"""Offline m14x Build 20 driver integration test. Produces only a private DLKM fragment."""
import json
from pathlib import Path
import struct
import subprocess
from zipfile import ZipFile

from audit_recore18 import PORT, PORT_LENGTH, files, module, sha
from check_otg20 import host_exports
from verify_build7 import ROOT

TARGET = b"lib/modules/xhci-exynos.ko"
ORIGINAL = "e49471f4ecd6758fe257a2c7050c3ff1653138eb67c1be1a83caca30c0fe36e6"
FRAGMENT = "8ae48dcdab9058ad236fd7a90fe7b5111950e5ea5c8b19121dde645e92cf48cc"


def locate(data):
    # ReCore's DLKM trailer uses NUL rather than ASCII zero in unused fields.
    pos = 0
    hosts = []
    modules = set()
    while pos < len(data):
        if data[pos:pos+6] != b"070701":
            raise ValueError("invalid newc header")
        length = int(data[pos+94:pos+102], 16)
        start = (pos + 110 + length + 3) & ~3
        raw = data[pos+110:pos+110+length]
        if length < 2 or len(raw) != length or raw[-1:] != b"\0" or b"\0" in raw[:-1]:
            raise ValueError("invalid newc name")
        name = raw[:-1]
        if name == b"TRAILER!!!":
            if start != len(data) or len(hosts) != 1 or len(modules) != 297:
                raise ValueError("unexpected DLKM inventory")
            return hosts[0]
        size = int(data[pos+54:pos+62], 16)
        if size < 0 or start + size > len(data):
            raise ValueError("truncated record")
        if name.endswith(b".ko"):
            if name in modules:
                raise ValueError("duplicate module")
            modules.add(name)
        if name == TARGET:
            hosts.append((pos, start, start + size))
        pos = (start + size + 3) & ~3
    raise ValueError("missing trailer")


def replace(data, new, expected):
    pos, start, end = locate(data)
    if not new or sha(data[start:end]) != expected:
        raise ValueError("unexpected driver")
    header = data[:pos+54] + f"{len(new):08X}".encode() + data[pos+62:start]
    return header + new + bytes(-len(new) % 4) + data[(end+3) & ~3:]


def stage():
    work = ROOT / "work-audit"
    state = json.loads((ROOT / "PROGRESS.json").read_bytes())["recore85_otg"]["build20"]
    archive = work / "build20.zip"
    if sha(archive.read_bytes()) != state["artifact_sha256"]:
        raise ValueError("wrong build archive")
    with ZipFile(archive) as z:
        new, = (d for k, d in files(z) if k == "drivers/usb/host/xhci-exynos.ko")
    if sha(new) != state["xhci_sha256"]:
        raise ValueError("wrong Build 20 module")
    name = "vendor_boot.img"
    vendor = (work / "kf-current" / name).read_bytes()
    if sha(vendor[:PORT_LENGTH[name]]) != PORT[name]:
        raise ValueError("unexpected vendor payload")
    align = lambda size: (size+4095) & ~4095
    ramdisk = struct.unpack_from("<I", vendor, 24)[0]
    table = 4096 + align(ramdisk) + align(struct.unpack_from("<I", vendor, 2100)[0])
    size, offset, kind = struct.unpack_from("<III", vendor, table+108)
    if kind != 3 or offset+size != ramdisk:
        raise ValueError("unexpected DLKM table")
    decompress = lambda b: subprocess.check_output(["lz4", "-dc"], input=b)
    original = decompress(vendor[4096+offset:4096+ramdisk])
    if sha(original) != FRAGMENT:
        raise ValueError("wrong DLKM fragment")
    _, start, end = locate(original)
    old = original[start:end]
    before, after = module(old), module(new)
    if (before[1] != after[1] or host_exports(old) != host_exports(new)
            or any(before[0][k] != after[0][k] for k in ("name", "depends"))):
        raise ValueError("driver contract mismatch")
    candidate = replace(original, new, ORIGINAL)
    compressed = subprocess.check_output(["lz4", "-l", "-12", "-c"], input=candidate)
    if table + align(offset + len(compressed)) - align(ramdisk) + 4096 > len(vendor):
        raise ValueError("fragment exceeds vendor partition capacity")
    readback = decompress(compressed)
    if readback != candidate or replace(readback, old, sha(new)) != original:
        raise ValueError("round trip failed")
    dest = work / "otg20-private" / "dlkm-hc-review-only.cpio.lz4"
    if dest.resolve() != dest or not str(dest).startswith("/mnt/d/"):
        raise ValueError("use the verified D drive under WSL")
    dest.parent.mkdir(exist_ok=True)
    if not dest.exists():
        with dest.open("xb") as stream:
            stream.write(compressed)
    if dest.read_bytes() != compressed:
        raise ValueError("output mismatch")
    print("DLKM round trip passed. Only xHCI changed. Bytes:", size, "->", len(compressed))
    print("Private fragment only. No boot image, signature or flash approval.")


if __name__ == "__main__":
    stage()
