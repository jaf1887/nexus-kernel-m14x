# Release readiness checklist — Nexus Kernel

**Current status: development only; this checklist is not permission to flash.** Complete a separate record for each proposed tag/commit.

## Record
- Date (UTC):
- Candidate version / exact Git commit:
- Target: Galaxy M14 5G (SM-M146B / m14x)
- Exact firmware/CSC and tested hardware revision:
- Maintainer/reviewer:
- Evidence links (CI, reports, redacted logs):

## Required gates

- [ ] Verify exact source revisions, original notices, dependency licensing and redistribution rights.
- [ ] Verify the pinned Samsung 5.15.211 source, all integration patches, resolved config and absence of rejects.
- [ ] Compile Image, modules and device trees in one successful run; retain manifest, logs and SHA-256 sums.
- [ ] Confirm module ABI/CRC/signing, firmware paths and boot header/ramdisk/DTB compatibility.
- [ ] Review packaging and model checks; confirm complete corresponding source can be supplied under applicable GPL terms.
- [ ] Verify a safe recovery/restore route and offline backups before any separately authorised device test.
- [ ] Document real-device boot and hardware tests: storage, display/touch, radio/calls/data, Wi-Fi/Bluetooth, audio, camera, fingerprint, charging and thermal behaviour.
- [ ] Compare repeated reboot/suspend and sustained-load stability to an appropriate baseline.
- [ ] Resolve or disclose all remaining integration, compatibility and security issues; no raw Actions Image may be presented as a flashable release.
- [ ] Prepare accurate release notes, checksums, known limitations, licence notices and validated recovery guidance.
- [ ] Obtain explicit maintainer go/no-go decision with links to evidence.

## Verification record

| Gate | Status (pending / passed / failed / blocked / not applicable) | Exact evidence link and date |
| --- | --- | --- |
| Provenance and licences | Pending | |
| Host/source checks | Pending | |
| Build and integrity | Pending | |
| Packaging and recovery | Pending | |
| Physical boot and hardware | Pending | |
| Stability and security | Pending | |
| Release review | Pending | |

Keep all gates pending until evidence for this exact candidate is available. Previous workflow success does not automatically apply to a changed candidate. Report failures honestly. Never upload private device dumps, firmware archives, identifiers or signing keys.

Reference: [Testing](TESTING.md) · [Rollback gates](ROLLBACK_AND_FLASH_GATES.md) · [Source provenance](wiki/Sources.md).
