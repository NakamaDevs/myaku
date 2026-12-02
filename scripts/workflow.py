"""Package and install only Myaku's own Alfred workflow."""

import argparse
import datetime
import json
import os
import pathlib
import plistlib
import shutil
import uuid
import zipfile

from version import channel, version

ROOT = pathlib.Path(__file__).resolve().parents[1]
BUNDLE = "dev.nakamadevs.myaku"
REQUIRED_FILES = ("info.plist", "Myaku.alfredui/ui.json", "Myaku.alfredui/myaku")
KEYWORD, EXTERNAL, VIEW = "MYAKU-KEYWORD", "MYAKU-EXTERNAL", "MYAKU-VIEW"


def metadata():
    rc = channel() == "rc"
    keyword = "myaku-rc" if rc else "myaku"
    name = "Myaku RC" if rc else "Myaku"
    connection = [
        {"destinationuid": VIEW, "modifiers": 0, "modifiersubtext": "", "vitoclose": False}
    ]
    return {
        "bundleid": BUNDLE + (".rc" if rc else ""),
        "name": name,
        "createdby": "Hector De Diego / NakamaDevs",
        "description": "Your Mac's pulse: CPU, memory, swap and process disk activity.",
        "webaddress": "https://github.com/nakamadevs/myaku",
        "version": version(),
        "disabled": False,
        "readme": f"Type {keyword} in Alfred and press Return. This workflow only reads local resource counters.",
        "connections": {KEYWORD: connection, EXTERNAL: connection},
        "objects": [
            {
                "uid": KEYWORD,
                "type": "alfred.workflow.input.keyword",
                "version": 1,
                "config": {
                    "keyword": keyword,
                    "argumenttype": 2,
                    "withspace": False,
                    "text": name,
                    "subtext": "CPU, memory, swap and disk activity",
                    "skipuniversalaction": True,
                },
            },
            {
                "uid": EXTERNAL,
                "type": "alfred.workflow.trigger.external",
                "version": 1,
                "config": {"triggerid": "show", "availableviaurlhandler": True},
            },
            {
                "uid": VIEW,
                "type": "alfred.workflow.userinterface.alfredui",
                "version": 1,
                "config": {"path": "Myaku.alfredui", "launchmode": 0, "stackview": not rc},
            },
        ],
        "uidata": {
            KEYWORD: {"xpos": 40, "ypos": 40},
            EXTERNAL: {"xpos": 40, "ypos": 180},
            VIEW: {"xpos": 320, "ypos": 40},
        },
    }


def package():
    stage = ROOT / ".build/workflow"
    stage.mkdir(parents=True, exist_ok=True)
    with (stage / "info.plist").open("wb") as f:
        plistlib.dump(metadata(), f)
    # Explicit file list prevents stale binaries or local exports entering the package.
    ui = stage / "Myaku.alfredui"
    ui.mkdir(exist_ok=True)
    for name in ("ui.json", "myaku"):
        shutil.copy2(ROOT / "Myaku.alfredui" / name, ui / name)
    ui_data = json.loads((ui / "ui.json").read_text())
    info = metadata()
    ui_data["bundleid"] = info["bundleid"]
    ui_data["iconpath"] = "../icon.png"
    ui_data["window"]["title"] = info["name"]

    def set_name(node):
        if isinstance(node, dict):
            if node.get("id") == "appName":
                node["text"] = info["name"]
            for value in node.values():
                set_name(value)
        elif isinstance(node, list):
            for value in node:
                set_name(value)

    set_name(ui_data)
    (ui / "ui.json").write_text(json.dumps(ui_data, indent=2, ensure_ascii=False) + "\n")
    shutil.copy2(ROOT / "icon.png", stage / "icon.png")
    output = ROOT / "dist/Myaku.alfredworkflow"
    output.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in (stage / "info.plist", ui / "ui.json", ui / "myaku", stage / "icon.png"):
            archive.write(file, file.relative_to(stage))
    return stage, output


