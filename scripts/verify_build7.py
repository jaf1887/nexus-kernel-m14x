"""Read-only Build 7 comparison for ARM64 raw output. Never load a module."""
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "configs/build7-abi.json"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def module(data):
    if data[:6] != b"\x7fELF\x02\x01" or data[18:20] != b"\xb7\0":
        raise ValueError("expected little-endian ARM64 ELF")
    offset = struct.unpack_from("<Q", data, 40)[0]
    size, count, index = struct.unpack_from("<HHH", data, 58)
    sections = [struct.unpack_from("<II16xQQ", data, offset+i*size) for i in range(count)]
    names = sections[index][2]
    fields = {}
    for name, _, pos, length in sections:
        key = data[names+name:names+name+128].partition(b"\0")[0]
        if key in (b"__versions", b".modinfo"):
            fields[key] = data[pos:pos+length]
    rows = fields[b"__versions"]
    if not rows or len(rows) % 64:
        raise ValueError("invalid modversion records")
    imports = {name.rstrip(b"\0").decode(): crc for crc, name in struct.iter_unpack("<Q56s", rows)}
    if len(imports) != len(rows)//64 or "module_layout" not in imports:
        raise ValueError("incomplete imports")
    metadata = dict(item.split(b"=", 1) for item in fields[b".modinfo"].split(b"\0") if b"=" in item)
    return {key.decode(): metadata[key].decode() for key in (b"name", b"depends", b"vermagic")}, imports


def inventory(entries, exports):
    modules, trees, errors = {}, {}, []
    for path, data in entries:
        if path in modules or path in trees:
            raise ValueError("duplicate entry " + path)
        if path.endswith(".ko"):
            info, imports = module(data)
            info["versions"] = sha(json.dumps(imports, sort_keys=True).encode())
            modules[path] = info
            for key, crc in imports.items():
                if exports.get(key) != crc:
                    errors.append(f"{path}: {key}")
        else:
            magic, length = struct.unpack_from(">II", data)
            if magic != 0xd00dfeed or not 40 <= length <= len(data):
                raise ValueError("invalid FDT " + path)
            trees[path] = sha(data)
    names = {m["name"] for m in modules.values()}
    for path, info in modules.items():
        for dep in info["depends"].split(","):
            if dep and dep.replace("-", "_") not in names:
                errors.append(f"{path}: dependency {dep}")
    if errors:
        raise ValueError(f"{len(errors)} unresolved imports/dependencies: {errors[:8]}")
    return dict(modules=modules, trees=trees)


def compare(reference, current):
    return {group: sorted(key for key in set(ref) | set(current[group])
                          if ref.get(key) != current[group].get(key))
            for group, ref in reference.items()}



def image_exports(image, start, end):
    if image[56:60] != b"ARMd" or not 0 < start < end < len(image) or (end-start) % 12:
        raise ValueError("invalid ARM64 export boundaries")
    kernel = {}
    for pos in range(start, end, 12):
        name = pos+4+struct.unpack_from("<i", image, pos+4)[0]
        if not end+(end-start)//3 <= name < len(image):
            raise ValueError("invalid symbol address")
        symbol = image[name:name+256].partition(b"\0")[0].decode()
        if not symbol or symbol in kernel:
            raise ValueError("invalid or duplicate symbol")
        kernel[symbol] = struct.unpack_from("<I", image, end+(pos-start)//3)[0]
    return kernel


def linked(image, map_text):
    symbols = {}
    for row in map_text.splitlines():
        address, _, key = row.split(maxsplit=2)
        if key in {"_text", "__start___ksymtab", "__stop___ksymtab_gpl", "__start___kcrctab"}:
            if key in symbols:
                raise ValueError("duplicate boundary")
            symbols[key] = int(address, 16)
    if symbols["__start___kcrctab"] != symbols["__stop___ksymtab_gpl"]:
        raise ValueError("unexpected CRC layout")
    return image_exports(image, symbols["__start___ksymtab"]-symbols["_text"],
                         symbols["__start___kcrctab"]-symbols["_text"])



def symvers(text):
    exports, kernel = {}, {}
    for line in text.splitlines():
        crc, symbol, owner, *_ = line.split()
        if symbol in exports:
            raise ValueError("duplicate export " + symbol)
        exports[symbol] = int(crc, 16)
        if owner == "vmlinux":
            kernel[symbol] = exports[symbol]
    return exports, kernel


def check_contracts(reference, current, profile):
    from nexus_pair import PROFILE as NEXUS
    if profile != NEXUS:
        return compare(reference, current)
    # Compare the reviewed lockscreen-restricted USB module builds separately.
    # Never package these modules. All built-in CRCs and trees still use Build 7.
    usb = json.loads((ROOT / "configs/recore18-usb.json").read_bytes())
    if len(usb) != 4 or not all(k.startswith("drivers/usb/") for k in usb):
        raise ValueError("unexpected USB reference")
    modules = reference["modules"].copy()
    for name, digest in usb.items():
        modules[name] = modules[name] | {"versions": digest}
    return compare(reference | {"modules": modules}, current)


def verify(out, report, profile=None):
    reference = json.loads(REFERENCE.read_bytes())
    exports, kernel = symvers((out / "Module.symvers").read_text())
    image = (out / "arch/arm64/boot/Image").read_bytes()
    if linked(image, (out / "System.map").read_text()) != kernel:
        raise ValueError("Image and Module.symvers disagree")
    entries = ((p.relative_to(out).as_posix(), p.read_bytes()) for p in out.rglob("*")
               if p.suffix in (".ko", ".dtb", ".dtbo") and p.is_file())
    current = inventory(entries, exports)
    current["kernel"] = kernel
    delta = compare(reference, current)
    report.write_text(json.dumps(delta, indent=2) + "\n")
    print({k: len(v) for k, v in current.items()})
    delta = check_contracts(reference, current, profile)
    if any(delta.values()):
        raise SystemExit("Build 7 ABI or device-tree drift: " + str({k: v[:5] for k, v in delta.items()}))


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] if len(sys.argv) == 4 else None)
