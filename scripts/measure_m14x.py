"""Summarize paired read-only snapshots from observe-m14x.sh. No device access."""
import argparse
import json
from math import isfinite
from pathlib import Path
import re

BATTERY = "/sys/class/power_supply/battery/"
PROFILE_NODES = ("/sys/kernel/mm/lru_gen/enabled",
                 "/sys/module/workqueue/parameters/power_efficient",
                 "/sys/block/zram0/comp_algorithm")


def parse_snapshot(text):
    meta, blocks = {}, {}
    current = None
    for line in text.splitlines():
        if line.startswith("/"):
            if line in blocks:
                raise ValueError("duplicate path " + line)
            current = blocks[line] = []
        elif current is None:
            key, value = line.split("=", 1)
            if key in meta:
                raise ValueError("duplicate metadata " + key)
            meta[key] = value
        else:
            current.append(line)
    if meta.get("selinux") != "Enforcing" or meta.get("encryption") != "encrypted":
        raise ValueError("enforcing SELinux and encryption required")
    if not meta.get("kernel"):
        raise ValueError("missing kernel release")
    return meta, {k: v for k, v in blocks.items() if v and "unavailable" not in v}


def counters(blocks):
    result = {}
    for line in blocks.get("/proc/vmstat", []):
        key, value = line.split()
        if key.startswith(("pgscan_", "pgsteal_", "allocstall", "workingset_refault",
                           "pswpin", "pswpout", "compact_")):
            result[key] = int(value)
    for resource in ("memory", "io", "cpu"):
        for line in blocks.get("/proc/pressure/" + resource, []):
            match = re.fullmatch(r"(some|full) .*total=(\d+)", line)
            if match:
                result[f"psi_{resource}_{match[1]}_us"] = int(match[2])
    for name in ("success", "fail"):
        path = "/sys/power/suspend_stats/" + name
        if path in blocks:
            result["suspend_" + name] = int(blocks[path][0])
    return result


def summarize(start, end):
    meta, a = parse_snapshot(start)
    other, b = parse_snapshot(end)
    if meta != other:
        raise ValueError("different kernel or metadata")
    for key in PROFILE_NODES:
        if a.get(key) != b.get(key):
            raise ValueError("runtime profile changed at " + key)
    if not all("/proc/uptime" in x for x in (a, b)):
        raise ValueError("uptime unavailable")
    elapsed = float(b["/proc/uptime"][0].split()[0]) - float(a["/proc/uptime"][0].split()[0])
    if not isfinite(elapsed) or elapsed <= 0:
        raise ValueError("invalid or reversed interval")
    first, last = counters(a), counters(b)
    delta = {k: last[k] - first[k] for k in first.keys() & last.keys()}
    if any(value < 0 for value in delta.values()):
        raise ValueError("counter reset during sample")
    report = {"seconds": round(elapsed, 3), "delta": delta,
              "observed": {key: a.get(key) for key in PROFILE_NODES},
              "mean_discharge_mA": None}
    charge = BATTERY + "charge_counter"
    if all(x.get(BATTERY + "status") == ["Discharging"] and charge in x for x in (a, b)):
        before, after = int(a[charge][0]), int(b[charge][0])
        if before > after >= 0:
            # power_supply reports charge in uAh. A rise or flat gauge is inconclusive.
            report["mean_discharge_mA"] = round((before - after) * 3.6 / elapsed, 3)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start", type=Path)
    parser.add_argument("end", type=Path)
    args = parser.parse_args()
    try:
        report = summarize(args.start.read_text(), args.end.read_text())
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2, sort_keys=True))
