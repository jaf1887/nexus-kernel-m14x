"""Check a no-change repack offline. Never sign, patch or flash a partition."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from check_dzi1_firmware import STOCK
from verify_build7 import ROOT


def isolated_verify(data, tool, parent):
    # avbtool resolves the boot descriptor by partition name. Keeping a
    # sibling boot.img next to a differently named candidate can test the
    # wrong file. Each invocation gets only its own canonical boot.img.
    with TemporaryDirectory(dir=parent) as temp:
        directory = Path(temp)
        image = directory / "boot.img"
        with image.open("xb") as stream:
            stream.write(data)
        if image.read_bytes() != data:
            raise ValueError("temporary image readback failed")
        proc = subprocess.run([sys.executable, "-B", str(tool), "verify_image",
                               "--image", str(image)], cwd=directory, timeout=90,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if proc.returncode:
            return False
        message = b"boot: Successfully verified sha256 hash of " + os.fsencode(image) + b" for image of "
        if not any(line.startswith(message) for line in proc.stdout.splitlines()):
            raise ValueError("missing explicit boot hash verification")
        return True


def compare(original, repacked, tool, parent):
    if len(original) != STOCK["boot.img"][0] or len(repacked) != len(original):
        raise ValueError("expected two full M14x boot partitions")
    return {
        "input_avb_verified": isolated_verify(original, tool, parent),
        "output_avb_verified": isolated_verify(repacked, tool, parent),
        "unchanged_prefix_before_footer": original[:-64] == repacked[:-64],
        "footer_preserved": original[-64:] == repacked[-64:],
        "output_footer_present": repacked[-64:-60] == b"AVBf",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("original", "repacked", "avbtool"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    parent = ROOT / "work-audit"
    if parent.resolve() != parent or parent.is_symlink() or not parent.is_dir():
        parser.error("requires a local work-audit folder")
    if args.original.samefile(args.repacked):
        parser.error("supply distinct input and output files")
    tool = args.avbtool.resolve(strict=True)
    report = compare(args.original.read_bytes(), args.repacked.read_bytes(), tool, parent)
    print(json.dumps(report, indent=2))
    print("Offline comparison only. No authorization to flash.")
    return 0 if all(report.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
