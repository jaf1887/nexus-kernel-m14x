"""Local-only ReCore 8.5 boot v4 layout trial. No device access or signing."""
import argparse
from io import BytesIO
from pathlib import Path
import re
import struct
import zipfile

from audit_dzi1_stock import BUILD15, pinned
from check_dzi1_firmware import PORT
from dzi1 import check_image
from recore_profile import PROFILES
from verify_artifact import audit
from verify_build7 import ROOT, sha

PAGE = 4096


def kernel(blob):
    if len(blob) < PAGE or blob[:8] != b"ANDROID!":
        raise ValueError("expected Android boot header")
    size, ramdisk, _, header_size, *reserved, version = struct.unpack_from("<9I", blob, 8)
    signature = struct.unpack_from("<I", blob, 1580)[0]
    if (version != 4 or header_size != 1584 or ramdisk or signature
            or any(reserved) or any(blob[1584:PAGE])):
        raise ValueError("unsupported header, ramdisk or signature")
    end = PAGE + size
    if (size < 64 or len(blob) != (end + PAGE - 1) // PAGE * PAGE
            or any(blob[end:]) or blob[PAGE+56:PAGE+60] != b"ARMd"):
        raise ValueError("unexpected kernel or trailing data")
    return blob[PAGE:end]


def trial(template, image):
    original = kernel(template)
    if len(image) > len(original):
        raise ValueError("exceeds reference kernel size")
    data = template[:8] + struct.pack("<I", len(image)) + template[12:PAGE]
    result = data + image + bytes(-len(image) % PAGE)
    if kernel(result) != image or result[12:PAGE] != template[12:PAGE]:
        raise ValueError("boot layout mismatch")
    return result


def verify_origin(archive, revision, profile):
    if profile not in PROFILES or not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("expected a ReCore profile and full builder SHA")
    if archive.read("builder-revision.txt").strip() != revision.encode():
        raise ValueError("wrong builder revision")
    if archive.read("optimization-profile.txt").strip() != profile.encode():
        raise ValueError("wrong ReCore profile")


def prepare(reference, artifact, candidate=None):
    for name in ("vendor_boot.img", "dtbo.img"):
        pinned(reference / name, PORT[name])
    boot = pinned(reference / "boot.img", PORT["boot.img"])
    filename = "boot-UNVERIFIED.img"
    digest = BUILD15
    if candidate:
        profile, revision, digest = candidate
        digest = digest.removeprefix("sha256:")
    with zipfile.ZipFile(BytesIO(pinned(artifact, digest))) as z:
        if candidate:
            verify_origin(z, revision, profile)
            audit(z, legacy=False)
            filename = f"boot-{profile}-{digest[:12]}-UNVERIFIED.img"
        image = z.read("Image")
        if not candidate:
            print(check_image(z.read("kernel.config"), image))
    result = trial(boot, image)
    folder = ROOT / "work-audit" / "recore85-check"
    path = folder / filename
    if path.resolve() != path or path.is_symlink():
        raise ValueError("unexpected output redirect")
    folder.mkdir(exist_ok=True)
    if not path.exists():
        with path.open("xb") as f:
            f.write(result)
    if pinned(path, sha(result)) != result:
        raise ValueError("readback mismatch")
    print("boot bytes", len(result), "SHA256", sha(result))
    print("Header and payload only. No device or AVB validation. DO NOT FLASH.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--candidate", nargs=3, metavar=("PROFILE", "REVISION", "DIGEST"))
    args = parser.parse_args()
    prepare(args.reference, args.artifact, args.candidate)
