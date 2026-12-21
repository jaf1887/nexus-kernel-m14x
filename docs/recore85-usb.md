# Build 19 is incompatible with the checked ReCore 8.5 installation

**Do not flash the Build 19 ZIP.** The backup matches its Kernel Flasher
manifest. The ZIP requires zero-filled tails after the ReCore boot,
vendor_boot and dtbo payloads. All three full partitions instead match
the ReCore payloads followed by the remaining stock DZI1 bytes. Only
init_boot matches the package's full partition requirement.

The Android Verified Boot footers in boot and vendor_boot point to locations
without valid vbmeta headers. The dtbo content digest and top-level vbmeta
signature fail verification. The top-level vbmeta matches the ReCore reference.
These results concern the existing layout. They are independent of whether
the backup was copied correctly. Restoration has not been tested.

Keep the backup private and unmodified. Do not trim partition images,
replace the installer's expected hashes or disable verification. A new
candidate requires a verified boot layout and recovery plan.

## Kernel Flasher backup comparison

Use the Linux audit with the original private Kernel Flasher directory,
stock DZI1 partition files, and the input booster from the backed-up
vendor_dlkm filesystem. The tool checks the four complete partition files
against the backup manifest and the expected stock and ReCore components.
It does not generate installation hashes, modify images or authorize flashing.

~~~sh
python3 -B scripts/audit_recore18.py "$REFERENCE" "$BUILD19_ZIP" --nexus \
  --backup-layout "$KF_DIRECTORY" "$DZI1_DIRECTORY" --dzi1-booster "$BOOSTER"
~~~

