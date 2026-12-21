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
