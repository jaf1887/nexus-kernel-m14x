"""Compare a private Kernel Flasher backup with one attached M14. Read only."""
import argparse
import gzip
import hashlib
import re
import json
from pathlib import Path
import struct

from check_otg20 import PARTS, check_backup, has_header
from check_build20_layout import block_path, capacities
from check_build20_chain import load_tool, parse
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


def check_capacities(lengths, read):
    if set(lengths) != PARTS:
        raise ValueError("incomplete backup inventory")

    def mappings():
        links = {}
        for name in sorted(PARTS | {"vbmeta_system"}):
            link = read("readlink", block_path(name)).decode().strip()
            device = r"dm-[0-9]+" if name.endswith("_dlkm") else r"sd[a-z][0-9]+"
            if not re.fullmatch("/dev/block/" + device, link):
                raise ValueError("unrecognized mapping for " + name)
            links[name] = link
        return links

    links = mappings()
    sizes = capacities(read("cat", "/proc/partitions").decode(), links)
    if links != mappings():
        raise ValueError("mapping changed during inspection")
    for name in sorted(PARTS):
        if lengths[name] != sizes[name]:
            raise ValueError("backup differs from reported capacity for " + name)
    return sizes["vbmeta_system"]


def matches_hash(row, data):
    if (row.hash_algorithm not in ("sha256", "sha512") or row.flags
            or not 0 < row.image_size <= len(data)):
        return False
    digest = hashlib.new(row.hash_algorithm, row.salt)
    digest.update(data[:row.image_size])
    return digest.digest() == row.digest


def inspect_parent(folder):
    tool = load_tool()
    path = folder / "vbmeta.img"
    footer, header, rows, _ = parse(tool, path)
    if footer:
        raise ValueError("expected standalone vbmeta")
    signed = bool(header.algorithm_type) and tool.verify_vbmeta_signature(header, path.read_bytes())
    print("Saved parent flags:", header.flags, "embedded signature valid:", signed)
    for name in ("boot", "vendor_boot", "init_boot"):
        direct = [r for r in rows if isinstance(r, tool.AvbHashDescriptor) and r.partition_name == name]
        if len(direct) > 1:
            raise ValueError("ambiguous parent hash for " + name)
        match = matches_hash(direct[0], (folder / (name + ".img")).read_bytes()) if direct else None
        print(name, "direct parent hash:", "absent" if match is None else match)
    chains = {r.partition_name for r in rows if isinstance(r, tool.AvbChainPartitionDescriptor)}
    print("Saved parent chains vbmeta_system:", "vbmeta_system" in chains)
    if header.flags or not signed:
        print("BLOCKED: saved parent cannot establish verified boot.")


def review(folder, read=usb):
    for prop, value in TARGET.items():
        if read("getprop", prop).strip() != value.encode():
            raise ValueError("unexpected target " + prop)
    release = read("uname", "-r").decode().strip()
    version = read("uname", "-v").decode().strip()
    check_identity(json.loads((folder / "backup.json").read_bytes()), release, version)
    check_backup(folder)
    missing = check_capacities({k: (folder / (k + ".img")).stat().st_size for k in PARTS}, read)
    print("Eight reported capacities match. Uncovered vbmeta_system bytes:", missing)
    inspect_parent(folder)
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
