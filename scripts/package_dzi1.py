"""Offline assembly of a reviewed experimental DZI1 ZIP. No device operations."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import zipfile

from dzi1 import PROFILE, check_image
from verify_artifact import audit
from verify_build7 import ROOT, sha

R2 = "1675bd5e4311b6bfbba7937f951a79178632b400457b5582e3e5865095b521a3"
INSTALLER = "6a66b96eb3699140db916d680dff9307226d6b54cab8162594d89d0863bbe5d8"
NAME = "Nexus-M14x-DZI1-5.15.211-BakaSU-35307-development.zip"


def reviewed_image(blob, state):
    if (state.get("profile") != PROFILE or state.get("conclusion") != "success"
            or state.get("offline_recheck") != "passed" or state.get("artifact_sha256") != sha(blob)):
        raise ValueError("requires a verified successful DZI1 build")
    with zipfile.ZipFile(BytesIO(blob)) as z:
        if z.read("optimization-profile.txt").decode().strip() != PROFILE:
            raise ValueError("wrong build profile")
        if z.read("builder-revision.txt").decode().strip() != state["sha"]:
            raise ValueError("builder commit mismatch")
        audit(z, False)
        image = z.read("Image")
        if sha(image) != state["image_sha256"]:
            raise ValueError("unreviewed Image")
        print("Embedded version", check_image(z.read("kernel.config"), image))
        return image


def installer(template, old, new):
    if sha(template) != INSTALLER:
        raise ValueError("unreviewed installer")
    before = b'check_digest "$AKHOME/Image" ' + sha(old).encode()
    after = b'check_digest "$AKHOME/Image" ' + sha(new).encode()
    if template.count(before) != 1 or before == after:
        raise ValueError("unexpected Image binding")
    label = b"kernel.string=Nexus Kernel M14x - BakaSU v4.2.0-rc3 development"
    if template.count(label) != 1:
        raise ValueError("unexpected package label")
    return template.replace(before, after).replace(
        label, b"kernel.string=Nexus Kernel M14x - BakaSU dca70aef development (untested)")


def assemble(template, image):
    if sha(template) != R2:
        raise ValueError("unreviewed DZI1 r2 package")
    with zipfile.ZipFile(BytesIO(template)) as old:
        files = {i.filename: old.read(i) for i in old.infolist()}
        modes = {i.filename: i.external_attr for i in old.infolist()}
    files["anykernel.sh"] = installer(files["anykernel.sh"], files["Image"], image)
    files["Image"] = image
    return encode(files, modes)


def encode(files, modes):
    result = BytesIO()
    with zipfile.ZipFile(result, "w") as package:
        for name, content in sorted(files.items()):
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = modes[name]
            package.writestr(entry, content, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(result) as verify:
        if verify.testzip() or verify.namelist() != sorted(files):
            raise ValueError("archive integrity failure")
        for entry in verify.infolist():
            if (entry.external_attr != modes[entry.filename]
                    or verify.read(entry) != files[entry.filename]):
                raise ValueError("package mismatch " + entry.filename)
    return result.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("r2", type=Path)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    state = json.loads((ROOT / "PROGRESS.json").read_bytes()).get("dzi1_candidate", {})
    image = reviewed_image(args.artifact.read_bytes(), state)
    data = assemble(args.r2.read_bytes(), image)
    args.output.mkdir(parents=True, exist_ok=False)
    archive = args.output / NAME
    with archive.open("xb") as f:
        f.write(data)
    if archive.read_bytes() != data:
        raise ValueError("readback mismatch")
    with (args.output / "SHA256SUMS").open("x", newline="\n", encoding="ascii") as f:
        f.write(sha(data) + "  " + NAME + "\n")
    print(sha(data), archive)
    print("Unverified on hardware. DO NOT FLASH.")


if __name__ == "__main__":
    main()
