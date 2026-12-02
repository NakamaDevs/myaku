"""Check downloaded archives without making network requests or running their code."""

import hashlib
import io
import json
import plistlib
import sys
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import update
from workflow import BUNDLE, REQUIRED_FILES


def rejected(call):
    try:
        call()
    except RuntimeError:
        return
    raise AssertionError("Unsafe release input was accepted")


def archive(info, extra=None):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("info.plist", plistlib.dumps(info))
        z.writestr("Myaku.alfredui/ui.json", "{}")
        z.writestr("Myaku.alfredui/myaku", "fixture, never executed")
        if extra:
            z.writestr(extra, "unexpected")
    return data.getvalue()


value = "9.9.9"
name = "myaku-9.9.9-macos-arm64.alfredworkflow"
release = {"tag_name": "v9.9.9", "draft": False, "prerelease": False}
package = archive({"bundleid": BUNDLE, "version": value})
manifest = {
    "version": value,
    "architecture": "arm64",
    "channel": "stable",
    "files": {name: hashlib.sha256(package).hexdigest()},
}
manifest_name = "myaku-9.9.9-macos-arm64.json"
files = {name: package, manifest_name: json.dumps(manifest).encode()}
files["SHA256SUMS"] = "".join(
    f"{hashlib.sha256(data).hexdigest()}  {filename}\n" for filename, data in files.items()
).encode()
with patch.object(update, "asset", side_effect=lambda _release, filename: files[filename]):
    assert update.verified_package(release, "arm64", "stable") == (package, value)
    rejected(lambda: update.verified_package(release, "arm64", "rc"))
    files[name] = b"changed after publication"
    rejected(lambda: update.verified_package(release, "arm64", "stable"))
with tempfile.TemporaryDirectory() as temporary:
    stage = Path(temporary)
    update.unpack(package, stage, value, "stable")
    assert {str(p.relative_to(stage)) for p in stage.rglob("*") if p.is_file()} == set(
        REQUIRED_FILES
    )
    rejected(lambda: update.unpack(package, stage, value, "rc"))
    rejected(
        lambda: update.unpack(
            archive({"bundleid": BUNDLE, "version": value}, "../escape"), stage, value, "stable"
        )
    )
with patch.object(
    update, "fetch", return_value=json.dumps({**release, "prerelease": True}).encode()
):
    rejected(lambda: update.latest("stable"))
with patch.object(
    update,
    "fetch",
    return_value=json.dumps(
        [release, {**release, "tag_name": "v9.9.9-rc.1", "prerelease": True}]
    ).encode(),
):
    assert update.latest("rc")["tag_name"] == "v9.9.9-rc.1"
print("PASS: release checksums, stable/RC separation, archive contents and path traversal checks")
