"""Offline check of Build 20 boot, vendor, DTBO and TWRP development images."""
from pathlib import Path
import importlib.util
import os
import struct
import subprocess
import sys

from check_build20_parent import check_parent
from check_dzi1_firmware import PORT, PORT_LENGTH
from verify_otg20_signing import AVB, TOOL_SHA, WORK, sha, check_report, check_metadata

SLOTS = {"recovery": 6, "dtbo": 7}
CAPACITY = {"recovery": 96 << 20, "dtbo": 8 << 20}
PARENT = "64d77d0d2726555d23f2133ec2ce49b03d44c514b75ed29cfa32619d90b77477"
TWRP = "1cb282f3cc3cd263edd36f6e4dbe03620b9f676e0f3bc73e5d8ab199c1840f32"


def inputs():
    dtbo = (WORK / "rom85-input/dtbo.img").read_bytes()
    recovery = (WORK / "kf-current/recovery.img").read_bytes()
    if (sha(dtbo) != PORT["dtbo.img"] or len(dtbo) != PORT_LENGTH["dtbo.img"]
            or struct.unpack_from(">II", dtbo) != (0xd7b7ab1e, len(dtbo))
            or not (WORK / "kf-current/dtbo.img").read_bytes().startswith(dtbo)):
        raise ValueError("unexpected ReCore overlay")
    if sha(recovery) != TWRP:
        raise ValueError("unexpected recovery")
    size = struct.unpack_from(">Q", recovery, len(recovery)-52)[0]
    if size != 72810512 or recovery[size-16:size] != b"SEANDROIDENFORCE":
        raise ValueError("unexpected TWRP boundary")
    return {"dtbo": dtbo, "recovery": recovery[:size]}


def load_tool():
    if sha(AVB.read_bytes()) != TOOL_SHA:
        raise ValueError("unexpected avbtool")
    spec = importlib.util.spec_from_file_location("avbtool", AVB)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def parse(tool, path):
    return tool.Avb()._parse_image(tool.ImageHandler(str(path), read_only=True))


CSC = {
    "optics": (13, 31457280, "240f39bf7d132ed7584484164bc01978970e3cf877a1cd1bd5561b4c1fd83e77"),
    "prism": (12, 687865856, "3639a85cb3c32648f1f1832663ea23d390517815cf992334a3b5c6917a7d48b3"),
}


def check_csc(tool, output, key):
    for name, (slot, capacity, digest) in CSC.items():
        source = (WORK / "rom85-input" / (name + ".img")).read_bytes()
        path = output / (name + ".img")
        with path.open("rb") as stream:
            if (sha(source) != digest or path.stat().st_size != capacity
                    or stream.read(len(source)) != source):
                raise ValueError("CSC payload or partition mismatch")
        footer, hdr, rows, _ = parse(tool, path)
        if (not footer or footer.original_image_size != len(source) or hdr.flags
                or hdr.rollback_index or hdr.rollback_index_location or len(rows) != 1
                or not isinstance(rows[0], tool.AvbHashtreeDescriptor)):
            raise ValueError("unexpected CSC metadata")
        tree = rows[0]
        if (tree.flags or tree.partition_name != name or tree.image_size != len(source)
                or tree.fec_num_roots != 2 or not tree.fec_size or not tree.tree_size
                or not tree.root_digest or tree.hash_algorithm != "sha256"):
            raise ValueError("unexpected CSC verification tree")
        report = subprocess.check_output(
            [sys.executable, "-B", AVB, "verify_image", "--image", path, "--key", key],
            text=True, timeout=90)
        if (f"{name}: Successfully verified sha256 hashtree of {path} for image of {len(source)} bytes"
                not in report.splitlines() or "footer and SHA256_RSA4096" not in report):
            raise ValueError("CSC signature or hash tree verification missing")
        print(name, "development hash tree verified, rollback slot", slot)


def bind(tool, rows, public, *, csc=False):
    slots = SLOTS | ({k: v[0] for k, v in CSC.items()} if csc else {})
    seen = set()
    for row in rows:
        name = getattr(row, "partition_name", None)
        if name in slots:
            if (name in seen or not isinstance(row, tool.AvbChainPartitionDescriptor)
                    or row.flags or row.rollback_index_location != slots[name]):
                raise ValueError("unexpected chain descriptor")
            seen.add(name)
            row.public_key = public
    if seen != set(slots):
        raise ValueError("missing chain")


def verify(previous, output, *, csc=False):
    tool = load_tool()
    old = previous / "vbmeta.img"
    if sha(old.read_bytes()) != PARENT:
        raise ValueError("unexpected previous development metadata")
    check_parent(old, output)
    key = output / "Nexus-AVB-public.pem"
    public = tool.RSAPublicKey(str(key)).encode()
    parent = output / "vbmeta.img"
    _, before, rows, _ = parse(tool, old)
    bind(tool, rows, public, csc=csc)
    footer, hdr, actual, _ = parse(tool, parent)
    if (footer or hdr.flags or hdr.rollback_index != before.rollback_index
            or hdr.rollback_index_location != before.rollback_index_location
            or hdr.algorithm_type != before.algorithm_type
            or hdr.required_libavb_version_minor != before.required_libavb_version_minor
            or [x.encode() for x in rows] != [x.encode() for x in actual]):
        raise ValueError("unexpected metadata change")
    blob = parent.read_bytes()
    end = hdr.SIZE + hdr.authentication_data_block_size + hdr.auxiliary_data_block_size
    offset = hdr.SIZE + hdr.authentication_data_block_size + hdr.public_key_offset
    if (len(blob) != 65536 or any(blob[end:]) or blob[offset:offset+hdr.public_key_size] != public
            or not tool.verify_vbmeta_signature(hdr, blob[:end])):
        raise ValueError("invalid development parent")
    for name, payload in inputs().items():
        path = output / (name + ".img")
        if path.stat().st_size != CAPACITY[name] or not path.read_bytes().startswith(payload):
            raise ValueError("changed payload or partition size")
        foot, child, desc, _ = parse(tool, path)
        if (not foot or foot.original_image_size != len(payload) or child.flags or
                child.rollback_index != 0 or child.rollback_index_location != 0 or
                len(desc) != 1 or desc[0].partition_name != name):
            raise ValueError("unexpected child settings")
        def run(op, *args):
            return subprocess.check_output([sys.executable, "-B", AVB, op, "--image",
                                            path, *args], text=True, timeout=90)
        check_metadata(run("info_image"), [name])
        check_report(run("verify_image", "--key", key), {name: (path, len(payload))})
        print(name, "verified against development chain, rollback slot", SLOTS[name])
    if csc:
        check_csc(tool, output, key)
    print("Remaining partitions and device trust are unverified. Do not flash.")


if __name__ == "__main__":
    os.environ["TMPDIR"] = str(WORK)
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--csc", action="store_true")
    args = parser.parse_args()
    verify(args.previous.resolve(), args.output.resolve(), csc=args.csc)
