# Nexus Kernel changes

## Unreleased

### Experimental optimization suite

- Recovered the Build 7 export, module and tree reference. Check linked Image CRCs, imports, dependencies and every device-tree digest.
- Split Eco, Balanced, Memory, Turbo, Storage and compressor experiments into independently checked fragments. Preserve battery and storage-wbt aliases.
- Isolated PELT and schedutil fixes from Samsung diagnostics changes. Neither patch is part of Baseline.
- Added checksums for staged evidence, exact action revisions, a read-only Android counter sampler and a [hardware protocol](docs/HARDWARE-TESTS.md).
- See the [matrix and sources](docs/OPTIMIZATION.md). Raw artifacts remain untested on hardware.

- Added public issue and pull request templates, maintainer triage guidance and a candidate-specific release evidence checklist. Clarified GPL-2.0-only licensing for original maintainer-owned kernel-specific work while retaining third-party terms. Documentation only; no new firmware or kernel build is claimed.

- Renamed the existing repository and introduced independent artwork and a classroom guide.
- Kept source revisions and kernel release checks unchanged. Run130 now offers separate diagnostic and configuration downloads alongside the combined artifact.
- Preserved historical test records. This change authorises no device installation.
