"""Verify Build 20 development metadata against both signed images, not device trust."""
from collections import Counter
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

from verify_otg20_signing import AVB, TOOL_SHA, INPUTS, WORK, sha, check_report, check_metadata

ORIGINAL = "4a17b7e724817f61c18b53aaed8478aaa5267528f3b8cfaca2d11be32d647d6a"


def check_parent(path, folder):
    original = WORK / "rom85-input/vbmeta.img"
    if sha(AVB.read_bytes()) != TOOL_SHA or sha(original.read_bytes()) != ORIGINAL:
        raise ValueError("unexpected AVB tool or ReCore metadata")
    spec = importlib.util.spec_from_file_location("avbtool", AVB)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    public = folder / "Nexus-AVB-public.pem"

    def parse(source):
        image = tool.ImageHandler(str(source), read_only=True)
        _, header, rows, _ = tool.Avb()._parse_image(image)
        return header, rows

    old, before = parse(original)
    header, after = parse(path)
    if (path.stat().st_size != original.stat().st_size or header.flags != 0
            or header.rollback_index != old.rollback_index
            or header.rollback_index_location != old.rollback_index_location
            or header.algorithm_type != old.algorithm_type):
        raise ValueError("partition size, flags, algorithm or rollback mismatch")
    blob = path.read_bytes()
    end = header.SIZE + header.authentication_data_block_size + header.auxiliary_data_block_size
    if any(blob[end:]) or not tool.verify_vbmeta_signature(header, blob[:end]):
        raise ValueError("invalid parent signature or padding")
    start = header.SIZE + header.authentication_data_block_size + header.public_key_offset
    if blob[start:start+header.public_key_size] != tool.RSAPublicKey(str(public)).encode():
        raise ValueError("wrong parent signer")
    preserved = Counter(bytes(d.encode()) for d in before
                        if not (isinstance(d, tool.AvbHashDescriptor) and d.partition_name == "boot"))
    expected = preserved.copy()
    for name, (size, digest) in INPUTS.items():
        image = folder / (name + ".img")
        if sha(image.read_bytes()[:size]) != digest:
            raise ValueError("unexpected kernel or vendor payload")
        def run(action, *args):
            return subprocess.check_output(
                [sys.executable, "-B", AVB, action, "--image", image, *args],
                text=True, timeout=90)
        check_metadata(run("info_image"), [name])
        check_report(run("verify_image", "--key", public), {name: (image, size)})
        _, child = parse(image)
        if len(child) != 1 or not isinstance(child[0], tool.AvbHashDescriptor):
            raise ValueError("expected one child hash descriptor")
        expected[bytes(child[0].encode())] += 1
        matches = [d for d in after if getattr(d, "partition_name", None) == name]
        if (len(matches) != 1 or not isinstance(matches[0], tool.AvbHashDescriptor)
                or matches[0].image_size != size or not matches[0].digest
                or not matches[0].verify(str(folder), ".img", {}, None, False)):
            raise ValueError("parent payload mismatch: " + name)
    if Counter(bytes(d.encode()) for d in after) != expected:
        raise ValueError("unexpected descriptor changes")
    print("Parent signature and both payloads verified, preserved descriptors:", sum(preserved.values()))
    print("No other partition or device trust is certified. Do not flash.")


if __name__ == "__main__":
    output = Path(sys.argv[1]).resolve()
    os.environ["TMPDIR"] = str(WORK)
    check_parent(output / "vbmeta.img", output)
