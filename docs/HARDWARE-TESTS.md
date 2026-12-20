# M14x hardware validation and rollback

**Engineered at the Core.** No measured performance results yet. Never install the raw CI evidence. Use only a separately validated device package, a verified recovery route and a spare test handset. This plan contains no automatic root, flashing or partition writes.

## Admission

* Record the public firmware release, ROM build, RAM size (4 or 6 GB), kernel revision/profile, display refresh mode, app versions, test dataset, ambient temperature, charge range and free storage. Do not collect serial numbers or radio identifiers. Keep traces and device logs private.
* Verify stock recovery availability and an independently restorable data backup. Check the board overlay, boot-chain requirements, vendor/ODM module dependencies and partition layout against the exact phone. Compare early module loading with the approved reference. Confirm enforcing SELinux and file-based encryption before performance tests.
* Smoke-test cold boot, unlocked and locked screen resume, incoming and outgoing calls, 5G, VoLTE, Wi-Fi roaming, Bluetooth calls and media, USB tethering, camera preview/video, fingerprint, speakers, microphones, rotation, proximity, GPS, haptics, both SIM slots if fitted, touch and brightness. Verify normal charge current and thermal behavior with the stock charger. Stop on a watchdog, boot loop, I/O error, module rejection, sensor failure, abnormal heat, unexpected charging behavior or a security regression.
* Where ADB is already authorized, run `adb shell sh < scripts/observe-m14x.sh` from a POSIX shell at the start and end. This reads counters without changing services. Compare the delta over the interval. Treat inaccessible nodes as missing data. Use the reported active compressor, scheduler, governors and MGLRU mask. If the ROM overrides the requested profile, mark the test inconclusive.

## Offline counter comparison

Use two snapshots from the same uninterrupted boot, recorded with the
same sampler version in an ignored private directory. Run
`python3 -B scripts/measure_m14x.py START END`. The report includes elapsed
seconds, PSI stall deltas in microseconds, VM and suspend counter deltas,
and observed MGLRU, workqueue and compressor values. Missing counters are
omitted. A null discharge estimate means the endpoints do not establish
a charge decrease during discharge. Confirm the gauge reports microamp-hours
and that the phone stayed unplugged throughout. Endpoint checks cannot
detect intermediate charging, a reboot with higher uptime or a transient
policy change. Treat those trials as invalid. Avoid USB charging during
idle tests. The result is a measurement for one interval, never evidence
of a performance gain by itself.

## Matched trials

Use each RAM variant separately. Keep identical network conditions, display brightness, refresh mode, battery band, starting temperature and background sync. Prevent updates during trials. Cool to within 1 °C of the original starting temperature. Alternate baseline and candidate order. Record raw observations, sample count, median and p95, plus p99 where sufficient frames exist. Compare candidate against both adjacent baselines. Repeat at least three sessions per profile. Keep first-run compilation and shader setup separate.

| Test | Method and acceptance evidence |
|---|---|
| Launch and animation | Run 30 cold and 30 warm launches per app with a fixed sequence. Record launch-to-first-frame and fully drawn time. Use Perfetto FrameTimeline to count missed deadlines and app versus SurfaceFlinger delays for five identical scrolling runs. Compare big/little residency, migration and wakeup-to-run delay under touch. |
| Memory | Cycle a fixed app set until memory pressure repeats. Record retained tasks, process restarts, LMKD events, PSI some/full stall deltas, refaults, reclaim, compaction, swap traffic, ZRAM compressed and allocated bytes and backing writes. Repeat with matched swap capacity for LZO-RLE, LZ4 and ZSTD. Reject writeback increases that lack a measured benefit. |
| Sustained performance | Run a repeatable game scene and CPU task for 30 minutes each. Log frame times, CPU cluster and GPU frequencies, thermal status, power and throttling at fixed intervals. Compare the final 10 minutes separately. Leave Power HAL, thermal controls and DVFS enabled. |
| Storage | Use disposable files in a test app directory, never raw partitions. Measure 4 KiB random reads during sequential buffered writes, sync latency and throughput. Compare WBT off/on under the same scheduler first. Test SSG, BFQ, Kyber and MQ-Deadline separately only where offered by the queue and approved for the test device. Preserve fsync. Check filesystem and UFS errors and runtime suspend. |
| Idle and charging | Three matched eight-hour screen-off windows per profile, unplugged. Compare charge-counter change per hour, suspend successes, wake sources and deep-idle residency. Repeat with a controlled mobile signal. Separately log charging temperatures and current at the same starting state of charge. Never bypass a limit. |
| Connectivity | Use an isolated LAN peer for simultaneous upload/download and latency measurements. Record loss, latency percentiles, throughput and reconnects. Test tethering, WireGuard and Bluetooth coexistence under the same load. |

## Rollback

Stop testing on any admission failure. Return to the known working matched kernel, modules and device trees using the prevalidated recovery procedure for that exact firmware. If recovery is uncertain, do not attempt the experiment. Verify boot, encryption, radio, thermal controls and charging again. Selecting baseline in Actions only creates a control build. It never changes a device. Retain failure notes and anonymized summary metrics locally. Do not commit traces.
