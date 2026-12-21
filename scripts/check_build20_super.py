"""Offline Build 20 LP review. No device access or installation."""
import argparse
import hashlib
from pathlib import Path
import struct

SUPER_SIZE = 8287944704
GROUP_SIZE = 8283750400
SOURCE = "bb1969354189bc1e6a8dc39b82863208636a835120ed4835e2e8dec689f6632d"
NAMES = ("system", "product", "odm", "vendor_dlkm", "system_dlkm", "vendor")
MIB = 1 << 20


def digest(stream, offset, length):
    stream.seek(offset)
    h = hashlib.sha256()
    while length:
        block = stream.read(min(length, 8 * MIB))
        if not block:
            raise ValueError("truncated image")
        length -= len(block)
        h.update(block)
    return h.hexdigest()


def layout(stream):
    stream.seek(0)
    raw = stream.read(MIB)
    g = raw[4096:4148]
    if (len(raw) != MIB or raw[4096:8192] != raw[8192:12288]
            or struct.unpack_from("<II", g) != (0x616c4467, 52)
            or hashlib.sha256(g[:8]+bytes(32)+g[40:]).digest() != g[8:40]
            or struct.unpack_from("<III", g, 40) != (65536, 2, 4096)):
        raise ValueError("invalid geometry")
    copies = [raw[i:i+65536] for i in range(12288, 12288+4*65536, 65536)]
    if len(set(copies)) != 1:
        raise ValueError("metadata copies differ")
    h = copies[0][:128]
    t = copies[0][128:744]
    if (struct.unpack_from("<IHHI", h) != (0x414c5030, 10, 0, 128)
            or hashlib.sha256(h[:12]+bytes(32)+h[44:]).digest() != h[12:44]
            or struct.unpack_from("<I", h, 44)[0] != len(t)
            or hashlib.sha256(t).digest() != h[48:80]
            or struct.unpack_from("<6I", h, 80) != (0, 6, 52, 312, 6, 24)):
        raise ValueError("unexpected LP header or tables")
    parts = {}
    end = MIB
    for i, expected in enumerate(NAMES):
        name, flags, idx, count, group = struct.unpack_from("<36s4I", t, i*52)
        sectors, kind, start, device = struct.unpack_from("<QIQI", t, 312+i*24)
        offset, size = start*512, sectors*512
        if (name.rstrip(b"\0").decode() != expected or (flags, idx, count, group) != (1, i, 1, 1)
                or kind or device or not size or offset < end or offset % MIB
                or offset+size > SUPER_SIZE or size % 4096):
            raise ValueError("invalid or overlapping extent")
        parts[expected] = (offset, size)
        end = offset + size
    if sum(n for _, n in parts.values()) > GROUP_SIZE:
        raise ValueError("group overflow")
    return parts, raw


def fixed_metadata(raw):
    # Only header/table checksums and the six linear extent records may differ.
    data = bytearray(raw)
    for i in range(12288, 12288+4*65536, 65536):
        for start, end in ((12, 44), (48, 80), (440, 584)):
            data[i+start:i+end] = bytes(end-start)
    return data


def check_reference(tool, reference, stock, csc, trees, key):
    """Compare DZI1 firmware descriptors without trusting or modifying live firmware."""
    def entries(rows):
        result = {}
        for row in rows:
            name = getattr(row, "partition_name", None)
            if name is not None:
                if name in result:
                    raise ValueError("duplicate partition descriptor")
                result[name] = row
        return result

    expected = entries(stock)
    actual = entries(reference)
    if set(expected) != set(actual) or len(actual) != 19:
        raise ValueError("DZI1 inventory mismatch")
    for name in ("bootloader", "fld", "harx", "init_boot", "keystorage", "ldfw", "tzsw"):
        if actual[name].encode() != expected[name].encode():
            raise ValueError("DZI1 firmware metadata changed")
    for name in ("dtbo", "prism", "optics"):
        row = actual[name]
        if (not isinstance(row, tool.AvbChainPartitionDescriptor) or row.flags or
                row.public_key != key or row.rollback_index_location != expected[name].rollback_index_location):
            raise ValueError("DZI1 child key or rollback slot mismatch")
    if [actual[n].encode() for n in sorted(NAMES)] != trees:
        raise ValueError("DZI1 logical descriptors differ")
    prior = entries(csc)
    for name in ("boot", "vendor_boot"):
        if actual[name].encode() != prior[name].encode():
            raise ValueError("unexpected kernel or vendor boot")
    properties = lambda rows: [r.encode() for r in rows if isinstance(r, tool.AvbPropertyDescriptor)]
    if properties(csc) != properties(reference) or len(reference) != 25:
        raise ValueError("unexpected change to inherited properties")


