"""Offline diagnostic only. Build 18 failed the full module compatibility gate."""
import argparse
from io import BytesIO
import json
import os
from pathlib import Path
import re
import struct
import subprocess
from zipfile import ZipFile

from audit_dzi1_stock import compare, pinned
from check_dzi1_firmware import PORT, PORT_LENGTH, STOCK
from dzi1 import check_image
from recore85_trial import kernel, trial, verify_origin
from verify_artifact import checksums
from reference_build7 import files
from verify_build7 import (REFERENCE, compare as compare_build, image_exports,
                           inventory, linked, module, sha, symvers)

DIGEST = "f1d4701d166ef9fb67d3276e7872709f1bd33b3c20b284346e6872a1b7777cf3"
REVISION = "e44f0838e09f70077697e3196676f8f3193bc19b"


TEST10_VENDOR = "7361e0908a05420a2b40f776c7daa8e7d8c94db6cd13afd20df0fbf2b2b956f9"
TEST10_XHCI = "01e8c5c3de4f84ba3586e180b058b651974e29072858dfe8af9688560144d8bb"


def drivers_from_vendor(blob):
    drivers, exports, _ = _inventory(blob, PORT["vendor_boot.img"])
    return drivers, exports


def _inventory(blob, expected):
    if sha(blob) != expected:
        raise ValueError("wrong vendor image")
    size = struct.unpack_from("<I", blob, 24)[0]
    data = subprocess.check_output(["lz4", "-dc"], input=blob[4096:4096+size])
    drivers, exports, hashes = {}, {}, {}
    # Locate newc headers across concatenated archives in this exact ramdisk.
    for match in re.finditer(rb"070701[0-9A-Fa-f]{104}", data):
        p = match.start()
        length = int(data[p+54:p+62], 16)
        n = int(data[p+94:p+102], 16)
        if not data[p+110:p+109+n].endswith(b".ko"):
            continue
        start = (p+110+n+3) & ~3
        elf = data[start:start+length]
        info, refs = module(elf)
        name = info["name"]
        if name in drivers:
            raise ValueError("duplicate vendor module")
        drivers[name] = (info, refs)
        hashes[name] = sha(elf)
        if b"__ksymtab_strings" not in elf:
            continue
        # kmod inspection only. Never insert a driver or extract to disk.
        with os.fdopen(os.memfd_create("driver"), "wb") as f:
            f.write(elf)
            f.flush()
            f.seek(0)
            lines = subprocess.check_output(
                ["modprobe", "--show-exports", f"/proc/self/fd/{f.fileno()}"],
                pass_fds=(f.fileno(),), text=True)
        for row in lines.splitlines():
            crc, symbol = row.split()
            if symbol in exports:
                raise ValueError("duplicate vendor export")
            exports[symbol] = (name, int(crc, 16))
    if len(drivers) != 297:
        raise ValueError("incomplete vendor modules")
    return drivers, exports, hashes


def compare_test10(original, newer):
    drivers, exports, hashes = original
    candidate, providers, updated = newer
    if drivers != candidate or exports != providers or hashes.keys() != updated.keys():
        raise ValueError("test 10 driver contract drift")
    changes = [name for name in hashes if hashes[name] != updated[name]]
    if len(changes) != 1 or updated[changes[0]] != TEST10_XHCI:
        raise ValueError("unexpected test 10 driver changes")
    print("Only the reviewed xHCI driver differs. No runtime or AVB approval.")


def check_delta(current, reported):
    delta = compare_build(json.loads(REFERENCE.read_bytes()), current)
    if delta != reported or delta["kernel"] or delta["trees"]:
        raise ValueError("incorrect report or kernel/tree drift")
    if delta["modules"]:
        print("Rejected modules", delta["modules"])


BOOSTER = "87daa0addea9a7cb935d5fd24ee88c0e83e96d6d88fccf36b6aa7e5ed868ce6b"


def with_booster(drivers, data):
    if sha(data) != BOOSTER:
        raise ValueError("wrong DZI1 input booster")
    info, imports = module(data)
    name = info["name"]
    if name != "input_booster_lkm" or name in drivers or b"__ksymtab_strings" in data:
        raise ValueError("unexpected late module or duplicate provider")
    return drivers | {name: (info, imports)}