All 298 driver import sets resolve using the original providers, including
the exact input booster recovered from the backup. This does not test runtime
behavior. The vendor_boot USB host driver matches the version preceding
[ReCore’s OTG fix](https://github.com/Abhinav-Sharmaaaa/ReCoreUI-Revamp/blob/222079cd19ef9878b4bb1dc030852c5fc9c62069/platform/m14x/kernel.sh).
Avoid USB host accessories until a compatible vendor image with that fix is
verified. Build 19 is kernel-only and does not replace that driver.

# ReCore 8.5 USB comparison

**Do not flash r3 on this ROM.** The DZI1 bootloader alone cannot establish stock partition identity.

Connect one authorized USB device. Use the original ReCore 8.5 boot image and the unmodified Build 15 artifact archive.

```sh
python -B scripts/check_recore85.py /path/to/boot.img /path/to/build15.zip
python -B scripts/check_recore85.py /path/to/boot.img /path/to/build18.zip --build 18
```

Exit 1 indicates incomplete evidence or a mismatch. Exit 2 means the comparison ran and flashing remains blocked. No exit code authorizes installation. The script reads selected properties, kernel release, SELinux mode, configuration, loaded module names and dependency relationships in memory. It writes nothing to the phone and emits only summary fields. Keep local reports private.

## Experimental builds

Use the manual experimental workflow with `recore85-lz4` or `recore85-zstd`.
Both start from the verified Build 15 settings and combine MGLRU, power-efficient
workqueues, scheduler and Samsung diagnostics
patches, legacy block autoload and the reference USB and AP settings. Each
uses one zram default. Existing vendor modules retain their compiled settings.

Build 17 combined storage writeback throttling and 300 Hz with the above
changes. It failed Build 7 comparison on 2,716 kernel exports and 215 module
contracts. All 169 device trees matched. Keep Storage and Turbo isolated.
This comparison cannot attribute drift to a single option.

The archived lightweight BakaSU v4.2.0-rc3 tag points to 239e1e88. The manager
run used its descendant dca70aef (35307). The build restores the tag locally
from the archived mapping and checks ancestry, commit count and embedded
identity. The older r3 Image has the v4.1.0 fallback string. Neither profile
changes manager signature enforcement or the stock installer.

The Build 18 option verifies the pinned archive, revision, profile and image
before reading the device. It compares the artifact and Build 7 dependency
graphs with /proc/modules, reversing the holder list into consumer-to-provider
edges. The kernel marker [permanent] describes unload behavior. It does
not identify a provider. A match cannot resolve the four USB symbol import
differences or prove the installed binaries are identical.

## Interpreting differences

The reference boot kernel is 5.15.189-android13-8. The 5.15.180 version in vendor module metadata describes a different build. Matching module names cannot verify the loaded objects or their symbol versions.

In Samsung source 906601a25962, drivers/net/wireless/scsc/netif.c selects the AP interface name. The USB notification Makefile links dock_notify and usb_notify into usb_notify_layer and builds usb_notifier separately. Both configurations select these three drivers as modules. Replacing the kernel alone does not replace those module binaries. Preserve swlan0 and lockscreen USB restrictions when evaluating replacement modules.

Build 15 also lacks BLOCK_LEGACY_AUTOLOAD from the reference. Review that built-in change separately. Keep Samsung security features, SELinux, encryption and thermal controls intact. Do not relax stock installer checks.

Before considering a separate port package, establish the installed boot, init_boot, vendor_boot and dtbo contents from trusted backups, verify driver compatibility, encryption and bootloader status, and resolve manager signing compatibility. Physical boot and functional tests remain necessary.

## Validate a completed experimental run

Confirm the job succeeded. Use the full head SHA and experimental artifact
digest from that same GitHub Actions run. The reference directory must contain
the pinned ReCore boot, vendor_boot and dtbo images.

```sh
python3 -B scripts/recore85_trial.py "$REFERENCE" "$ARCHIVE" --candidate recore85-lz4 "$HEAD_SHA" "$DIGEST"
```

The trial checks the archive and Build 7 contracts before reconstructing the
boot v4 layout under `work-audit/recore85-check`. Each candidate has a
digest-specific name. Keep the result private. This does not check AVB,
the installed partitions or runtime compatibility. Do not flash it.

## Build 18 diagnostic

[Build 18](https://github.com/jaf1887/nexus-kernel-m14x/actions/runs/50707896509)
compiled with BakaSU v4.2.0-rc3-dca70aef. The strict module check failed.
All 7,946 built-in exports and 169 device trees matched Build 7. Compared
with Build 15, usb_notify_layer gains device_attach and schedule. usb_notifier
and pdic_sm5714 drop is_blocked while usb_typec_manager gains it. Shared
import CRCs did not change in those four modules. Keep the lockscreen
restriction enabled. Do not ship the rebuilt drivers.

Run the following diagnostic under Linux with Python 3.10+, lz4 and kmod.
It only accepts the pinned failed artifact and ReCore reference images.
It does not write an image, load modules or authorize a release.

```sh
python3 -B scripts/audit_recore18.py "$REFERENCE" "$BUILD18_ZIP"
```

The 297 original vendor_boot drivers resolve 13,592 kernel imports and
1,938 inter-driver imports against the candidate Image and original providers.
Mixing in rebuilt providers breaks sec_vibrator_register and
sec_vibrator_unregister for dc_vibrator. The in-memory boot layout occupies
38,592,512 bytes. By default the test excludes separately supplied vendor_dlkm modules.
Add `--dzi1-booster /path/to/input_booster_lkm.ko` to check the pinned DZI1
reference module with the original ReCore providers. This adds 46 kernel
imports and four driver imports. All 13,638 kernel and 1,942 driver imports
resolve in this combination. The installed late module is unverified.

Neither comparison establishes installed partition identity, AVB acceptance, encryption,
manager authentication, runtime behavior or performance. Keep the original
firmware intact. No rollback is required for these host-only checks.

## Verify the Build 18 manager pairing

Use a trusted Android SDK apksigner JAR. Set the temporary directory to a
private project directory. The check takes a digest-pinned artifact and
the five APKs in release naming format.

~~~sh
python3 -B scripts/check_manager18.py "$BUILD18_ZIP" "$APK_DIR" "$APKSIGNER_JAR"
~~~

The published Nexus Manager APKs all pass Android v2 verification, but
all five fail two independent checks. They share a signer outside the
Build 18 trust configuration, and Android verifies an additional v3 signature
in every variant. The pinned [BakaSU verifier](https://github.com/Baka-SU/BakaSU/blob/dca70aefe5dc9e3abc09f2998ac643ffc83fd60f/kernel/manager/apk_sign.c#L318-L351)
accepts a single v2 block and optional verity padding. Enabling additional
trusted signers alone would leave the v3 incompatibility unresolved.

The SDK output reports verified schemes and cannot rule out arbitrary extra
APK blocks. The five upstream APKs pass as controls
with the filename prefix option set to the original distribution names.
The check reads the certificate size and SHA-256 against the pinned source
and checks the embedded digest and single-manager configuration. It cannot
verify a different kernel or authorize release. Keep signature enforcement
enabled. Do not pair the published Nexus APKs with Build 18.

## Check a recovery backup before using it for rollback

Keep the original backup private and intact. Run the following on a local
directory or a ZIP with the raw files at its root.

~~~sh
python3 -B scripts/check_dzi1_firmware.py "$BACKUP"
~~~

Look for boot, init_boot, vendor_boot and dtbo. The checker recognizes
`.img` and single raw TWRP `.emmc.win` files. Split archives, compressed
backups and encrypted recovery containers need separate verification.
Duplicate aliases are rejected. A ReCore prefix means only the beginning
matches the ROM payload. Even a zero tail leaves the stock installer blocked.
The check never pads, trims or writes a partition. It cannot establish which
device produced the backup. Exit 0 only means all four full hashes match
the stock DZI1 reference. It never authorizes a flash.

## Nexus single-signer experiment

The manual recore85-lz4-nexus profile retains Build 18 settings. It pins
the Nexus public signing certificate in the fork and preserves BakaSU
signature enforcement, with multi-manager support and debug disabled.
Only the certificate constants differ from the pinned BakaSU source.
The upstream version formatter records this change with a dirty suffix.
No private signing material belongs in the repository or workflow.

The unmodified Build 7 comparison is saved as build7-delta.json. The
separate profile requires all Build 7 kernel exports, trees, dependencies,
module names and vermagic, with the four precise USB import sets from
Build 18 for lockscreen restrictions. Other profiles still require the
original Build 7 contracts. This is a reproducibility check for the rebuilt
drivers. They are excluded from any kernel-only package. Mixing replacement
modules with vendor drivers remains unsupported. A passing compile cannot
establish compatibility with the installed boot chain or Kernel Flasher.

## Kernel Flasher candidate

The separate ReCore ZIP uses the pinned r3 AnyKernel3 runtime and retains
its license. The kernel Image and installer are the only replacement files.
The package contains no APK, vendor module, partition dump or signing key.
Do not extract the ZIP or select a raw boot image in Kernel Flasher.

The host packaging tool accepts only the reviewed successful Nexus build.
Its target is a full-length boot, vendor_boot and dtbo matching the pinned
ReCore payloads with zero tails, plus the exact DZI1 init_boot. These are
candidate assumptions until all four backups match. A different tail,
patched vendor_boot or a different init_boot blocks installation. Keep the
backup even if it differs. Never trim it to match the candidate.

After manually entering existing TWRP on the M14x, the Windows helper
\`python -B scripts/backup_twrp.py\` reads four partitions over USB and verifies
the copies under work-audit/twrp-private. It does not restart adbd, request
root or mount, modify or flash any partition. The helper requires TWRP to
already provide privileged read access and identify the device and firmware.

The Android-side installer requires the exact model, device, bootloader,
ReCore codename, One UI version and orange Android Verified Boot state.
It rejects contradictory lock properties. The r3 stock installer is unchanged.
Kernel Flasher requires working root authorization before installation.
An installed app or an unlocked bootloader alone does not provide that access.
Do not flash before reviewing the backup comparison and rollback procedure.

## ReCore M14x test 10 comparison

[Upstream build](https://github.com/Abhinav-Sharmaaaa/ReCoreUI-Revamp/actions/runs/49290562040)
and [maintainer test files](https://huggingface.co/datasets/Abhinav2654/RecoreUI-Revamp/tree/main/tests/m14x).

Four entries were read from the test ZIP. The full ROM was not downloaded or
verified. Its boot, dtbo and vbmeta images match the original reference.
Android Verified Boot signature verification still fails for vbmeta.
A signed ZIP does not establish a signed boot chain.

The vendor_boot image differs. Across 297 vendor modules only xhci-exynos.ko
changed. The new driver contains the upstream USB host fix. Versioned imports,
dependencies, vermagic and exported symbol providers match the old set.
No hardware test was performed. Do not flash test 10 or mix its partitions
with Build 19 based on these checks.

Append `--compare-test10 /path/to/test10/vendor_boot.img` to the Linux
backup comparison command to reproduce the driver assessment. This option
never changes the images accepted by the installer.

## Build 19 repacker control test

The ARM magiskboot executable from the digest-pinned Build 19 package ran
under QEMU on private file copies with no network or device access. The
unpack and repack steps used the original kernel without modification.
No installer or block partition operations ran.

| Input | Original AVB result | Repacked AVB result |
| --- | --- | --- |
| ReCore backup | Invalid metadata | Footer absent |
| DZI1 stock | Passed | Content digest mismatch |

Both outputs were 64 MiB. ReCore's final 64 bytes became zero while all
preceding bytes matched. The stock control retained a footer but changed
the signed contents. A package accepting the backup's input hash alone
would leave this problem unresolved.

To compare an existing no-change repack offline, supply two distinct files
and a trusted AOSP avbtool Python script.

~~~sh
python3 -B scripts/check_boot_roundtrip.py "$ORIGINAL" "$REPACKED" "$AVBTOOL"
~~~

The checker isolates each file under its canonical partition filename.
Otherwise a boot descriptor can cause verification of a neighboring boot.img
instead of the candidate. The verification uses the embedded public key.
It cannot establish device trust, authorize flashing or validate a different
kernel. Exit 2 means at least one comparison failed.

### Upstream repacker comparison

The Build 19 update-binary, ak3-core.sh and magiskboot files exactly match
[AnyKernel3 master at 41f04bd](https://github.com/osm0sis/AnyKernel3/tree/41f04bdb4ee30a44e429c2c1131d5e8bb32b15f1).
The [ARM64 tool at cc7d2ce](https://github.com/osm0sis/AnyKernel3/tree/cc7d2cee9b1b4298f6ab8666eb4486dea342748c)
was tested under QEMU AArch64 using the same isolated no-change procedure.
For each of the two inputs, both repackers produced byte-identical outputs.
The ARM64 stock output failed content verification and the ReCore output
lost its footer. Switching architectures therefore does not resolve either
failure. Keep the original private backups and the packaging block.

### OTG reboot mitigation for recore85-lz4-nexus

The [ReCore workaround](https://github.com/Abhinav-Sharmaaaa/ReCoreUI-Revamp/blob/222079cd19ef9878b4bb1dc030852c5fc9c62069/tools/patch_xhci_exynos.py)
skips both fast-enumeration writes. The Nexus patch removes the corresponding
source block in xhci_exynos_probe. An unbound hub interface or missing first
port can no longer cause a dereference there. Both host controllers retain
normal enumeration, which can add connection latency. Wakeup and PHY handling
are unchanged. The recipe checks the original and patched Git blob IDs.

The installed driver lives in vendor_boot. A kernel-only ZIP leaves it unchanged.
Before release, verify the rebuilt module's ABI, dependencies, image integrity
and rollback path. Test cold boot, repeated OTG attach/detach with a USB drive
and USB audio, suspend/resume, charging and USB device mode on the M146B.
Build 19 remains blocked and these hardware tests are pending.
