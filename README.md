# Myaku

Myaku (脈, “pulse”) helps you see what's keeping your Mac busy. Open Alfred, type `myaku`, and press Return to see CPU use, memory pressure, swap activity, and the processes doing the work. You can also get the same readings as JSON from the terminal.

[CI and release](https://github.com/NakamaDevs/myaku/actions/workflows/ci-release.yml) · [Downloads and changelogs](https://github.com/NakamaDevs/myaku/releases)

It reads local macOS counters. It doesn't send data anywhere, run a background service, require root, or stop processes.

[Gallery publishing notes](docs/publishing.md) explain the requirements, current gaps, and why the GitHub installer stays outside the shipped workflow.

## Stable and RC

`main` is the stable channel. `dev` is where we try changes and publish GitHub prereleases. RC installs as **Myaku RC**, with keyword `myaku-rc`, alongside stable **Myaku**, with keyword `myaku`. They have different bundle IDs, so an RC install doesn't replace stable.

```sh
mise run version:check    # Installed stable version vs GitHub's latest stable release
mise run install:latest   # Download, verify and install that stable release
mise run version:rc       # Installed RC version vs the newest dev prerelease
mise run install:rc       # Download and install RC alongside stable
```

The release installer checks the manifest and workflow against `SHA256SUMS`, checks the packaged version/channel, and backs up an existing install. It keeps the release's version instead of relabeling it with the checkout's development version. It doesn't compile the collector. These commands use GitHub explicitly; the installed workflow itself makes no network requests and contains no updater.

The new icon and development tools are on `dev` until promoted. Installing an earlier stable release keeps that release's contents; it doesn't quietly add files from the checkout.

For end users, the `.alfredworkflow` download already contains the executable, UI definition, metadata, and icon. They don't need mise, Python, Xcode, or this repo to run it.

![Myaku inside Alfred 6, showing system metrics and processes ranked by CPU usage](docs/images/myaku-cpu.jpg)

The screenshot shows processes sorted by CPU use. Choose Memory or Writes to change the order. These are readings from one moment, not example values.

## Quick start

You'll need macOS, [mise](https://mise.jdx.dev/), and Xcode or Apple's Command Line Tools (`xcode-select --install`). The Alfred view needs Alfred 6 with Powerpack. The CLI works without Alfred.

```sh
git clone https://github.com/nakamadevs/myaku.git
cd myaku
mise trust
mise install
mise run setup
mise run
```

`mise install` sets up Python, Apple's `swift-format`, `clang-format`, Ruff, ShellCheck, and actionlint. Swift, Clang, and the macOS SDK come from your Apple developer tools. The formatter is built from the official `swiftlang/swift-format` source with two build jobs, so the first install takes longer. This is Apple's formatter, not Nick Lockwood's SwiftFormat. `mise run setup` builds Myaku and installs the workflow. After that, type `myaku` in Alfred. You can also use `mise run` to build, install or update, and open it in one go.

```sh
mise run --quiet snapshot > snapshot.json
mise run --quiet watch > samples.jsonl  # Ctrl-C stops
mise run report
mise run test
mise run install  # Install or update the Alfred workflow (alias: mise run update)
mise run package # Produce dist/Myaku.alfredworkflow for manual import
```

Build and task messages go to stderr, so they won't get mixed into your JSON exports. The example export files stay local and are ignored by Git.

A snapshot takes about a second. Watch mode keeps the previous reading in memory and writes a JSON line about once a second, plus the time spent collecting counters. Alfred takes a one-second sample, then waits four seconds before sampling again. Activity between those windows can be missed. For bounded history, use the commands below; `--watch` remains an unbounded stream that you manage yourself.

`--alfred` returns instructions for updating the Alfred view. The default CLI output is the metrics JSON. If sampling fails, the CLI reports the error and exits with a nonzero status; the Alfred view shows the failure too.

Use CPU, Memory, or Writes to sort the process list, or press `⌘1`, `⌘2`, or `⌘3`. Switching takes about a second because Myaku collects a new sample. The choice stays selected on later refreshes. The list starts sorted by memory and shows up to eight processes whose counters Myaku could read; scroll to see rows below the visible area.

Claude Design helped with the first layout. We simplified it after trying it in Alfred, taking cues from shadcn/ui's tab controls. Alfred still draws the interface using its native components. There's no React or shadcn runtime. If you're changing the layout, `scripts/ui.py` generates the checked-in UI JSON.

## Local history

While the Alfred view is open, Myaku saves at most one of its displayed one-second samples per minute. Closing the view stops collection. For a longer session without keeping Alfred open:

```sh
mise run history:record                       # Keep this terminal running; Ctrl-C stops
mise run --quiet history:export > myaku-history.json
mise run history:clear                        # Delete saved samples
```

The standalone executable has the same commands: `myaku --history-watch`, `myaku --history-export`, and `myaku --history-clear`. `--history-record` saves a single sample. Recording from the terminal takes an initial one-second sample, then measures roughly 60-second windows. You don't need a service, agent, API key or network connection. The history feature is on `dev` until a release containing it is published.

Samples live in `~/Library/Application Support/Myaku/history`. Stable and RC share this history. Myaku keeps up to seven days and **10 MiB of JSON**, deleting the oldest samples first. Retention runs when saving or exporting, so files can remain past seven days while Myaku isn't running. The exported file is your copy and isn't managed by retention. Directory/files are restricted to your user; `MYAKU_HISTORY_DIR` overrides the directory for experiments and tests.

Each sample keeps system CPU, memory pressure, compression, swap traffic, process coverage, observed disk totals, and the union of the top five processes for CPU, footprint, reads and writes (at most 20 processes). It includes names and PIDs, but no command arguments, executable paths, environment variables, hostname or serial number. Ordinary JSON snapshots are unchanged. Saving failures don't prevent the live Alfred report from rendering; the footer reports the failure.

The export includes schema versions, UTC timestamps, sample durations, retention settings and interpretation notes. You can hand it to another agent yourself. Myaku doesn't call one or upload the data. There are no historical charts yet. See [Using a history export](docs/history.md) for a suggested analysis request and what the data can actually support.

## Use inside Alfred

Run `mise run install` whenever you want to install or update the workflow. The installer finds Myaku by its bundle ID (`dev.nakamadevs.myaku`), including copies you imported manually. It uses Alfred's default workflows directory or configured sync folder. Set `ALFRED_WORKFLOWS_DIR` if yours lives elsewhere. It stops if it finds duplicate copies or can't identify the target as Myaku.

Before an update, the installer saves a backup under `.build/workflow-backups/`. It keeps your variables, disabled state, and files you've added, but replaces Myaku's keyword, UI definitions, and collector. It leaves other workflows alone.

To import it manually, run `mise run package` and open `dist/Myaku.alfredworkflow`. Both the `myaku` keyword and the `show` external trigger open the view inside Alfred. `mise run` calls that external trigger.

For development, `mise run standalone` opens the same UI in Alfred's separate host window. Set `ALFRED_APP_PATH` to Alfred's `.app` path if it isn't in `/Applications/Alfred 6.app`.

## Formatting and lint

```sh
mise install
mise run format        # Format Swift, C and Python
mise run format:check  # Check formatting without editing
mise run lint          # Python, shell, Actions and the Clang static analyzer
mise run ci            # Formatting, lint and tests, as run in GitHub Actions
```

Tool versions and commands live in `mise.toml`. Swift style comes from Apple's `swift-format`; C style comes from LLVM's `clang-format`. The config files are `.swift-format`, `.clang-format`, and `pyproject.toml`.

## Working on dev

```sh
git switch dev
mise install
mise run dev
```

The development task builds and opens Myaku RC once, then watches the source. Swift/C or version changes rebuild the collector. Changes to the UI, icon, or workflow metadata update the RC package without recompiling it. Editing `scripts/ui.py` regenerates the JSON. After each change, the task reopens RC inside Alfred. Ctrl-C stops it. `mise run dev -- --once` does only the initial build/install/open.

This is rebuild-and-reopen, not in-place hot reloading. Alfred's documented `reloadshortcut` only works in the external UI host. The watcher leaves stable alone and takes one initial RC backup rather than making a backup on every save.

Push `dev` to publish an RC. When you choose to promote the tested commit:

```sh
git switch main
git merge --ff-only dev
git push origin main
git switch dev
```

That main push builds a normal stable release. It does not rename the app to “GM”, publish a prerelease as latest stable, or submit anything to Alfred Gallery. Don't run the promotion commands until the RC is the version you want to ship.

## Releases

Pull requests run the checks and build downloads on Apple Silicon and Intel macOS runners. A passing current `main` run publishes a stable release; a passing current `dev` run publishes an RC prerelease. Both contain:

- An `.alfredworkflow` for each architecture.
- A CLI `.tar.gz` for each architecture.
- Build manifests with the source commit, version, architecture, minimum macOS version, and file hashes.
- `SHA256SUMS` and a changelog covering commits since the previous release.
- A GitHub deployment record linking to the published downloads.

The CLI and packaged workflow share the same version. Run `myaku --version` to see the version and source commit; the view also shows its built version in the footer. Stable uses `0.1.<workflow run number>` and RC adds `-rc.<run number>`. See [Changes](CHANGELOG.md) for numbering and reruns.

The publish job checks that both builds refer to the tested commit and verifies their checksums before uploading. It uploads to a draft first, then publishes. Failed checks leave no public release. If the branch has moved on by publication time, the newer run handles its release instead. RC never replaces GitHub's latest stable release.

Here, deployment means publishing the downloads. CI doesn't connect to your Mac or install into Alfred. Download the workflow matching your Mac and open it to import the release, or keep using `mise run install` to build and install your checkout. Binaries target macOS 14 or later and are ad-hoc signed, not notarized; macOS may require approval when opening a downloaded build.

The workflow uses GitHub's standard hosted runners and its built-in token. It doesn't need a personal token, signing secret, or a self-hosted runner. Release jobs can write releases and deployment status; check jobs have read-only repository access.

```mermaid
flowchart LR
    Change["Pull request, main or dev push"] --> Checks["mise run ci<br/>arm64 and x86_64"]
    Checks --> Build["mise run release:build<br/>Versioned workflow and CLI archives"]
    Build --> Gate{"Passing main/dev run<br/>and current commit?"}
    Gate -->|Yes| Verify["Verify both builds and checksums"]
    Verify --> Draft["Upload draft release<br/>Downloads and changelog"]
    Draft --> Publish["Publish stable release or RC prerelease<br/>Record deployment result"]
    Gate -->|No| Artifacts["CI artifacts only"]
```

## Architecture

Alfred draws the view and asks for new readings. Each request starts the Swift collector, which calls a small C bridge to read macOS counters. It returns the result and exits.

```mermaid
flowchart TD
    User["Alfred keyword: myaku"] --> Workflow["Alfred workflow"]
    Workflow --> UI["Native Alfred UI<br/>Myaku.alfredui/ui.json"]
    UI -->|"Pulse: refresh or ranking change"| CLI["Swift CLI: myaku --alfred ranking"]
    CLI --> Bridge["C bridge: Counters.c"]
    Bridge --> Mach["Mach<br/>CPU ticks and VM statistics"]
    Bridge --> Sysctl["sysctl<br/>RAM, memory pressure and swap"]
    Bridge --> Libproc["libproc<br/>Process CPU, footprint and disk I/O"]
    CLI -->|"JSON Actions"| UI
    CLI -->|"At most once/minute in Alfred"| History["Local bounded history<br/>7 days / 10 MiB"]
    History -->|"--history-export"| AgentInput["JSON file for your own analysis"]
    Terminal["Terminal or scripts"] -->|"myaku / myaku --watch"| CLI
    CLI -->|"JSON snapshot or JSONL stream"| Export["stdout / local export"]
    Mise["mise run setup / install"] --> Build["Compile CLI and package workflow"]
    Build --> Install["Find workflow by bundle ID<br/>Back up previous installation"]
    Install --> Workflow
```

When you change the sort order, Alfred passes that choice directly to the collector. Later refreshes use the same argument.

```mermaid
sequenceDiagram
    actor User
    participant Alfred as Alfred UI
    participant CLI as Swift collector
    participant OS as macOS counters
    User->>Alfred: Type myaku and press Return
    Alfred->>CLI: Pulse: --alfred footprint_bytes
    CLI->>OS: Read system and process counters
    Note over CLI: Wait one second
    CLI->>OS: Read counters again
    Note over CLI: Compute rates, rank processes,<br/>disclose inaccessible processes
    CLI-->>Alfred: JSON Actions: metrics, rows, selected state
    Note over Alfred: Wait four seconds after completion,<br/>then repeat while the view is open
    User->>Alfred: Choose CPU, Memory or Writes
    Alfred->>Alfred: Highlight selection immediately
    Alfred->>CLI: Pulse now with explicit ranking argument
    CLI->>OS: Sample a new one-second interval
    CLI-->>Alfred: Update the selected ranking and rows
```

## What the data means

- System CPU busy is averaged across all logical cores. Per-process CPU uses 100% for one core and can exceed 100%. CPU times use `mach_timebase_info` to convert Mach ticks on Apple Silicon. Process identity includes its start time so PID reuse does not produce false rates.
- Memory footprint is the kernel's `ri_phys_footprint`, including compressed/swapped accounting. Resident bytes are also exported. These are different measures; do not sum footprints to infer used physical RAM. Shared mappings and kernel accounting complicate totals.
- Compression is the physical RAM occupied by the compressor. Free bytes alone are not a memory-pressure measure: caches can be reclaimed. Use macOS pressure (normal/warning/critical), swap rates, and repeated samples together. Swap allocated is the currently allocated swap size, not a fixed capacity.
- Process disk read/write rates are deltas of libproc's disk-I/O counters. These are process-attributed counters, not block-device throughput, disk latency, logical file writes, or a complete accounting of system traffic.
- Process enumeration includes processes that may exit, kernel PID 0, or processes whose counters are denied by macOS. Coverage records the excluded count. New processes have null rates until a second sample; unavailable system swap counters are null. Zero means an observed zero, not an access failure.
- Process names are supplied by macOS and may be truncated. Full command lines and environment variables are intentionally not collected.
- GPU utilization, GPU memory attribution, thermal throttling, device queue/latency, historical charts, and application-family grouping are not implemented. No privilege escalation or `powermetrics` is attempted.

## Checks

Run `mise run test`.

The CPU test runs a small workload for 0.15 CPU-seconds and compares Myaku's reading with `getrusage`. This catches a useful trap: Apple Silicon reports these CPU counters in Mach ticks, so treating them as nanoseconds gives the wrong answer. Other tests check JSON output, rates, UI updates, the arguments wired to each sort button, row order, and streaming output. Run them in a normal terminal; an agent sandbox can block some counters.

In one local `/usr/bin/time -l` run, a snapshot took 1.02 seconds, used 0.01 seconds each of user and system CPU, and peaked at 12.5 MiB resident memory. That's one collector run, not a sustained benchmark or a measurement of Alfred's rendering cost.

We've tried the CLI and Alfred view on macOS 27 with Alfred 6.0.4. The readings can help you decide what to investigate. They don't establish that a process is leaking memory or causing a slowdown.

## References

- [Alfred UI toolkit](https://www.alfredapp.com/help/alfredui/)
- [Pulse refresh scripts](https://www.alfredapp.com/help/alfredui/pulse/)
- [JSON Actions](https://www.alfredapp.com/help/alfredui/actions/json/)
- [Apple rusage_info_v4](https://developer.apple.com/documentation/kernel/rusage_info_v4)

The installed Xcode SDK headers define the native counters; no third-party collector is used.
