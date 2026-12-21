"""Read-only comparison of Build 20 AVB extents with one USB-connected M14."""
import argparse
from pathlib import Path
import shutil
import subprocess
import struct

from assemble_otg20 import align
from verify_otg20_signing import INPUTS

from check_build20_chain import WORK, load_tool, parse, sha
from check_build20_parent import ORIGINAL
from check_recore85 import TARGET

LOGICAL = ("odm", "product", "system", "vendor")
PHYSICAL = ("boot", "vendor_boot", "vbmeta", "dtbo", "recovery", "optics", "prism")


def capacities(table, links):
    blocks = {}
    for line in table.splitlines():
        fields = line.split()
        if len(fields) == 4 and fields[0].isdigit():
            name = fields[3]
            if name in blocks:
                raise ValueError("duplicate block device")
            blocks[name] = int(fields[2]) * 1024
    result = {}
    used = set()
    for part, target in links.items():
        name = target.strip().split("/")[-1]
        if name in used or blocks.get(name, 0) <= 0:
            raise ValueError("ambiguous or absent mapping for " + part)
        used.add(name)
        result[part] = blocks[name]
    return result


def extent(row):
    return max(row.image_size, row.tree_offset + row.tree_size,
               row.fec_offset + row.fec_size if row.fec_size else 0)


def trees(tool, path, names=LOGICAL):
    result = {}
    for row in parse(tool, path)[2]:
        name = getattr(row, "partition_name", None)
        if name in names:
            if name in result or not isinstance(row, tool.AvbHashtreeDescriptor):
                raise ValueError("unexpected descriptor for " + name)
            result[name] = row
    if not set(LOGICAL) <= result.keys():
        raise ValueError("missing logical partition descriptors")
    return result


def first_stage_fstab(image):
    length, digest = INPUTS["vendor_boot"]
    if sha(image[:length]) != digest:
        raise ValueError("unreviewed vendor boot payload")
    table = (4096 + align(struct.unpack_from("<I", image, 24)[0])
             + align(struct.unpack_from("<I", image, 2100)[0]))
    size, offset, kind = struct.unpack_from("<III", image, table)
    if offset or kind != 1:
        raise ValueError("unexpected platform ramdisk")
    data = subprocess.check_output(["lz4", "-dc"], input=image[4096:4096+size], timeout=30)
    pos = 0
    while data[pos:pos+6] == b"070701":
        n = int(data[pos+94:pos+102], 16)
        name = data[pos+110:pos+109+n]
        start = (pos+110+n+3) & ~3
        size = int(data[pos+54:pos+62], 16)
        if name == b"first_stage_ramdisk/fstab.s5e8535":
            return data[start:start+size].decode()
        pos = (start+size+3) & ~3
    raise ValueError("missing platform fstab")


def avb_mounts(text):
    required = set()
    for line in text.splitlines():
        fields = line.partition("#")[0].split()
        if not fields:
            continue
        if len(fields) != 5:
            raise ValueError("malformed fstab row")
        flags = set(fields[4].split(","))
        if {"logical", "first_stage_mount"} <= flags and any(
                f == "avb" or f.startswith("avb=") for f in flags):
            required.add(fields[0])
    if not required:
        raise ValueError("no first-stage logical AVB mounts")
    return required


def block_path(name):
    if name in LOGICAL + ("vendor_dlkm", "system_dlkm"):
        return "/dev/block/mapper/" + name
    if name in PHYSICAL + ("super", "vbmeta_system", "init_boot"):
        return "/dev/block/by-name/" + name
    raise ValueError("unrecognized partition")


def review(folder, repaired=None):
    adb = shutil.which("adb.exe") or shutil.which("adb")
    if not adb:
        raise ValueError("ADB unavailable")

    def read(*args):
        return subprocess.check_output([adb, "-d", "exec-out", *args],
                                       text=True, timeout=20).strip()

    for key, value in TARGET.items():
        if read("getprop", key) != value:
            raise ValueError("unexpected target " + key)
    tool = load_tool()
    original = WORK / "rom85-input/vbmeta.img"
    if sha(original.read_bytes()) != ORIGINAL:
        raise ValueError("unrecognized ROM parent")
    before = trees(tool, original)
    required = avb_mounts(first_stage_fstab((folder / "vendor_boot.img").read_bytes()))
    print("First-stage logical AVB requests:", sorted(required))
    physical = {name: folder for name in PHYSICAL}
    packed = {}
    if repaired is None:
        after = trees(tool, folder / "vbmeta.img", required.union(LOGICAL))
    else:
        from check_build20_super import NAMES, layout, verify_parents
        verify_parents(repaired, folder)
        with (repaired / "super.img").open("rb") as stream:
            packed, _ = layout(stream)
        after = trees(tool, repaired / "vbmeta.img", NAMES)
        if set(after) != set(packed):
            raise ValueError("incomplete repaired descriptor set")
        physical.update({n: repaired for n in ("vbmeta", "vbmeta_system", "super")})
    missing = required - set(after)
    if missing:
        print("No reviewed direct hashtree coverage:", sorted(missing))
    links = {}
    for name in tuple(physical) + tuple(sorted(after)):
        links[name] = read("readlink", block_path(name))
    sizes = capacities(read("cat", "/proc/partitions"), links)
    conflicts = sorted(missing)
    for name, directory in physical.items():
        size = (directory / (name + ".img")).stat().st_size
        if size != sizes[name]:
            conflicts.append(name)
        print(name, "file", size, "capacity", sizes[name])
    for name, row in after.items():
        if repaired is None and name in before and row.encode() != before[name].encode():
            raise ValueError("descriptor changed for " + name)
        minimum = extent(row)
        required = minimum
        if repaired is not None:
            required = packed[name][1]
            if minimum > required or required != (repaired / (name + ".img")).stat().st_size:
                raise ValueError("invalid packed extent " + name)
            print(name, "tree and FEC end", minimum, "exceeds live by", max(0, minimum - sizes[name]))
        print(name, "payload", row.image_size, "required", required,
              "capacity", sizes[name], "shortfall", max(0, required - sizes[name]))
        if required > sizes[name]:
            conflicts.append(name)
    print("Layout only. No verification of contents or permission to flash.")
    return 2 if conflicts else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--repaired", type=Path, help="Compare the private LP repair with live capacities")
    args = parser.parse_args()
    raise SystemExit(review(args.folder, args.repaired))
