# Changes

Each published version has its own changelog in [GitHub Releases](https://github.com/NakamaDevs/myaku/releases). It lists the commits since the previous release and links to the comparison. The same notes are attached to the release as `CHANGELOG.md`.

CI uses `0.1.<workflow run number>` for stable builds from `main`. Builds from `dev` add `-rc.<run number>` and are published as prereleases, never latest stable. Gaps are expected when a pull request, failed check, or superseded branch run uses a number without publishing a release. A rerun keeps its original version.

To start another major or minor series, change the prefix in `.github/workflows/ci-release.yml` and the local development version in `VERSION` together. Published releases and their downloads are left unchanged on reruns.
