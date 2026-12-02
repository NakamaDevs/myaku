# Mac Scope

Small macOS monitor: compiled Swift CLI with a C bridge to Mach, sysctl and libproc; Alfred 6 native UI from the same data. No dependencies, daemon, network requests, root requirement, or process control. Sampling runs only while requested.

## Quick start

Requires macOS, [mise](https://mise.jdx.dev/), and Xcode or Apple's Command Line Tools (`xcode-select --install`). The graphical monitor also requires Alfred 6. The CLI works independently of Alfred.

```sh
git clone https://github.com/nakamadevs/mac-scope.git
cd mac-scope
mise trust
mise install
mise run setup
mise run
```

`mise install` installs the pinned Python used for validation. Swift, Clang and the macOS SDK come from the Apple toolchain; setup checks them rather than downloading a separate Swift distribution. `mise run setup` builds the CLI and embeds it in the UI package. `mise run` (also `mise run ui`) checks, builds and launches the monitor in one task, including on the first run.

```sh
mise run --quiet snapshot > snapshot.json
mise run --quiet watch > samples.jsonl  # Ctrl-C stops
mise run report
mise run test
```

Task diagnostics go to stderr; snapshot/watch stdout contains only JSON/JSONL. Exports remain local and are ignored by Git. If Alfred is installed elsewhere, set `ALFRED_APP_PATH` to its `.app` path. No workflow installation is required for the standalone window.

Default snapshot takes approximately one second. Watch retains a baseline in memory and emits one JSON object per sample, about once per second plus collection overhead. Alfred samples for one second, then waits four seconds before the next sample. It measures those sampling windows, not all activity between refreshes. There is no background history unless you record JSONL yourself.

`--alfred` emits Alfred JSON Actions, separate from the versioned telemetry schema. Errors go to stderr and return nonzero; Alfred also receives a visible failure message.

## Use inside Alfred

Requires Alfred 6 and workflow access. Create a blank workflow, connect a Keyword Input (e.g. `macscope`, No Argument) to an Alfred UI object. Copy the built `MacScope.alfredui` folder into the workflow, and select it in that object. Choose Open within Alfred or Launch Externally. The CLI is embedded in the package by `build.sh`.

`launch-ui.sh` opens the package with the installed Alfred 6 UI host as a standalone native window. It does not install or modify workflows.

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

The native check compares measured process CPU time against `getrusage` during a bounded 0.15 CPU-second workload; it catches the Apple Silicon time-unit error. The smoke check verifies telemetry shape, finite nonnegative rates, UI actions, and two streaming samples. Run in a normal terminal for full counter access; agent sandboxes may deny some counters.

One local `/usr/bin/time -l` snapshot measured 1.02 seconds elapsed, 0.01 seconds user CPU, 0.01 seconds system CPU, and 12.5 MiB maximum resident size. This measures the collector, not the Alfred rendering host, and is a single sample rather than a sustained benchmark.

The CLI and Alfred host were verified locally on macOS 27 with Alfred 6.0.4. Rankings show measured resource use; they do not prove a leak or a single root cause of a slowdown. The tool does not stop processes or services.

## References

- [Alfred UI toolkit](https://www.alfredapp.com/help/alfredui/)
- [Pulse refresh scripts](https://www.alfredapp.com/help/alfredui/pulse/)
- [JSON Actions](https://www.alfredapp.com/help/alfredui/actions/json/)
- [Apple rusage_info_v4](https://developer.apple.com/documentation/kernel/rusage_info_v4)

The installed Xcode SDK headers define the native counters; no third-party collector is used.
