import Darwin
import Foundation

struct Reading {
    let counters: ProcessCounters
    let name: String
    let time: UInt64
}
struct Sample {
    let system: SystemCounters
    let processes: [Int32: Reading]
    let enumerated: Int
    let time: UInt64
}
func takeSample() throws -> Sample {
    let needed = scope_pids(nil, 0)
    guard needed > 0 else { throw NSError(domain: "Cannot enumerate processes", code: 1) }
    var pids = [Int32](repeating: 0, count: Int(needed) + 1024)
    let count = pids.withUnsafeMutableBufferPointer { scope_pids($0.baseAddress, Int32($0.count)) }
    guard count > 0, count < pids.count else {
        throw NSError(domain: "Process enumeration failed or truncated", code: 1)
    }
    var readings: [Int32: Reading] = [:]
    for pid in pids.prefix(Int(count)) where pid > 0 {
        var counters = ProcessCounters()
        var name = [CChar](repeating: 0, count: 256)
        if scope_process(pid, &counters, &name, 256) == 0 {
            readings[pid] = Reading(
                counters: counters, name: String(cString: name),
                time: DispatchTime.now().uptimeNanoseconds)
        }
    }
    let system = scope_system()
    guard system.vm_ok != 0, system.cpu_ok != 0, system.total > 0 else {
        throw NSError(domain: "System counters unavailable", code: 1)
    }
    return Sample(
        system: system, processes: readings, enumerated: Int(count),
        time: DispatchTime.now().uptimeNanoseconds)
}
func delta(_ a: UInt64, _ b: UInt64) -> Double { Double(b >= a ? b - a : 0) }
func ticks(_ s: SystemCounters) -> [UInt64] { [s.cpu.0, s.cpu.1, s.cpu.2, s.cpu.3] }
func gib(_ value: Double) -> String { String(format: "%.2f GiB", value / 1_073_741_824) }
func escape(_ name: String) -> String {
    name.replacingOccurrences(of: "|", with: " ").replacingOccurrences(of: "`", with: "")
        .replacingOccurrences(of: "\n", with: " ")
}
func encode(_ object: Any, pretty: Bool = false) throws -> String {
    let data = try JSONSerialization.data(
        withJSONObject: object, options: pretty ? [.prettyPrinted, .sortedKeys] : [.sortedKeys])
    return String(decoding: data, as: UTF8.self)
}
func report(_ before: Sample, _ after: Sample) -> [String: Any] {
    let seconds = delta(before.time, after.time) / 1e9
    let cpuDelta = zip(ticks(before.system), ticks(after.system)).map { a, b in
        Double(UInt32(truncatingIfNeeded: b) &- UInt32(truncatingIfNeeded: a))
    }
    let totalTicks = cpuDelta.reduce(0, +)
    let cpu = totalTicks > 0 ? 100 * (1 - cpuDelta[2] / totalTicks) : 0
    var rows: [[String: Any]] = []
    for (pid, reading) in after.processes {
        let r = reading.counters
        var row: [String: Any] = [
            "pid": pid, "name": reading.name, "footprint_bytes": r.footprint,
            "resident_bytes": r.resident,
        ]
        if let previous = before.processes[pid], previous.counters.start == r.start {
            let elapsed = delta(previous.time, reading.time) / 1e9
            row["cpu_percent"] = delta(previous.counters.cpu_ns, r.cpu_ns) / 1e9 / elapsed * 100
            row["disk_read_bytes_per_second"] =
                delta(previous.counters.read_bytes, r.read_bytes) / elapsed
            row["disk_write_bytes_per_second"] =
                delta(previous.counters.write_bytes, r.write_bytes) / elapsed
        } else {
            row["cpu_percent"] = NSNull()
            row["disk_read_bytes_per_second"] = NSNull()
            row["disk_write_bytes_per_second"] = NSNull()
        }
        rows.append(row)
    }
    rows.sort { ($0["footprint_bytes"] as! UInt64) > ($1["footprint_bytes"] as! UInt64) }
    let s = after.system
    let pressure =
        s.pressure_ok == 0
        ? "unavailable"
        : ([1: "normal", 2: "warning", 4: "critical"][Int(s.pressure)] ?? "unknown")
    var warnings: [String] = []
    if pressure == "warning" || pressure == "critical" {
        warnings.append("macOS reports \(pressure) memory pressure.")
    }
    let excluded = after.enumerated - after.processes.count
    if excluded > 0 {
        warnings.append(
            "\(excluded) processes inaccessible, exited, or kernel-only; rankings are incomplete.")
    }
    warnings.append(
        "GPU counters unavailable. Disk rates cover readable processes and do not measure device latency or all system I/O."
    )
    return [
        "schema_version": 1, "timestamp": ISO8601DateFormatter().string(from: Date()),
        "sample_seconds": seconds,
        "cpu": [
            "busy_percent": cpu, "logical_cores": ProcessInfo.processInfo.activeProcessorCount,
            "process_percent_basis": "100 percent = one core",
        ],
        "memory": [
            "total_bytes": s.total, "free_bytes": s.free, "compressed_physical_bytes": s.compressed,
            "wired_bytes": s.wired, "pressure": pressure,
            "swap_used_bytes": s.swap_ok != 0 ? s.swap_used as Any : NSNull(),
            "swap_allocated_bytes": s.swap_ok != 0 ? s.swap_total as Any : NSNull(),
            "swapin_bytes_per_second": delta(before.system.swapins, s.swapins) * Double(s.page_size)
                / seconds,
            "swapout_bytes_per_second": delta(before.system.swapouts, s.swapouts)
                * Double(s.page_size) / seconds,
        ],
        "coverage": [
            "enumerated_processes": after.enumerated, "readable_processes": after.processes.count,
            "excluded_processes": excluded,
        ],
        "gpu": ["available": false, "reason": "No unprivileged supported collector implemented"],
        "processes": rows, "warnings": warnings,
    ]
}
func markdown(_ r: [String: Any]) -> String {
    let cpu = r["cpu"] as! [String: Any]
    let mem = r["memory"] as! [String: Any]
    let coverage = r["coverage"] as! [String: Any]
    let rows = r["processes"] as! [[String: Any]]
    func number(_ value: Any?) -> Double { (value as? NSNumber)?.doubleValue ?? 0 }
    var text = "# Myaku\n\n\(r["timestamp"]!) · \(coverage["enumerated_processes"]!) processes\n\n"
    text += String(
        format: "**CPU:** %.1f%% busy · **Memory pressure:** %@\n\n", number(cpu["busy_percent"]),
        mem["pressure"] as! String)
    text +=
        "**RAM:** \(gib(number(mem["total_bytes"]))) · **Compressed:** \(gib(number(mem["compressed_physical_bytes"]))) · **Swap used:** \(mem["swap_used_bytes"] is NSNull ? "unavailable" : gib(number(mem["swap_used_bytes"])))\n\n"
    text += String(
        format: "**Swap traffic:** %.2f MiB/s in · %.2f MiB/s out\n\n",
        number(mem["swapin_bytes_per_second"]) / 1_048_576,
        number(mem["swapout_bytes_per_second"]) / 1_048_576)
    for (title, key) in [
        ("Largest memory footprints", "footprint_bytes"),
        ("CPU leaders (100% = one core)", "cpu_percent"),
        ("Disk write leaders", "disk_write_bytes_per_second"),
    ] {
        text += "## \(title)\n\n| Process | PID | Usage |\n| :--- | ---: | ---: |\n"
        for row in rows.sorted(by: { number($0[key]) > number($1[key]) }).prefix(10) {
            let value =
                row[key] is NSNull
                ? "—"
                : key == "footprint_bytes"
                    ? gib(number(row[key]))
                    : String(
                        format: key == "cpu_percent" ? "%.1f%%" : "%.2f MiB/s",
                        number(row[key]) / (key == "cpu_percent" ? 1 : 1_048_576))
            text += "| \(escape(row["name"] as! String)) | \(row["pid"]!) | \(value) |\n"
        }
        text += "\n"
    }
    text +=
        "Footprint includes compressed/swapped allocations; it is not resident RAM. Do not sum footprints as physical usage.\n\n"
    text += (r["warnings"] as! [String]).map { "- " + $0 }.joined(separator: "\n")
    return text
}
func alfredActions(_ r: [String: Any], sortKey: String) -> [String: Any] {
    let cpu = r["cpu"] as! [String: Any]
    let mem = r["memory"] as! [String: Any]
    let coverage = r["coverage"] as! [String: Any]
    let rows = r["processes"] as! [[String: Any]]
    func n(_ value: Any?) -> Double { (value as? NSNumber)?.doubleValue ?? 0 }
    let key = sortKey
    let pressure = mem["pressure"] as! String
    let colour =
        pressure == "critical"
        ? "systemRedColor" : pressure == "warning" ? "systemOrangeColor" : "systemTealColor"
    let status =
        pressure == "warning"
        ? "Memory under pressure"
        : pressure == "critical"
            ? "Memory pressure is critical"
            : pressure == "normal" ? "Memory pressure is normal" : "Memory pressure unavailable"
    let writes = rows.reduce(0.0) { $0 + n($1["disk_write_bytes_per_second"]) }
    let sorted = rows.sorted {
        let a = n($0[key])
        let b = n($1[key])
        return a == b ? ($0["pid"] as! Int32) < ($1["pid"] as! Int32) : a > b
    }.prefix(8)
    let data: [[String: Any]] = sorted.map { row in
        [
            "uid": String(row["pid"] as! Int32), "processName.text": row["name"]!,
            "processName.tooltip": "\(row["name"]!) · PID \(row["pid"]!)",
            "processPID.text": String(row["pid"] as! Int32),
            "processMemory.text": gib(n(row["footprint_bytes"])),
            "processCPU.text": row["cpu_percent"] is NSNull
                ? "—" : String(format: "%.1f%%", n(row["cpu_percent"])),
            "processWrites.text": row["disk_write_bytes_per_second"] is NSNull
                ? "—" : String(format: "%.2f", n(row["disk_write_bytes_per_second"]) / 1_048_576),
        ]
    }
    let formatter = DateFormatter()
    formatter.dateFormat = "HH:mm:ss"
    let sampled = String(format: "%.1fs window", n(r["sample_seconds"]))
    var ids: [String: Any] = [
        "statusTitle": ["text": status, "colour": colour],
        "statusDetail": [
            "text": pressure == "warning" || pressure == "critical"
                ? "Check large footprints and swap traffic below."
                : "A snapshot of activity, not a diagnosis."
        ],
        "cpuValue": ["text": String(format: "%.0f%%", n(cpu["busy_percent"]))],
        "cpuBar": ["progress": n(cpu["busy_percent"]) / 100, "colour": "labelColor"],
        "cpuDetail": ["text": "\(cpu["logical_cores"]!) logical cores"],
        "memoryValue": ["text": gib(n(mem["compressed_physical_bytes"]))],
        "memoryBar": [
            "progress": n(mem["compressed_physical_bytes"]) / max(1, n(mem["total_bytes"])),
            "colour": colour,
        ],
        "memoryDetail": ["text": "of \(gib(n(mem["total_bytes"]))) RAM"],
        "swapValue": [
            "text": mem["swap_used_bytes"] is NSNull ? "—" : gib(n(mem["swap_used_bytes"]))
        ],
        "swapDetail": [
            "text": String(
                format: "↓ %.1f  ↑ %.1f MiB/s", n(mem["swapin_bytes_per_second"]) / 1_048_576,
                n(mem["swapout_bytes_per_second"]) / 1_048_576)
        ],
        "writesValue": ["text": String(format: "%.1f MiB/s", writes / 1_048_576)],
        "writesDetail": ["text": "readable processes only"],
        "processes": ["data": ["type": "basic", "src": data]],
        "processTitle": [
            "text":
                "Processes · \(key == "cpu_percent" ? "CPU" : key == "footprint_bytes" ? "memory" : "writes") ↓"
        ],
        "coverage": [
            "text":
                "\(coverage["readable_processes"]!) / \(coverage["enumerated_processes"]!) processes · \(coverage["excluded_processes"]!) inaccessible or exited"
        ],
        "liveStatus": ["text": "Updated \(formatter.string(from: Date()))"],
        "sampleNote": [
            "text":
                "v\(BuildInfo.version) · \(sampled) · refresh ≈5s · history ≤1/min · GPU unavailable"
        ],
    ]
    for (id, sort) in [
        ("sortMemory", "footprint_bytes"), ("sortCPU", "cpu_percent"),
        ("sortWrites", "disk_write_bytes_per_second"),
    ] {
        ids[id] = [
            "contenttintcolour": key == sort ? "labelColor" : "secondaryLabelColor",
            "font": ["size": 12, "weight": key == sort ? "semibold" : "regular"],
        ]
        ids[id + "Tab"] = [
            "background": key == sort ? "controlBackgroundColor" as Any : NSNull(),
            "border": ["width": key == sort ? 1 : 0, "colour": "separatorColor"],
        ]
    }
    return ["update": ["ids": ids]]
}
let historyCommands = ["--history-export", "--history-clear"]
if CommandLine.arguments.count == 2, historyCommands.contains(CommandLine.arguments[1]) {
    do {
        let history = History()
        if CommandLine.arguments[1] == "--history-export" {
            print(try encode(history.export(), pretty: true))
        } else {
            try history.clear()
            fputs("Myaku history cleared.\n", stderr)
        }
        exit(0)
    } catch {
        fputs("myaku: \(error.localizedDescription)\n", stderr)
        exit(1)
    }
}
let originalArgs = Array(CommandLine.arguments.dropFirst())
let sortKeys = ["footprint_bytes", "cpu_percent", "disk_write_bytes_per_second"]
let explicitSort =
    originalArgs.count == 2 && originalArgs[0] == "--alfred" && sortKeys.contains(originalArgs[1])
