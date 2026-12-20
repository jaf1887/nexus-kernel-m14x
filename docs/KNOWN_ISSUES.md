# Known issues

- **Nexus Manager 35307 is incompatible with the r3 built-in signer check.** All five variants failed the [certificate comparison](DZI1.md#manager-pairing-result). Keep a working manager.

- The BakaSU manager revision failed to compile with the pinned SUSFS dependency in [Build #12](https://github.com/jaf1887/nexus-kernel-m14x/actions/runs/50647890358). Run130 profiles retain the original revision. The [DZI1 release trial](DZI1.md) is separate. See [validation results](OPTIMIZATION.md).

- The alternate Image workflow requires a [reference configuration](../configs/README.md) absent from main. Run130 generates its own.
- The earlier [SUSFS patch failure](RUN130_BUILD1_SUSFS_FAILURE.md) illustrates context drift. Inspect rejected hunks before retrying.
- The local 35308 output configuration examined during migration lacked baseband_guard in CONFIG_LSM. It fails Run130 preflight. This observation applies only to that local output.
- Some Project-24 changes remain unported. No complete hardware or stability result establishes compatibility for this revision.
