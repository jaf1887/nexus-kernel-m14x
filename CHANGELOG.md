# Nexus Kernel changes

## Unreleased

### ReCore 8.5 experiments

- Skipped unsafe USB fast enumeration in the Nexus m14x xHCI driver to address OTG reboots. Requires a matching vendor_boot module and device testing. Build 19 remains blocked.

- Isolated Storage and Turbo after Build 17 failed the ABI comparison. ReCore retains the reference timer rate and block writeback settings.
- Combined the scheduler and Samsung diagnostics patches with the reviewed DZI1 settings in separate LZ4 and Zstandard builds. Both restore the reference AP name, lockscreen USB restrictions and block autoload setting.
- Verified the archived BakaSU RC3 ancestry for manager run 48304846502. Reject the fallback version in new ReCore images. The independent Nexus Manager signing certificate remains incompatible with r3.
- Added a separate local boot layout trial that checks the artifact digest, builder revision, profile, kernel configuration, module contracts and device trees before writing an unverified test image. No installer or published release changed.

### Experimental optimization suite

- Verified Balanced #8, scheduler #10 and Samsung debug #13 against the same Build #7 contracts. Resolved four Samsung stack-frame warnings in #13.
- Rejected the manager source experiment after #12 failed to compile with the pinned dependencies. Removed its dispatch choice. No automatic integration or release.
- Added rate-limited Actions checks with persistent checkpoints and an offline comparison of matched hardware snapshots.

- Recovered the Build 7 export, module and tree reference. Check linked Image CRCs, imports, dependencies and every device-tree digest.
- Split Eco, Balanced, Memory, Turbo, Storage and compressor experiments into independently checked fragments. Preserve battery and storage-wbt aliases.
- Isolated PELT and schedutil fixes from Samsung diagnostics changes. Neither patch is part of Baseline.
- Added checksums for staged evidence, exact action revisions, a read-only Android counter sampler and a [hardware protocol](docs/HARDWARE-TESTS.md).
- See the [matrix and sources](docs/OPTIMIZATION.md). Raw artifacts remain untested on hardware.

- Added public issue and pull request templates, maintainer triage guidance and a candidate-specific release evidence checklist. Clarified GPL-2.0-only licensing for original maintainer-owned kernel-specific work while retaining third-party terms. Documentation only; no new firmware or kernel build is claimed.

- Renamed the existing repository and introduced independent artwork and a classroom guide.
- Kept source revisions and kernel release checks unchanged. Run130 now offers separate diagnostic and configuration downloads alongside the combined artifact.
- Preserved historical test records. This change authorises no device installation.
