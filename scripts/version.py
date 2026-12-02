"""Keep the CLI, workflow and release artifacts on the same version."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def channel():
    value = os.environ.get("MYAKU_CHANNEL")
    if value is None:
        branch = subprocess.check_output(
            ["git", "branch", "--show-current"], cwd=ROOT, text=True
        ).strip()
        value = "rc" if branch == "dev" else "stable"
    if value not in ("stable", "rc"):
        raise ValueError("MYAKU_CHANNEL must be stable or rc")
    return value


def version():
    default = (ROOT / "VERSION").read_text().strip() + ("-rc.0" if channel() == "rc" else "")
    value = os.environ.get("MYAKU_VERSION", default)
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-rc\.\d+)?", value):
        raise ValueError("MYAKU_VERSION must be numeric SemVer, optionally with -rc.N")
    if ("-rc." in value) != (channel() == "rc"):
        raise ValueError("Version does not match MYAKU_CHANNEL")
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