def verify_backup_layout(backup, stock, reference):
    """Verify complete files first. Never create a truncated image for flashing."""
    manifest = json.loads((backup / "backup.json").read_bytes())
    if manifest.get("hashAlgorithm") != "SHA-256":
        raise ValueError("unexpected backup digest algorithm")
    for name, (length, digest) in STOCK.items():
        expected = pinned(stock / name, digest)
        actual = pinned(backup / name, manifest["hashes"][Path(name).stem])
        if len(actual) != length or len(expected) != length:
            raise ValueError("incomplete partition " + name)
        if name in PORT:
            payload = pinned(reference / name, PORT[name])
            if len(payload) != PORT_LENGTH[name]:
                raise ValueError("wrong reference length")
            if actual[:len(payload)] != payload or actual[len(payload):] != expected[len(payload):]:
                raise ValueError("unexpected payload or tail " + name)
        elif actual != expected:
            raise ValueError("unexpected stock partition " + name)


def inspect(root, artifact, booster=None, *, nexus_state=None):
    digest, revision, profile = DIGEST, REVISION, "recore85-lz4"
    if nexus_state is not None:
        from nexus_pair import PROFILE
        if nexus_state["status"] != "success" or nexus_state["profile"] != PROFILE:
            raise ValueError("unsuccessful Nexus build")
        digest, revision, profile = nexus_state["artifact_sha256"], nexus_state["sha"], PROFILE
    boot = pinned(root / "boot.img", PORT["boot.img"])
    pinned(root / "dtbo.img", PORT["dtbo.img"])
    original = image_exports(kernel(boot), 0x2129038, 0x21400f0)
    with ZipFile(BytesIO(pinned(artifact, digest))) as z:
        checksums(z, False)
        verify_origin(z, revision, profile)
        image = z.read("Image")
        print(check_image(z.read("kernel.config"), image, profile=profile,
                          baseline=z.read("baseline-nexus.config")))
        candidate = linked(image, z.read("export-boundaries.txt").decode())
        all_symbols, builtins = symvers(z.read("Module.symvers").decode())
        if candidate != builtins:
            raise ValueError("linked exports differ")
        current = inventory(files(z), all_symbols)
        current["kernel"] = candidate
        if nexus_state is not None:
            from verify_artifact import audit
            audit(z, False)
        check_delta(current, json.loads(z.read("build7-delta.json")))
        magic = {info["vermagic"] for info in current["modules"].values()}
    drivers, exports = drivers_from_vendor(pinned(root / "vendor_boot.img", PORT["vendor_boot.img"]))
    if len(magic) != 1:
        raise ValueError("inconsistent module versions")
    version = magic.pop()
    print("Original driver imports", compare(drivers, exports, original, candidate, version))
    if booster is not None:
        drivers = with_booster(drivers, pinned(booster, BOOSTER))
        print("Including DZI1 reference booster",
              compare(drivers, exports, original, candidate, version))
    print("Mixed module mismatches", sorted({key for _, refs in drivers.values()
          for key, crc in refs.items() if all_symbols.get(key) != crc}))
    print("In-memory trial bytes", len(trial(boot, image)))
    print("Reference comparison only. Do not mix modules or flash.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--dzi1-booster", type=Path, help="DZI1 vendor_dlkm reference only")
    parser.add_argument("--nexus", action="store_true")
    parser.add_argument("--backup-layout", nargs=2, type=Path, metavar=("KF_DIRECTORY", "DZI1_DIRECTORY"))
    parser.add_argument("--compare-test10", type=Path, help="separate diagnostic vendor_boot only")
    args = parser.parse_args()
    if args.compare_test10:
        old = PORT["vendor_boot.img"]
        compare_test10(_inventory(pinned(args.reference / "vendor_boot.img", old), old),
                       _inventory(pinned(args.compare_test10, TEST10_VENDOR), TEST10_VENDOR))
    if args.backup_layout:
        if not args.dzi1_booster:
            parser.error("supply the input booster from the backed-up vendor_dlkm")
        verify_backup_layout(*args.backup_layout, args.reference)
        print("Confirmed ReCore payloads with stock DZI1 tails. Build 19 incompatible.")
    state = None
    if args.nexus:
        from package_recore import STATE
        from verify_build7 import ROOT
        state = json.loads((ROOT / "PROGRESS.json").read_bytes())[STATE]
    inspect(args.reference, args.artifact, args.dzi1_booster, nexus_state=state)
