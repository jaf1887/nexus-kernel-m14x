# M14 5G OTG recovery and validation plan

**Do not flash Build 19 or the raw Build 20 files.** This check applies only to
the reviewed SM-M146B ReCore 8.5 installation on M146BXXSFDZI1. Avoid USB host
accessories until the repair has passed device tests. A manager update cannot
replace the USB host driver.

## Repeat the offline check

Use Linux with Python 3, lz4 and kmod. Run from the project root with the
private Kernel Flasher backup, [Build 20 artifact](https://github.com/jaf1887/nexus-kernel-m14x/actions/runs/50816795111)
and original input booster. Keep these files private.

~~~sh
python3 -B scripts/check_otg20.py work-audit/kf-backup-private \
  work-audit/build20.zip work-audit/kf-dlkm/vendor/lib/modules/input_booster_lkm.ko
~~~

Exit 2 means the comparison finished and installation remains blocked.
An exception means the evidence check failed. The script never loads a module,
creates a partition image or connects to a phone.

All eight backup files matched their manifest. The model retains 296 vendor
drivers and the input booster, substituting only xhci_exynos from Build 20.
All 13,638 kernel references and 1,942 driver references resolve by version.
The two vibrator conflicts from mixing full module sets are absent in this
model. This comparison cannot check runtime behavior, internal structure
layouts, signature trust or load policy.

## Before device testing

1. Keep the original backup unchanged and a separately verified private copy
   off the phone. Confirm the recovery environment can access the backup
   and supports the exact partition layout. The eight images do not cover
   personal data. Back that up separately. Restore has not been tested.
2. Obtain a matching m14x release from the ROM maintainer with a trusted USB
   driver and verifiable boot chain. Request the exact firmware and ROM build,
   full partition sizes, checksums, signing provenance and recovery procedure.
   Do not substitute a14x, a partial vendor image or a loose driver.
3. Verify the complete signed images, partition descriptors and rollback
   compatibility before any test. Both reviewed boot headers fail the AVB
   structural check and the raw Build 20 module lacks a signature marker.
   Preserve SELinux, encryption, USB lockscreen policy and all installer checks.
4. Require a separate device test decision. Verify cold boot, charging,
   ordinary USB data, locked-screen behavior and suspend first. Then test a
   low-power USB mouse, read-only storage and USB audio one at a time across
   repeated connect, sleep and disconnect cycles. Stop on a reset, heat,
   charging fault or storage error. Disconnect the accessory and use the
   validated recovery plan. Keep any diagnostic logs private.

See [partition review](recore85-usb.md) and [release gates](RELEASE_CHECKLIST.md).

## After changing kernels

The earlier backup is historical. Its 5.15.189 kernel differs from the running
Project 24 kernel. Create a separate raw all-partition Kernel Flasher backup
without overwriting the original. With one authorized M14 connected, run
`python -B scripts/check_current_backup.py PATH_TO_PRIVATE_COPY` from the checkout.
The check compares kernel release, build version and embedded configuration,
checks all eight file hashes and identifies known vendor payload prefixes.
Exit 2 still blocks installation. Prefix recognition cannot establish partition
identity. The running kernel has CONFIG_MODULE_SIG disabled. Build 20 enables
module signature support without forcing it. Neither observation establishes
boot image trust or permission to load a particular driver.

## Project 24 backup result

All eight raw files matched the new manifest. The boot release and embedded
configuration matched the running Project 24 kernel. Only boot differed
between backups. The full vendor_boot file was identical, and the extracted
xhci-exynos.ko matched the pre-fix ReCore module. A kernel-only installation
leaves this copy untouched.

The current boot partition has no AVB footer. The vendor_boot footer does
not point to a valid header. The previously rejected vbmeta is unchanged.
A missing footer alone does not establish whether a partition is covered
by an external descriptor. The complete boot chain remains unverified.
Keep both backups private. No restore or OTG hardware test was performed.

## Offline driver integration

After checking the current backup, run `python3 -B scripts/stage_otg20.py`
in the D-drive checkout under WSL with lz4 and kmod. The script requires
the exact reviewed vendor payload and Build 20 archive. It creates only
an ignored private DLKM ramdisk fragment. Never give this fragment to
Kernel Flasher, Odin or recovery.

The corrected driver preserves its imports, exports and dependencies.
The new compressed fragment is 15,143,425 bytes, up from 14,956,785.
Reversing the replacement after decompression restores the original
archive byte for byte. A trusted ROM build must account for the changed
fragment size, regenerate the matching signed image set and verify it on
the target. This test provides no signing, install or rollback assurance.

The local DZI1 stock reference passed individual embedded checks for boot,
vendor_boot, init_boot, dtbo and recovery. Full verification stopped at
the prism hashtree. Do not mix those files with the ReCore installation.

## Build 20 signing inputs

Use the [Android 15 r1 boot tools](https://android.googlesource.com/platform/system/tools/mkbootimg/+/refs/tags/android-15.0.0_r1/).
Place mkbootimg.py, unpack_bootimg.py and gki/generate_gki_certificate.py
under work-audit/boot-tools with their relative paths intact. The script
checks the three file hashes. After staging the private fragment and verifying
the current backup, run `python3 -B scripts/assemble_otg20.py` under WSL
from the D-drive checkout. Do not share the output or put it in a flash ZIP.

The AOSP tools reproduced both logical v4 payloads byte for byte before
any replacement. They do not reproduce or authenticate partition tails.
An independent comparison checked every output byte against the expected
component changes, alignment and size fields. A second unpack found changes
only in kernel and vendor_ramdisk01. The DTB, first ramdisk and bootconfig
stayed unchanged. This result applies to AOSP assembly only. The prior
AnyKernel3 round-trip failures still apply.

| Private input | Payload bytes | Maximum with standard AVB hash footer |
| --- | ---: | ---: |
| boot | 38,592,512 | 67,039,232 |
| vendor_boot | 15,941,632 | 33,484,800 |

The maximums use avbtool's size calculator. They do not establish the
device's trust policy. The inputs have no new signatures. Only a signing
authority trusted by the target can provide a matching signed image set.
Before release, verify its complete descriptor chain, rollback compatibility
and trust anchor, and test recovery, boot, USB host mode and manager
authentication on the target. Never append the old partition tails.

## Bootloader evidence

The owner reports an unlocked bootloader. Android reports locked/green.
The running configuration supports bootconfig spoofing. That setting cannot
show whether spoofing is active. Treat all three Android lock properties as
one report, even when they agree. Ordinary ADB access has not established
the physical lock state.

For independent evidence, record only the OEM LOCK and KG STATE lines
from the phone's Samsung Download Mode status screen. Do not change lock
settings or share identifiers. These lines address device policy. They
cannot fix mismatched image digests, establish the current signing chain,
or validate recovery. A confirmed unlock alone does not approve Build 20.

## Offline signing and virtual boot results

The Android 15 r1 [avbtool](https://android.googlesource.com/platform/external/avb/+/refs/tags/android-15.0.0_r1/avbtool.py)
belongs at work-audit/boot-tools/avbtool.py. Run
`python3 -B scripts/verify_otg20_signing.py` in WSL. It signs disposable
copies, checks each partition against the temporary public key, then
verifies both payload hashes together. Both passed. No production key is
used. The temporary fixture covers two images only and is deleted with the
test key. It cannot stand in for the phone's full verified boot chain.

The virtual test uses Ubuntu Jammy QEMU 6.2 TCG and its shared libraries
under work-audit/arm64-smoke, AArch64 GNU binutils and setpriv. Run from
the D-drive checkout under WSL as a user able to drop to nobody. There is
no network, storage device, phone passthrough or persistent guest disk.
Only private local signing inputs and the verified backup are read.

~~~sh
python3 -B scripts/boot_smoke.py --mode minimal
python3 -B scripts/boot_smoke.py --mode android
python3 -B scripts/boot_smoke.py --mode reference
~~~

The minimal guest reached a synthetic PID 1 and printed its marker with
no detected kernel warnings. It runs on a Cortex-A72 model. Samsung init
on that CPU model stopped with SIGILL, so the Android comparisons both
use the QEMU max CPU model. The two diagnostic modes return 2, including
when init starts, because this environment cannot verify a complete boot.

Both Build 20 and the current Project 24 backup reached Android first-stage
init with their respective vendor fragments and the backed-up init_boot
ramdisk. Both printed three module load messages, a BTF mismatch and an
init abort followed by a panic. Build 20 reported an exynos_chipid_v2
module signature warning and no version disagreements before the stop.
The reference emitted 179 symbol-version messages. These counts only cover
early startup. The guest lacks the Samsung hardware and Android storage
layout. The cause of the abort on this virtual board remains unresolved.
Neither run verified xHCI loading, Android completion, OTG or recovery.

## USB dependency test in QEMU

Run `python3 -B scripts/boot_smoke.py --mode usb` with the same tools as the
minimal test. Only the guest PID 1 attempts module loads. The test uses the
staged driver bytes and their declared dependencies. There is no access to
physical USB hardware. Exit 2 indicates a stopped test.

The corrected host driver has 43 transitive dependencies. Five loaded before
sec_debug_extra_info reported a missing extra-info buffer and returned EFAULT.
The [Samsung initializer](https://github.com/devhunter1/android_kernel_samsung_s5e8535/blob/906601a25962356b037817ed5deaa483b44b9233/drivers/samsung/debug/sec_debug_extra_info.c#L1566-L1570)
requires a Samsung-specific buffer. One signature warning appeared before
the stop. No symbol-version disagreement appeared in those early loads.

Applying each of the three backed-up M14 overlays to the staged base DTB
with fdtoverlay produced an enabled /sec_debug node. In every merged tree
its memory-region phandle matched /reserved-memory/sec_debug_next. The
reference phone reported the Samsung module live. QEMU virt lacks this
platform setup. The test did not reach xHCI, explain the separate Android
init abort or establish physical bootability. Keep Samsung diagnostics intact.

## ReCore 8.5 M146B distribution check

The supplied ROM ZIP has SHA-256
`40312936e6d6c72b11845ce1aca3f46307f11d03aae70a5f19face60ef561713`.
All 25 files matched the extracted folder, including super.img. Its Android
whole-file signature verified using the included certificate. That certificate
matches the [public AOSP test certificate](https://android.googlesource.com/platform/build/+/refs/tags/android-15.0.0_r1/target/product/security/testkey.x509.pem).
This does not establish publisher identity or AVB trust. The embedded
vbmeta signature failed AOSP verification.

The ZIP's vendor_boot and dtbo match the current backup payload prefixes.
Its vbmeta matches the full backed-up file. The kernel differs, consistent
with the later Project 24 installation. This distribution contains the old
xHCI driver. Its installer writes super, boot, vendor_boot, vbmeta, dtbo,
optics and prism, so reinstalling it is not an OTG repair. The comparison
does not establish equality of the live super partition.

## Build 20 CSC review (offline only)

Run `python3 -B scripts/check_build20_chain.py PREVIOUS OUTPUT --csc` with
the original development parent directory and the CSC review directory.
The default mode still checks the earlier DTBO and recovery set. CSC mode
also verifies the original optics and prism filesystem bytes, partition
capacities, SHA-256 trees, signatures and rollback slots 13 and 12.
All six images match the development parent. AVB flags remain zero.

**Do not flash.** Full verification stops at the absent bootloader image.
Separate DZI1 stock references for bootloader, harx, keystorage, ldfw and
tzsw disagree with the inherited hashes. These are reference comparisons,
not live firmware measurements. The supplied super layout also conflicts
with the inherited descriptors.

| Partition | Descriptor bytes | Logical capacity in bytes |
| --- | ---: | ---: |
| system | 6125912064 | 5429739520 |
| product | 1211949056 | 834199552 |
| odm | 4194304 | 585728 |
| vendor | 1426362368 | 395378688 |

Keep the firmware unchanged. A consistent signed ROM set, device key trust,
hardware boot, recovery and USB host tests remain outstanding.

## Build 20 read-only hardware check

With a single authorized M14 connected over USB, run
`python3 -B scripts/check_build20_layout.py OUTPUT` under WSL after the
CSC review. OUTPUT contains the seven development images. The check
uses the Windows ADB client when available. Exit 2 means a size conflict or missing direct AVB coverage.
An exit of 0 establishes size compatibility only.

All seven physical file sizes matched. The four logical descriptors
above are byte-identical to the inherited ROM entries. Counting tree and
FEC extents, system exceeds the live mapping by 793,223,168 bytes,
product by 396,959,744, odm by 3,686,400 and vendor by 1,053,593,600.
The payloads alone also exceed capacity. A kernel rebuild cannot correct
these entries. Obtain matching signed ROM metadata before further testing.

The [pinned kernel source](https://github.com/devhunter1/android_kernel_samsung_s5e8535/tree/906601a25962356b037817ed5deaa483b44b9233/android)
has header-only abi_gki_modules_protected and abi_gki_modules_exports
lists. The generator skips the first line of each. Neither source list
names a restricted symbol. Build 20 enables MODULE_SIG_PROTECT with
MODULE_SIG_FORCE unset. Runtime enforcement and acceptance of the
unsigned xHCI driver remain unverified. The controller address matched
the backup device tree. The observed USB role was device, so the host
path and OTG reboot fix have not been tested.

### First-stage logical mounts

The pinned platform ramdisk in vendor_boot requests AVB on odm,
system_dlkm and vendor_dlkm. The development parent has an oversized
odm entry and neither DLKM tree. It has no chain descriptor pointing to
vbmeta_system. The phone exposes that partition but the ADB shell cannot
read it. Its presence alone cannot establish coverage.

All four LP table copies in the supplied super image agreed after checksum
checks. Each of six EROFS filesystems occupies its full logical extent.
None ends with an AVB footer. The two DLKM images match the saved backup
byte for byte. This comparison does not measure live partition contents.
A compatible signed ROM build must provide the missing verification data
and sufficient space for the verified filesystems. Preserve the mount
checks and obtain the complete matching image set from the ROM builder.

### Private ReCore 8.5 logical image repair

The [maintainer release](https://huggingface.co/datasets/Abhinav2654/RecoreUI-Revamp/tree/a4485c29fe9448b03414473dd7b390d0503cd39c/releases/m14x)
matches the supplied ZIP by SHA-256. Its raw super image uses the full
capacity of each EROFS partition. The group still has spare physical space.

A private offline experiment allocated room for SHA-256 trees, two FEC
roots and development signatures in all six partitions. The new logical
sizes total 6,932,135,936 bytes within a group limit of 8,283,750,400.
The raw image remains 8,287,944,704 bytes. The original EROFS data is
unchanged. The four metadata copies contain the same revised extents.

Run `python3 -B scripts/check_build20_super.py ORIGINAL_SUPER REVIEW_DIR`
for the byte comparison. It checks the original digest, LP geometry and
tables, each complete packed extent and all original filesystem bytes.
Under WSL, add `--previous CSC_REVIEW_DIR` for the separate parent and
child metadata checks. These checks complement AOSP avbtool verification
of each child tree. They cannot establish a device root of trust.

**Do not flash.** The layout differs from the installed system. A boot
or kernel-only ZIP cannot install this change. No live partition has
been resized or written. The hardware boot and OTG checks remain open.

The logical-only parent carries over all 17 non-tree descriptors, including
the five incompatible ReCore firmware hashes. The separate offline
DZI1 reference uses the unmodified Samsung descriptors for bootloader,
fld, harx, init_boot, keystorage, ldfw and tzsw. The chain slots follow
the DZI1 parent for dtbo (1), prism (2) and optics (3). Recovery uses
a direct hash. The comparison keeps the ReCore properties, which describe
an older Android build and cannot certify the installed security patch.
Use `--stock DZI1_VBMETA` alongside `--previous` to check these bindings.

The two parents are distinct experiments. No Samsung private key was
used. Neither parent is established as trusted by the device. A successful
offline reference comparison does not verify live firmware, encryption,
rollback counters, recovery, boot or USB behavior.

### Comparing the repaired layout with the phone

Run `python3 -B scripts/check_build20_layout.py CSC_REVIEW_DIR --repaired REVIEW_DIR`
from WSL with one authorized M14 connected. The check reads physical
capacities by partition name and logical capacities through the device
mapper. It compares the allocated extents and the actual tree and FEC
ends separately. Exit 2 means the installed layout is incompatible.

All nine physical sizes matched. The six logical mappings leave no room
beyond the original filesystem data. The tree and FEC ends alone exceed
the mappings by 105,570,304 bytes combined. The private layout
allocates 272,179,200 additional bytes including alignment and headroom.
Trimming padding cannot make this a kernel-only update. This measurement
does not read live partition contents or establish device key trust.

## Build 21 rebuild

[GitHub Actions run 50902414326](https://github.com/jaf1887/nexus-kernel-m14x/actions/runs/50902414326)
compiled the recore85-lz4-nexus profile from revision 9f2d4a6. The raw
ZIP is development evidence only. **Do not install it with Kernel Flasher
or TWRP.** It contains no installer.

In WSL on the D checkout with the pinned private audit inputs, run
`python3 -B scripts/check_nexus_rebuild.py 21 --smoke`. This checks the
two Actions archives against PROGRESS.json, the embedded configuration,
the pinned BakaSU identity, the OTG patch, and the compiled files. It
reconstructs private unsigned payloads using the backed-up v4 layout.
The synthetic ARM64 guest receives no device storage or network access.

Build 21 has the same 7,946 exported symbol versions, 298 module binaries
and 169 device tree files as Build 20. The kernel Image differs. Observed
differences include the timestamp, generated module certificate and
export table addresses. The private vendor boot payload is byte-identical.
The new kernel reached synthetic PID 1 in QEMU with no reported warnings.

A separate offline signing test verified the new boot hash and locally
signed DZI1 reference. Only the boot descriptor changed among 25 entries.
The other 24 entries were compared to the previous offline reference.
The reference still requires the revised logical layout. Neither that
layout nor device trust, recovery, OTG operation or an Android boot has
been demonstrated on the phone. No signing material or backup is included.

### Kernel Flasher compatibility of Build 21

Kernel Flasher 1.6.0 includes two AnyKernel3 shell wrappers. Both extract
the archive's update-binary and BusyBox. The older Nexus ZIP targets
boot only. Build 21's raw archive has no installer. No wrapper was run
on a phone.

The reviewed AnyKernel3 magiskboot binary ran in ARM user-mode emulation
against temporary files, with vbmeta patching off. Three cases matter.

* Unpacking the already signed development boot and repacking without
  changes preserved every byte and the AVB signature.
* Replacing the kernel in a copy of the current Project 24 backup reproduced
  the unsigned AOSP boot payload with a zero tail. It did not reproduce
  the signed Build 21 image or its AVB footer.
* Repacking the signed development vendor boot without editing any file
  changed its ramdisk from 15,707,837 to 15,662,517 bytes. The footer
  remained present but the payload digest failed AVB verification. An
  independent ARM64 tool run reproduced the size change and hash failure.

The kernel-only packager now rejects a required vendor update or a
repacked boot that differs from the signed target. The OTG driver lives
in vendor boot. A future release needs a verified, byte-preserving path
for both images, compatible ROM metadata and hardware validation.

### Build 21 ZIP extraction

Run `python3 -B scripts/check_signed_pair.py VENDOR_BOOT RUNTIME_ZIP KERNEL_FLASHER_APK`
under WSL in the D checkout. Inputs are the signed CSC review vendor boot,
the archived Nexus AnyKernel3 runtime and Kernel Flasher 1.6.0. The check
uses the private signed Build 21 boot image and offline DZI1 reference.
It checks the pinned BusyBox and emulator hashes before running them as
an unprivileged user. The test executes no installer or APK.

Both the ZIP's ARM BusyBox and the app's ARM64 fallback extracted the same
30,683,279-byte archive into separate temporary directories. Each path
preserved both full images, including the signed footers. AOSP avbtool
verified each payload against the local public key. Both descriptors
matched the signed development parent.

This tests ZIP extraction only. The temporary ZIP contains no installer
and is discarded. It cannot replace the six logical partitions or
establish device trust. The boot-only installer remains incompatible.
