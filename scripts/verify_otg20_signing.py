"""AVB signing rehearsal only. No phone, release keys, permanent images or installer."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from assemble_otg20 import WORK
from check_dzi1_firmware import STOCK
from verify_build7 import sha

AVB = WORK / "boot-tools/avbtool.py"
TOOL_SHA = "78a50c8620985709f2e131cf948dcd66ecc43f09ed735e09d75751a7e21e4eb8"
INPUTS = {
    "boot": (38592512, "47a67e5ae9f6018b3238744dbb19bab5f889c1bc047f054f09ad5fcdd9d0bf7b"),
    "vendor_boot": (15941632, "c6fd12daaa988548d78777038857fc700b3d313815081c7d8a0b8544351dae7f"),
}


def check_report(output, images):
    """Demand explicit verification of each payload and its full logical length."""
    observed = [s for s in output.splitlines() if " hash of " in s]
    expected = [f"{name}: Successfully verified sha256 hash of {path} for image of {size} bytes"
                for name, (path, size) in images.items()]
    if sorted(observed) != sorted(expected):
        raise ValueError("incomplete or unexpected descriptor verification")


def check_metadata(info, names):
    flags = re.findall(r"^\s*Flags:\s+(\d+)\s*$", info, re.M)
    parts = re.findall(r"^\s*Partition Name:\s+(\S+)\s*$", info, re.M)
    digests = re.findall(r"^\s*Digest:\s+([0-9a-f]{64})\s*$", info, re.M)
    if (sorted(parts) != sorted(names) or len(digests) != len(names)
            or flags != ["0"] * (len(names) + 1)
            or not re.search(r"^Algorithm:\s+SHA256_RSA4096$", info, re.M)):
        raise ValueError("unexpected test metadata")


def trial(directory, source):
    env = dict(os.environ, TMPDIR=str(directory))

    def run(*args):
        return subprocess.check_output(args, cwd=directory, env=env, text=True, timeout=90)

    def avb(*args):
        return run(sys.executable, "-B", AVB, *args)

    key = directory / "ephemeral.pem"
    public = directory / "test-public.pem"
    run("openssl", "genrsa", "-out", key, "4096")
    run("openssl", "pkey", "-in", key, "-pubout", "-out", public)
    sign = ["--algorithm", "SHA256_RSA4096", "--key", key]
    images = {}
    for name, (size, digest) in INPUTS.items():
        path = directory / (name + ".img")
        payload = (source / (path.name + ".unsigned")).read_bytes()
        if len(payload) != size or sha(payload) != digest:
            raise ValueError("unexpected Build 20 signing input")
        capacity = STOCK[path.name][0]
        path.write_bytes(payload)
        avb("add_hash_footer", "--partition_size", str(capacity), "--partition_name", name,
            "--image", path, "--hash_algorithm", "sha256", *sign)
        if path.stat().st_size != capacity or path.read_bytes()[:size] != payload:
            raise ValueError("payload or partition length changed")
        check_metadata(avb("info_image", "--image", path), [name])
        images[name] = (path, size)
        check_report(avb("verify_image", "--image", path, "--key", public), {name: images[name]})

    # This fixture intentionally covers just the two build outputs. Never distribute it.
    manifest = directory / "pair.img"
    args = [item for path, _ in images.values() for item in ("--include_descriptors_from_image", path)]
    avb("make_vbmeta_image", "--output", manifest, *sign, *args)
    check_metadata(avb("info_image", "--image", manifest), images)
    check_report(avb("verify_image", "--image", manifest, "--key", public), images)


def main():
    private = WORK / "otg20-private"
    source = private / "presign"
    if (not str(private).startswith("/mnt/d/") or source.resolve() != source
            or shutil.disk_usage(private).free < 512 * 1024**2):
        raise ValueError("requires verified D-drive workspace under WSL")
    if sha(AVB.read_bytes()) != TOOL_SHA:
        raise ValueError("expected AOSP android-15.0.0_r1 avbtool")
    with TemporaryDirectory(dir=private) as folder:
        trial(Path(folder), source)
    print(json.dumps(dict(development_signatures_verified=2, pair_hashes_verified=2,
                          device_trust_verified=False, full_chain_verified=False,
                          recovery_tested=False, flash_approved=False)))


if __name__ == "__main__":
    main()
