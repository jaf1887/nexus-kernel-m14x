"""Offline comparison of a digest-verified Actions artifact with Build 7."""
import argparse
import json
from pathlib import Path
import zipfile

from nexus_profile import (BASE, BASE_SHA, MANAGER_PROFILE, MANAGER_SHA,
                           baseline_digest, fragment, parse, verify)
from reference_build7 import files
from verify_build7 import (REFERENCE, compare, image_exports, inventory,
                           linked, sha, symvers)

BUILD8 = "b838556dffe59c6a3a0425eb623820ff7f16ae48646aef2dfc8e93de5e6aa4ee"


def checksums(archive, legacy):
    names = archive.namelist()
    if len(names) != len(set(names)):
        raise ValueError("duplicate ZIP member")
    expected = {"staged/Image"} if legacy else set(names) - {"SHA256SUMS"}
    seen = set()
    for line in archive.read("SHA256SUMS").decode().splitlines():
        digest, path = line.split("  ", 1)
        path = path.removeprefix("./")
        if path in seen or path not in expected:
            raise ValueError("unexpected manifest entry " + path)
        seen.add(path)
        if sha(archive.read("Image" if legacy else path)) != digest:
            raise ValueError("checksum mismatch " + path)
    if seen != expected:
        raise ValueError("incomplete checksum manifest")


def audit(archive, legacy):
    checksums(archive, legacy)
    baseline = archive.read("baseline-nexus.config")
    config = archive.read("kernel.config")
    profile = archive.read("optimization-profile.txt").decode().strip()
    revision = MANAGER_SHA if profile == MANAGER_PROFILE else BASE_SHA
    provenance = archive.read("run130-inputs.txt").decode().splitlines()
    if [s for s in provenance if s.startswith("bakasu_commit=")] != ["bakasu_commit=" + revision]:
        raise ValueError("wrong source for selected profile")
    if baseline_digest(baseline, revision) != BASE or config != archive.read("resolved-nexus.config"):
        raise ValueError("configuration provenance mismatch")
    cfg = "baseline" if profile in ("scheduler", "debug-stack", MANAGER_PROFILE) else profile
    verify(parse(baseline.decode()), parse(config.decode()), fragment(cfg))
    exports, kernel = symvers(archive.read("Module.symvers").decode())
    image = archive.read("Image")
    if legacy:
        # Build 8 predates export-boundaries.txt. These offsets apply only to
        # this exact archive. The full table must still agree with symvers.
        actual = image_exports(image, 0x1b74260 - 7946 * 12, 0x1b74260)
    else:
        actual = linked(image, archive.read("export-boundaries.txt").decode())
    if actual != kernel:
        raise ValueError("Image and Module.symvers disagree")
    current = inventory(files(archive), exports)
    current["kernel"] = kernel
    delta = compare(json.loads(REFERENCE.read_bytes()), current)
    print(profile, sha(image), {k: len(v) for k, v in current.items()})
    if any(delta.values()):
        raise ValueError({k: v[:5] for k, v in delta.items()})
    print("Build 7 contracts match. Hardware unverified. DO NOT FLASH.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("digest", help="SHA-256 from GitHub's artifact metadata")
    args = parser.parse_args()
    digest = sha(args.archive.read_bytes())
    if digest != args.digest.removeprefix("sha256:"):
        parser.error("archive digest mismatch")
    with zipfile.ZipFile(args.archive) as archive:
        audit(archive, digest == BUILD8)
