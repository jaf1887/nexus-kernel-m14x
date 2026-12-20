"""Isolate one experiment at a time against a Build 7 configuration."""
import hashlib
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE = "e5f9655d7f23b0bad7569a6ce64ddf84a312a09eea4a16dce1965cff0b7e37ec"
BASE_SHA = "239e1e8871b8fcd51a6e5b3002e0ba522fdd99fb"
ALIASES = {"battery": "eco", "storage-wbt": "storage"}


def parse(text):
    result = {}
    for line in text.splitlines():
        match = re.fullmatch(r"(?:CONFIG_(\w+)=(.+)|# CONFIG_(\w+) is not set)", line)
        if match:
            key = match[1] or match[3]
            if key in result:
                raise ValueError("duplicate " + key)
            result[key] = match[2] or "n"
    return result


def read(path):
    return parse(path.read_text())


def fragment(profile):
    name = ALIASES.get(profile, profile)
    if not re.fullmatch(r"[a-z0-9-]+", name):
        raise ValueError("invalid profile")
    path = ROOT / "configs/profiles" / (name + ".config")
    expected = read(path)
    if len(expected) != len(path.read_text().splitlines()):
        raise ValueError("malformed fragment")
    return expected


def verify(before, after, requested):
    changed = {k for k in before.keys() | after.keys()
               if before.get(k, "n") != after.get(k, "n")}
    missed = {k for k, v in requested.items() if after.get(k) != v}
    if missed or changed != set(requested):
        raise ValueError(f"missed={sorted(missed)} unexpected={sorted(changed ^ requested.keys())}")


def check_baseline(data, revision):
    if revision != BASE_SHA:
        raise ValueError("unreviewed source revision")
    if hashlib.sha256(data).hexdigest() != BASE:
        raise ValueError("Build 7 baseline drift. Compare compiler and resolved config before proceeding.")


def apply(source, output, baseline, profile):
    revision = subprocess.check_output(
        ["git", "-C", source / "KernelSU", "rev-parse", "HEAD"], text=True).strip()
    check_baseline(baseline.read_bytes(), revision)
    cfg = output / ".config"
    cfg.write_bytes(baseline.read_bytes())
    requested = fragment(profile)
    for key, value in requested.items():
        subprocess.run(["git", "grep", "-qE", "^[[:space:]]*(menu)?config[[:space:]]+"
                        + key + "([[:space:]]|$)", "--", "*Kconfig*"], cwd=source, check=True)
        # Only set choice inputs. Kconfig derives HZ and the ZRAM algorithm string.
        if value in ("y", "n"):
            subprocess.run([source / "scripts/config", "--file", cfg,
                            "--enable" if value == "y" else "--disable", key], check=True)
    subprocess.run(["make", "-C", source, "O="+str(output.resolve()), "ARCH=arm64",
                    "LLVM=1", "olddefconfig"], check=True)
    verify(read(baseline), read(cfg), requested)
    print(profile, "verified", sorted(requested))


if __name__ == "__main__":
    apply(*map(Path, sys.argv[1:4]), sys.argv[4])
