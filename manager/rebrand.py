# SPDX-License-Identifier: GPL-3.0-only
"""Rebuild Nexus Manager resources from the exact upstream release APK."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
INPUTS = json.loads((HERE / "inputs.json").read_bytes())
APKTOOL = "56d59c524fc764263ba8d345754d8daf55b1887818b15cd3b594f555d249e2db"


def overlay(res):
    changes = {
        "values/strings.xml": ("string", "app_name", "BakaSU", "Nexus Manager"),
    }
    for suffix, value in [("", "#ffdff2fe"), ("-night", "#ff024a70"),
                          ("-v31", "@android:color/system_accent1_100"),
                          ("-night-v31", "@android:color/system_neutral1_800")]:
        changes[f"values{suffix}/colors.xml"] = (
            "color", "ic_launcher_background", value, "#ff0a1630")
    for path, (kind, name, before, after) in changes.items():
        file = res / path
        old = f'<{kind} name="{name}">{before}</{kind}>'.encode()
        data = file.read_bytes()
        if data.count(old) != 1:
            raise ValueError("unexpected original resource " + path)
        file.write_bytes(data.replace(old, old.replace(before.encode(), after.encode())))
    for name in ("foreground", "foreground_alt", "monochrome_alt"):
        icon = "ic_launcher_" + name + ".xml"
        (res / "drawable" / icon).write_bytes((HERE / "resources" / icon).read_bytes())


def contents(path):
    with ZipFile(path) as z:
        if len(set(z.namelist())) != len(z.namelist()):
            raise ValueError("duplicate archive entry")
        return {i.filename: sha256(z.read(i)).digest() for i in z.infolist() if not i.is_dir()}


def rebuild(apk, tool, directory, compare=None):
    if sha256(tool.read_bytes()).hexdigest() != APKTOOL:
        raise ValueError("expected Apktool 2.11.1")
    actual = sha256(apk.read_bytes()).hexdigest()
    abi = next((a for a, digest in INPUTS.items()
                if digest == actual), None)
    if not abi:
        raise ValueError("expected run 48304846502 release APK")
    root = directory.resolve() / abi
    root.mkdir(parents=True, exist_ok=False)
    decoded, out = root / "decoded", root / "unsigned.apk"
    java = ["java", "-XX:-UsePerfData", "-Duser.home=" + str(root),
            "-Djava.io.tmpdir=" + str(root), "-jar", tool.resolve()]
    framework = ["-p", root / "framework"]
    subprocess.run(java + ["d", "-s", *framework, "-o", decoded, apk.resolve()], check=True)
    overlay(decoded / "res")
    subprocess.run(java + ["b", *framework, "-o", out, decoded], check=True)
    before, after = contents(apk), contents(out)
    def payload(entries):
        return {k: v for k, v in entries.items() if k.startswith(("assets/", "lib/"))
                or k.endswith(".dex")}
    if not payload(before) or payload(before) != payload(after):
        raise ValueError("executable or asset change")
    if compare and after != contents(compare):
        raise ValueError("signed APK payload differs from rebuild")
    print(abi, len(after), "packaged files checked", out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("apk", "apktool", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    rebuild(args.apk, args.apktool, args.output, args.compare)
