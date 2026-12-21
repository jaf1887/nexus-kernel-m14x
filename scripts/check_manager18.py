"""Read-only Android signature compatibility check for the pinned Build 18 only."""
import argparse
import base64
from io import BytesIO
from pathlib import Path
import re
import subprocess
import tempfile
from zipfile import ZipFile

from audit_dzi1_stock import pinned
from audit_recore18 import DIGEST
from verify_build7 import sha

# BakaSU dca70aef kernel/manager/manager_sign.h, single-manager configuration.
EXPECTED = "d3469712b6214462764a1d8d3e5cbe1d6819a0b629791b9f4101867821f1df64"
SIZE = 0x377
ABIS = ("arm64-v8a", "armeabi-v7a", "riscv64", "universal", "x86_64")


def certificate(output):
    lines = output.splitlines()
    if ("Verified using v2 scheme (APK Signature Scheme v2): true" not in lines
            or "Number of signers: 1" not in lines):
        raise ValueError("expected a single verified APK v2 signer")
    blocks = re.findall(r"-----BEGIN CERTIFICATE-----(.*?)-----END CERTIFICATE-----",
                        output, re.S)
    if len(blocks) != 1:
        raise ValueError("ambiguous certificate chain")
    der = base64.b64decode("".join(blocks[0].split()), validate=True)
    if not der or "Signer #1 certificate SHA-256 digest: " + sha(der) not in lines:
        raise ValueError("inconsistent signer evidence")
    return der


def inspect(artifact, directory, tool, prefix):
    with ZipFile(BytesIO(pinned(artifact, DIGEST))) as z:
        image = z.read("Image")
        if (EXPECTED.encode() + b"\0" not in image or
                b"# CONFIG_KSU_MULTI_MANAGER_SUPPORT is not set" not in z.read("kernel.config")):
            raise ValueError("unexpected manager verification configuration")
    rejected = []
    for abi in ABIS:
        apk = directory / (prefix + abi + ".apk")
        if not apk.is_file() or apk.is_symlink():
            raise ValueError("missing or redirected APK " + abi)
        result = subprocess.run(
            ["java", "-XX:-UsePerfData", "-Djava.io.tmpdir=" + tempfile.gettempdir(),
             "-jar", tool, "verify", "--verbose", "--print-certs", "--print-certs-pem", apk],
            stdout=subprocess.PIPE, check=True)
        der = certificate(result.stdout.decode("utf-8", "replace"))
        if len(der) != SIZE or sha(der) != EXPECTED:
            rejected.append(abi)
    if rejected:
        raise ValueError("Build 18 signer mismatch for " + ", ".join(rejected))
    print("All five signers match Build 18. Runtime authentication and boot remain unverified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("apksigner_jar", type=Path)
    parser.add_argument("--prefix", default="NexusManager-35307-")
    args = parser.parse_args()
    try:
        inspect(args.artifact, args.directory, args.apksigner_jar, args.prefix)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
