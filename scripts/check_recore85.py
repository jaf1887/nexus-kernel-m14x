"""Read-only USB comparison with ReCore 8.5 and Build 15. Never approves flashing."""
import argparse
import gzip
from io import BytesIO
import json
from pathlib import Path
import subprocess
import zipfile

from audit_dzi1_stock import BUILD15, pinned
from check_dzi1_firmware import PORT
from dzi1 import check_image
from nexus_profile import parse
from recore85_trial import kernel
from verify_build7 import REFERENCE

RELEASE = "5.15.189-android13-8"
TARGET = {
    "ro.product.vendor.model": "SM-M146B",
    "ro.product.vendor.device": "m14x",
    "ro.bootloader": "M146BXXSFDZI1",
    "ro.bootimage.build.version.incremental": "M146BXXSFDZI1",
    "ro.build.version.release": "16",
    "ro.build.version.oneui": "80500",
    "ro.recore.codename": "monster14",
    "sys.boot_completed": "1",
}
REVIEW = ("BLOCK_LEGACY_AUTOLOAD", "DISABLE_LOCKSCREEN_USB_RESTRICTION",
          "SCSC_AP_INTERFACE_NAME", "FIVE", "PROCA", "SECURITY_DEFEX",
          "SECURITY_SAFESETID", "FS_ENCRYPTION", "SECURITY_SELINUX", "THERMAL")


def usb(*args):
    return subprocess.check_output(["adb", "-d", "exec-out", *args],
                                   stderr=subprocess.DEVNULL, timeout=20)


def compare(reference, candidate, expected, read=usb):
    for prop, value in TARGET.items():
        if read("getprop", prop).strip() != value.encode():
            raise ValueError("target mismatch: " + prop)
    if read("uname", "-r").strip() != RELEASE.encode():
        raise ValueError("kernel release mismatch")
    live = gzip.decompress(read("cat", "/proc/config.gz"))
    if live != reference:
        raise ValueError("running configuration differs from ReCore 8.5")
    before, after = parse(live.decode()), parse(candidate.decode())
    changed = {k for k in before.keys() | after.keys()
               if before.get(k, "n") != after.get(k, "n")}
    rows = [line.split() for line in read("cat", "/proc/modules").splitlines()]
    if not rows or any(len(row) < 6 or row[4] != b"Live" for row in rows):
        raise ValueError("missing or unstable module inventory")
    loaded = {row[0].decode() for row in rows}
    if len(loaded) != len(rows) or loaded != expected:
        raise ValueError("module inventory mismatch")
    return {
        "reference_config_exact": True,
        "matched_module_names": len(loaded),
        "module_binaries_verified": False,
        "selinux_enforcing": read("getenforce").strip() == b"Enforcing",
        "encryption_reported": read("getprop", "ro.crypto.state").strip() == b"encrypted",
        "unlock_reported": read("getprop", "ro.boot.flash.locked").strip() == b"0",
        "build15_effective_differences": len(changed),
        "review_differences": [k for k in REVIEW if k in changed],
        "installed_partitions_verified": False,
        "flash_approved": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("boot", type=Path)
    parser.add_argument("artifact", type=Path)
    args = parser.parse_args()
    image = kernel(pinned(args.boot, PORT["boot.img"]))
    if b"Linux version " + RELEASE.encode() + b" " not in image:
        raise ValueError("unexpected reference release")
    reference = gzip.decompress(image.partition(b"IKCFG_ST")[2].partition(b"IKCFG_ED")[0])
    with zipfile.ZipFile(BytesIO(pinned(args.artifact, BUILD15))) as archive:
        candidate = archive.read("kernel.config")
        check_image(candidate, archive.read("Image"))
    expected = {m["name"] for m in json.loads(REFERENCE.read_bytes())["modules"].values()}
    print(json.dumps(compare(reference, candidate, expected), indent=2))
    return 2  # This comparison cannot establish flash safety.


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, EOFError, subprocess.SubprocessError, zipfile.BadZipFile):
        raise SystemExit("Comparison refused. Check pinned inputs, USB access and target.")
