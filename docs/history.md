# Using a history export

We want enough context to investigate a slow Mac without storing a full process dump every second. Myaku keeps a small set of local samples. Another agent can read an export later; there is no agent integration inside Myaku.

Open the Alfred view during the period you want to inspect, or run `mise run history:record` in a terminal and leave it running. The terminal recorder is more useful for a work session because it measures roughly one-minute windows after the initial sample. Alfred saves a one-second observation at most once per minute, so it can miss short bursts between observations. They share one store and the same throttle. If both are active, whichever saves first supplies that minute's observation.

Export with:

```sh
mise run --quiet history:export > myaku-history.json
```

The exported JSON has `schema_version`, `exported_at`, `retention`, `notes` and a chronological `samples` array. Samples retain the ordinary system fields, `timestamp`, `sample_seconds`, `coverage` and `warnings`. They also contain:

- `history_schema_version` and `myaku_version` for interpreting older exports.
- `processes`, the union of up to five leaders per metric, with at most 20 rows.
- `leaders`, mapping each ranking metric to its selected PIDs.
- `observed_disk`, read/write rates summed across all readable processes before the rows are trimmed.

All byte counts/rates keep their original units. There are no rounded display strings in the metrics. Missing rates remain null. The size limit is 10 MiB of retained JSON, not a promise to hold seven complete days. Older files are removed when either limit is reached. The history directory can use slightly more space for filesystem metadata and a lock file.

You can give another agent a request like this:

> Read this Myaku history export and help me understand local resource use. Start with the observed date range, sampling windows, gaps and process coverage. Identify sustained CPU load, memory pressure, swap traffic and large disk activity. Show the times and processes behind each finding. Separate observations from possible explanations. Suggest a few reversible optimizations and a way to measure their effect. Do not recommend killing processes, removing data or changing system settings without explaining the impact and asking me first. Say what this export cannot establish.

A PID can be reused, names can be truncated, and several helpers can belong to one app. The export doesn't establish application ownership or a memory leak. Don't sum process footprints as physical RAM. System CPU percent covers all cores; process CPU uses 100 percent per core. Disk attribution is incomplete and doesn't measure device latency. GPU and thermal data are unavailable. A gap in samples means no observation, not an idle machine.

Myaku doesn't send the export anywhere. Process names are still part of it, so review the file before sharing it. Use `mise run history:clear` to remove the saved samples. Exported copies remain where you put them.
