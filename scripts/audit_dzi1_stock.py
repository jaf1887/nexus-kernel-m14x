"""Read-only DZI1 r3 check against private stock images and stock modules.

Run under Linux with kmod. Never loads a driver, opens a device, or executes
installer code. Only the exact published ZIP and exact stock boot are accepted.
"""
import argparse
from io import BytesIO
import json
from pathlib import Path
import struct
import subprocess
import zipfile

from dzi1 import check_image
from verify_build7 import image_exports, linked, module, sha


R3 = "0a521de9b4e310e9f0129206ffe5c54df7c611c9ed8d1f29d7c85e3893e361e6"
BUILD15 = "5dbc28a4650ed8458e7609324d2c40131bf55676a934c82ccbd63b9793594dbe"
BOOT = "c273ebc54038e9eb6cec23fd7d8c155dcd2579659fe6fa5ab5c5435a503ea865"


def pinned(path, expected):
    if not path.is_file() or path.is_symlink():
        raise ValueError("expected regular file " + path.name)
    data = path.read_bytes()
    if sha(data) != expected:
        raise ValueError("unexpected digest " + path.name)
    return data


def check_partitions(root, installer, image):
    boot = pinned(root / "boot.img", BOOT)
    if (boot[:8] != b"ANDROID!" or struct.unpack_from("<I", boot, 40)[0] != 4
            or struct.unpack_from("<I", boot, 1580)[0] != 0):
        raise ValueError("unexpected boot format")
    expected = {'"$BOOTIMG"': BOOT, '"$AKHOME/Image"': sha(image)}
    for part in ("vendor_boot", "init_boot", "dtbo"):
        path = root / (part + ".img")
        if not path.is_file() or path.is_symlink():
            raise ValueError("missing stock partition image")
        expected["/dev/block/by-name/" + part] = sha(path.read_bytes())
    rows = [line.split() for line in installer.splitlines() if line.startswith("check_digest ")]
    if len(rows) != 5 or {path: digest for _, path, digest in rows} != expected:
        raise ValueError("installer partition or Image digest mismatch")
    # Offsets apply only to the exact pinned DZI1 boot partition.
    return image_exports(boot[4096:], 0x1b64038, 0x1b7bbdc)


def read_drivers(root):
    drivers, exports = {}, {}
    for directory in ("stock-f-modules/lib/modules", "m14-tree/vendor_dlkm/lib/modules"):
        for path in sorted((root / directory).glob("*.ko")):
            if not path.is_file() or path.is_symlink():
                raise ValueError("expected regular module file")
            data = path.read_bytes()
            info, imports = module(data)
            name = info["name"]
            if name in drivers:
                raise ValueError("duplicate driver " + name)
            drivers[name] = (info, imports)
            if b"__ksymtab_strings" not in data:
                continue
            # kmod inspection mode prints the ELF symbol table, without loading.
            lines = subprocess.check_output(
                ["modprobe", "--show-exports", str(path.resolve())], text=True)
            for row in lines.splitlines():
                crc, symbol = row.split()
                if symbol in exports:
                    raise ValueError("duplicate driver export " + symbol)
                exports[symbol] = (name, int(crc, 16))
    return drivers, exports


def compare(drivers, exports, stock, candidate, vermagic):
    if exports.keys() & (stock.keys() | candidate.keys()):
        raise ValueError("ambiguous kernel/driver symbol")
    kernel_refs = driver_refs = 0
    for name, (info, refs) in drivers.items():
        # The pinned kernel/module.c same_magic() compares the suffix only
        # for ELF modules carrying version records. Require those records.
        if ("module_layout" not in refs or " " not in vermagic
                or info["vermagic"].partition(" ")[2] != vermagic.partition(" ")[2]):
            raise ValueError("module version mismatch " + name)
        deps = set(info["depends"].replace("-", "_").split(",")) - {""}
        if not deps <= drivers.keys():
            raise ValueError("missing dependency " + name)
        for sym, crc in refs.items():
            if sym in stock:
                if stock[sym] != crc or candidate.get(sym) != crc:
                    raise ValueError("kernel CRC mismatch " + sym)
                kernel_refs += 1
            else:
                provider, actual = exports.get(sym, (None, None))
                if actual != crc or provider not in deps:
                    raise ValueError("driver CRC or dependency mismatch " + sym)
                driver_refs += 1
    return kernel_refs, driver_refs


def audit(root, release, artifact):
    with zipfile.ZipFile(BytesIO(pinned(release, R3))) as r3:
        image = r3.read("Image")
        installer = r3.read("anykernel.sh").decode()
    with zipfile.ZipFile(BytesIO(pinned(artifact, BUILD15))) as build:
        if build.read("Image") != image:
            raise ValueError("build and release Image differ")
        check_image(build.read("kernel.config"), image)
        crc = linked(image, build.read("export-boundaries.txt").decode())
        from reference_build7 import files
        magic = {module(data)[0]["vermagic"] for path, data in files(build)
                 if path.endswith(".ko")}
    if len(magic) != 1 or " modversions " not in next(iter(magic)):
        raise ValueError("inconsistent candidate module versions")
    stock = check_partitions(root / "boot-f", installer, image)
    drivers, exports = read_drivers(root)
    totals = compare(drivers, exports, stock, crc, magic.pop())
    if (len(drivers), len(exports), *totals) != (297, 2389, 13633, 1942):
        raise ValueError("incomplete DZI1 inventory")
    return dict(stock_modules=len(drivers), stock_driver_exports=len(exports),
                kernel_imports=totals[0], driver_imports=totals[1],
                stock_partition_digests=4, image_digest_verified=True,
                hardware_verified=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("stock", "release", "artifact"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.stock, args.release, args.artifact), indent=2))
