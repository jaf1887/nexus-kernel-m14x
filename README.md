<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/branding/nexus-kernel-logo-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/branding/nexus-kernel-logo-light.svg">
  <img width="100%" alt="Nexus Kernel — Engineered at the Core." src="assets/branding/nexus-kernel-banner.svg">
</picture>

<h1 align="center">Nexus Kernel</h1>

[Experimental optimization matrix and build guide](docs/OPTIMIZATION.md) | [Hardware tests and rollback](docs/HARDWARE-TESTS.md)

**Experimental branch. Do not flash.** Build 20 has passed an [offline DZI1 reference comparison](docs/otg20.md#private-recore-85-logical-image-repair). Its development images require a different logical partition layout. Device trust, boot and OTG remain unverified.

The [Nexus Manager preview](https://github.com/jaf1887/nexus-kernel-m14x/releases/tag/nexus-manager-35307-v2-preview) matches Build 20's signer in static tests. Keep your installed Manager. The Nexus preview cannot update an upstream-signed installation in place. See [Manager compatibility](docs/KNOWN_ISSUES.md#manager-compatibility).

<p align="center">
<img alt="Linux 5.15.211" src="https://img.shields.io/badge/Linux-5.15.211-38BDF8">
<img alt="Samsung SM-M146B" src="https://img.shields.io/badge/Galaxy_M14_5G-SM--M146B-0B1120">
<img alt="ARM64" src="https://img.shields.io/badge/ARM64-8B5CF6">
<img alt="Experimental" src="https://img.shields.io/badge/status-experimental-orange">
<a href="https://github.com/jaf1887/nexus-kernel-m14x/actions/workflows/jaf-run130-pinned.yml"><img alt="Run130 build" src="https://github.com/jaf1887/nexus-kernel-m14x/actions/workflows/jaf-run130-pinned.yml/badge.svg?branch=main"></a>
</p>

**[Project wiki](docs/wiki/Home.md)** · [Build guide](docs/wiki/Build.md) · [Troubleshooting](docs/wiki/Troubleshooting.md) · [Validation checklist](docs/wiki/Validation.md)

Experimental ARM64 kernel build scripts for the **Samsung Galaxy M14 5G** (`SM-M146B`, `m14x`) running **One UI 8.5 ported from the Samsung Galaxy S23 FE**. This repository contains the build scripts and configuration. The build fetches the Samsung kernel source separately.

> [!WARNING]
> **Do not flash the build artifacts.** The BakaSU integration on `main` has not been verified by a full kernel build or a device boot test. A raw `Image` cannot be used as a Samsung `boot.img`.

## What we can verify

Run130 checks the Samsung source revision, applies pinned integrations, resolves the board configuration and checks required settings before compilation. The source selector rejects a different Linux base. The [architecture](docs/ARCHITECTURE.md) explains why the vendor modules and board description matter even when these checks pass.

BakaSU, SUSFS, Baseband-guard and the Exynos Droidspaces changes remain experimental. See [known issues](docs/KNOWN_ISSUES.md) and [compatibility limits](docs/COMPATIBILITY.md) before interpreting results.

## Build target

| Component | Run130 configuration |
| --- | --- |
| Target hardware | Galaxy M14 5G · Exynos 1330 · `m14x_defconfig` |
| Current ROM | One UI 8.5 port from the Galaxy S23 FE |
| Target kernel release | `5.15.211-android13-8@jaf1887` |
| Samsung kernel source | [devhunter1/android_kernel_samsung_s5e8535 at `906601a`](https://github.com/devhunter1/android_kernel_samsung_s5e8535/commit/906601a25962356b037817ed5deaa483b44b9233) |
| BakaSU | [Baka-SU/BakaSU at `239e1e8`](https://github.com/Baka-SU/BakaSU/commit/239e1e8871b8fcd51a6e5b3002e0ba522fdd99fb) |
| Additional integrations | SUSFS, Baseband-guard and the Exynos Droidspaces patch |

The [Run130 workflow](.github/workflows/jaf-run130-pinned.yml) records the full commit IDs. The [integration script](scripts/integrate-run130.sh) applies the selected changes. Some original Project-24 patches remain unported.

## Run the experimental build

1. Open [Run130 in GitHub Actions](https://github.com/jaf1887/nexus-kernel-m14x/actions/workflows/jaf-run130-pinned.yml).
2. Select **Run workflow**, choose **main** and confirm **Run workflow**. Pushing a commit does not start this workflow.
3. Open the run and check the integration, configuration and compilation steps. If a step fails, start with its first error.
4. Under **Artifacts**, look for `nexus-kernel-m14x-experimental-<run number>`. The workflow attempts to upload diagnostic files even after a failure, so an artifact alone does not prove the build succeeded.

| File | What to check |
| --- | --- |
| `kernel.config` | The final kernel configuration after defaults were resolved |
| `Image` and `SHA256SUMS` | The raw ARM64 kernel and its checksum |
| `modules-not-flashable.tar.gz` | Kernel modules produced by this run |
| `device-trees-not-flashable.tar.gz` | Device tree files produced by this run |

Before packaging, verify the module ABI, device trees and boot image layout against the target firmware. A release also needs a tested recovery procedure and real-device validation.

## Local development on Linux

```bash
git clone https://github.com/jaf1887/nexus-kernel-m14x.git
cd nexus-kernel-m14x
bash scripts/kernel-preflight.sh /path/to/Project24-m14x-jaf1887.config
```

Replace the example path with your [extracted configuration](configs/README.md). For the full build sequence, follow the [Run130 workflow](.github/workflows/jaf-run130-pinned.yml). The local scripts below cover individual stages.

- [verify-source.sh](scripts/verify-source.sh) checks the kernel version. A matching version alone cannot establish that the vendor patches match.
- [prepare-kernel.sh](scripts/prepare-kernel.sh) requires `SOURCE_URL` and `SOURCE_REF`. It checks out the source and pinned BakaSU revision in a fresh working directory.
- [build-image.sh](scripts/build-image.sh) requires Clang and a prepared `work/out/.config`. It builds only the raw kernel image.

## Project-24 reference

The [September 2026 archive audit](docs/PROJECT24_2026-09-24_AUDIT.md) identified `5.15.211-android13-8@MrPankaj24` with ReSukiSU in the original prebuilt image. That explains the older ReSukiSU references in the audit documents. The current build targets BakaSU. The exact source revision behind the original binary remains unconfirmed.

[Device findings](docs/DEVICE.md) · [Source audit](docs/SOURCE_AUDIT.md) · [Archive inspection](docs/PROJECT24_ZIP_INSPECTION.md) · [Build notes](docs/BUILD_FROM_SOURCE.md)

Preserve upstream copyright and licence notices. Remove device identifiers, credentials and personal backups from any logs or files you share.

## Review a build

Keep the numbered experimental bundle together. The separate diagnostics and config downloads help isolate failures without downloading an Image. Follow the [test protocol](docs/TESTING.md) and [rollback gates](docs/ROLLBACK_AND_FLASH_GATES.md). Root privileges increase the impact of a compromised app. A mismatched boot image can cause data loss or leave the device unable to start.

## Public development and release readiness

The maintainer welcomes reproducible source and documentation contributions. Review the [maintainer guide](docs/MAINTAINER_GUIDE.md) for triage and evidence standards, and the [release checklist](docs/RELEASE_CHECKLIST.md) before proposing any release. A historical successful experimental Image build is not validation of the current integration on real hardware.

Original maintainer-owned kernel-specific scripts and modifications are licensed GPL-2.0-only; [licensing scope](docs/LICENSING.md) clarifies exclusions and third-party obligations.

## Project resources

| For | Start here |
| --- | --- |
| Students | [Project overview](docs/PROJECT_OVERVIEW.md) · [Classroom presentation](docs/presentation/NEXUS_KERNEL_PROJECT.md) |
| Builders | [Build guide](docs/BUILD_GUIDE.md) · [Source manifest](docs/wiki/Sources.md) · [Migration record](docs/REBRANDING_MIGRATION.md) |
| Contributors | [Roadmap](docs/ROADMAP.md) · [Contributing](CONTRIBUTING.md) · [Maintainer guide](docs/MAINTAINER_GUIDE.md) · [Security](SECURITY.md) · [Changes](CHANGELOG.md) |
| Redistributors | [Upstream credits](docs/UPSTREAM_CREDITS.md) · [GPL-2.0-only scope](docs/LICENSING.md) · [Licence text](LICENSE) · [Branding](docs/BRANDING.md) |

---

<p align="center"><strong>Nexus Kernel</strong> · Engineered at the Core. · Maintained by jaf1887</p>
