# Nexus Kernel experimental optimization suite

**Engineered at the Core.** · J.A.F. / jaf1887 · Exynos 1330 · SM-M146B m14x

All output is experimental and **not flashable**. The intended userspace is ReCoreUI-Revamp One UI 8.5. An extracted kernel image or a matching set of module CRCs cannot establish compatibility with that ROM. There are no measured battery, latency or gaming gains yet.

## Experiment matrix

The [DZI1 release trial](DZI1.md) is a separate build path. Each Run130 choice starts from Build #7. No profiles stack. Use Baseline as the control until device testing establishes a daily-driver candidate.

| Choice | Isolated variable | Hypothesis and risk |
|---|---|---|
| baseline | Empty fragment, original Build #7 configuration and source recipe | Reference. No new driver patch. |
| eco (battery alias) | WQ_POWER_EFFICIENT_DEFAULT | Let eligible workqueues consolidate work. Measure idle residency and wakeup latency. |
| memory | LRU_GEN_ENABLED | Build #7 compiles MGLRU with the default off. Test reclaim and refaults under pressure. Check the actual runtime mask. |
| balanced | Eco + Memory | Daily-driver candidate only. Compare each individual effect and their interaction. |
| turbo | 250 to 300 Hz tick | Test foreground timing at the cost of possible additional active wakeups. No forced frequency, governor change or display refresh override. The tick does not set frame rate. |
| storage (storage-wbt alias) | BLK_WBT + BLK_WBT_MQ | Bound buffered write pressure. Check tail latency, write throughput and Samsung SSG interaction. |
| zram-lz4 / zram-zstd | ZRAM default choice and derived string | Compare with baseline LZO-RLE. The Android swap service may choose its own compressor. Verify before benchmarking. |
| scheduler | Two Linux stable scheduler fixes | Avoid loss of long PELT intervals and stale schedutil limits on policy restart. No EMS replacement or change to task placement policy. |
| debug-stack | Samsung debug driver only | Reduce crash-report stack use, preserve captured frames, and protect the first record boundary. Verify captured diagnostics without deliberately crashing a daily-use phone. |

Every Run130 dispatch checks all config fragments independently with olddefconfig. Only the selected profile produces compiled artifacts. An unexpected setting stops the workflow. Scripts do not write runtime knobs.

## Reproduction and evidence

