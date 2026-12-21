"""Read-only USB comparison with ReCore 8.5 and pinned Build 15 or 18. Never approves flashing."""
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


def boot_evidence(config, read=usb):
    """Classify Android reports only. Even consistent properties can be spoofed."""
    fields = tuple(read("getprop", "ro.boot." + key).strip()
                   for key in ("flash.locked", "vbmeta.device_state", "verifiedbootstate"))
    reports = {
        (b"1", b"locked", b"green"): "locked/green",
        (b"1", b"locked", b"yellow"): "locked/yellow",
        (b"0", b"unlocked", b"orange"): "unlocked/orange",
    }
    report = reports.get(fields, "incomplete" if not all(fields) else "inconsistent or unknown")
    return {
        "android_boot_report": report,
        "unlock_reported": report == "unlocked/orange",
        "bootconfig_spoof_support": b"CONFIG_KSU_SUSFS_SPOOF_CMDLINE_OR_BOOTCONFIG=y" in config.splitlines(),
        "physical_lock_verified": False,
    }


def graph(modules):
    result = {}
    for info in modules:
        name = info["name"]
        deps = info["depends"].replace("-", "_").split(",") if info["depends"] else []
        if name in result or len(set(deps)) != len(deps):
            raise ValueError("duplicate driver or dependency")
        result[name] = set(deps)
    if any(not deps <= result.keys() for deps in result.values()):
        raise ValueError("unknown dependency")
    return result


def verify_holders(rows, expected):
    # /proc/modules lists consumers per provider. ELF depends lists providers per consumer.
    actual = {name: set() for name in expected}
    for row in rows:
        provider = row[0].decode()
        if row[3] == b"-":
            continue
        for client in row[3].decode().removesuffix(",").split(","):
            # Linux marks modules without an exit function in this same column.
            if client == "[permanent]":
                continue
            if client not in actual or provider in actual[client]:
                raise ValueError("unknown or duplicate module holder")
            actual[client].add(provider)
    if actual != expected:
        raise ValueError("live driver dependencies differ")
    return sum(map(len, actual.values()))


def compare(reference, candidate, expected, read=usb, *, build=15):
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
    if len(loaded) != len(rows) or loaded != set(expected):
        raise ValueError("module inventory mismatch")
    return {
        "reference_config_exact": True,
        "matched_module_names": len(loaded),
        "matched_module_dependencies": verify_holders(rows, expected),
        "module_binaries_verified": False,
        "selinux_enforcing": read("getenforce").strip() == b"Enforcing",
        "encryption_reported": read("getprop", "ro.crypto.state").strip() == b"encrypted",
        **boot_evidence(live, read),
        f"build{build}_effective_differences": len(changed),
        "review_differences": [k for k in REVIEW if k in changed],
        "installed_partitions_verified": False,
        "flash_approved": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("boot", type=Path)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--build", choices=(15, 18), type=int, default=15)
    args = parser.parse_args()
    image = kernel(pinned(args.boot, PORT["boot.img"]))
    if b"Linux version " + RELEASE.encode() + b" " not in image:
        raise ValueError("unexpected reference release")
    reference = gzip.decompress(image.partition(b"IKCFG_ST")[2].partition(b"IKCFG_ED")[0])
    from audit_recore18 import DIGEST, REVISION
    from recore85_trial import verify_origin
    from reference_build7 import files
    from verify_build7 import module

    digest = BUILD15 if args.build == 15 else DIGEST
    expected = graph(json.loads(REFERENCE.read_bytes())["modules"].values())
    with zipfile.ZipFile(BytesIO(pinned(args.artifact, digest))) as archive:
        candidate = archive.read("kernel.config")
        if args.build == 18:
            verify_origin(archive, REVISION, "recore85-lz4")
            check_image(candidate, archive.read("Image"), profile="recore85-lz4",
                        baseline=archive.read("baseline-nexus.config"))
        else:
            check_image(candidate, archive.read("Image"))
        if graph(module(data)[0] for path, data in files(archive)
                 if path.endswith(".ko")) != expected:
            raise ValueError("artifact driver dependencies differ")
    print(json.dumps(compare(reference, candidate, expected, build=args.build), indent=2))
    return 2  # This comparison cannot establish flash safety.


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, EOFError, subprocess.SubprocessError, zipfile.BadZipFile):
        raise SystemExit("Comparison refused. Check pinned inputs, USB access and target.")