def workflows_directory():
    if value := os.environ.get("ALFRED_WORKFLOWS_DIR"):
        return pathlib.Path(value).expanduser()
    prefs = (
        pathlib.Path.home() / "Library/Preferences/com.runningwithcrayons.Alfred-Preferences.plist"
    )
    config = plistlib.load(prefs.open("rb")) if prefs.exists() else {}
    if sync := config.get("syncfolder"):
        return pathlib.Path(sync).expanduser() / "Alfred.alfredpreferences/workflows"
    return (
        pathlib.Path.home()
        / "Library/Application Support/Alfred/Alfred.alfredpreferences/workflows"
    )


def install(stage, directory, backup=True):
    with (stage / "info.plist").open("rb") as stream:
        info = plistlib.load(stream)
    bundle = info.get("bundleid")
    if bundle not in (BUNDLE, BUNDLE + ".rc"):
        raise RuntimeError("The downloaded workflow is not Myaku.")
    for relative in ("Myaku.alfredui/ui.json", "Myaku.alfredui/myaku"):
        if not (stage / relative).is_file():
            raise RuntimeError(f"Workflow is missing {relative}")
    if not directory.is_dir():
        raise RuntimeError(
            "Alfred workflows directory not found. Set ALFRED_WORKFLOWS_DIR to the correct workflows directory."
        )
    # Find by bundle ID so an earlier manual import is updated instead of duplicated.
    matches = []
    for info_path in directory.glob("*/info.plist"):
        with info_path.open("rb") as f:
            if plistlib.load(f).get("bundleid") == bundle:
                matches.append(info_path.parent)
    if len(matches) > 1:
        raise RuntimeError(
            "Multiple Myaku installations found; resolve duplicates before updating."
        )
    target = matches[0] if matches else directory / f"user.workflow.{bundle}"
    if target.is_symlink() or (target.exists() and not matches):
        raise RuntimeError("Refusing to overwrite an unrecognized workflow or symlink.")
    if target.exists():
        if backup:
            stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
            saved = ROOT / ".build/workflow-backups" / (stamp + "-" + uuid.uuid4().hex[:8])
            shutil.copytree(target, saved)
            print(f"Previous workflow backed up to {saved}")
        with (target / "info.plist").open("rb") as f:
            previous = plistlib.load(f)
        for key in ("disabled", "variables", "userconfigurationconfig"):
            if key in previous:
                info[key] = previous[key]
    else:
        target.mkdir()
    # Write each managed file atomically. Preserve unrelated user-added workflow files.
    managed = ["Myaku.alfredui/ui.json", "Myaku.alfredui/myaku"]
    if (stage / "icon.png").is_file():
        managed.append("icon.png")
    for relative in managed:
        destination = target / relative
        destination.parent.mkdir(exist_ok=True)
        temporary = destination.with_name(destination.name + ".new")
        if destination.is_symlink() or temporary.is_symlink() or destination.parent.is_symlink():
            raise RuntimeError("Refusing to overwrite symlinked workflow content.")
        shutil.copy2(stage / relative, temporary)
        os.replace(temporary, destination)
    temporary = target / "info.plist.new"
    if temporary.is_symlink() or (target / "info.plist").is_symlink():
        raise RuntimeError("Refusing to overwrite symlinked workflow metadata.")
    with temporary.open("wb") as f:
        plistlib.dump(info, f)
    os.replace(temporary, target / "info.plist")
    keyword = next(
        obj["config"]["keyword"]
        for obj in info["objects"]
        if obj["type"] == "alfred.workflow.input.keyword"
    )
    print(
        f"Installed {info['name']} {info['version']} in {target}. Open Alfred, type {keyword}, then press Return."
    )
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["package", "install"])
    parser.add_argument(
        "--no-backup",
        action="store_true",
        help="RC watcher only: keep the initial backup instead of backing up every edit",
    )
    args = parser.parse_args()
    stage, output = package()
    if args.action == "install":
        if args.no_backup and channel() != "rc":
            parser.error("--no-backup is only allowed for the RC development watcher")
        install(stage, workflows_directory(), backup=not args.no_backup)
    else:
        print(output)
