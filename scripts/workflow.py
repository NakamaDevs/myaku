"""Package and install only Myaku's own Alfred workflow."""

import argparse
import datetime
import os
import pathlib
import plistlib
import shutil
import uuid
import zipfile

from version import version

ROOT = pathlib.Path(__file__).resolve().parents[1]
BUNDLE = "dev.nakamadevs.myaku"
KEYWORD, EXTERNAL, VIEW = "MYAKU-KEYWORD", "MYAKU-EXTERNAL", "MYAKU-VIEW"


def metadata():
    connection = [
        {"destinationuid": VIEW, "modifiers": 0, "modifiersubtext": "", "vitoclose": False}
    ]
    return {
        "bundleid": BUNDLE,
        "name": "Myaku",
        "createdby": "Hector De Diego / NakamaDevs",
        "description": "Your Mac's pulse: CPU, memory, swap and process disk activity.",
        "webaddress": "https://github.com/nakamadevs/myaku",
        "version": version(),
        "disabled": False,
        "readme": "Type myaku in Alfred and press Return. This workflow only reads local resource counters.",
        "connections": {KEYWORD: connection, EXTERNAL: connection},
        "objects": [
            {
                "uid": KEYWORD,
                "type": "alfred.workflow.input.keyword",
                "version": 1,
                "config": {
                    "keyword": "myaku",
                    "argumenttype": 2,
                    "withspace": False,
                    "text": "Myaku — your Mac's pulse",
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
                "config": {"path": "Myaku.alfredui", "launchmode": 0, "stackview": True},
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
    output = ROOT / "dist/Myaku.alfredworkflow"
    output.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in (stage / "info.plist", ui / "ui.json", ui / "myaku"):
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


def install(stage, directory):
    if not directory.is_dir():
        raise RuntimeError(
            "Alfred workflows directory not found. Set ALFRED_WORKFLOWS_DIR to the correct workflows directory."
        )
    # Find by bundle ID so an earlier manual import is updated instead of duplicated.
    matches = []
    for info in directory.glob("*/info.plist"):
        with info.open("rb") as f:
            if plistlib.load(f).get("bundleid") == BUNDLE:
                matches.append(info.parent)
    if len(matches) > 1:
        raise RuntimeError(
            "Multiple Myaku installations found; resolve duplicates before updating."
        )
    target = matches[0] if matches else directory / "user.workflow.dev.nakamadevs.myaku"
    if target.is_symlink() or (target.exists() and not matches):
        raise RuntimeError("Refusing to overwrite an unrecognized workflow or symlink.")
    info = metadata()
    if target.exists():
        stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
        backup = ROOT / ".build/workflow-backups" / (stamp + "-" + uuid.uuid4().hex[:8])
        shutil.copytree(target, backup)
        with (target / "info.plist").open("rb") as f:
            previous = plistlib.load(f)
        for key in ("disabled", "variables", "userconfigurationconfig"):
            if key in previous:
                info[key] = previous[key]
        print(f"Previous workflow backed up to {backup}")
    else:
        target.mkdir()
    # Write each managed file atomically. Preserve unrelated user-added workflow files.
    for relative in ("Myaku.alfredui/ui.json", "Myaku.alfredui/myaku"):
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
    print(f"Installed Myaku in {target}. Open Alfred, type myaku, then press Return.")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["package", "install"])
    args = parser.parse_args()
    stage, output = package()
    if args.action == "install":
        install(stage, workflows_directory())
    else:
        print(output)
