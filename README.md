# Myaku

Myaku (脈, “pulse”) is a local Mac resource monitor that lives inside Alfred 6. Type `myaku` in Alfred and press Return. A compiled Swift CLI with a C bridge to Mach, sysctl and libproc provides the same metrics as JSON. No runtime dependencies, daemon, network requests, root requirement, or process control. Sampling runs only while requested.

![Myaku inside Alfred 6, showing system metrics and processes ranked by CPU usage](docs/images/myaku-cpu.jpg)

CPU ranking in the native Alfred panel. Memory and Writes change the process ranking; the values shown are one captured sample.

## Quick start

Requires macOS, [mise](https://mise.jdx.dev/), and Xcode or Apple's Command Line Tools (`xcode-select --install`). The graphical monitor also requires Alfred 6. The CLI works independently of Alfred.

```sh
git clone https://github.com/nakamadevs/myaku.git
cd myaku
mise trust
mise install
mise run setup
mise run
```

`mise install` installs the pinned Python used for packaging, installation and validation. Swift, Clang and the macOS SDK come from the Apple toolchain. `mise run setup` checks the toolchain, builds the CLI, and installs the keyword workflow directly in Alfred. Then open Alfred, type `myaku`, and press Return. `mise run` (also `mise run ui`) installs or updates the workflow and triggers it inside Alfred in one task.

```sh
mise run --quiet snapshot > snapshot.json
mise run --quiet watch > samples.jsonl  # Ctrl-C stops
mise run report
mise run test
mise run install  # Install or update the Alfred workflow (alias: mise run update)
mise run package # Produce dist/Myaku.alfredworkflow for manual import
```

Task diagnostics go to stderr; snapshot/watch stdout contains only JSON/JSONL. Exports remain local and are ignored by Git.

Default snapshot takes approximately one second. Watch retains a baseline in memory and emits one JSON object per sample, about once per second plus collection overhead. Alfred samples for one second, then waits four seconds before the next sample. It measures those sampling windows, not all activity between refreshes. There is no background history unless you record JSONL yourself.

`--alfred` emits Alfred JSON Actions, separate from the versioned telemetry schema. Errors go to stderr and return nonzero; Alfred also receives a visible failure message.

The native dashboard has CPU / Memory / Writes segmented controls (also `⌘1`, `⌘2`, `⌘3`). Each changes the process ranking and keeps the selected ranking for later refreshes. A fresh one-second sampling window is collected when switching, so results take approximately one second to arrive. The table shows the top eight readable processes; scroll to see the remaining rows. Memory is the initial ranking.

The layout began with a Claude Design concept and was simplified after hands-on feedback, using the restrained grouping and selected states of shadcn/ui as a reference. Rendering remains native Alfred UI; React and shadcn are not runtime dependencies. `scripts/ui.py` generates the checked-in UI JSON for development.

## Use inside Alfred

Requires Alfred 6 with Powerpack workflow access. `mise run install` builds, packages, and installs or updates the workflow by its bundle ID (`dev.nakamadevs.myaku`). It uses Alfred's default workflows directory or its configured sync folder. Set `ALFRED_WORKFLOWS_DIR` for a custom workflows directory. An unrecognized target or duplicate installation causes an error rather than an overwrite.

Updates back up the previous workflow under `.build/workflow-backups/`, preserve its disabled state, variables and user-added files, and replace only managed metadata and UI files. Keyword and UI object definitions are maintained by the installer. Other workflows are untouched. A manually imported Myaku workflow is also found by bundle ID and updated.

For manual installation, run `mise run package` and open `dist/Myaku.alfredworkflow`. The workflow includes a `myaku` keyword and a `show` external trigger, both connected to an Alfred UI object configured to open within Alfred. `mise run` uses Alfred's documented external-trigger URL.

`mise run standalone` is an optional development preview in Alfred's external UI host. If Alfred is installed elsewhere, set `ALFRED_APP_PATH` to its `.app` path for that preview.

## Architecture

Alfred owns the interface and its refresh lifecycle. A short-lived collector samples macOS counters and returns data; there is no monitoring daemon or network service.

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
    Terminal["Terminal or scripts"] -->|"myaku / myaku --watch"| CLI
    CLI -->|"JSON snapshot or JSONL stream"| Export["stdout / local export"]
    Mise["mise run setup / install"] --> Build["Compile CLI and package workflow"]
    Build --> Install["Find workflow by bundle ID<br/>Back up previous installation"]
    Install --> Workflow
```

Each UI refresh measures a new interval. Switching rankings passes an explicit sort argument to the collector, so later refreshes retain that ranking.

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

## Validation

Run `mise run test`.

The native check compares measured process CPU time against `getrusage` during a bounded 0.15 CPU-second workload; it catches the Apple Silicon time-unit error. The smoke check verifies telemetry shape, finite nonnegative rates, UI actions, each sort button's exact pulse arguments and resulting row order, and two streaming samples. Run in a normal terminal for full counter access; agent sandboxes may deny some counters.

One local `/usr/bin/time -l` snapshot measured 1.02 seconds elapsed, 0.01 seconds user CPU, 0.01 seconds system CPU, and 12.5 MiB maximum resident size. This measures the collector, not the Alfred rendering host, and is a single sample rather than a sustained benchmark.

The CLI and Alfred host were verified locally on macOS 27 with Alfred 6.0.4. Rankings show measured resource use; they do not prove a leak or a single root cause of a slowdown. The tool does not stop processes or services.

## References

- [Alfred UI toolkit](https://www.alfredapp.com/help/alfredui/)
- [Pulse refresh scripts](https://www.alfredapp.com/help/alfredui/pulse/)
- [JSON Actions](https://www.alfredapp.com/help/alfredui/actions/json/)
- [Apple rusage_info_v4](https://developer.apple.com/documentation/kernel/rusage_info_v4)

The installed Xcode SDK headers define the native counters; no third-party collector is used.
