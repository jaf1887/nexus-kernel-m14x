"""Offline comparison of a digest-verified Actions artifact with Build 7."""
import argparse
import json
from pathlib import Path
import zipfile

from dzi1 import BAKASU, SOURCE, PROFILE, check_image
from recore_profile import PROFILES
from nexus_profile import BASE_SHA, check_baseline, fragment, parse, verify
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
    config = archive.read("kernel.config")
    profile = archive.read("optimization-profile.txt").decode().strip()
    if config != archive.read("resolved-nexus.config"):
        raise ValueError("configuration provenance mismatch")
    if profile == PROFILE or profile in PROFILES:
        inputs = archive.read("dzi1-inputs.txt").decode().splitlines()
        if inputs[:2] != ["source_commit=" + SOURCE, "bakasu_commit=" + BAKASU]:
            raise ValueError("wrong DZI1 source")
        baseline = archive.read("baseline-nexus.config") if profile in PROFILES else None
        print(check_image(config, archive.read("Image"), profile=profile, baseline=baseline))
    else:
        baseline = archive.read("baseline-nexus.config")
        provenance = archive.read("run130-inputs.txt").decode().splitlines()
        if [s for s in provenance if s.startswith("bakasu_commit=")] != ["bakasu_commit=" + BASE_SHA]:
            raise ValueError("wrong source for selected profile")
        check_baseline(baseline, BASE_SHA)
        cfg = "baseline" if profile in ("scheduler", "debug-stack") else profile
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
    from verify_build7 import check_contracts
    reference = json.loads(REFERENCE.read_bytes())
    if not legacy and "build7-delta.json" in archive.namelist():
        if json.loads(archive.read("build7-delta.json")) != compare(reference, current):
            raise ValueError("incorrect Build 7 delta report")
    delta = check_contracts(reference, current, profile)
    print(profile, sha(image), {k: len(v) for k, v in current.items()})
    if any(delta.values()):
        raise ValueError({k: v[:5] for k, v in delta.items()})
    print("Profile contracts match. Hardware unverified. DO NOT FLASH.")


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
