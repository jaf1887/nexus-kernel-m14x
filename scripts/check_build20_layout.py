"""Read-only comparison of Build 20 AVB extents with one USB-connected M14."""
import argparse
from pathlib import Path
import shutil
import subprocess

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


def trees(tool, path):
    result = {}
    for row in parse(tool, path)[2]:
        name = getattr(row, "partition_name", None)
        if name in LOGICAL:
            if name in result or not isinstance(row, tool.AvbHashtreeDescriptor):
                raise ValueError("unexpected descriptor for " + name)
            result[name] = row
    if set(result) != set(LOGICAL):
        raise ValueError("missing logical partition descriptors")
    return result


def review(folder):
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
    after = trees(tool, folder / "vbmeta.img")
    links = {}
    for name in PHYSICAL + LOGICAL:
        base = "mapper" if name in LOGICAL else "by-name"
        links[name] = read("readlink", "/dev/block/" + base + "/" + name)
    sizes = capacities(read("cat", "/proc/partitions"), links)
    conflicts = []
    for name in PHYSICAL:
        size = (folder / (name + ".img")).stat().st_size
        if size != sizes[name]:
            conflicts.append(name)
        print(name, "file", size, "capacity", sizes[name])
    for name, row in after.items():
        if row.encode() != before[name].encode():
            raise ValueError("descriptor changed for " + name)
        required = extent(row)
        print(name, "payload", row.image_size, "required", required,
              "capacity", sizes[name], "shortfall", max(0, required - sizes[name]))
        if required > sizes[name]:
            conflicts.append(name)
    print("Layout only. No verification of contents or permission to flash.")
    return 2 if conflicts else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    raise SystemExit(review(parser.parse_args().folder))
