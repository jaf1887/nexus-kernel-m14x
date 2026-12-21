# Known issues

## Manager compatibility

- **Project 24 and upstream BakaSU** use a different Manager certificate from Nexus. Keep your working Manager installed. The preview uses the same Android package name and cannot coexist under that name. A higher installed version code also prevents a normal downgrade.
- **DZI1 r3** rejected all five earlier rebranded APKs in the [certificate comparison](DZI1.md#manager-pairing-result).
- **Build 20** expects the separate Nexus certificate. The ARM64 NexusV2 preview passes that static check. Runtime authentication remains untested.

For a read-only check from the D drive checkout in WSL, run
`python3 -B scripts/check_manager20.py PATH_TO_ARM64_PREVIEW.apk`.
This requires one USB-authorized M14, ADB, Java, aapt, the pinned Build 20
archive and SDK apksigner JAR in the private audit directory. It checks
the APK signatures and version codes, then discards the temporary APK
copy. Exit 2 reports an update conflict. Exit 0 does not certify a boot
or authorize installation.

## Other issues


- The BakaSU manager revision failed to compile with the pinned SUSFS dependency in [Build #12](https://github.com/jaf1887/nexus-kernel-m14x/actions/runs/50647890358). Run130 profiles retain the original revision. The [DZI1 release trial](DZI1.md) is separate. See [validation results](OPTIMIZATION.md).

- The alternate Image workflow requires a [reference configuration](../configs/README.md) absent from main. Run130 generates its own.
- The earlier [SUSFS patch failure](RUN130_BUILD1_SUSFS_FAILURE.md) illustrates context drift. Inspect rejected hunks before retrying.
- The local 35308 output configuration examined during migration lacked baseband_guard in CONFIG_LSM. It fails Run130 preflight. This observation applies only to that local output.
- Some Project-24 changes remain unported. No complete hardware or stability result establishes compatibility for this revision.
