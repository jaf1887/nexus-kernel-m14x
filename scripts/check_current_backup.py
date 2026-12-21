"""Compare a private Kernel Flasher backup with one attached M14. Read only."""
import argparse
import gzip
import json
from pathlib import Path
import struct

from check_otg20 import check_backup, has_header
from check_recore85 import TARGET, boot_evidence, usb
from check_dzi1_firmware import PORT, PORT_LENGTH
from audit_recore18 import TEST10_VENDOR
from verify_build7 import sha


def check_identity(manifest, release, version):
    if manifest.get("type") != "raw" or manifest.get("kernelVersion", "").strip() != release + " " + version:
        raise ValueError("backup kernel differs from the running kernel")


def check_image(data, release, config):
    if data[:8] != b"ANDROID!" or len(data) < 4096 or struct.unpack_from("<I", data, 40)[0] != 4:
        raise ValueError("expected boot v4")
    size = struct.unpack_from("<I", data, 8)[0]
    image = data[4096:4096 + size]
    if len(image) != size or image[56:60] != b"ARMd":
        raise ValueError("expected raw ARM64 kernel")
    if b"Linux version " + release.encode() + b" " not in image:
        raise ValueError("boot release mismatch")
    _, start, rest = image.partition(b"IKCFG_ST")
    payload, end, _ = rest.partition(b"IKCFG_ED")
    if not start or not end or gzip.decompress(payload) != config:
        raise ValueError("running config differs from backup")


def review(folder, read=usb):
    for prop, value in TARGET.items():
        if read("getprop", prop).strip() != value.encode():
            raise ValueError("unexpected target " + prop)
    release = read("uname", "-r").decode().strip()
    version = read("uname", "-v").decode().strip()
    check_identity(json.loads((folder / "backup.json").read_bytes()), release, version)
    check_backup(folder)
    boot = (folder / "boot.img").read_bytes()
    config = gzip.decompress(read("cat", "/proc/config.gz"))
    check_image(boot, release, config)
    evidence = boot_evidence(config, read)
    print("Android properties only:", evidence["android_boot_report"])
    print("Bootloader lock state independently verified:", evidence["physical_lock_verified"])
    if evidence["bootconfig_spoof_support"]:
        print("Boot configuration spoofing is supported. Activation is unknown.")
    vendor = (folder / "vendor_boot.img").read_bytes()
    name = "vendor_boot.img"
    print("Boot release and embedded config match the running kernel.")
    print("Pre-fix vendor payload prefix:", sha(vendor[:PORT_LENGTH[name]]) == PORT[name])
    print("ReCore test 10 vendor payload prefix:", sha(vendor[:21291008]) == TEST10_VENDOR)
    print("Plausible footer targets for boot and vendor_boot:", has_header(boot), has_header(vendor))
    print("No live partition identity, signature trust or restore test established. Do not flash.")
    return 2


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    try:
        raise SystemExit(review(parser.parse_args().folder))
    except ValueError as exc:
        raise SystemExit(str(exc))
