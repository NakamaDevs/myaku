import json
import math
import pathlib
import subprocess

root = pathlib.Path(__file__).resolve().parents[1]
binary = str(root / "bin/myaku")
snapshot = json.loads(subprocess.check_output([binary], timeout=30))
assert snapshot["schema_version"] == 1
assert snapshot["sample_seconds"] >= 1
assert 0 <= snapshot["cpu"]["busy_percent"] <= 100
assert (
    snapshot["coverage"]["enumerated_processes"] >= snapshot["coverage"]["readable_processes"] > 0
)
assert snapshot["memory"]["total_bytes"] > 0
for row in snapshot["processes"]:
    for key in ("cpu_percent", "disk_read_bytes_per_second", "disk_write_bytes_per_second"):
        assert row[key] is None or math.isfinite(row[key]) and row[key] >= 0
action = json.loads(subprocess.check_output([binary, "--alfred"], timeout=30))
assert "Memory" in action["update"]["ids"]["statusTitle"]["text"]
assert 0 <= action["update"]["ids"]["cpuBar"]["progress"] <= 1
assert action["update"]["ids"]["processes"]["data"]["src"]
assert len(action["update"]["ids"]["processes"]["data"]["src"]) <= 8
ui = json.loads((root / "Myaku.alfredui/ui.json").read_text())


def ids(node):
    if isinstance(node, dict):
        if "id" in node:
            yield node["id"]
        for value in node.values():
            yield from ids(value)
    elif isinstance(node, list):
        for value in node:
            yield from ids(value)


assert set(action["update"]["ids"]) <= set(ids(ui))


def component(node, wanted):
    if isinstance(node, dict):
        if node.get("id") == wanted:
            return node
        for value in node.values():
            if found := component(value, wanted):
                return found
    elif isinstance(node, list):
        for value in node:
            if found := component(value, wanted):
                return found


for button, field, title in [
    ("sortCPU", "processCPU.text", "CPU"),
    ("sortMemory", "processMemory.text", "memory"),
    ("sortWrites", "processWrites.text", "writes"),
]:
    # Execute the exact pulse arguments wired to each UI button, not a separate test-only route.
    pulse_args = component(ui, button)["events"][0]["action"]["src"]["pulse"]["args"]
    sorted_action = json.loads(subprocess.check_output([binary, *pulse_args], timeout=30))[
        "update"
    ]["ids"]
    assert title in sorted_action["processTitle"]["text"]
    values = [
        float(row[field].split()[0].removesuffix("%"))
        for row in sorted_action["processes"]["data"]["src"]
        if row[field] != "—"
    ]
    assert values == sorted(values, reverse=True), (button, values)
    assert sorted_action[button + "Tab"]["border"]["width"] == 1
with subprocess.Popen([binary, "--watch"], stdout=subprocess.PIPE, text=True) as watch:
    try:
        first = json.loads(watch.stdout.readline())
        second = json.loads(watch.stdout.readline())
        assert second["timestamp"] >= first["timestamp"]
    finally:
        watch.terminate()
        watch.wait(timeout=5)
assert subprocess.run([binary, "--invalid"], check=False, capture_output=True).returncode == 2
print(
    "PASS: JSON snapshot, rates, UI actions, all three sort-button routes, streaming JSONL and invalid option checks"
)
