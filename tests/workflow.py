import importlib.util
import pathlib
import plistlib
import sys
import tempfile

path = pathlib.Path(__file__).resolve().parents[1] / "scripts/workflow.py"
sys.path.insert(0, str(path.parent))
spec = importlib.util.spec_from_file_location("workflow", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
stage, archive = module.package()
with tempfile.TemporaryDirectory() as temp:
    target = module.install(stage, pathlib.Path(temp))
    info = plistlib.load((target / "info.plist").open("rb"))
    assert info["objects"][0]["config"]["keyword"] == "myaku"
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
print(
    "PASS: workflow keyword, in-Alfred mode, install/update, backup and user configuration preservation"
)
