"""Keep the CLI, workflow and release artifacts on the same version."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def version():
    value = os.environ.get("MYAKU_VERSION", (ROOT / "VERSION").read_text().strip())
    if not re.fullmatch(r"\d+\.\d+\.\d+", value):
        raise ValueError("MYAKU_VERSION must be a three-part numeric version")
    return value


def commit():
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


if __name__ == "__main__":
    if sys.argv[1:] == ["--swift"]:
        print("enum BuildInfo {")
        print("    static let version = " + json.dumps(version()))
        print("    static let commit = " + json.dumps(commit()))
        print("}")
    else:
        print(version())
