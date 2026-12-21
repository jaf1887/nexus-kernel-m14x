"""Provision one public certificate fingerprint for the separate Nexus fork."""
from hashlib import sha256
from pathlib import Path
import sys

PROFILE = "recore85-lz4-nexus"
UPSTREAM_HEADER = "f387367c04f8c2bfcb7bd7bb46316dd1e802e92c87e20b5d2590256f564397ea"
UPSTREAM = "d3469712b6214462764a1d8d3e5cbe1d6819a0b629791b9f4101867821f1df64"
NEXUS = "204356f82f9bcabe034bdec65afb188b4481b108be9f0319c10b5da87ec030d2"
SIZE = 981


def provision(data):
    if sha256(data).hexdigest() != UPSTREAM_HEADER:
        raise ValueError("unreviewed manager certificate header")
    # Only certificate data changes. Never change verification code or add signers.
    if data.count(UPSTREAM.encode()) != 1 or data.count(b"0x377") != 1:
        raise ValueError("unexpected certificate constants")
    return data.replace(UPSTREAM.encode(), NEXUS.encode()).replace(b"0x377", hex(SIZE).encode())


def check_pair(config, image):
    if (b"# CONFIG_KSU_MULTI_MANAGER_SUPPORT is not set" not in config.splitlines()
            or b"CONFIG_KSU_DEBUG=y" in config.splitlines()
            or NEXUS.encode() + b"\0" not in image or UPSTREAM.encode() in image):
        raise ValueError("unexpected Nexus signer policy")


if __name__ == "__main__":
    header = Path("bakasu/kernel/manager/manager_sign.h")
    expected = provision(header.read_bytes())
    header.write_bytes(expected)
    if header.read_bytes() != expected:
        raise SystemExit("certificate header readback failed")
    print("Nexus single-signer header SHA256", sha256(expected).hexdigest())
