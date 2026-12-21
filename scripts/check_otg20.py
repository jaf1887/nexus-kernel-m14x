"""Linux offline audit for Nexus Build 20. No device reads or image writes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
from zipfile import ZipFile

from audit_recore18 import (PORT, PORT_LENGTH, STOCK, drivers_from_vendor, with_booster,
                            pinned, kernel, image_exports, compare, module, linked, files, sha)
from recore85_trial import verify_origin
from verify_artifact import audit
from verify_build7 import ROOT

PARTS = {"boot", "dtbo", "init_boot", "recovery", "system_dlkm", "vbmeta",
         "vendor_boot", "vendor_dlkm"}
HOST = "xhci_exynos"


def check_backup(folder):
    manifest = json.loads((folder / "backup.json").read_bytes())
    hashes = manifest["hashes"]
    if manifest["hashAlgorithm"] != "SHA-256" or set(hashes) != PARTS:
        raise ValueError("incomplete backup or wrong algorithm")
    for name in sorted(PARTS):
        path = folder / (name + ".img")
        if not path.is_file() or path.is_symlink() or not path.stat().st_size:
            raise ValueError("missing regular backup file " + name)
        if path.name in STOCK and path.stat().st_size != STOCK[path.name][0]:
            raise ValueError("wrong full partition size " + name)
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1 << 20), b""):
                digest.update(block)
        if digest.hexdigest() != hashes[name]:
            raise ValueError("backup digest mismatch " + name)
    print("Eight backup hashes match their manifest. Restore remains untested.")


def has_header(data):
    # Structural check only. An AVB0 marker is insufficient to trust an image.
    if len(data) < 64 or data[-64:-60] != b"AVBf":
        return False
    original, offset, length = struct.unpack_from(">QQQ", data, len(data) - 52)
    return (0 < original <= offset and length >= 256 and offset + length <= len(data) - 64
            and data[offset:offset+4] == b"AVB0")


def host_exports(elf):
    with os.fdopen(os.memfd_create("xhci-review"), "wb") as stream:
        stream.write(elf)
        stream.seek(0)
        rows = subprocess.check_output(
            ["modprobe", "--show-exports", f"/proc/self/fd/{stream.fileno()}"],
            pass_fds=(stream.fileno(),), text=True).splitlines()
    result = {}
    for line in rows:
        crc, symbol = line.split()
        if symbol in result:
            raise ValueError("duplicate xHCI export")
        result[symbol] = (HOST, int(crc, 16))
    return result


def substitute(drivers, exports, candidate, supplied):
    info, refs = candidate
    original, expected = drivers[HOST]
    if info["name"] != HOST or original["depends"] != info["depends"] or refs != expected:
        raise ValueError("xHCI import or dependency mismatch")
    if not supplied or supplied != {k: v for k, v in exports.items() if v[0] == HOST}:
        raise ValueError("xHCI export mismatch")
    return drivers | {HOST: candidate}


def review(folder, archive, booster):
    check_backup(folder)
    state = json.loads((ROOT / "PROGRESS.json").read_bytes())["recore85_otg"]["build20"]
    if sha(archive.read_bytes()) != state["artifact_sha256"]:
        raise ValueError("wrong Build 20 archive")
    payloads = {}
    for name, digest in PORT.items():
        full = (folder / name).read_bytes()
        payloads[name] = full[:PORT_LENGTH[name]]
        if sha(payloads[name]) != digest:
            raise ValueError("backup is not the reviewed ReCore payload " + name)
        if name != "dtbo.img":
            print(name, "AVB footer points to a plausible header:", has_header(full))
    original = image_exports(kernel(payloads["boot.img"]), 0x2129038, 0x21400f0)
    drivers, exports = drivers_from_vendor(payloads["vendor_boot.img"])
    drivers = with_booster(drivers, booster.read_bytes())
    with ZipFile(archive) as z:
        verify_origin(z, state["sha"], state["profile"])
        audit(z, False)
        patch = "patches/m14x-xhci-otg.patch"
        if sha((ROOT / patch).read_bytes()) + "  " + patch not in z.read("inputs.txt").decode().splitlines():
            raise ValueError("OTG patch provenance mismatch")
        elf, = (data for name, data in files(z) if name == "drivers/usb/host/xhci-exynos.ko")
        if sha(elf) != state["xhci_sha256"]:
            raise ValueError("wrong xHCI driver")
        candidate = linked(z.read("Image"), z.read("export-boundaries.txt").decode())
    replacement = module(elf)
    proposed = substitute(drivers, exports, replacement, host_exports(elf))
    counts = compare(proposed, exports, original, candidate, replacement[0]["vermagic"])
    print("Single xHCI substitution:", len(proposed), "drivers, kernel and driver references:", counts)
    print("Module signature marker present:", elf.endswith(b"~Module signature appended~\n"))
    print("BLOCKED: signature trust, verified boot, recovery and device testing unresolved.")
    return 2


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("backup", "archive", "booster"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    raise SystemExit(review(args.backup, args.archive, args.booster))