let sortKey = explicitSort ? originalArgs[1] : "footprint_bytes"
let args = explicitSort ? ["--alfred"] : originalArgs
let valid = [
    "--help", "--version", "--watch", "--alfred", "--markdown", "--history-record",
    "--history-watch",
]
if args.contains(where: { !valid.contains($0) }) || Set(args).count != args.count
    || args.filter({ $0 != "--help" }).count > 1
{
    fputs(
        "Use myaku [--watch | --alfred | --markdown | --history-record | --history-watch | --history-export | --history-clear | --version | --help]\n",
        stderr)
    exit(2)
}
if args == ["--version"] {
    print("Myaku \(BuildInfo.version) (\(BuildInfo.commit.prefix(12)))")
    exit(0)
}
if args.contains("--help") {
    print(
        "myaku: JSON snapshot (default), --watch: 1-second JSONL samples until Ctrl-C, --alfred: UI JSON actions, --markdown: readable report. History: --history-record saves one bounded snapshot; --history-watch records every minute until Ctrl-C; --history-export prints JSON; --history-clear deletes samples. Alfred saves at most once per minute while open. No root required; restricted processes are excluded."
    )
    exit(0)
}
do {
    var before = try takeSample()
    var first = true
    repeat {
        Thread.sleep(forTimeInterval: args.contains("--history-watch") && !first ? 60 : 1)
        first = false
        let after = try takeSample()
        let result = report(before, after)
        if args.contains("--alfred") {
            var actions = alfredActions(result, sortKey: sortKey)
            do { try History().record(result) } catch {
                fputs("myaku history: \(error.localizedDescription)\n", stderr)
                if var update = actions["update"] as? [String: Any],
                    var ids = update["ids"] as? [String: Any]
                {
                    ids["sampleNote"] = [
                        "text": "History could not be saved. Live values are current."
                    ]
                    update["ids"] = ids
                    actions["update"] = update
                }
            }
            print(try encode(actions))
        } else if args.contains("--history-record") || args.contains("--history-watch") {
            let saved = try History().record(result)
            print(try encode(["saved": saved, "directory": History().directory.path]))
        } else if args.contains("--markdown") {
            print(markdown(result))
        } else {
            print(try encode(result, pretty: !args.contains("--watch")))
        }
        fflush(stdout)
        before = after
    } while args.contains("--watch") || args.contains("--history-watch")
} catch {
    if args.contains("--alfred"),
        let json = try? encode([
            "update": [
                "ids": [
                    "statusTitle": ["text": "Sampling failed", "colour": "systemRedColor"],
                    "statusDetail": ["text": error.localizedDescription],
                    "liveStatus": ["text": "● OFFLINE"],
                    "sampleNote": [
                        "text": "Last values may be stale. Retrying on the next refresh."
                    ],
                ]
            ]
        ])
    {
        print(json)
    }
    fputs("myaku: \(error)\n", stderr)
    exit(1)
}