1. Select branch `experimental/nexus-optimization-suite` in **Actions → Nexus Kernel — Experimental Build → Run workflow**. Choose one profile. Check the source SHA on the run. Do not run the older Run128 workflow.
2. The workflow checks out pinned sources and actions, applies only the selected experiment and compares the starting config SHA-256 against [Build #7](https://github.com/jaf1887/nexus-kernel-m14x/actions/runs/49367302381) at `0c3850343a9387db14125258fbc2b30b714c29b8`. The original checkout remains available via that commit. Ubuntu package repositories and the hosted runner image can change. Record compiler/package versions and investigate drift rather than replacing the baseline hash.
3. Download the raw experimental evidence. Check the job conclusion first. Failed jobs can include partial files. Run `sha256sum -c SHA256SUMS` inside the extracted folder. Inspect optimization-profile.txt, input hashes, baseline and resolved configs, delta files, compiler/build logs, Module.symvers and build7-delta.json. Uploaded evidence expires after seven days. Keep artifacts private and out of Git.
4. Run `python3 -B -m unittest discover -s scripts -p test_nexus.py -v` for fixture tests. Recreate the reference with `python3 -B scripts/reference_build7.py PATH_TO_ORIGINAL_EXPERIMENTAL_7_ZIP`. Only the original archive digest is accepted. The committed JSON contains public symbols, module contract hashes and hardware tree digests. Build #7 omitted Module.symvers. Its exact Image supplies 7,946 built-in CRCs via PREL32 tables. The 298 modules supply versioned imports, direct dependencies and vermagic. No claim is made about unused module-only exports in #7.
5. On a fresh Linux output tree run `python3 -B scripts/verify_build7.py out delta.json`. The check compares the linked Image to the build's Module.symvers, verifies imports and direct dependencies, and checks tree headers and exact Build #7 hashes (149 DTBs and 20 DTBOs including three m14x overlays). A changed CRC, module contract, tree or file inventory requires investigation. This does not test overlay application on the actual board or stock vendor module loading.

## Validation results

The results below describe separate experiments. There is no combined build.
Use [PROGRESS.json](../PROGRESS.json) for run IDs and artifact digests.

| Experiment | Outcome | Evidence |
|---|---|---|
| Baseline #7 | Reference | 7,946 built-in CRCs, 298 module contracts and 169 device trees. |
| [Balanced #8](https://github.com/jaf1887/nexus-kernel-m14x/actions/runs/50606544220) | Passed | MGLRU default and efficient workqueues together. No contract drift. |
| [Samsung debug #9](https://github.com/jaf1887/nexus-kernel-m14x/actions/runs/50645983931) | Rejected | One changed import set and one remaining stack warning. |
| [Scheduler #10](https://github.com/jaf1887/nexus-kernel-m14x/actions/runs/50646390028) | Passed | Two scheduler fixes with zero configuration or contract changes. Four Samsung warnings as in #7. |
| [Source trial #11](https://github.com/jaf1887/nexus-kernel-m14x/actions/runs/50647214659) | Rejected | Configuration drift stopped compilation. |
| [Source trial #12](https://github.com/jaf1887/nexus-kernel-m14x/actions/runs/50647890358) | Rejected | Configuration passed. BakaSU and SUSFS interfaces incompatible. No Image. |
| [Samsung debug #13](https://github.com/jaf1887/nexus-kernel-m14x/actions/runs/50648874201) | Passed | Zero stack frame warnings in sec_debug_extra_info.c. Unchanged module imports, dependencies, vermagic, built-in CRCs and tree hashes. |
| Eco, Memory, Storage, Turbo, LZ4 and ZSTD individually | Configuration only | Pinned Kconfig accepted the requested deltas. Independent Images and runtime results remain unverified. |

The three successful experimental artifacts also passed offline archive checks.
Within the Samsung diagnostics experiment, the reduced warning count is a
compiler result. It does not measure peak kernel stack use on hardware.
Review the [test protocol](HARDWARE-TESTS.md) before any device evaluation.

## Balanced result

[Build #8](https://github.com/jaf1887/nexus-kernel-m14x/actions/runs/50606544220)
at 4ab1738 passed with Ubuntu Clang 18.1.3. Only LRU_GEN_ENABLED and
WQ_POWER_EFFICIENT_DEFAULT changed. The linked Image agreed with the
7,946 vmlinux entries in Module.symvers. All Build #7 module contracts and
tree hashes matched. Four stack-frame warnings remain. The build log reports
v4.1.0-239e1e88@ReSukiSU. This baseline cannot establish rc3 compatibility.
See the [DroidSpaces configuration gaps](DROIDSPACES.md).

Verify the original artifact offline with
`python3 -B scripts/verify_artifact.py PATH_TO_ZIP b838556dffe59c6a3a0425eb623820ff7f16ae48646aef2dfc8e93de5e6aa4ee`.
Only that digest allows the legacy Image offsets and Image-only manifest.
New runs provide the four System.map boundaries and a full manifest. Use
the SHA-256 from GitHub artifact metadata for each new ZIP.

## Monitoring progress

Run `python3 -B scripts/check_runs.py 50606544220 50645983931` to check specific
runs without dispatching builds. Pass an optional read-only GH_TOKEN via
the environment for authenticated GitHub access. The monitor spaces requests
by at least 1.55 seconds across processes using the same local SQLite file.
It retries throttled requests with 2, 4, 8 and 16 second delays or a longer
server delay. It records the final cooldown even after exhausting retries.
Run metadata and artifact digests are checkpointed in ignored
`work-audit/actions.sqlite`. A later invocation rechecks status and skips
the artifact lookup for an unchanged completed attempt. Check expires_at
before attempting downloads. This budget covers the monitor's REST calls,
not independent clients on the same GitHub account.

## Source identity

The [DZI1 r2 prerelease](https://github.com/jaf1887/ReCoreUI-Nexus-M14-5G/releases/tag/nexus-manager-35307-m14x-dzi1-r2)
has a different configuration from Run130. Its Image contains
`v4.2.0-rc3-239e1e88@ReSukiSU`. Build #8 reports
`v4.1.0-239e1e88@ReSukiSU`. Both identify the same short revision.
The pinned Kbuild uses `git describe --abbrev=0 --tags` with v4.1.0 as a
fallback. Local tag availability can affect the embedded string.
The [manager run](https://github.com/Baka-SU/BakaSU/actions/runs/48304846502)
points to dca70aefe5dc9e3abc09f2998ac643ffc83fd60f. Its Kbuild identifies
BakaSU. GitHub did not resolve the upstream v4.2.0-rc3 tag during review.
The original Manager-release artifact SHA-256 was
`a78e57e5af4142d74c3be44588a9b18b06b9255ffbce2ba66fcc0d14d292e3e8`.
It matches the archive containing all five v4.2.0-rc3 35307 APKs.
The revision experiment stopped at configuration in #11. The retry
restored the original full-name format, preserved all effective Build #7
values and accounted for a renamed comment and a new disabled declaration.
In #12 the kernel compiler reported a missing interface between this
revision and the pinned SUSFS dependency in dispatch.c. The log identified
v4.1.0-dca70aef@BakaSU. No kernel was produced. The incompatible choice
was removed from dispatch after #12. The failed experiment is preserved
at [d9a1573](https://github.com/jaf1887/nexus-kernel-m14x/commit/d9a157369ae8462217efd678e1fc69b4346cc33c).
The active workflow again requires the exact Build #7 digest. A compatible,
reviewed source pair is needed before retrying. Do not infer an rc3 kernel
from the manager version.

Treat source revisions and signatures as separate evidence. A matching
display label does not establish trust or successful authentication.

## Source audit and decisions

* Samsung source [906601a](https://github.com/devhunter1/android_kernel_samsung_s5e8535/tree/906601a25962356b037817ed5deaa483b44b9233), m14x_defconfig. The four later lineage-24.0 commits reviewed through 3d087b1 touch DRM UAPI and Samsung input DTS. Do not import these without display and touch validation.
* The [pinned BakaSU Kbuild](https://github.com/Baka-SU/BakaSU/blob/239e1e8871b8fcd51a6e5b3002e0ba522fdd99fb/kernel/Kbuild) assigns REPO_NAME to ReSukiSU and substitutes it into the version string. This explains Build #7's ReSukiSU 35171 log despite the BakaSU remote. The manager version is a different identifier. Authentication and runtime compatibility are unverified. All Run130 profiles retain the Build #7 BakaSU revision. Project24 patches, Baseband Guard, DroidSpaces and SUSFS pins are unchanged. No manager signature exception was added.
* Scheduler backports credit Hui Su, Linux stable [244f03c](https://github.com/gregkh/linux/commit/244f03c7d9743a1fe6e0c59a6f6c66af9e132801) and [e2669c1](https://github.com/gregkh/linux/commit/e2669c1f99a49c0bacb7a122b60705b6d2ece7d2). Preserve the u64 period count. Use explicit update_lock operations for this older tree matching the governor attribute writer. No new lock on the per-tick path.
* Samsung Electronics' sec_debug_extra_info.c had four linker warnings at 2,080–2,128 bytes. Remove one redundant frequency buffer, use one byte per EHLD flag plus terminator, stream complete records to the per-reader seq_file, and keep register and stack formatting out of the trace caller's frame. Splitting frames does not guarantee a lower cumulative stack peak. Keep all 128 entries. Avoid indexing before the buffer on an oversized first record. Never allocate in the hard-lockup handler.
* Preserve EMS, energy model, UCLAMP groups, schedutil, no-HZ idle, HALO, RCU offload support, Mali DVFS/runtime PM/QoS, watchdog, charging and thermal governors. Task migration, IRQ placement, touch/app boosts, GPU floors, bus QoS and SurfaceFlinger hints need per-cluster traces and Power HAL ownership data. Do not hard-code CPU masks or override Samsung services.
* Keep PSI, Page Boost, LRU writeback and DAMON capability. Enabling proactive reclaim, changing LMKD or swap capacity, and porting recompression need device pressure data, write budgets and maintenance review for both RAM sizes. ZRAM_MEMORY_TRACKING is off, so the debug reader fix in Linux stable 26a55336be has no active target in this build.
* UFS, SSG, F2FS, EROFS, fsync and encryption remain intact. EROFS already checks the page-count bound from 778acd52e9. F2FS recovery changes such as 1b3f12d3b5 need filesystem recovery fixtures first. Linux 5.15.227 was reviewed as a source of candidates, not merged as a security update.
* No networking code added. Existing FQ, FQ-CoDel, WireGuard and CUBIC come from the pinned tree. CAKE is disabled. BBRv3 needs a separately pinned and audited implementation. Keep TCP Fast Open policy, Wi-Fi, Bluetooth and USB tethering unchanged pending controlled testing.

## Changelog

* Build #7 provided the reference. Commit 4ab1738 introduced initial profile checks.
* This series records the reference, separates fragments and driver patches, checks exact binary contracts, hashes staged evidence and adds read-only measurement guidance.

## Samsung diagnostics experiment

[Build #9](https://github.com/jaf1887/nexus-kernel-m14x/actions/runs/50645983931)
compiled but failed the module comparison. One 2,128-byte backtrace frame
remained. The diagnostic module stopped importing seq_printf and gained
seq_puts, kfree, kmalloc_caches and kmem_cache_alloc_trace. Built-in exports,
all other module contracts and device trees matched. The second patch uses
bounded seq_printf records without a temporary 2 KiB allocation. It keeps
the register formatter separate from the saved trace array as well.
The proc reader no longer logs the whole reset record on every read or
emits a trailing comma when a final key is absent. Check consumer parsing
on a test device. Exported buffer-based readers retain their interface.
