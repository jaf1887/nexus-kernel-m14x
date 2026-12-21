# Nexus Kernel v1.0 acceptance record

**Blocked before alpha. Do not flash Build 21.** This audit covers the experimental branch at be595be. It records a baseline for subsequent work. No device test has passed for this candidate.

Target only SM-M146B (m14x, Exynos 1330), ReCoreUI 8.5 Android 16 on M146BXXSFDZI1. Preserve Samsung radio, thermal and charging protections, enforcing SELinux, encryption, user data and the installed ROM.

## Evidence at intake

[CI](https://github.com/jaf1887/nexus-kernel-m14x/actions/runs/50915582587) passed. Builds 19 through 21 succeeded. [Build 21](https://github.com/jaf1887/nexus-kernel-m14x/actions/runs/50902414326) was the newest kernel build reviewed. Its log contained no compiler warnings or errors. All three artifacts were available. The raw archive digest matched GitHub (see PROGRESS.json under release_v1_audit). Of six release records reviewed, the blocked Build 19 draft predates OTG integration. Keep it quarantined. The five Manager preview APK hashes matched local outputs.

| Requirement | Evidence and remaining decision |
| --- | --- |
| 1. Reproducible kernel | Linux 5.15.211, recore85-lz4-nexus, Clang 18.1.3, BakaSU RC3 dca70aefe5dc9e3abc09f2998ac643ffc83fd60f. Builds 20 and 21 match across 298 module binaries, 169 device trees and 7,946 exports. Image bytes differ. Investigate timestamp, generated module certificate and export addresses before scheduling another build. |
| 2. Kernel Flasher | Both BusyBox variants extracted the signed pair intact. This tested transport only. Kernel Flasher 1.6.0 AK3 repacking lost boot signing or failed vendor_boot verification. No validated installer exists. |
| 3 and 4. Install and boot | Pending on physical hardware. QEMU reached synthetic PID 1 only. |
| 5. Manager | ARM64 Nexus 35307 matches candidate policy offline. Installed upstream 35347 has another certificate. In-place update unsupported. Runtime verification pending. |
| 6. OTG | Corrected xHCI module resides in vendor_boot. A boot-only update omits it. Static interface checks cannot prove loading or USB stability. |
| 7 and 8. Hardware and recovery | All physical checks below pending. |
| 9. Security and stability | Development key trust, active partition chain, encryption state and 48-hour test unresolved. |
| 10. Publication | No qualified v1 release. |

## Before a physical trial

1. Match the exact ROM, model, firmware and live partition layout against verified backups. Check boot, vendor_boot, init_boot where present, dtbo, recovery and chained vbmeta. Record sizes, headers, ramdisks, compression, device trees, descriptors, rollback indexes and trust evidence. Reject unknown or conflicting inputs. The offline DZI1 reference with only boot changed among 25 descriptors cannot establish handset trust. Resolve DTBO and recovery against the actual installed base.
2. The previous offline filesystem experiment required 105,570,304 extra bytes of verification data beyond available mapping capacity. Exclude that layout. Obtain separate approval for any ROM scope change. Never resize logical partitions or disable verification to force a fit.
3. Test AK3 recognition, archive SHA-256 against an independently trusted manifest, payload checksums and exact preservation of both signed images. Check module dependencies and symbol versions. Reject wrong targets, corrupt input, insufficient space and missing backups before writes. Verify failure handling under interrupted installation and partial updates offline.
4. Require explicit approval before flashing, partition changes or destructive operations. Require verified restorable backups of every affected partition before any write, an independent recovery route and a reviewed rollback plan. Stop on any failed check. Keep keys, identifiers, backups and raw logs private.
5. Keep the working upstream Manager installed until a migration and recovery plan is verified. Check APK signature, kernel certificate policy, version and future signing continuity. Require consent for destructive migration. Never relax authentication.

## Physical evidence required for promotion

Record the exact ZIP and APK digests, environment, elapsed time, expected and observed results and pass/fail for every row. Use read-only diagnostics where possible. Stop on unexpected reboot, data loss, security regression, unsafe thermal or charging behavior, or failed recovery. Revalidate affected gates after changes.

| Earliest stage | Pending physical checks |
| --- | --- |
| v1.0.0-alpha.1 | Install through Kernel Flasher AK3 on target hardware. Confirm Android completes boot with the candidate kernel, expected modules and intact data. Verify enforcing SELinux and encryption protections. |
| v1.0.0-beta.1 | Pass alpha. Verify ARM64 Manager authentication, authorized root, permission grant, denial and revocation, module install and removal. Confirm corrected xHCI loads and repeated OTG attach, use and detach cause no reboot. |
| v1.0.0-beta.1 | Verify Wi-Fi, Bluetooth, cellular registration, calls and data, camera stills and video, fingerprint, speaker and microphone, charging, battery drain and thermal management. |
| v1.0.0 | Pass prior gates on the release candidate. Demonstrate recovery and rollback to verified backups. Require five consecutive successful reboots and at least 48 hours of stable use on the exact candidate. Close all critical security and stability issues and confirm reproducibility before publication. |

Each stage requires a versioned AnyKernel3 ZIP (stable name `Nexus-Kernel-M14x-v1.0.0.zip`), matching Nexus Kernel Manager ARM64 APK, SHA-256 manifest, changelog, exact supported configuration, tested Kernel Flasher guide, recovery and rollback instructions, known issues and explicit flash-at-own-risk warning. Include source revisions, build provenance, applicable licences and [upstream credits](UPSTREAM_CREDITS.md). Verify published asset hashes. Keep raw images and Odin packages outside the primary installation path.

## Reproducing raw build evidence

Run `python3 -B scripts/check_reproduction.py 20 21` under WSL with Python
cryptography installed and both private Actions archives in work-audit.
The checker verifies the pinned archive hashes, manifests, builder revisions
and profile contracts. Promotion requires two independent runs at the same
builder revision. The comparison includes the entire Image and every module
and tree. It does not normalize away certificates or timestamps.

Builds 20 and 21 had different builder revisions. Both passed the static
contracts and had zero compiler warning lines. Their Image hashes, banners,
export table offsets and embedded autogenerated module public keys differ.
The export table moved by 768 bytes despite equal symbol versions. Fixed
Kbuild metadata and sorted, timestamped tar entries address two sources of
variance. The module signing identity remains unresolved. Require a reviewed
persistent public certificate and a protected external signing process before
claiming reproducibility. Never make private keys deterministic or put them
in Actions artifacts. Keep signature enforcement intact.

## Read-only baseline on 21 December 2026

The connected M14 reported DZI1 bootloader, vendor and boot image versions,
One UI 8.5, enforcing SELinux and the existing Project 24 kernel. All eight
backup hashes matched their manifest. The running kernel release and config
matched the backup. Android reported `ro.crypto.state=unsupported`. The
inlinecrypt mount option alone cannot establish data encryption. Treat
encryption and bootloader trust as unresolved. No partition was written.

Run `python3 -B scripts/check_manager20.py ARM64_APK --build 21` under WSL.
The ARM64-only Nexus 35307 candidate passed the static Build 21 signer check.
The installed 35347 failed the update comparison on both signer and version.
Keep the current Manager installed. A destructive migration could remove
authorization data and leave no working Manager. Before any migration,
verify recovery of the installed APK, authorization state and original kernel
together, and separately approve the procedure. Runtime tests remain pending.

## Offline recovery rehearsal

Run `python3 -B scripts/check_pair_recovery.py VENDOR_BOOT` with the signed
CSC review vendor image and the private kf-current and Build 21 inputs.
The script checks the eight backup hashes and the pinned transport ZIP,
then works only on in-memory copies. Unix ZIP metadata makes the same
review archive reproducible under Windows and WSL.

One clean copy matched both candidate digests. Interruptions at zero bytes,
4 KiB, halfway, before the footer and after the last byte of either copy
all returned to the original pair in memory. Both corrupt readbacks also
returned to the original pair. Both simulated restore failures required
independent recovery. Never treat a partial restore as safe to reboot.

This assumes that recovery can run independently and read intact backups.
It does not test storage durability, a device installer, startup after power
loss, the installed parent signature, or the ability to enter recovery.
A transport ZIP with no installer cannot qualify for alpha.

## Backup coverage and parent verification

Run `python -B scripts/check_current_backup.py work-audit/kf-current` from
the Windows checkout with one authorized M14 attached and the pinned AOSP
tool available. Exit 2 means inspection completed without authorizing a
flash. The check reads the name mappings twice around /proc/partitions.
All eight raw file sizes matched the reported KiB capacities. Android
denied separate sector-count reads. The manifest excludes the additional
65,536-byte vbmeta_system partition. The development copy is unsuitable
as evidence of the installed contents.

The saved vbmeta has flags 3 and fails embedded signature validation.
Its boot hash disagrees with the saved boot image. It has no direct hash
for vendor_boot or init_boot and no chain descriptor for vbmeta_system.
These are findings about the backup only. Android's locked and green
properties cannot resolve them. Treat this set as unsuitable for proving
a verified rollback. Obtain authenticated matching metadata and independent
recovery evidence before any physical trial. Preserve the original images.

## Installer preflight review

The archived Build 19 script accepted empty lock-state reports. Keep that
archive retired. The revised template requires successful reads of 11
properties and SELinux status. It checks the bootloader, boot image and
vendor DZI1 revisions separately because the port uses a different Android
system build. Missing, conflicting or unreadable reports stop preflight.
The package builder also requires explicit evidence that vendor_boot can
remain unchanged and the signed boot has verified device trust. Build 21
cannot satisfy these conditions.

The host shell and pinned ARM BusyBox each ran 37 simulated report checks.
One consistent fixture passed. Each of the 12 checks rejected an empty
value, an incorrect value and a failed command that printed the expected
value. The test ran only the property checks. It did not execute an
installer. Android properties alone cannot authenticate the boot chain.

The maintainer dataset at a4485c29fe9448b03414473dd7b390d0503cd39c
still lists only the reviewed m14x release and Test 10. The latest
platform/m14x source change was the previously reviewed xHCI workaround
at ae61271a3dc770de5719c7f1d1481622e9dd9a69.