def verify_parents(folder, previous, stock=None):
    """Verify both development parents and bind trees to the actual child metadata."""
    import os
    from check_build20_chain import load_tool, parse, sha, WORK
    from check_build20_layout import extent
    os.environ["TMPDIR"] = str(WORK)
    tool = load_tool()
    prior = previous / "vbmeta.img"
    if sha(prior.read_bytes()) != "e0ee808d23c59a4d0ea5234f6262b5ccc7b1e780d352a192d91c7f38c5258c9f":
        raise ValueError("wrong CSC review parent")
    key = tool.RSAPublicKey(str(previous / "Nexus-AVB-public.pem")).encode()

    def signed(path):
        footer, header, rows, _ = parse(tool, path)
        with path.open("rb") as stream:
            if footer:
                stream.seek(footer.vbmeta_offset)
            blob = stream.read(65536)
        start = header.SIZE + header.authentication_data_block_size
        end = start + header.auxiliary_data_block_size
        pos = start + header.public_key_offset
        if (header.flags or header.rollback_index or header.rollback_index_location
                or blob[pos:pos+header.public_key_size] != key or end > len(blob)
                or not tool.verify_vbmeta_signature(header, blob[:end])):
            raise ValueError("invalid development signature or metadata")
        if not footer and (len(blob) != path.stat().st_size or len(blob) != 65536 or any(blob[end:])):
            raise ValueError("unexpected parent size or padding")
        return footer, rows

    _, old = signed(prior)
    preserved = [r.encode() for r in old if not isinstance(r, tool.AvbHashtreeDescriptor)]
    if len(preserved) != 17:
        raise ValueError("unexpected CSC descriptor inventory")
    trees = []
    for name in sorted(NAMES):
        path = folder / (name + ".img")
        footer, rows = signed(path)
        if not footer or len(rows) != 1 or not isinstance(rows[0], tool.AvbHashtreeDescriptor):
            raise ValueError("invalid logical child")
        row = rows[0]
        if (row.partition_name != name or row.flags or row.image_size != footer.original_image_size
                or row.hash_algorithm != "sha256" or not row.root_digest or not row.tree_size
                or row.fec_num_roots != 2 or not row.fec_size or extent(row) > footer.vbmeta_offset):
            raise ValueError("invalid tree or FEC range")
        trees.append(row.encode())
    for name, expected in (("vbmeta_system", trees), ("vbmeta", preserved + trees)):
        footer, rows = signed(folder / (name + ".img"))
        if footer or [r.encode() for r in rows] != expected:
            raise ValueError("parent binding mismatch " + name)
    if stock is not None:
        if sha(stock.read_bytes()) != "401d743e37ea89aad7f799abf8c1e7d81a463f46f503a5bef1cf669fbe4c191a":
            raise ValueError("unexpected Samsung DZI1 reference")
        _, _, stock_rows, _ = parse(tool, stock)
        footer, reference = signed(folder / "DZI1-reference-only.avb")
        recovery_footer, recovery = signed(previous / "recovery.img")
        expected = [r.encode() for r in reference if getattr(r, "partition_name", None) == "recovery"]
        if (footer or not recovery_footer or len(recovery) != 1
                or expected != [recovery[0].encode()]):
            raise ValueError("unexpected DZI1 recovery binding")
        check_reference(tool, reference, stock_rows, old, trees, key)
        print("Reference metadata matches the pinned DZI1 firmware entries and rollback slots.")
    print("Both local parents bind all six trees. Other 17 descriptors preserved.")


def review(source, folder):
    candidate = folder / "super.img"
    if any(p.stat().st_size != SUPER_SIZE for p in (source, candidate)):
        raise ValueError("unexpected super capacity")
    with source.open("rb") as old, candidate.open("rb") as new:
        before, original = layout(old)
        after, rebuilt = layout(new)
        if fixed_metadata(original) != fixed_metadata(rebuilt):
            raise ValueError("unexpected changes outside LP extents")
        if digest(old, 0, SUPER_SIZE) != SOURCE:
            raise ValueError("unrecognized source")
        for name in NAMES:
            offset, size = after[name]
            pos, length = before[name]
            path = folder / (name+".img")
            if size < length or size != path.stat().st_size:
                raise ValueError("partition size mismatch " + name)
            with path.open("rb") as child:
                if (digest(old, pos, length) != digest(child, 0, length)
                        or digest(new, offset, size) != digest(child, 0, size)):
                    raise ValueError("payload mismatch " + name)
            print(name, "original bytes and packed copy match", flush=True)
    print("Layout and payloads only. Device trust unverified. Do not flash.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--previous", type=Path, help="Also verify signed metadata under WSL")
    parser.add_argument("--stock", type=Path, help="DZI1 vbmeta image for the separate reference")
    args = parser.parse_args()
    if args.stock and not args.previous:
        parser.error("--stock requires --previous")
    if args.previous:
        verify_parents(args.folder, args.previous, args.stock)
    review(args.source, args.folder)
