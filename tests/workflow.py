import importlib.util
import os
import pathlib
import plistlib
import struct
import sys
import tempfile
import zipfile
from unittest.mock import patch

path = pathlib.Path(__file__).resolve().parents[1] / "scripts/workflow.py"
sys.path.insert(0, str(path.parent))
spec = importlib.util.spec_from_file_location("workflow", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
stage, archive = module.package()
expected = module.metadata()
with zipfile.ZipFile(archive) as packaged:
    assert set(packaged.namelist()) == set(module.REQUIRED_FILES) | {"icon.png"}
    assert not any(name.endswith((".py", ".sh")) for name in packaged.namelist())
    icon = packaged.read("icon.png")
    assert icon.startswith(b"\x89PNG\r\n\x1a\n")
    assert min(struct.unpack(">II", icon[16:24])) >= 256
with tempfile.TemporaryDirectory() as temp:
    target = module.install(stage, pathlib.Path(temp))
    info = plistlib.load((target / "info.plist").open("rb"))
    assert info["objects"][0]["config"]["keyword"] == expected["objects"][0]["config"]["keyword"]
    assert info["version"] == expected["version"]
    assert info["objects"][2]["config"]["launchmode"] == 0
    info["variables"] = {"custom": "preserve me"}
    with (target / "info.plist").open("wb") as f:
        plistlib.dump(info, f)
    (target / "user-note.txt").write_text("preserve me")
    assert module.install(stage, pathlib.Path(temp)) == target
    updated = plistlib.load((target / "info.plist").open("rb"))
    assert updated["variables"] == info["variables"]
    assert (target / "user-note.txt").read_text() == "preserve me"
    assert len(list(pathlib.Path(temp).glob("user.workflow.*"))) == 1
    # Installing a published archive must retain its version, not the checkout's version.
    with (stage / "info.plist").open("wb") as f:
        plistlib.dump({**expected, "version": "9.9.9"}, f)
    module.install(stage, pathlib.Path(temp))
    assert plistlib.load((target / "info.plist").open("rb"))["version"] == "9.9.9"
    other = "stable" if expected["bundleid"].endswith(".rc") else "rc"
    other_version = "8.8.8" + ("-rc.1" if other == "rc" else "")
    with patch.dict(os.environ, {"MYAKU_CHANNEL": other, "MYAKU_VERSION": other_version}):
        other_stage, _ = module.package()
        other_target = module.install(other_stage, pathlib.Path(temp))
    assert other_target != target
    assert plistlib.load((target / "info.plist").open("rb"))["version"] == "9.9.9"
    assert len(list(pathlib.Path(temp).glob("user.workflow.*"))) == 2
print(
    "PASS: workflow keyword, in-Alfred mode, install/update, backup and user configuration preservation"
)
