# Nexus Kernel DZI1 source trial

**Experimental, do not flash.** The device target is the Exynos 1330 Galaxy M14 5G
SM-M146B, codename m14x, with M146BXXSFDZI1 firmware. The release configuration
is independent of Run130. It does not use the Run130 SUSFS, DroidSpaces, BBG,
or optimization patches. The Run130 workflow choices retain their existing
features and baseline source pin.

## Inputs

* [DZI1 r2 recipe and installer](https://github.com/jaf1887/ReCoreUI-Nexus-M14-5G/tree/88b5cbae832b7299eaeea0724c3ba602a0864560)
  and [reviewed development ZIP](https://github.com/jaf1887/ReCoreUI-Nexus-M14-5G/releases/tag/nexus-manager-35307-m14x-dzi1-r2).
  ZIP SHA-256 `1675bd5e4311b6bfbba7937f951a79178632b400457b5582e3e5865095b521a3`.
  Its embedded configuration SHA-256 is
  `492624394d6be7a05fd3b8eaf9798e069d9b21d476386522d24e620c3b3e1965`.
  The old Image identifies 239e1e88@ReSukiSU. It cannot satisfy the new identity check.
* [Samsung kernel tree](https://github.com/devhunter1/android_kernel_samsung_s5e8535/tree/906601a25962356b037817ed5deaa483b44b9233)
  and [BakaSU tree](https://github.com/Baka-SU/BakaSU/tree/dca70aefe5dc9e3abc09f2998ac643ffc83fd60f)
  from [manager run 48304846502](https://github.com/Baka-SU/BakaSU/actions/runs/48304846502).
  The run's Manager-release archive contains five v4.2.0-rc3 build 35307 APKs.
  The upstream tag was unavailable during review. Kbuild can report a v4.1.0
  fallback. Check the embedded commit and project name before interpreting it.
* The five independent Nexus Manager builds matched their published hashes.
  Their DEX files, native libraries, assets and decoded manifest elements and
  attributes matched the corresponding original builds. They use a separate
  signing key. **That signer fails the r3 manager certificate requirement.** No signer check is
  removed or bypassed. Keep an existing working manager and recovery route.
* [AnyKernel3](https://github.com/osm0sis/AnyKernel3/tree/41f04bdb4ee30a44e429c2c1131d5e8bb32b15f1)
  by osm0sis and contributors. Preserve the included LICENSE, upstream
  copyrights and source obligations. See [licensing](LICENSING.md).

## Manager pairing result

**Failed for all five Nexus Manager 35307 APKs.** Do not replace a working
manager with these rebranded APKs. They are branding test artifacts only.

The Android SDK apksigner verifier (33.0.2) verified APK Signature Scheme v2
on the five original Manager-release APKs and the five published Nexus APKs.
All five original signer certificate SHA-256 values matched the BakaSU
certificate specified in the pinned [manager key definitions](https://github.com/Baka-SU/BakaSU/blob/dca70aefe5dc9e3abc09f2998ac643ffc83fd60f/kernel/manager/manager_sign.h).
None of the five independent signers matched. The r3 Image contains the
upstream digest and none of the independent signer digests. The Build #15
configuration excludes multi-manager support, leaving one built-in signer
in the pinned [verification code](https://github.com/Baka-SU/BakaSU/blob/dca70aefe5dc9e3abc09f2998ac643ffc83fd60f/kernel/manager/apk_sign.c).

For future candidates, run `apksigner verify --verbose --print-certs FILE.apk`
on each original and release variant. Require valid Android signatures and
a certificate digest recognized by that exact kernel build. Stop pairing
on a mismatch. Do not share private signing keys or relax verification.
A valid signer is necessary but does not establish runtime authentication.
The original signed apps are upstream BakaSU builds, not branded Nexus APKs.

## Validation

Use the manual experimental workflow on the experimental branch and select
`dzi1-35307`. It checks the Samsung source and integration diff, then resolves
m14x_defconfig. The fingerprint in [dzi1.py](../scripts/dzi1.py) includes every
effective r2 option except four compiler identification/version fields.
The runner uses Ubuntu Clang 18 while the r2 build used Clang 23. A passing
configuration comparison does not prove binary equivalence. A targeted
object compile precedes the full Image, modules and device-tree build.

The r2 Image had the same 7,946 built-in CRCs as Build #7. The trial compares
all those CRCs against the linked Image and Module.symvers. It also compares
the 298 Build #7 module contracts and 169 device-tree files. Historical DZI1
checks used 297 stock modules. These inventories have different purposes.
Revalidate stock driver loading on the exact target before any release decision.

Use `python3 -B scripts/verify_artifact.py ARTIFACT_ZIP SHA256` with the
original GitHub archive digest. A successful run and an independent offline
check are both required for a candidate record in PROGRESS.json. For that
record only, `python3 -B scripts/package_dzi1.py R2_ZIP ARTIFACT_ZIP NEW_FOLDER`
produces a local development package with checksums. Do not commit archives
or private data. No tool in this workflow installs to a phone.

The installer retains the r2 checks for exact model, device, bootloader,
unlocked state and stock boot, vendor_boot, init_boot and dtbo hashes.
Any change to those partitions can stop installation. Never bypass a failed
check. A ZIP passing offline checks can still cause data loss or boot failure.
No physical boot, Kernel Flasher installation, manager authentication, charging,
radio, thermal or recovery result follows from host tests. Follow the
[hardware validation and rollback protocol](HARDWARE-TESTS.md).

## Build #15

[Build #14](https://github.com/jaf1887/nexus-kernel-m14x/actions/runs/50683895815)
stopped at a missing generated SELinux header before the full compilation.
[Build #15](https://github.com/jaf1887/nexus-kernel-m14x/actions/runs/50684418713)
generated the headers through the SELinux object dependency, then passed
the targeted compile and full build. The runner reported BakaSU 35307,
`v4.1.0-dca70aef@BakaSU`. The commit matches the source from the rc3
manager run. No replacement tag or version string was injected.

The downloaded artifact matched the GitHub SHA-256. The linked Image
matched Module.symvers and the Build #7 comparison returned no differences.
Two local assemblies were byte-identical. Compared with r2, only the Image,
installer label and expected Image digest changed. The r3 installer retains
the original device and partition checks. No hardware acceptance is claimed.

| File | SHA-256 |
|---|---|
| Raw Actions artifact | `5dbc28a4650ed8458e7609324d2c40131bf55676a934c82ccbd63b9793594dbe` |
| Image | `fb0eaa96c19fd9b4cf76faccb4d1d532db6a5398fef37cbb5e318a84f294ca44` |
| Development ZIP | `0a521de9b4e310e9f0129206ffe5c54df7c611c9ed8d1f29d7c85e3893e361e6` |

## Published development assets

The [public r3 prerelease](https://github.com/jaf1887/nexus-kernel-m14x/releases/tag/m14x-dzi1-bakasu-35307-r3-dev)
provides the development ZIP, five Nexus Manager variants and a checksum
manifest. All seven anonymous downloads matched the local files. No handset
was connected for physical acceptance. **Do not flash.**

On 20 December 2026 the [Project-24 Run132 release](https://github.com/MrPankaj24/Project-24/releases/tag/P24-m14x-BakaSU-Run132)
reported the same Linux 5.15.211 base. Its m14x BakaSU ZIP digest matched
GitHub metadata. The Image had module_layout 0xb2f05a4c versus the DZI1
reference 0x0222dd63, 5,407 different shared CRCs and four missing reference
exports. The installer lacked do.devicecheck=1. Do not substitute this Image
or its modules on DZI1. The r3 Image matched all 7,946 reference CRCs.
Upstream changes require review before adoption.

## Direct r3 stock check

The exact published ZIP was compared with Build #15 and a private DZI1
firmware extraction. Stock boot, init_boot, vendor_boot and dtbo digests
match the installer. All 297 stock drivers were inspected. Each of 13,633
kernel imports matched both the stock kernel and the r3 Image. All 1,942
driver-to-driver imports resolved to a declared provider with a matching
CRC among 2,389 driver exports. No stock module was loaded.

The stock modules report 5.15.197 while r3 reports 5.15.211. The pinned
[Samsung loader](https://github.com/devhunter1/android_kernel_samsung_s5e8535/blob/906601a25962356b037817ed5deaa483b44b9233/kernel/module.c)
uses the vermagic suffix when version records are present. Every tested
module had those records and the same suffix. This checks versioned
symbols only. It cannot establish driver behavior, signing enforcement,
load order, firmware compatibility or safe physical boot.

Run on Linux with kmod and the original Build #15 archive. STOCK must
contain boot-f/{boot,init_boot,vendor_boot,dtbo}.img,
stock-f-modules/lib/modules and m14-tree/vendor_dlkm/lib/modules.

```sh
python3 -B scripts/audit_dzi1_stock.py "$STOCK" "$R3_ZIP" "$BUILD15_ZIP"
python3 -B scripts/test_dzi1_installer.py "$R3_ZIP"
```

The installer harness accepts only the pinned release. It replaces block
paths with regular files, simulates properties and digest checks and stubs
all recovery operations. It passed 20 pre-write rejection cases, a simulated
success and a simulated write error. No actual recovery environment,
partition writes, kernel startup or manager pairing were tested.

## Firmware files and the ReCore-Revamp 8.5 port

**The DZI1 r3 package is incompatible with the ReCore-Revamp 8.5 SM-M146B
signed reference.** The port's boot, vendor_boot and dtbo contents differ
even after trimming trailing zero bytes. The reference set did not include
init_boot. All three available image hashes matched the reference metadata
from [the earlier port-specific trial](https://github.com/jaf1887/nexus-kernel-m14x/releases/tag/m14x-bakasu-35308-recore85-test1).

The port's vendor ramdisk lists 297 startup drivers. The original kernel
control and the r3 Image both matched 13,592 kernel imports and 1,938
driver imports, with zero unresolved references. This cannot establish
partition compatibility. Do not substitute the r3 ZIP or bypass its checks.

To compare a local directory or a ZIP containing top-level partition files,
run `python3 -B scripts/check_dzi1_firmware.py FIRMWARE`. The tool reads
only boot.img, vendor_boot.img, init_boot.img and dtbo.img. It never extracts
members or accesses the phone. Exit 0 means all four files match the exact
stock partition sizes and digests. Exit 2 indicates a mismatch or invalid
input. Exit 3 means incomplete evidence without a known mismatch. Compressed
Odin members, sparse images and nested folders are not decoded. A file
match cannot prove the same bytes are installed on a phone.

## Separate ReCore 8.5 layout trial

The reported target is ReCore-Revamp 8.5 with M146BXXSFDZI1. A bootloader
version cannot identify the contents of the installed partitions. The
stock r3 installer remains incompatible with the reviewed 8.5 reference.

The local-only trial uses the three pinned 8.5 reference files and the
original Build #15 archive. It rejects an embedded ramdisk, boot signature,
unknown header, extra payload or unexpected digest. The original v4 header
is preserved apart from the four-byte kernel length. No device partitions,
verification settings, signed files or keys are modified.
Run `python3 -B scripts/recore85_trial.py REFERENCE_DIRECTORY BUILD15_ZIP`
to reproduce the layout test under the ignored work-audit directory.

The trial was 38,592,512 bytes. AOSP unpack_bootimg.py recovered the exact
38,586,880-byte Build #15 Image and an empty ramdisk. The trial SHA-256 was
`9d442473c4d7a7f9227d3c268beebca81a2b8e14b29a148594bb09642907ecc3`.
This is an offline layout test. It does not establish AVB acceptance,
init_boot compatibility, Kernel Flasher support, signing compatibility
or physical boot. **Do not flash this test output.**
