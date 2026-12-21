"""Validate the DZI1 r2 effective configuration and linked BakaSU identity."""
import gzip
import json
from pathlib import Path
import re
import sys

from nexus_profile import parse
from verify_build7 import sha

SOURCE = "906601a25962356b037817ed5deaa483b44b9233"
BAKASU = "dca70aefe5dc9e3abc09f2998ac643ffc83fd60f"
PROFILE = "dzi1-35307"
REFERENCE = "5bcc0e3b13026d64d0bcff21187b5dcc2fb95a44a55f3966091d0cec2d53bfa0"
COMPILER_FIELDS = {"CC_VERSION_TEXT", "AS_VERSION", "CLANG_VERSION", "LLD_VERSION"}


def effective_digest(data):
    options = parse(data.decode("utf8"))
    active = {k: v for k, v in options.items() if k not in COMPILER_FIELDS and v != "n"}
    return sha(json.dumps(active, sort_keys=True).encode())


def check_config(data):
    if effective_digest(data) != REFERENCE:
        raise ValueError("configuration differs from reviewed DZI1 r2 settings")


def check_image(data, image, *, profile=PROFILE, baseline=None):
    if profile == PROFILE:
        check_config(data)
    else:
        from recore_profile import check
        if baseline is None:
            raise ValueError("missing DZI1 baseline")
        check(baseline, data, profile)
    if not 0 < len(image) < 64 * 1024 ** 2 - 65536 or image[56:60] != b"ARMd":
        raise ValueError("unexpected ARM64 Image size or header")
    if b"Linux version 5.15.211-android13-8@jaf1887 " not in image:
        raise ValueError("unexpected kernel release")
    embedded = image.partition(b"IKCFG_ST")[2].partition(b"IKCFG_ED")[0]
    if not embedded or gzip.decompress(embedded) != data:
        raise ValueError("embedded configuration differs")
    from nexus_pair import PROFILE as NEXUS, check_pair
    if profile == NEXUS:
        check_pair(data, image)
        label = b"v4.2.0-rc3-dca70aef-dirty@BakaSU"
        if label + b"\0" not in image:
            raise ValueError("missing modified Nexus source identity")
        return label.decode("ascii")
    match = re.search(rb"[^\x00\s]{1,64}-dca70aef@BakaSU\x00", image)
    if not match:
        raise ValueError("missing pinned BakaSU build identity")
    identity = match.group(0)[:-1].decode("ascii")
    if profile != PROFILE and identity != "v4.2.0-rc3-dca70aef@BakaSU":
        raise ValueError("wrong ReCore BakaSU identity")
    return identity


if __name__ == "__main__":
    config = Path(sys.argv[1]).read_bytes()
    if len(sys.argv) == 2:
        check_config(config)
    elif len(sys.argv) in (3, 4):
        profile, baseline = PROFILE, None
        if len(sys.argv) == 4:
            reports = Path(sys.argv[3])
            profile = (reports / "optimization-profile.txt").read_text().strip()
            if profile != PROFILE:
                baseline = (reports / "baseline-nexus.config").read_bytes()
        print(check_image(config, Path(sys.argv[2]).read_bytes(), profile=profile, baseline=baseline))
    else:
        raise SystemExit("expected CONFIG [IMAGE [REPORTS]]")
