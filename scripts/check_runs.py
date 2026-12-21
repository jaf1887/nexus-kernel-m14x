"""Resume read-only Nexus Actions checks, with a shared local request budget."""
import argparse
from email.utils import parsedate_to_datetime
import json
import os
from pathlib import Path
import sqlite3
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.github.com/repos/jaf1887/nexus-kernel-m14x/actions/runs/"
INTERVAL = 1.55  # At most 39 starts in any rolling minute, including retries.


def retry_delay(error, attempt, now):
    headers = error.headers
    exhausted = headers.get("X-RateLimit-Remaining") == "0"
    value = headers.get("Retry-After", "")
    if error.code != 429 and not (error.code == 403 and (exhausted or value)):
        return None
    delay = 2 ** (attempt + 1)
    if value:
        try:
            delay = max(delay, float(value))
        except ValueError:
            delay = max(delay, parsedate_to_datetime(value).timestamp() - now)
    if exhausted:
        delay = max(delay, float(headers.get("X-RateLimit-Reset", 0)) - now + 1)
    return delay


class Monitor:
    def __init__(self, db, *, api=API):
        self.api = api
        self.db = db
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS budget (id INTEGER PRIMARY KEY, ready REAL)")
            db.execute("INSERT OR IGNORE INTO budget VALUES (1, 0)")
            db.execute("CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, data TEXT)")

    def reserve(self):
        while True:
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                ready = self.db.execute("SELECT ready FROM budget WHERE id=1").fetchone()[0]
                now = time.time()
                if now >= ready:
                    self.db.execute("UPDATE budget SET ready=? WHERE id=1", (now + INTERVAL,))
                    return
            time.sleep(ready - now)

    def request(self, path):
        req = urllib.request.Request(self.api + path, headers={"Accept": "application/vnd.github+json"})
        if token := os.environ.get("GH_TOKEN"):
            req.add_unredirected_header("Authorization", "Bearer " + token)
        for attempt in range(5):
            self.reserve()
            try:
                with urllib.request.urlopen(req, timeout=30) as response:
                    return json.load(response)
            except urllib.error.HTTPError as error:
                delay = retry_delay(error, attempt, time.time())
                if delay is None:
                    raise
                with self.db:
                    self.db.execute("UPDATE budget SET ready=max(ready,?) WHERE id=1",
                                    (time.time() + delay,))
                if attempt == 4:
                    raise

    def save(self, run_id, state):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO runs VALUES (?,?)", (run_id, json.dumps(state)))

    def check(self, run_id):
        row = self.db.execute("SELECT data FROM runs WHERE id=?", (run_id,)).fetchone()
        previous = json.loads(row[0]) if row else {}
        # Check the latest attempt even for completed runs. GitHub can rerun the same id.
        run = self.request(str(run_id))
        if run["id"] != run_id:
            raise ValueError("run id mismatch")
        state = {k: run[k] for k in ("id", "head_sha", "display_title", "run_attempt",
                                     "status", "conclusion", "updated_at", "html_url")}
        if run["status"] == "completed" and previous.get("artifacts") and all(
                previous.get(k) == v for k, v in state.items()):
            return previous
        self.save(run_id, state)
        if run["status"] == "completed":
            result = self.request(f"{run_id}/artifacts?per_page=100")
            if result["total_count"] != len(result["artifacts"]):
                raise ValueError("artifact list is incomplete")
            state["artifacts"] = [{k: a.get(k) for k in ("id", "name", "digest", "expires_at")}
                                  for a in result["artifacts"]]
            self.save(run_id, state)
        return state


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=int, nargs="+")
    args = parser.parse_args()
    folder = ROOT / "work-audit"
    db_path = folder / "actions.sqlite"
    if db_path.resolve() != db_path:
        parser.error("redirected state path")
    folder.mkdir(exist_ok=True)
    db = sqlite3.connect(db_path)
    try:
        monitor = Monitor(db)
        for run_id in dict.fromkeys(args.runs):
            print(json.dumps(monitor.check(run_id), indent=2))
    finally:
        db.close()
