"""Reproduce both m14x v4 payloads with AOSP before staging private signing inputs."""
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from check_dzi1_firmware import PORT, PORT_LENGTH, STOCK
from check_otg20 import check_backup
from recore85_trial import verify_origin
from stage_otg20 import FRAGMENT, ORIGINAL, locate, replace
from verify_artifact import audit
from verify_build7 import ROOT, sha

TOOLS = {
    "mkbootimg.py": "37d84b3d162e0bc62e36c1f4e1c63c85ea0caa9f29be023eb2f8efe006ad948c",
    "unpack_bootimg.py": "a9d260978a63bd06a24b6347e7dee8a28ff96639793caea15dff6aa491316308",
    "gki/generate_gki_certificate.py": "6ee0b2e3c3323ae8fccf326bf9a526451eac977005efabf7d129b3063bcfb945",
}
WORK = ROOT / "work-audit"
PAGE = 4096


def align(n):
    return (n + PAGE - 1) // PAGE * PAGE


def check_control(name, reference, control):
    if len(reference) != STOCK[name][0] or not control or control != reference[:len(control)]:
        raise ValueError("AOSP no-change control failed for " + name)
    if name == "boot.img":
        size = struct.unpack_from("<I", reference, 8)[0]
        if (reference[:8] != b"ANDROID!" or len(control) != PAGE + align(size)
                or any(reference[PAGE+size:]) or any(reference[44:PAGE])
                or struct.unpack_from("<I", reference, 12)[0] != 0):
            raise ValueError("unexpected boot layout")
    elif (name != "vendor_boot.img" or len(control) != PORT_LENGTH[name]
          or sha(control) != PORT[name]):
        raise ValueError("unexpected vendor layout")


def verify_delta(name, control, candidate, replacement):
    # Independent byte-level oracle. Device trees, command lines, platform
    # ramdisk, bootconfig, vendor board IDs and all padding must survive.
    if not replacement or len(candidate) >= STOCK[name][0]:
        raise ValueError("empty replacement or insufficient space")
    header = bytearray(control[:PAGE])
    if name == "boot.img":
        struct.pack_into("<I", header, 8, len(replacement))
        expected = header + replacement + bytes(-len(replacement) % PAGE)
    elif name == "vendor_boot.img":
        total = struct.unpack_from("<I", control, 24)[0]
        ramdisk_end = PAGE + align(total)
        dtb_len = struct.unpack_from("<I", control, 2100)[0]
        if struct.unpack_from("<III", control, 2112) != (216, 2, 108):
            raise ValueError("unexpected vendor table")
        table = ramdisk_end + align(dtb_len)
        size, offset, kind = struct.unpack_from("<III", control, table+108)
        if kind != 3 or offset + size != total or offset == 0:
            raise ValueError("unexpected DLKM layout")
        blob = control[PAGE:PAGE+offset] + replacement
        struct.pack_into("<I", header, 24, len(blob))
        tail = bytearray(control[ramdisk_end:])
        struct.pack_into("<I", tail, align(dtb_len)+108, len(replacement))
        expected = header + blob + bytes(-len(blob) % PAGE) + tail
    else:
        raise ValueError("unexpected target")
    if candidate != expected:
        raise ValueError("unexpected change in " + name)


def validate_fragment(old, new, digest):
    def unpack(blob):
        return subprocess.check_output(["lz4", "-dc"], input=blob, timeout=60)
    original = unpack(old)
    if sha(original) != FRAGMENT:
        raise ValueError("wrong DLKM input")
    _, start, end = locate(original)
    if sha(original[start:end]) != ORIGINAL or replace(unpack(new), original[start:end], digest) != original:
        raise ValueError("unexpected DLKM changes")


def assemble(name, replacement, directory, module_digest):
    def tool(script, *args):
        return subprocess.check_output(
            [sys.executable, "-B", WORK / "boot-tools" / script, *args],
            env=dict(os.environ, TMPDIR=str(directory)), timeout=90)
    boot = name == "boot.img"
    source = WORK / "kf-current" / name
    reference = source.read_bytes()
    if boot:
        if reference[:8] != b"ANDROID!" or any(reference[44:PAGE]):
            raise ValueError("expected empty boot command line and signature")
    elif sha(reference[:PORT_LENGTH[name]]) != PORT[name]:
        raise ValueError("wrong vendor payload")
    parts = directory / (name + ".parts")
    args = tool("unpack_bootimg.py", "--boot_img", source, "--out", parts,
                "--format=mkbootimg", "-0").decode().split("\0")
    if args[-1] == "":
        args.pop()
    if args[:2] != ["--header_version", "4"]:
        raise ValueError("expected boot header v4")
    output = "--output" if boot else "--vendor_boot"
    control = directory / (name + ".control")
    tool("mkbootimg.py", *args, output, control)
    old = control.read_bytes()
    check_control(name, reference, old)
    component = parts / ("kernel" if boot else "vendor_ramdisk01")
    if not boot:
        validate_fragment(component.read_bytes(), replacement, module_digest)
    if args.count(str(component)) != 1:
        raise ValueError("ambiguous replacement component")
    component.write_bytes(replacement)
    dest = directory / (name + ".unsigned")
    tool("mkbootimg.py", *args, output, dest)
    result = dest.read_bytes()
    verify_delta(name, old, result, replacement)
    return result


def main():
    private = WORK / "otg20-private"
    output = private / "presign"
    if (not str(WORK).startswith("/mnt/d/") or output.resolve() != output
            or shutil.disk_usage(WORK).free < 1024**3):
        raise ValueError("requires local D storage under WSL")
    for script, expected in TOOLS.items():
        if sha((WORK / "boot-tools" / script).read_bytes()) != expected:
            raise ValueError("unexpected AOSP tool " + script)
    state = json.loads((ROOT / "PROGRESS.json").read_bytes())["recore85_otg"]["build20"]
    archive = WORK / "build20.zip"
    if sha(archive.read_bytes()) != state["artifact_sha256"]:
        raise ValueError("wrong build archive")
    check_backup(WORK / "kf-current")
    with ZipFile(archive) as z:
        verify_origin(z, state["sha"], state["profile"])
        audit(z, False)
        image = z.read("Image")
    fragment = (private / "dlkm-hc-review-only.cpio.lz4").read_bytes()
    with TemporaryDirectory(dir=private) as temp:
        payloads = {name: assemble(name, data, Path(temp), state["xhci_sha256"])
                    for name, data in [("boot.img", image), ("vendor_boot.img", fragment)]}
    output.mkdir(exist_ok=True)
    for name, data in payloads.items():
        path = output / (name + ".unsigned")
        if path.is_symlink() or path.resolve() != path:
            raise ValueError("redirected output")
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(data)
        if path.read_bytes() != data:
            raise ValueError("private output mismatch")
        print(name, len(data), "bytes; byte-level checks passed")
    print("Unsigned signing inputs only. No AVB or device approval. Do not flash.")


if __name__ == "__main__":
    main()
