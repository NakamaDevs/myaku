"""Build release downloads and publish them after CI passes on main."""

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import tarfile

from version import ROOT, channel, commit, version
from workflow import package

OUTPUT = ROOT / "dist/release"
REPO = "NakamaDevs/myaku"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build():
    arch = platform.machine()
    if arch not in ("arm64", "x86_64"):
        raise RuntimeError("Release builds require an Apple Silicon or Intel Mac")
    binary = ROOT / "bin/myaku"
    actual = subprocess.check_output(["xcrun", "lipo", "-archs", binary], text=True).strip()
    if actual != arch:
        raise RuntimeError(f"Binary architecture {actual} does not match builder {arch}")
    reported = subprocess.check_output([binary, "--version"], text=True)
    if f"Myaku {version()} ({commit()[:12]})" not in reported:
        raise RuntimeError("CLI version or source commit does not match this release")
    _, workflow = package()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    name = f"myaku-{version()}-macos-{arch}"
    workflow_copy = OUTPUT / f"{name}.alfredworkflow"
    shutil.copy2(workflow, workflow_copy)
    cli_archive = OUTPUT / f"{name}.tar.gz"
    with tarfile.open(cli_archive, "w:gz") as archive:
        archive.add(binary, arcname="myaku")
        archive.add(ROOT / "README.md", arcname="README.md")
    manifest = {
        "version": version(),
        "channel": channel(),
        "commit": commit(),
        "architecture": arch,
        "minimum_macos": "14.0",
        "signing": "ad-hoc; not notarized",
        "files": {p.name: digest(p) for p in (workflow_copy, cli_archive)},
    }
    (OUTPUT / f"{name}.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Built {name}: Alfred workflow, CLI archive and build manifest")


def verified_assets(directory, expected_version, expected_commit):
    manifests = sorted(directory.glob("myaku-*.json"))
    architectures = set()
    assets = []
    for manifest in manifests:
        data = json.loads(manifest.read_text())
        if data["version"] != expected_version or data["commit"] != expected_commit:
            raise RuntimeError("Release artifacts contain a different version or commit")
        expected_channel = "rc" if "-rc." in expected_version else "stable"
        if data.get("channel", "stable") != expected_channel:
            raise RuntimeError("Release artifact channel does not match its version")
        arch = data["architecture"]
        if arch not in ("arm64", "x86_64") or arch in architectures:
            raise RuntimeError("Unexpected or duplicate artifact architecture")
        architectures.add(arch)
        expected = {
            f"myaku-{expected_version}-macos-{arch}{suffix}"
            for suffix in (".alfredworkflow", ".tar.gz")
        }
        if set(data["files"]) != expected:
            raise RuntimeError("Unexpected release asset names")
        for name, checksum in data["files"].items():
            asset = directory / name
            if asset.is_symlink() or digest(asset) != checksum:
                raise RuntimeError(f"Checksum mismatch: {name}")
            assets.append(asset)
        assets.append(manifest)
    if architectures != {"arm64", "x86_64"}:
        raise RuntimeError("Both Apple Silicon and Intel builds must pass before publishing")
    return assets


def gh(*args, payload=None, missing_ok=False):
    result = subprocess.run(
        ["gh", *args],
        check=False,
        input=json.dumps(payload) if payload is not None else None,
        text=True,
        capture_output=True,
        env={**os.environ, "GH_TOKEN": os.environ["GITHUB_TOKEN"]},
    )
    if result.returncode:
        if missing_ok and "404" in result.stderr:
            return None
        raise RuntimeError(result.stderr.strip())
    return result.stdout


def api(path, payload=None, missing_ok=False):
    args = ["api", f"repos/{REPO}/{path}"]
    if payload is not None:
        args += ["--method", "POST", "--input", "-"]
    result = gh(*args, payload=payload, missing_ok=missing_ok)
    return json.loads(result) if result else None


