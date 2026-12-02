# Publishing Myaku

GitHub releases work today. Alfred Gallery is a separate review and distribution path; Myaku has not been submitted or accepted there. These notes were checked against the [submission page](https://alfred.app/submit/) on 2 December 2026.

## What the Gallery asks for

The submission page recommends sharing a workflow on the forum first, gathering use and feedback, and letting the Alfred team decide whether to invite a Gallery submission. A public GitHub release alone does not complete that process.

The shipped workflow must contain its executable code, avoid downloading dependencies or updating itself, respect privacy, and leave Gatekeeper intact. Compiled executables need signing and notarization. Its main icon must be at least 256 × 256 pixels. A sensible keyword of at least three characters is expected; making it configurable is recommended. Instructions should follow the Gallery style guide. [Source](https://alfred.app/submit/).

## Where we are

| Part | Current state | What we need next |
| --- | --- | --- |
| Runtime packaging | One compiled collector plus Alfred metadata, native UI JSON, and the icon in one `.alfredworkflow` download. No Python, mise, compiler, or source checkout is needed to run it. | Keep testing the archive contents. A literal single file inside the archive is unnecessary. |
| Extra downloads | The installed workflow reads local counters. It has no network calls, dependency installer, or updater. | Keep GitHub checking/install tasks in the repo, outside the archive. This separation is our reading of the rule, not Gallery approval. |
| Signing | CI currently uses an ad-hoc signature. | Verify our Apple Developer access and Developer ID Application identity. Configure real signing in CI; do not put credentials or certificates in Git. |
| Notarization | Not configured or tested. | Add notarization, retain Apple's acceptance result, and test the final downloaded workflow through Gatekeeper on a clean Mac. Ad-hoc signatures and checksums do not replace this. |
| Icon | A 512 × 512 PNG is included in the new dev package. The earlier stable release predates it. | Review it at Alfred sidebar size and promote it with a stable release. |
| Keyword | `myaku` for stable; `myaku-rc` for RC. Both are long enough and use separate bundle IDs. | Add a configurable keyword before a Gallery review. Keep RC outside the Gallery distribution. |
| Instructions | The repo has usage, screenshots, installation notes, and architecture diagrams. | Prepare a short Gallery-facing description and embedded workflow instructions in the required style. |
| Reviewability | The source, CI, release notes, and build manifests are public. | Include the final signed release and source links when sharing for review. Choose a source license separately; the submission page does not prescribe one. |
| Community review | No forum post, invitation, or Gallery acceptance is recorded. | Hector decides when to share it. No submission or message has been sent by this work. |

The icon and packaging changes are on `dev` until explicitly promoted. Do not treat the earlier stable release as containing those changes.

## Keep development separate

`dev` publishes GitHub prereleases and an RC deployment record. Its workflow is **Myaku RC**, with keyword `myaku-rc` and bundle ID `dev.nakamadevs.myaku.rc`. `main` publishes ordinary stable releases as **Myaku**, with keyword `myaku`. No “GM” label is needed.

The repo contains formatters, tests, the source installer, the GitHub release installer, and the development watcher. Those are tools for the developer. The release archive contains only `info.plist`, `icon.png`, `Myaku.alfredui/ui.json`, and `Myaku.alfredui/myaku`. Tests reject extra scripts in that archive.

A universal Mach-O collector could eventually put both CPU architectures into one Gallery download. That would simplify choosing a download; it is not a requirement stated on the submission page. It would still need real signing/notarization and Alfred's JSON/assets beside it.

## Before sharing it

1. Finish signing and notarization and test the actual downloaded artifact, including quarantine/Gatekeeper behavior. Do not add commands that strip quarantine or disable checks.
2. Try stable on Apple Silicon and Intel with Alfred 6. Confirm that importing an update preserves configuration and opens the correct keyword.
3. Follow the [Gallery style guide](https://alfred.app/submit/styleguide/): start the user-facing instructions with `## Usage`, explain the keyword in one or two sentences, then show a screenshot. Describe shortcuts and configuration where they matter. Keep developer setup out of those instructions.
4. Promote the tested dev commit to `main` when Hector chooses. Check the stable release, icon, version, archive contents, and signatures again.
5. Prepare a forum post with the download, source, screenshot, supported versions, limitations, and a request for feedback. Leave it unsent for review. Wait for the Gallery process rather than assuming publication is automatic.

## Why Launchpad shows an update arrow

Alfred checks Gallery-listed workflows and shows an upward arrow when an update is available. Its own updater downloads and verifies the workflow, then presents the import/update screen. Myaku's GitHub releases do not automatically enter that system. [Alfred's explanation](https://www.alfredapp.com/help/troubleshooting/workflows/).

For now, use `mise run version:check` and `mise run install:latest` for stable GitHub releases. RC has separate check/install tasks. None of these commands is embedded in the workflow.
