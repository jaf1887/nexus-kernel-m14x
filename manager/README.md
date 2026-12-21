# Nexus Manager 35307

Experimental Android resource fork of BakaSU v4.2.0-rc3, based on the phone
Manager-release artifact from [run 48304846502](https://github.com/Baka-SU/BakaSU/actions/runs/48304846502).
The package is still `com.resukisu.resukisu`. The independent Nexus signing
certificate means an upstream installation cannot accept this APK as an
in-place update. Keep your existing manager if it controls your kernel.
Installing the APK alone cannot fix OTG, change the kernel or grant access.

## Corresponding source

BakaSU contributors provide the [full source at dca70aef](https://github.com/Baka-SU/BakaSU/tree/dca70aefe5dc9e3abc09f2998ac643ffc83fd60f)
and the [exact build workflow](https://github.com/Baka-SU/BakaSU/blob/dca70aefe5dc9e3abc09f2998ac643ffc83fd60f/.github/workflows/build-manager.yml).
[Download that revision](https://github.com/Baka-SU/BakaSU/archive/dca70aefe5dc9e3abc09f2998ac643ffc83fd60f.tar.gz).
Use the same submodule revisions and build steps as the linked workflow for
the underlying app, native components and assets. The Nexus changes are
in this directory under [GPL version 3](LICENSE). They were made by the
Nexus project on 2026-12-21. The kernel repo's separate license does not
apply to these manager changes.

The fork replaces the launcher label, four background variants and three
launcher vectors. The replacement N design is independent of the
[reserved artwork](https://github.com/Baka-SU/BakaSU/blob/dca70aefe5dc9e3abc09f2998ac643ffc83fd60f/ASSETS_LICENSE.md).
The original launcher foreground and documentation logos are excluded
from these resources. Internal BakaSU references and credits remain.

## Rebuild and compare

Use Python 3.11, Java and [Apktool 2.11.1](https://github.com/iBotPeaches/Apktool/releases/tag/v2.11.1).
The input artifact ZIP has SHA-256
`a78e57e5af4142d74c3be44588a9b18b06b9255ffbce2ba66fcc0d14d292e3e8`.
The per-ABI APK hashes are in [inputs.json](inputs.json).
Run from the checkout root with an empty output directory.

~~~sh
python3 -B manager/rebrand.py BakaSU_v4.2.0-rc3_35307-arm64-v8a-release.apk \
  apktool_2.11.1.jar work-audit/rebuild \
  --compare NexusManager-35307-NexusV2-arm64-v8a.apk
~~~

For another ABI change both filenames. Omit `--compare` to generate just
the unsigned APK. The script fails on different input resources, changed
DEX files, native libraries, assets or different packaged file contents.
It compares decompressed entries, so ZIP offsets and signatures may differ.
For a source checkout without the original release binaries, use the same
three vectors in `manager/app/src/main/res/drawable`, set the Gradle property
`KSU_NAME` to `Nexus Manager`, and set `ic_launcher_background` in all four
resource sets to `#ff0a1630` before running upstream's build workflow.
A new upstream build will have different hashes.

## Signing and compatibility

The release uses zip alignment and a single Android APK v2 signer. To sign
an independent build use the Android SDK with your own development key.

~~~sh
zipalign -f 4 unsigned.apk aligned.apk
apksigner sign --ks YOUR_KEYSTORE --v1-signing-enabled false \
  --v2-signing-enabled true --v3-signing-enabled false \
  --v4-signing-enabled false --out local.apk aligned.apk
apksigner verify --verbose --print-certs local.apk
~~~

A different certificate cannot authenticate to the pinned Nexus kernel.
The distributed APKs were checked against the signer configured in
[Build 20](https://github.com/jaf1887/nexus-kernel-m14x/actions/runs/50816795111).
The only blocks observed were APK v2 and verity padding. A static match
does not prove runtime authentication. No kernel is included. Build 20
has no approved flash package. This release does not support r3, upstream
BakaSU or Project 24 manager authentication. No warranty.
