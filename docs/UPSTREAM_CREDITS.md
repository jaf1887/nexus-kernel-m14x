# Upstream work and distribution

Linux contributors maintain the kernel. Samsung contributors and devhunter1 supplied the device tree and vendor kernel source used here. MrPankaj24 and the Project-24 developers provided the historical build reference and patch collection. Credit Baka-SU for BakaSU, simonpunk and contributors for SUSFS, vc-teahouse for Baseband-guard and the original Exynos Droidspaces patch authors. See the [pins](wiki/Sources.md) and [integration sources](../scripts/integrate-run130.sh).

The Samsung tree at 906601a specifies GPL version 2 only with the Linux syscall note in COPYING. BakaSU at 239e1e8 includes GPL v2 in kernel/LICENSE. Check userspace and artwork separately. Preserve file-level notices, modification history and applicable licence texts. For binary distribution, provide complete corresponding source including modifications, configuration and build scripts under the applicable GPL terms. A link to an unmodified upstream branch alone is insufficient.

This repository describes integration and testing. Original maintainer-owned kernel-specific scripts and modifications are licensed GPL-2.0-only under the [licence text](../LICENSE), with the exclusions and upstream obligations in [licensing scope](LICENSING.md). Check each patch, dependency, artwork and other inherited material before redistribution; this grant is not a blanket relicensing.
