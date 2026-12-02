"""Reject incomplete, mixed or changed downloads before publishing anything."""

import importlib.util
import json
import sys
import tempfile
from pathlib import Path

scripts = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(scripts))
spec = importlib.util.spec_from_file_location("myaku_release", scripts / "release.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def rejected(directory):
    try:
        release.verified_assets(directory, "0.1.123", "a" * 40)
    except RuntimeError:
        return
    raise AssertionError("Invalid release artifacts were accepted")


with tempfile.TemporaryDirectory() as temporary:
    directory = Path(temporary)
    for arch in ("arm64", "x86_64"):
        prefix = f"myaku-0.1.123-macos-{arch}"
        files = {}
        for suffix in (".alfredworkflow", ".tar.gz"):
            asset = directory / (prefix + suffix)
            asset.write_bytes(b"test artifact")
            files[asset.name] = release.digest(asset)
        manifest = directory / (prefix + ".json")
        manifest.write_text(
            json.dumps(
                {"architecture": arch, "version": "0.1.123", "commit": "a" * 40, "files": files}
            )
        )
        if arch == "arm64":
            rejected(directory)
    assert len(release.verified_assets(directory, "0.1.123", "a" * 40)) == 6
    asset.write_bytes(b"changed after build")
    rejected(directory)
    asset.write_bytes(b"test artifact")
    data = json.loads(manifest.read_text())
    data["commit"] = "b" * 40
    manifest.write_text(json.dumps(data))
    rejected(directory)
print("PASS: release requires both architectures, matching source commits and intact checksums")