def changelog(previous, sha):
    revision = f"{previous}..{sha}" if previous else sha
    commits = subprocess.check_output(
        ["git", "log", "--reverse", "--format=%H%x09%s", revision], cwd=ROOT, text=True
    )
    lines = [f"# Myaku {version()}", "", "## Changes", ""]
    for line in commits.splitlines():
        commit_sha, subject = line.split("\t", 1)
        lines.append(
            f"- {subject} ([{commit_sha[:7]}](https://github.com/{REPO}/commit/{commit_sha}))"
        )
    if previous:
        lines += [
            "",
            f"[Compare with {previous}](https://github.com/{REPO}/compare/{previous}...v{version()})",
        ]
    lines += [
        "",
        "## Downloads",
        "",
        "Use `arm64` for Apple Silicon or `x86_64` for Intel. Open the `.alfredworkflow` file to import it into Alfred 6 with Powerpack. The `.tar.gz` contains the standalone CLI.",
        "RC builds install as Myaku RC (`myaku-rc`) alongside stable Myaku (`myaku`)."
        if channel() == "rc"
        else "This is the stable Myaku workflow (`myaku`).",
        "",
        "`SHA256SUMS` covers all downloads and manifests. Binaries are ad-hoc signed, not notarized. Publishing a release does not install it on your Mac.",
        "",
        f"Source commit: `{sha}`.",
        "",
    ]
    return "\n".join(lines)


def publish():
    branch = "dev" if channel() == "rc" else "main"
    if (
        os.environ.get("GITHUB_ACTIONS") != "true"
        or os.environ.get("GITHUB_REF") != f"refs/heads/{branch}"
    ):
        raise RuntimeError(f"This release channel may only publish from GitHub Actions on {branch}")
    sha = os.environ["GITHUB_SHA"]
    if commit() != sha:
        raise RuntimeError("Checkout does not match the tested commit")
    if api(f"commits/{branch}")["sha"] != sha:
        print(
            f"{branch} has moved on. Keeping CI artifacts; the newer run will publish the release."
        )
        return
    tag = f"v{version()}"
    assets = verified_assets(OUTPUT, version(), sha)
    existing = api(f"releases/tags/{tag}", missing_ok=True)
    if existing:
        reference = api(f"git/ref/tags/{tag}", missing_ok=existing["draft"])
        target = reference["object"] if reference else None
        if target and (target["type"] != "commit" or target["sha"] != sha):
            raise RuntimeError("Existing release points to a different source commit")
        if not target and existing["target_commitish"] != sha:
            raise RuntimeError("Existing release points to a different source commit")
    if existing and not existing["draft"]:
        print(f"Release {tag} is already published; leaving its downloads unchanged.")
        return
    previous = api("releases/latest", missing_ok=True)
    if channel() == "rc":
        candidates = api("releases?per_page=100")
        previous = next(
            (
                r
                for r in candidates
                if r["prerelease"] and not r["draft"] and "-rc." in r["tag_name"]
            ),
            previous,
        )
    notes = OUTPUT / "CHANGELOG.md"
    notes.write_text(changelog(previous["tag_name"] if previous else None, sha))
    checksums = OUTPUT / "SHA256SUMS"
    checksums.write_text("".join(f"{digest(p)}  {p.name}\n" for p in sorted(assets)))
    assets += [notes, checksums]
    deployment = api(
        "deployments",
        {
            "ref": sha,
            "environment": "rc" if channel() == "rc" else "releases",
            "auto_merge": False,
            "required_contexts": [],
            "production_environment": False,
            "description": f"Publish Myaku {tag} downloads",
        },
    )
    status_path = f"deployments/{deployment['id']}/statuses"
    api(status_path, {"state": "in_progress", "description": "Publishing tested release downloads"})
    try:
        if not existing:
            gh(
                "release",
                "create",
                tag,
                "--repo",
                REPO,
                "--target",
                sha,
                "--draft",
                "--title",
                f"Myaku {tag}",
                "--notes-file",
                str(notes),
            )
        gh("release", "upload", tag, *map(str, assets), "--repo", REPO, "--clobber")
        gh(
            "release",
            "edit",
            tag,
            "--repo",
            REPO,
            "--draft=false",
            "--prerelease=true" if channel() == "rc" else "--prerelease=false",
            "--latest=false" if channel() == "rc" else "--latest=true",
            "--notes-file",
            str(notes),
        )
        api(
            status_path,
            {
                "state": "success",
                "environment_url": f"https://github.com/{REPO}/releases/tag/{tag}",
                "description": "Release downloads published",
            },
        )
    except Exception:
        api(
            status_path,
            {
                "state": "failure",
                "description": "Release publication failed; inspect the workflow logs",
            },
        )
        raise
    print(f"Published https://github.com/{REPO}/releases/tag/{tag}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "publish"])
    args = parser.parse_args()
    build() if args.action == "build" else publish()
