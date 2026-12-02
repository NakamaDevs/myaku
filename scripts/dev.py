"""Watch source files and reopen Myaku RC after a change. Stable is untouched."""

import argparse
import os
import subprocess
import sys
import time

from version import ROOT


def snapshot():
    files = list((ROOT / "Sources").glob("*"))
    files += [
        ROOT / name
        for name in (
            "Myaku.alfredui/ui.json",
            "scripts/ui.py",
            "scripts/workflow.py",
            "scripts/version.py",
            "icon.png",
            "VERSION",
        )
    ]
    return {
        str(p.relative_to(ROOT)): (p.stat().st_mtime_ns, p.stat().st_size)
        for p in files
        if p.is_file()
    }


def needs_build(changed):
    return any(
        name.startswith("Sources/") or name in ("VERSION", "scripts/version.py") for name in changed
    )


def refresh(changed, first=False):
    if "scripts/ui.py" in changed:
        subprocess.run([sys.executable, "scripts/ui.py"], cwd=ROOT, check=True)
    if first or needs_build(changed):
        subprocess.run(["sh", "build.sh"], cwd=ROOT, check=True)
    command = [sys.executable, "scripts/workflow.py", "install"]
    if not first:
        command.append("--no-backup")
    subprocess.run(command, cwd=ROOT, check=True)
    subprocess.run(["open", "alfred://runtrigger/dev.nakamadevs.myaku.rc/show/"], check=True)
    print("Myaku RC refreshed. Stable Myaku was not changed.", flush=True)


if __name__ == "__main__":
    os.environ["MYAKU_CHANNEL"] = "rc"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Build, install and open RC once")
    args = parser.parse_args()
    try:
        refresh(set(), first=True)
        previous = snapshot()
        while not args.once:
            time.sleep(1)
            current = snapshot()
            changed = {
                name
                for name in current.keys() | previous.keys()
                if current.get(name) != previous.get(name)
            }
            if not changed:
                continue
            time.sleep(0.4)
            if snapshot() != current:
                continue
            try:
                refresh(changed)
            except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
                print(f"RC refresh failed: {error}. Fix the file and save again.", file=sys.stderr)
            previous = snapshot()
    except KeyboardInterrupt:
        print("\nStopped watching Myaku RC.")
