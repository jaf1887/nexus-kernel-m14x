"""Read-only incremental release review. No downloads, builds or device access."""
from contextlib import closing
import json
import sqlite3
from urllib.parse import quote

from check_runs import Monitor, ROOT

UPSTREAM = "MrPankaj24/Project-24"
NEXUS = "jaf1887/nexus-kernel-m14x"
LEGACY = "jaf1887/ReCoreUI-Nexus-M14-5G"


def release(fetch, repo):
    for page in range(1, 6):
        rows = fetch(f"{repo}/releases?per_page=50&page={page}")
        for row in rows:
            if row["draft"]:
                continue
            assets = {item["name"]: item.get("digest") for item in row["assets"]}
            if not any("m14x" in n.lower() and "bakasu" in n.lower()
                       and n.lower().endswith(".zip") for n in assets):
                continue
            tag = row["tag_name"]
            ref = fetch(f"{repo}/git/ref/tags/{quote(tag, safe='')}")["object"]
            return dict(tag=tag, target=ref["sha"], assets=assets,
                        prerelease=row["prerelease"], url=row["html_url"])
        if len(rows) < 50:
            break
    raise ValueError("missing public m14x BakaSU release in " + repo)


def changes(current, tag, target, assets):
    result = []
    if current["tag"] != tag:
        result.append("tag")
    if current["target"] != target:
        result.append("tag target")
    result.extend(sorted(name for name in assets.keys() | current["assets"].keys()
                         if not assets.get(name) or assets[name] != current["assets"].get(name)))
    return result


def review(db, progress):
    fetch = Monitor(db, api="https://api.github.com/repos/").request
    baseline = progress["daily_review"]
    nexus = progress["github_dzi1"]
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS release_checks "
                   "(task TEXT PRIMARY KEY, checked TEXT, report TEXT)")
    report = {}

    def checkpoint(task, data):
        with db:
            db.execute("INSERT OR REPLACE INTO release_checks VALUES (?,datetime('now'),?)",
                       (task, json.dumps(data)))
        report[task] = data

    for repo, key, tag, target in (
        (UPSTREAM, "project24", baseline["project24_tag"], baseline["project24_head"]),
        (NEXUS, "nexus", nexus["tag"], nexus["target"]),
    ):
        current = release(fetch, repo)
        delta = changes(current, tag, target, baseline[key + "_assets"])
        if repo == NEXUS and current["prerelease"] != nexus["prerelease"]:
            delta.append("release status")
        checkpoint(key, dict(tag=current["tag"], url=current["url"], changes=delta))
    head = fetch(UPSTREAM + "/commits?per_page=1")[0]["sha"]
    checkpoint("source", dict(head=head, changed=head != baseline["project24_head"]))
    for repo, path, key in ((UPSTREAM, "op_.yml", "build"),
                            (LEGACY, "project24-daily.yml", "legacy_schedule")):
        suffix = "&event=schedule" if repo == LEGACY else ""
        rows = fetch(f"{repo}/actions/workflows/{path}/runs?per_page=1{suffix}")["workflow_runs"]
        checkpoint(key, {k: rows[0][k] for k in ("html_url", "created_at", "status",
                         "conclusion", "head_sha")} if rows else {"status": "no runs"})
    return report


if __name__ == "__main__":
    path = ROOT / "work-audit" / "actions.sqlite"
    if path.resolve() != path or path.is_symlink():
        raise SystemExit("redirected state path")
    path.parent.mkdir(exist_ok=True)
    with closing(sqlite3.connect(path)) as db:
        result = review(db, json.loads((ROOT / "PROGRESS.json").read_bytes()))
    print(json.dumps(result, indent=2))
    if result["source"]["changed"] or any(result[k]["changes"] for k in ("project24", "nexus")):
        raise SystemExit(2)
    if any(result[k].get("conclusion") != "success" for k in ("build", "legacy_schedule")):
        raise SystemExit(3)
