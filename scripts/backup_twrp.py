"""Read four M14x partitions from an already running, authorized TWRP session."""
from pathlib import Path
import re
import subprocess
import sys

from check_dzi1_firmware import STOCK, inspect
from verify_build7 import ROOT, sha


def read(*args):
    return subprocess.check_output(["adb", "-d", "exec-out", *args],
                                   stderr=subprocess.DEVNULL, timeout=120)


def recovery(reader):
    def prop(key):
        return reader("getprop", key).strip()
    if (not prop("ro.twrp.version") or prop("ro.bootmode") != b"recovery"
            or reader("id", "-u").strip() != b"0"):
        raise ValueError("requires an existing TWRP recovery session")
    if (b"m14x" not in (prop("ro.product.device"), prop("ro.product.vendor.device"))
            or b"SM-M146B" not in (prop("ro.boot.em.model"), prop("ro.product.model"),
                                   prop("ro.product.vendor.model"))
            or b"M146BXXSFDZI1" not in (prop("ro.bootloader"), prop("ro.boot.bootloader"))):
        raise ValueError("recovery does not establish the required M14x firmware")


def copy_parts(directory, reader=read):
    recovery(reader)
    if directory.resolve() != directory or directory.is_symlink():
        raise ValueError("redirected backup directory")
    directory.mkdir(parents=True, exist_ok=True)
    for name, (size, _) in STOCK.items():
        block = "/dev/block/by-name/" + name.removesuffix(".img")
        path = directory / name
        if path.resolve() != path or path.is_symlink():
            raise ValueError("redirected backup file")
        if reader("blockdev", "--getsize64", block).strip() != str(size).encode():
            raise ValueError("unexpected partition size for " + name)
        check = reader("sha256sum", block).split()
        if len(check) != 2 or not re.fullmatch(rb"[a-f0-9]{64}", check[0]) or check[1] != block.encode():
            raise ValueError("unavailable partition hash for " + name)
        expected = check[0].decode()
        if not path.exists():
            data = reader("cat", block)
            if len(data) != size or sha(data) != expected:
                raise ValueError("partition read mismatch for " + name)
            with path.open("xb") as stream:
                stream.write(data)
        if not path.is_file() or path.stat().st_size != size or sha(path.read_bytes()) != expected:
            raise ValueError("backup differs, preserving original " + name)
        print(name, "readback verified")
    recovery(reader)


if __name__ == "__main__":
    if sys.platform != "win32" or ROOT.drive.upper() != "D:":
        raise SystemExit("use the D: Windows checkout")
    folder = ROOT / "work-audit" / "twrp-private"
    try:
        copy_parts(folder)
        print(inspect(folder))
        print("No flash authorized. Keep backups private.")
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        raise SystemExit(str(error))
