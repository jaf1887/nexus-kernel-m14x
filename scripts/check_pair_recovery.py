"""Offline fault injection with bytearrays only. No installer or device interface."""
import argparse
import json
from pathlib import Path

from check_otg20 import check_backup
from check_signed_pair import NAMES, check_archive, encode
from verify_build7 import ROOT, sha


def validate(pair, sizes, hashes):
    if set(pair) != set(NAMES) or set(sizes) != set(NAMES) or set(hashes) != set(NAMES):
        raise ValueError("expected boot and vendor_boot only")
    for name in NAMES:
        if (not pair[name] or len(pair[name]) != sizes[name]
                or sha(pair[name]) != hashes[name]):
            raise ValueError("size or checksum mismatch for " + name)


def simulate(original, candidate, expected, target, cut=None, restore_fault=None, corrupt=None):
    sizes = {name: len(original[name]) for name in NAMES}
    validate(original, sizes, expected)
    validate(candidate, sizes, target)
    memory = {name: bytearray(original[name]) for name in NAMES}
    backup = {name: bytes(memory[name]) for name in NAMES}
    validate(backup, sizes, expected)
    touched = []
    try:
        for name in NAMES:
            touched.append(name)
            if cut and cut[0] == name:
                offset = cut[1]
                if not 0 <= offset <= sizes[name]:
                    raise ValueError("invalid fault offset")
                memory[name][:offset] = candidate[name][:offset]
                raise InterruptedError
            memory[name][:] = candidate[name]
            if corrupt == name:
                memory[name][-1] ^= 1
            if sha(memory[name]) != target[name]:
                raise IOError("readback mismatch")
        validate(memory, sizes, target)
        return "candidate matched"
    except OSError:
        # Model an independent recovery session with intact saved bytes.
        validate(backup, sizes, expected)
        for name in reversed(touched):
            memory[name][:] = backup[name]
            if restore_fault == name:
                memory[name][0] ^= 1
        try:
            validate(memory, sizes, expected)
        except ValueError:
            return "recovery required"
        return "original matched"


def review(vendor):
    root = ROOT / "work-audit"
    folder = root / "kf-current"
    state = json.loads((ROOT / "PROGRESS.json").read_bytes())["recore85_otg"]["build21"]
    check_backup(folder)
    manifest = json.loads((folder / "backup.json").read_bytes())
    if manifest["type"] != "raw":
        raise ValueError("expected raw backup")
    expected = {k: manifest["hashes"][k] for k in NAMES}
    original = {k: (folder / (k + ".img")).read_bytes() for k in NAMES}
    candidate = {"boot": (root / "otg21-private/review/boot.img").read_bytes(),
                 "vendor_boot": vendor.read_bytes()}
    target = {"boot": state["signing_review"]["boot_signed_sha256"],
              "vendor_boot": state["ak3_roundtrip"]["signed_vendor_boot_sha256"]}
    archive = encode(candidate)
    if sha(archive) != state["pair_transport_review"]["zip_sha256"]:
        raise ValueError("unexpected transport ZIP")
    check_archive(archive, candidate)
    cases = [({}, "candidate matched")]
    for name in NAMES:
        size = len(original[name])
        for offset in (0, 4096, size // 2, size - 64, size):
            cases.append((dict(cut=(name, offset)), "original matched"))
        cases.append((dict(corrupt=name), "original matched"))
        cases.append((dict(corrupt="vendor_boot", restore_fault=name), "recovery required"))
    for fault, result in cases:
        if simulate(original, candidate, expected, target, **fault) != result:
            raise ValueError("unexpected fault outcome " + str(fault))
    print(len(cases), "offline cases passed. No hardware restore or power-loss proof.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vendor", type=Path)
    review(parser.parse_args().vendor)
