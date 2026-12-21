"""Compare local firmware files with r3 installer requirements. Never access a phone."""
import argparse
import json
from pathlib import Path
from zipfile import ZipFile, BadZipFile

from verify_build7 import sha

# Exact full partitions checked by the DZI1 installer. Short images are not padded.
STOCK = {
    "boot.img": (64 << 20, "c273ebc54038e9eb6cec23fd7d8c155dcd2579659fe6fa5ab5c5435a503ea865"),
    "vendor_boot.img": (32 << 20, "17e7b5ab8d5b4ec7698f680b83309ae22be4fc8bd0df4ee2f58a02bfa3aae6c2"),
    "init_boot.img": (16 << 20, "fb64d7e5fdabb2ad120e0568fb50a3665ed52387b9359a7851829ffebcd704c3"),
    "dtbo.img": (8 << 20, "f04861880ec6556da692476a3891e9b4af2f4f107ada7c07e089ff1c48b18857"),
}
PORT = {
    "boot.img": "3317ca251dbf36ced882b53bb2e948a638f1ab699e0d7a37889a55742fe3d9f5",
    "vendor_boot.img": "af4821bccb312c0a7b2e628ddea807d2150e9dc5ee3de219a03c075b93ff12d2",
    "dtbo.img": "5c4520d71173d823e645f0d5ec703f0f319df26b707c462306984eb2f0567232",
}


PORT_LENGTH = {"boot.img": 49278976, "vendor_boot.img": 15757312, "dtbo.img": 687196}


def inspect(source):
    if source.is_symlink():
        raise ValueError("use a local regular ZIP or directory")
    results = dict.fromkeys(STOCK, "missing")

    aliases = {filename: name for name in STOCK
               for filename in (name, name.removesuffix(".img") + ".emmc.win")}

    def compare(name, size, read):
        if results[name] != "missing":
            raise ValueError("duplicate " + name)
        limit, digest = STOCK[name]
        if size > limit:
            results[name] = "oversize"
            return
        data = read(limit + 1)
        if len(data) != size:
            raise ValueError("inconsistent length for " + name)
        actual = sha(data)
        if size == limit and actual == digest:
            results[name] = "DZI1"
        elif PORT.get(name) == actual:
            results[name] = "ReCore-Revamp 8.5"
        elif size != limit:
            results[name] = "short or encoded image"
        elif name in PORT and sha(data[:PORT_LENGTH[name]]) == PORT[name]:
            # A full backup may include stale or signed bytes after the ROM payload.
            # Neither case is an exact stock partition match.
            tail = "nonzero" if any(data[PORT_LENGTH[name]:]) else "zero"
            results[name] = "ReCore prefix, " + tail + " tail"
        else:
            results[name] = "different"

    if source.is_dir():
        for filename, name in aliases.items():
            item = source / filename
            if item.is_symlink():
                raise ValueError("unexpected link " + name)
            if item.is_file():
                with item.open("rb") as stream:
                    compare(name, item.stat().st_size, stream.read)
    elif source.is_file():
        with ZipFile(source) as archive:
            for entry in archive.infolist():
                name = aliases.get(entry.filename.removeprefix("./"))
                if name is not None:
                    with archive.open(entry) as stream:
                        compare(name, entry.file_size, stream.read)
    else:
        raise ValueError("expected a local regular ZIP or directory")
    return results


def status(results):
    if any(v not in ("DZI1", "missing") for v in results.values()):
        return 2
    return 0 if results == dict.fromkeys(STOCK, "DZI1") else 3


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    args = parser.parse_args()
    try:
        report = inspect(args.firmware)
    except (ValueError, OSError, BadZipFile, RuntimeError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))
    print("Files only. Installed partitions, boot and manager pairing are unverified.")
    raise SystemExit(status(report))
