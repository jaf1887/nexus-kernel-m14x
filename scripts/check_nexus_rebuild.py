"""Verify a pinned Nexus rebuild and stage a private ARM64 smoke test on D."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile
from zipfile import ZipFile

from assemble_otg20 import TOOLS, WORK, assemble
from audit_recore18 import pinned
from boot_smoke import run_guest
from check_otg20 import check_backup
from nexus_pair import PROFILE
from recore85_trial import kernel, verify_origin
from reference_build7 import files
from verify_artifact import audit
from verify_build7 import ROOT, linked, sha
from verify_otg20_signing import INPUTS

HOST = "drivers/usb/host/xhci-exynos.ko"


def inventory(archive):
    result = {}
    for name, data in files(archive):
        if name in result:
            raise ValueError("duplicate build output")
        result[name] = sha(data)
    if HOST not in result:
        raise ValueError("missing xHCI module")
    return result


def compare(previous, current):
    if previous.keys() != current.keys():
        raise ValueError("module or device tree inventory changed")
    if current[HOST] != previous[HOST]:
        raise ValueError("changed xHCI driver needs a new vendor review")
    trees = [name for name in current if not name.endswith(".ko")]
    if not trees or any(previous[name] != current[name] for name in trees):
        raise ValueError("device tree drift")
    return sum(current[name] != previous[name] for name in current)


def review(number, smoke=False):
    if (number <= 20 or not str(WORK).startswith("/mnt/d/") or WORK.resolve() != WORK
            or shutil.disk_usage(WORK).free < 1024**3):
        raise ValueError("expected a new build and local D storage under WSL")
    state = json.loads((ROOT / "PROGRESS.json").read_bytes())["recore85_otg"]
    earlier, fresh = state["build20"], state[f"build{number}"]
    if (fresh["status"] != "success" or fresh["profile"] != PROFILE
            or fresh["run"] == earlier["run"]):
        raise ValueError("unexpected run or profile")
    for name, digest in TOOLS.items():
        pinned(WORK / "boot-tools" / name, digest)
    with ZipFile(WORK / "build20.zip") as old, ZipFile(WORK / f"build{number}.zip") as new:
        for archive, record in ((old, earlier), (new, fresh)):
            if sha(Path(archive.filename).read_bytes()) != record["artifact_sha256"]:
                raise ValueError("wrong Actions archive")
            verify_origin(archive, record["sha"], PROFILE)
        audit(new, False)
        for field in ("kernel.config", "baseline-nexus.config", "nexus-certificate.txt",
                      "dzi1-inputs.txt", "compiler.txt"):
            if new.read(field) != old.read(field):
                raise ValueError("unreviewed build input change in " + field)
        patch = "patches/m14x-xhci-otg.patch"
        if sha((ROOT / patch).read_bytes()) + "  " + patch not in new.read("inputs.txt").decode().splitlines():
            raise ValueError("missing OTG patch provenance")
        image = new.read("Image")
        exports = linked(image, new.read("export-boundaries.txt").decode())
        if exports != linked(old.read("Image"), old.read("export-boundaries.txt").decode()):
            raise ValueError("kernel symbol version drift")
        baseline = inventory(old)
        if baseline[HOST] != earlier["xhci_sha256"]:
            raise ValueError("old driver digest mismatch")
        changed = compare(baseline, inventory(new))
        print("Kernel exports:", len(exports), "Module binaries changed:", changed)
        print("Image SHA256:", sha(image), "Identical to Build 20:", sha(image) == sha(old.read("Image")))
        print("OTG driver SHA256:", baseline[HOST])
    check_backup(WORK / "kf-current")
    previous = WORK / "otg20-private"
    fragment = (previous / "dlkm-hc-review-only.cpio.lz4").read_bytes()
    with tempfile.TemporaryDirectory(dir=WORK) as name:
        folder = Path(name)
        boot = assemble("boot.img", image, folder, baseline[HOST])
        vendor = assemble("vendor_boot.img", fragment, folder, baseline[HOST])
    if kernel(boot) != image or (len(vendor), sha(vendor)) != INPUTS["vendor_boot"]:
        raise ValueError("unexpected reconstructed payload")
    dest = WORK / f"otg{number}-private" / "presign"
    if dest.resolve() != dest:
        raise ValueError("redirected output")
    dest.mkdir(parents=True, exist_ok=True)
    for name, payload in (("boot", boot), ("vendor_boot", vendor)):
        path = dest / (name + ".img.unsigned")
        if path.resolve() != path or path.is_symlink():
            raise ValueError("redirected file")
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(payload)
        pinned(path, sha(payload))
        print(name, "unsigned bytes", len(payload), "SHA256", sha(payload))
    if smoke:
        run_guest(kernel(boot), "minimal")
    print("Development outputs only. No device boot or AVB trust established. Do not flash.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("number", type=int)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    review(args.number, args.smoke)
