"""Compare a Nexus 35307 ARM64 APK with the installed Manager over read-only USB."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from zipfile import ZipFile

from check_manager18 import certificate, signing_issues
from nexus_pair import NEXUS, SIZE, check_pair
from verify_build7 import ROOT, sha

PACKAGE = "com.resukisu.resukisu"
TOOL = "925fb5189d62fea563eaa24636108cb28a7281c05b63f3478f6c53e7768c7d3b"


def version(badging):
    match = re.match(r"package: name='([^']+)' versionCode='([0-9]+)'", badging)
    if not match or match[1] != PACKAGE:
        raise ValueError("unexpected Manager package")
    return int(match[2])


def compare(current, candidate):
    errors = []
    if current[1] != candidate[1]:
        errors.append("different signing certificates")
    if current[0] > candidate[0]:
        errors.append("version downgrade")
    return errors


def base_path(output):
    if not re.fullmatch(r"package:/data/app/[A-Za-z0-9=_./~-]+/base\.apk", output) or ".." in output:
        raise ValueError("expected one installed Manager base APK")
    return output.removeprefix("package:")


def require_arm64(badging):
    if [line for line in badging.splitlines() if line.startswith("native-code:")] != ["native-code: 'arm64-v8a'"]:
        raise ValueError("expected a single ARM64 ABI")


def inspect(apk, jar, tmp, *, candidate=False):
    output = subprocess.check_output(
        ["java", "-XX:-UsePerfData", "-Djava.io.tmpdir=" + str(tmp), "-jar", jar,
         "verify", "--verbose", "--print-certs", "--print-certs-pem", apk],
        text=True, timeout=60)
    badging = subprocess.check_output(["aapt", "dump", "badging", apk], text=True, timeout=30)
    if candidate:
        require_arm64(badging)
    return (version(badging), certificate(output)), signing_issues(output, expected=NEXUS, size=SIZE)


def review(candidate, build=20):
    work = ROOT / "work-audit"
    jar = work / "verification/apksigner.jar"
    archive = work / f"build{build}.zip"
    if work.resolve() != work or not str(work).startswith("/mnt/d/"):
        raise ValueError("run under WSL from the physical D checkout")
    state = json.loads((ROOT / "PROGRESS.json").read_bytes())["recore85_otg"][f"build{build}"]
    if sha(jar.read_bytes()) != TOOL or sha(archive.read_bytes()) != state["artifact_sha256"]:
        raise ValueError("unreviewed kernel archive or apksigner")
    with ZipFile(archive) as z:
        check_pair(z.read("kernel.config"), z.read("Image"))
    adb = shutil.which("adb.exe") or shutil.which("adb")
    if not adb:
        raise ValueError("ADB unavailable")

    def usb(*command):
        return subprocess.check_output([adb, "-d", "exec-out", *command], timeout=60)

    if usb("getprop", "ro.product.vendor.device").strip() != b"m14x":
        raise ValueError("expected m14x")
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        new, issues = inspect(candidate, jar, tmp, candidate=True)
        if new[0] != 35307 or issues:
            raise ValueError("candidate does not match kernel Manager policy")
        path = base_path(usb("pm", "path", PACKAGE).decode().strip())
        installed = Path(tmp) / "current.apk"
        installed.write_bytes(usb("cat", path))
        old, old_issues = inspect(installed, jar, tmp)
    print("Installed version", old[0], "Nexus version", new[0])
    print("Installed APK passes static kernel signer checks:", not old_issues)
    errors = compare(old, new)
    if errors:
        print("Do not replace the working Manager:", ", ".join(errors))
        return 2
    print("No static update conflict detected. Runtime authentication untested.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--build", type=int, choices=(20, 21), default=20)
    args = parser.parse_args()
    raise SystemExit(review(args.candidate, args.build))
