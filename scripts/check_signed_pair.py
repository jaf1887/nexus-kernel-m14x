"""Offline Build 21 ZIP round trip. Never runs an installer or accesses block devices."""
import argparse
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from audit_dzi1_stock import pinned
from check_build20_chain import load_tool, parse
from verify_build7 import ROOT, sha
from verify_otg20_signing import AVB, WORK, check_report

NAMES = ("boot", "vendor_boot")
NOTICE = b"Private Build 21 transport test only. No installer. DO NOT FLASH.\n"
TOOLS = {
    "archive": ("tools/busybox", "66436dc1e97d22886ed2d35bd69a9cb82bb0fdba4e4267c5184cee1d39a2f5f4",
                "qemu-arm-static", "0e5aea985be10c663432827468cd51e86cc53e53dfb9e3c1bee9fd2be7bd75be"),
    "fallback": ("lib/arm64-v8a/libbusybox.so", "4d60ab3f5a59ebb2ca863f2f514e6924401b581e9b64f602665c008177626651",
                 "arm64/qemu-aarch64-static", "ea42f43dce8e04f73535e5cd70c523a35dff69f02dca71cf5be0c61deba7fdf5"),
}


def encode(images):
    if set(images) != set(NAMES):
        raise ValueError("expected the exact boot pair")
    stream = BytesIO()
    with ZipFile(stream, "w") as z:
        for name, data in [("DO-NOT-FLASH.txt", NOTICE)] + [(k + ".img", images[k]) for k in NAMES]:
            info = ZipInfo(name)
            info.create_system = 3  # Unix metadata on every host, including Windows.
            info.external_attr = 0o100644 << 16
            z.writestr(info, data, compress_type=ZIP_DEFLATED)
    return stream.getvalue()


def check_archive(data, images):
    with ZipFile(BytesIO(data)) as z:
        expected = {"DO-NOT-FLASH.txt": NOTICE, **{k + ".img": images[k] for k in NAMES}}
        if z.namelist() != list(expected):
            raise ValueError("unexpected ZIP inventory")
        for item in z.infolist():
            body = expected[item.filename]
            if item.file_size != len(body) or z.read(item) != body:
                raise ValueError("ZIP payload changed " + item.filename)


def verify_extracted(tool, folder, public, parent, images):
    for name in NAMES:
        path = folder / (name + ".img")
        if path.resolve() != path or path.read_bytes() != images[name]:
            raise ValueError("extraction mismatch " + name)
        footer, hdr, rows, _ = parse(tool, path)
        expected = [r for r in parent if getattr(r, "partition_name", None) == name]
        if (not footer or hdr.flags or len(rows) != 1 or len(expected) != 1
                or not isinstance(rows[0], tool.AvbHashDescriptor) or rows[0].flags
                or rows[0].encode() != expected[0].encode()
                or footer.original_image_size != rows[0].image_size):
            raise ValueError("different descriptor " + name)
        report = subprocess.check_output(
            [sys.executable, "-B", AVB, "verify_image", "--image", path, "--key", public],
            text=True, timeout=120)
        check_report(report, {name: (path, footer.original_image_size)})


def review(vendor, runtime, flasher):
    base = WORK / "otg21-private"
    if (not str(base).startswith("/mnt/d/") or base.resolve() != base
            or shutil.disk_usage(base).free < 1024**3):
        raise ValueError("requires D storage under WSL")
    os.environ["TMPDIR"] = str(base)
    tool = load_tool()
    state = json.loads((ROOT / "PROGRESS.json").read_bytes())["recore85_otg"]["build21"]
    signing = state["signing_review"]
    source = base / "review"
    images = {"boot": pinned(source / "boot.img", signing["boot_signed_sha256"]),
              "vendor_boot": pinned(vendor, state["ak3_roundtrip"]["signed_vendor_boot_sha256"])}
    parent = source / "DZI1-reference-only.avb"
    blob = pinned(parent, signing["reference_sha256"])
    public = source / "Nexus-AVB-public.pem"
    footer, hdr, rows, _ = parse(tool, parent)
    start = hdr.SIZE + hdr.authentication_data_block_size
    offset = start + hdr.public_key_offset
    if (footer or hdr.flags or blob[offset:offset+hdr.public_key_size] != tool.RSAPublicKey(str(public)).encode()
            or not tool.verify_vbmeta_signature(hdr, blob[:start+hdr.auxiliary_data_block_size])):
        raise ValueError("wrong offline parent")
    data = encode(images)
    check_archive(data, images)
    print("Transport ZIP", len(data), sha(data), flush=True)
    for variant, archive in (("archive", runtime), ("fallback", flasher)):
        member, digest, emulator, expected = TOOLS[variant]
        qemu = WORK / "ak3-runtime" / emulator
        pinned(qemu, expected)
        with ZipFile(archive) as z:
            binary = z.read(member)
        if sha(binary) != digest:
            raise ValueError("unexpected extraction tool")
        with TemporaryDirectory(dir=base) as tmp:
            folder = Path(tmp)
            folder.chmod(0o755)
            (folder / "busybox").write_bytes(binary)
            (folder / "busybox").chmod(0o755)
            (folder / "pair.zip").write_bytes(data)
            out = folder / "output"
            out.mkdir()
            out.chmod(0o777)
            subprocess.run(["setpriv", "--reuid=nobody", "--regid=nogroup", "--clear-groups",
                            "--no-new-privs", qemu, folder / "busybox", "unzip", "-o", folder / "pair.zip"],
                           cwd=out, env=dict(PATH="/usr/bin:/bin", HOME=str(out), TMPDIR=str(out)),
                           check=True, timeout=180)
            verify_extracted(tool, out, public, rows, images)
            print(variant, "both signed images and descriptors match", flush=True)
    print("Transport test only. No flash approval.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vendor_boot", type=Path)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("flasher", type=Path)
    args = parser.parse_args()
    review(args.vendor_boot, args.runtime, args.flasher)
