"""Exercise real history persistence, bounded retention and export in a temporary directory."""

import fcntl
import json
import os
import stat
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

with tempfile.TemporaryDirectory() as tmp:
    directory = Path(tmp) / "history"
    env = dict(os.environ, MYAKU_HISTORY_DIR=str(directory))

    def run(command):
        result = subprocess.run(
            [str(ROOT / "bin/myaku"), command], env=env, text=True, capture_output=True, check=True
        )
        return json.loads(result.stdout) if result.stdout.strip() else None

    assert run("--history-export")["samples"] == []
    assert run("--history-record")["saved"] is True
    assert run("--history-record")["saved"] is False
    saved = list(directory.glob("*.json"))
    assert len(saved) == 1
    assert stat.S_IMODE(saved[0].stat().st_mode) == 0o600
    assert stat.S_IMODE(directory.stat().st_mode) == 0o700
    export = run("--history-export")
    sample = export["samples"][0]
    assert len(sample["processes"]) <= 20
    assert all(len(pids) <= 5 for pids in sample["leaders"].values())
    assert sample["history_schema_version"] == 1
    assert "observed_disk" in sample and "coverage" in sample and "warnings" in sample
    assert sample["sample_seconds"] > 0
    assert all("arguments" not in row and "path" not in row for row in sample["processes"])
    assert export["retention"]["max_bytes"] == 10 * 1024 * 1024
    assert export["notes"]

    # Old samples expire even if no new sample is recorded.
    old = directory / f"{int((time.time() - 8 * 86400) * 1000):016d}.json"
    old.write_text("{}")
    run("--history-export")
    assert not old.exists()

    # Drop the oldest samples when total storage exceeds the budget.
    large = []
    for age in (180, 120):
        path = directory / f"{int((time.time() - age) * 1000):016d}.json"
        path.write_text(json.dumps({"padding": "x" * (6 * 1024 * 1024)}))
        large.append(path)
    run("--history-export")
    assert not large[0].exists() and large[1].exists()
    assert sum(p.stat().st_size for p in directory.glob("*.json")) <= 10 * 1024 * 1024

    # Concurrent callers must not overwrite each other's snapshots.
    with (directory / ".lock").open("r+") as lock:
        fcntl.lockf(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        blocked = subprocess.run(
            [str(ROOT / "bin/myaku"), "--history-export"],
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        assert blocked.returncode == 1 and "busy" in blocked.stderr

    run("--history-clear")
    assert run("--history-export")["samples"] == []

print(
    "PASS: history throttling, compact process selection, permissions, age/size retention and export/clear"
)
