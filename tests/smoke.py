import json
import math
import pathlib
import subprocess

root = pathlib.Path(__file__).resolve().parents[1]
binary = str(root / "bin/mac-scope")
snapshot = json.loads(subprocess.check_output([binary], timeout=30))
assert snapshot["schema_version"] == 1
assert snapshot["sample_seconds"] >= 1
assert 0 <= snapshot["cpu"]["busy_percent"] <= 100
assert snapshot["coverage"]["enumerated_processes"] >= snapshot["coverage"]["readable_processes"] > 0
assert snapshot["memory"]["total_bytes"] > 0
for row in snapshot["processes"]:
    for key in ("cpu_percent", "disk_read_bytes_per_second", "disk_write_bytes_per_second"):
        assert row[key] is None or math.isfinite(row[key]) and row[key] >= 0
action = json.loads(subprocess.check_output([binary, "--alfred"], timeout=30))
assert "Mac Scope" in action["update"]["ids"]["report"]["text"]
assert 0 <= action["update"]["ids"]["cpuBar"]["progress"] <= 1
with subprocess.Popen([binary, "--watch"], stdout=subprocess.PIPE, text=True) as watch:
    try:
        first = json.loads(watch.stdout.readline())
        second = json.loads(watch.stdout.readline())
        assert second["timestamp"] >= first["timestamp"]
    finally:
        watch.terminate()
        watch.wait(timeout=5)
assert subprocess.run([binary, "--invalid"], capture_output=True).returncode == 2
print("PASS: JSON snapshot, rates, UI actions, streaming JSONL and invalid option checks")
