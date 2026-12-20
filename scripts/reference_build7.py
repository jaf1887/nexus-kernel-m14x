"""Regenerate the reference from the GitHub experimental-7 artifact, offline."""
import io
import sys
import tarfile
import zipfile
import json
from pathlib import Path
from verify_build7 import REFERENCE, sha, module, inventory, image_exports


def files(archive):
    for name in ("modules", "device-trees"):
        with tarfile.open(fileobj=io.BytesIO(archive.read(name+"-not-flashable.tar.gz"))) as tar:
            for member in tar:
                if member.isfile():
                    yield member.name.removeprefix("out/"), tar.extractfile(member).read()


def reference(archive):
    image = archive.read("Image")
    if sha(image) != "cfe8d09ade855f291300c91c11a4462edd5ae185d290996e2051cee476e22ff9":
        raise ValueError("wrong Build 7 Image")
    # Build 7 arm64 PREL32 ksymtab followed by kcrctab. Specific to this exact Image.
    start, end = 0x1b4d0e8, 0x1b64560
    kernel = image_exports(image, start, end)
    if len(kernel) != 7946 or kernel["module_layout"] != 0x222dd63:
        raise ValueError("unexpected export layout")
    exports = kernel.copy()
    for name, data in files(archive):
        if name.endswith(".ko"):
            for symbol, crc in module(data)[1].items():
                if exports.setdefault(symbol, crc) != crc:
                    raise ValueError("inconsistent " + symbol)
    result = inventory(files(archive), exports)
    result["kernel"] = kernel
    print({k: len(v) for k, v in result.items()})
    return result


if __name__ == "__main__":
    if sha(Path(sys.argv[1]).read_bytes()) != "889c477454762c3593a0cf7cd2bdfbe9535b401951144baa4fd1cf68b840e819":
        raise ValueError("Build 7 archive digest mismatch")
    with zipfile.ZipFile(sys.argv[1]) as archive:
        result = reference(archive)
    REFERENCE.write_bytes((json.dumps(result, sort_keys=True, indent=2)+"\n").encode())
