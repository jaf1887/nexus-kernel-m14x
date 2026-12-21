"""Offline kernel-only AK3 candidate for the pinned ReCore M14x layout."""
import argparse
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from audit_dzi1_stock import pinned, R3
from check_dzi1_firmware import PORT, PORT_LENGTH, STOCK
from nexus_pair import PROFILE
from package_dzi1 import encode
from recore85_trial import trial, verify_origin
from verify_artifact import audit
from verify_build7 import ROOT, sha

STATE = "recore85_run_50780307431"
NAME = "Nexus-m14x-ReCore85-DZI1-BakaSU-35307-KernelFlasher-EXPERIMENTAL.zip"


# Necessary Android reports only. They cannot establish hardware trust.
TARGET_REPORTS = {
    "ro.recore.codename": "monster14",
    "ro.build.version.oneui": "80500",
    "ro.build.version.release": "16",
    "ro.bootloader": "M146BXXSFDZI1",
    "ro.bootimage.build.version.incremental": "M146BXXSFDZI1",
    "ro.vendor.build.version.incremental": "M146BXXSFDZI1",
    "ro.boot.verifiedbootstate": "orange",
    "ro.boot.flash.locked": "0",
    "ro.boot.vbmeta.device_state": "unlocked",
    "ro.boot.veritymode": "enforcing",
    "ro.crypto.state": "encrypted",
}


def target_checks():
    lines = []
    for prop, expected in TARGET_REPORTS.items():
        lines.extend([
            f'actual=$(getprop {prop}) || stop_install "Cannot read {prop}"',
            f'[ "$actual" = "{expected}" ] || stop_install "Unexpected {prop}"',
        ])
    lines.extend([
        'actual=$(getenforce) || stop_install "Cannot read SELinux status"',
        '[ "$actual" = "Enforcing" ] || stop_install "Requires enforcing SELinux"',
    ])
    return "\n".join(lines)


def partition_digests(reference):
    # Only the exact reference payloads with zero tails. No truncation of
    # installed partitions, no wildcard matches and no replacement modules.
    result = {"init_boot.img": STOCK["init_boot.img"][1]}
    for name, digest in PORT.items():
        raw = pinned(reference / name, digest)
        if len(raw) != PORT_LENGTH[name]:
            raise ValueError("unexpected reference length")
        result[name] = sha(raw + bytes(STOCK[name][0] - len(raw)))
    return result


def check_backups(directory, expected):
    for name, digest in expected.items():
        if len(pinned(directory / name, digest)) != STOCK[name][0]:
            raise ValueError("incomplete backup")


def assemble(template, reference, image):
    if sha(template) != R3:
        raise ValueError("wrong AK3 base")
    trial(pinned(reference / "boot.img", PORT["boot.img"]), image)
    digests = partition_digests(reference)
    with ZipFile(BytesIO(template)) as old:
        files = {i.filename: old.read(i) for i in old.infolist()}
        modes = {i.filename: i.external_attr for i in old.infolist()}
    script = files["anykernel.sh"].decode("ascii")
    for name, digest in digests.items():
        original = STOCK[name][1]
        if script.count(original) != 1:
            raise ValueError("partition binding missing")
        script = script.replace(original, digest)
    if script.count(sha(files["Image"])) != 1:
        raise ValueError("missing Image binding")
    script = script.replace(sha(files["Image"]), sha(image))
    script = script.replace("Manual recovery installation only.", "Manual Kernel Flasher AK3 installation.")
    script = script.replace("BakaSU dca70aef development", "ReCore 8.5 BakaSU RC3 Nexus development")
    lock = '[ "$(getprop ro.boot.flash.locked)" = 0 ] || stop_install "Requires confirmed unlocked bootloader"'
    if script.count(lock) != 1:
        raise ValueError("unexpected bootloader guard")
    script = script.replace(lock, target_checks())
    files["anykernel.sh"] = script.encode("ascii")
    files["Image"] = image
    return encode(files, modes)


def prepare(base, reference, artifact, state):
    # This legacy installer supplies only an Image. It cannot deliver vendor
    # modules or add the signature from a separately prepared boot image.
    review = state.get("ak3_roundtrip", {})
    if review.get("vendor_boot_required"):
        raise ValueError("OTG fix requires vendor_boot, unsupported by this boot-only installer")
    signed = state.get("signing_review", {}).get("boot_signed_sha256")
    if signed and review.get("repacked_boot_sha256") != signed:
        raise ValueError("repacked boot does not match the signed image")
    if state.get("packaging_blocked"):
        raise ValueError("Build 19 rejected by Kernel Flasher backup review. Do not flash.")
    if (state.get("status") != "success" or state.get("profile") != PROFILE
            or not state.get("offline_recheck") == "passed"
            or state.get("driver_audit") != "passed" or state.get("apk_controls") != 5):
        raise ValueError("requires successful build, driver and signer review")
    if (review.get("vendor_boot_required") is not False or not signed
            or state.get("signing_review", {}).get("device_trust_verified") is not True):
        raise ValueError("missing explicit vendor and boot trust evidence")
    with ZipFile(BytesIO(pinned(artifact, state["artifact_sha256"]))) as z:
        verify_origin(z, state["sha"], PROFILE)
        audit(z, False)
        image = z.read("Image")
        if sha(image) != state["image_sha256"]:
            raise ValueError("unreviewed Image")
    return assemble(pinned(base, R3), reference, image)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("base", "reference", "artifact"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    state = json.loads((ROOT / "PROGRESS.json").read_bytes())[STATE]
    data = prepare(args.base, args.reference, args.artifact, state)
    output = ROOT / "work-audit" / "kernel-flasher" / NAME
    if output.resolve() != output or output.is_symlink():
        raise ValueError("unexpected redirect")
    output.parent.mkdir(exist_ok=True)
    if not output.exists():
        with output.open("xb") as stream:
            stream.write(data)
    pinned(output, sha(data))
    print(sha(data), NAME)
    print("Hardware unverified. Do not flash without a matching backup and recovery plan.")
