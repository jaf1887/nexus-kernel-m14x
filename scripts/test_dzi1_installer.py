"""Test the pinned r3 installer using regular files and shell stubs only."""
from io import BytesIO
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from audit_dzi1_stock import R3, pinned
from verify_build7 import ROOT, sha

STUB = r"""
AKHOME=.
BOOTIMG=./mock/boot
abort() { echo rejected; }
getprop() {
  case "$1" in
    ro.product.vendor.model) echo "$MODEL";;
    ro.product.vendor.device) echo "$DEVICE";;
    ro.recore.codename) echo "$ROM";;
    ro.build.version.oneui) echo "$ONEUI";;
    ro.boot.verifiedbootstate) echo "$AVB";;
    ro.boot.vbmeta.device_state) echo "$VSTATE";;
    ro.boot.flash.locked) echo "$LOCKED";;
    ro.boot.bootloader) echo "$BUILD";;
  esac
}
split_boot() { [ "$FAIL" != split ]; }
flash_boot() { echo simulated; [ "$FAIL" != write ]; }
ui_print() { :; }
sha256sum() {
    [ "$1" != "$UNREADABLE" ] || return 1
    if [ "$1" = "$BAD" ]; then echo wrong; else echo expected; fi
}
"""


def simulate(archive, expected=R3):
    with zipfile.ZipFile(BytesIO(pinned(archive, expected))) as z:
        script = z.read("anykernel.sh").decode()
        if sha(z.read("Image")) not in script:
            raise ValueError("missing Image binding")
    if ("do.devicecheck=1" not in script or "PATCH_VBMETA_FLAG=0" not in script
            or script.count("flash_boot") != 1):
        raise ValueError("unexpected installer")
    script = script.replace("/dev/block/by-name/", "./mock/").replace("[ -b ", "[ -f ")
    if "/dev/" in script:
        raise ValueError("device path left in harness")
    for line in script.splitlines():
        if line.startswith("check_digest "):
            script = script.replace(line.split()[-1], "expected")
    base = dict(PATH="/nonexistent", MODEL="SM-M146B", DEVICE="m14x",
                BUILD="M146BXXSFDZI1", LOCKED="0")
    parts = ["./mock/" + name for name in ("boot", "vendor_boot", "dtbo", "init_boot")]
    failures = [dict(MODEL="SM-M176B"), dict(DEVICE="m17x"), dict(BUILD="unknown"),
                dict(LOCKED="1"), dict(LOCKED=""), dict(FAIL="split")]
    if expected != R3:
        base.update(ROM="monster14", ONEUI="80500", AVB="orange", VSTATE="unlocked")
        failures.remove(dict(LOCKED=""))
        failures += [dict(AVB=""), dict(AVB="green"), dict(AVB="yellow"), dict(AVB="red"),
                     dict(ROM="stock"), dict(ONEUI="80000"), dict(VSTATE="locked"),
                     dict(AVB="", LOCKED="", VSTATE="")]
    failures += [{key: name} for name in parts + ["./Image"] for key in ("BAD", "UNREADABLE")]
    temp = ROOT / "work-audit"
    if temp.resolve() != temp:
        raise ValueError("redirected test directory")
    temp.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=temp) as directory:
        root = Path(directory)
        (root / "mock").mkdir()
        (root / "tools").mkdir()
        (root / "tools/ak3-core.sh").write_text(STUB)
        for part in parts:
            (root / part).touch()

        def run(env, expected=(1, "rejected")):
            p = subprocess.run(["/bin/sh", "-c", script], cwd=root, env=base | env,
                               text=True, capture_output=True, timeout=5)
            if (p.returncode, p.stdout.strip()) != expected or p.stderr:
                raise ValueError(f"unexpected simulation result for {env}: {p}")

        run({}, (0, "simulated"))
        if expected != R3:
            run(dict(LOCKED="", VSTATE=""), (0, "simulated"))
        for case in failures:
            run(case)
        for part in parts:
            (root / part).unlink()
            run({})
            (root / part).touch()
        run({"FAIL": "write"}, (1, "simulated\nrejected"))
    print(f"Passed {len(failures) + len(parts)} pre-write rejections, "
          "one simulated success and one simulated write failure. No device access.")


if __name__ == "__main__":
    digest = R3
    if sys.argv[2:] == ["--recore"]:
        import json
        from package_recore import STATE
        digest = json.loads((ROOT / "PROGRESS.json").read_bytes())[STATE]["ak3_sha256"]
    simulate(Path(sys.argv[1]), digest)
