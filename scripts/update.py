"""Check or install a published Myaku release. Never shipped inside the workflow."""

import argparse
import hashlib
import json
import platform
import plistlib
import re
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from workflow import BUNDLE, REQUIRED_FILES, install, workflows_directory

API = "https://api.github.com/repos/NakamaDevs/myaku/releases"


def fetch(url, limit=64 * 1024 * 1024):
    request = Request(
        url,
        headers={"User-Agent": "Myaku-release-installer", "Accept": "application/vnd.github+json"},
    )
    with urlopen(request, timeout=30) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise RuntimeError("Release download exceeds the expected size limit")
    return data


def latest(channel):
    response = json.loads(
        fetch(API + ("/latest" if channel == "stable" else "?per_page=100"), 2 * 1024 * 1024)
    )
    if channel == "rc":
        response = next(
            (
                r
                for r in response
                if not r["draft"]
                and r["prerelease"]
                and re.fullmatch(r"v\d+\.\d+\.\d+-rc\.\d+", r["tag_name"])
            ),
            None,
        )
        if response is None:
            raise RuntimeError("No Myaku RC release has been published yet")
    if response["draft"] or response["prerelease"] != (channel == "rc"):
        raise RuntimeError("GitHub returned the wrong release channel")
    pattern = r"v(\d+\.\d+\.\d+-rc\.\d+)" if channel == "rc" else r"v(\d+\.\d+\.\d+)"
    if not re.fullmatch(pattern, response["tag_name"]):
        raise RuntimeError("Unexpected Myaku release tag")
    return response


def installed(directory, channel):
    bundle = BUNDLE + (".rc" if channel == "rc" else "")
    matches = []
    for path in directory.glob("*/info.plist"):
        with path.open("rb") as stream:
            info = plistlib.load(stream)
        if info.get("bundleid") == bundle:
            matches.append(info)
    if len(matches) > 1:
        raise RuntimeError("Multiple installations found for this Myaku channel")
    return matches[0].get("version", "unknown") if matches else None


def report(release, channel, directory):
    current = installed(directory, channel)
    remote = release["tag_name"].removeprefix("v")
    print(f"Installed {channel} in Alfred: {current or 'not installed'}")
    print(f"Latest {channel} on GitHub: {remote}")
    if current == remote:
        print("You have the latest published version for this channel.")
    else:
        print(
            "To install it, run: mise run "
            + ("install:latest" if channel == "stable" else "install:rc")
        )


def asset(release, name):
    matches = [a for a in release["assets"] if a["name"] == name]
    if len(matches) != 1:
        raise RuntimeError(f"Release is missing a unique {name} asset")
    url = matches[0]["browser_download_url"]
    parsed = urlparse(url)
    prefix = f"/nakamadevs/myaku/releases/download/{release['tag_name']}/".lower()
    if (
        parsed.scheme != "https"
        or parsed.netloc.lower() != "github.com"
        or not parsed.path.lower().startswith(prefix)
    ):
        raise RuntimeError("Unexpected release asset URL")
    return fetch(url)


def verified_package(release, arch, channel):
    value = release["tag_name"].removeprefix("v")
    prefix = f"myaku-{value}-macos-{arch}"
    checksums = {}
    for line in asset(release, "SHA256SUMS").decode().splitlines():
        checksum, name = line.split("  ", 1)
        if not re.fullmatch(r"[a-f0-9]{64}", checksum) or name in checksums:
            raise RuntimeError("Invalid release checksum list")
        checksums[name] = checksum

    def checked(name):
        data = asset(release, name)
        if hashlib.sha256(data).hexdigest() != checksums.get(name):
            raise RuntimeError(f"Checksum verification failed: {name}")
        return data

    manifest = json.loads(checked(prefix + ".json"))
    if (
        manifest["version"] != value
        or manifest["architecture"] != arch
        or manifest.get("channel", "stable") != channel
    ):
        raise RuntimeError(
            "Release manifest does not match the requested version, architecture or channel"
        )
    data = checked(prefix + ".alfredworkflow")
    if hashlib.sha256(data).hexdigest() != manifest["files"].get(prefix + ".alfredworkflow"):
        raise RuntimeError("Workflow does not match its build manifest")
    return data, value


def unpack(data, destination, expected_version, channel):
    import io
    import zipfile

    allowed = set(REQUIRED_FILES) | {"icon.png"}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or not set(REQUIRED_FILES) <= set(names) <= allowed:
            raise RuntimeError(
                "Unexpected files in the workflow; update your installer before continuing"
            )
        for entry in archive.infolist():
            if stat.S_ISLNK(entry.external_attr >> 16) or entry.file_size > 64 * 1024 * 1024:
                raise RuntimeError("Unexpected workflow archive entry")
            path = destination / entry.filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(archive.read(entry))
    with (destination / "info.plist").open("rb") as stream:
        info = plistlib.load(stream)
    expected_bundle = BUNDLE + (".rc" if channel == "rc" else "")
    if info.get("bundleid") != expected_bundle or info.get("version") != expected_version:
        raise RuntimeError("Packaged workflow version or channel does not match the release")
    (destination / "Myaku.alfredui/myaku").chmod(0o755)


def install_release(release, channel, directory):
    arch = platform.machine()
    if arch not in ("arm64", "x86_64"):
        raise RuntimeError("Unsupported Mac architecture")
    data, value = verified_package(release, arch, channel)
    with tempfile.TemporaryDirectory(prefix="myaku-release-") as temporary:
        stage = Path(temporary)
        unpack(data, stage, value, channel)
        subprocess.run(
            ["codesign", "--verify", "--strict", str(stage / "Myaku.alfredui/myaku")], check=True
        )
        target = install(stage, directory)
    print(f"Installed published {channel} release {value}. No source build was needed.")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "install"])
    parser.add_argument("--channel", choices=["stable", "rc"], default="stable")
    args = parser.parse_args()
    try:
        if platform.system() != "Darwin":
            raise RuntimeError("Myaku requires macOS")
        selected = latest(args.channel)
        directory = workflows_directory()
        report(selected, args.channel, directory)
        if args.action == "install":
            install_release(selected, args.channel, directory)
    except (RuntimeError, URLError, OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Myaku: {error}", file=sys.stderr)
        sys.exit(1)
