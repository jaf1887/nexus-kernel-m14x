"""Apply reviewed ReCore experiments only after authenticating the DZI1 baseline."""
from pathlib import Path
import subprocess
import sys

from dzi1 import check_config
from nexus_profile import fragment, parse, verify

from nexus_pair import PROFILE as NEXUS

PROFILES = ("recore85-lz4", "recore85-zstd", NEXUS)


def options(profile):
    if profile not in PROFILES:
        raise ValueError("unknown combined profile")
    compressor = profile.split("-")[1]
    return (fragment("balanced")
            | fragment("zram-" + compressor) | {
                "BLOCK_LEGACY_AUTOLOAD": "y",
                "DISABLE_LOCKSCREEN_USB_RESTRICTION": "n",
                "SCSC_AP_INTERFACE_NAME": '"swlan0"',
            })


def check(baseline, resolved, profile):
    check_config(baseline)
    verify(parse(baseline.decode()), parse(resolved.decode()), options(profile))


def configure(source, output, profile):
    config = output / ".config"
    baseline = config.read_bytes()
    check_config(baseline)
    args = [source / "scripts/config", "--file", config]
    for key, value in options(profile).items():
        if value in ("y", "n"):
            args.extend(["--enable" if value == "y" else "--disable", key])
        elif key == "SCSC_AP_INTERFACE_NAME":
            args.extend(["--set-str", key, value.strip('"')])
        # HZ and ZRAM_DEF_COMP are derived by Kconfig.
    subprocess.run(args, check=True)
    subprocess.run(["make", "-C", source, "O=" + str(output.resolve()),
                    "ARCH=arm64", "LLVM=1", "olddefconfig"], check=True)
    check(baseline, config.read_bytes(), profile)


if __name__ == "__main__":
    configure(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
