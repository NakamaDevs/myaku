import Foundation
import Darwin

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
    guard count > 0, count < pids.count else { throw NSError(domain: "Process enumeration failed or truncated", code: 1) }
    var readings: [Int32: Reading] = [:]
    for pid in pids.prefix(Int(count)) where pid > 0 {
        var counters = ProcessCounters()
        var name = [CChar](repeating: 0, count: 256)
        if scope_process(pid, &counters, &name, 256) == 0 {
            readings[pid] = Reading(counters: counters, name: String(cString: name), time: DispatchTime.now().uptimeNanoseconds)
        }
    }
    let system = scope_system()
    guard system.vm_ok != 0, system.cpu_ok != 0, system.total > 0 else {
        throw NSError(domain: "System counters unavailable", code: 1)
    }
    return Sample(system: system, processes: readings, enumerated: Int(count), time: DispatchTime.now().uptimeNanoseconds)
}
func delta(_ a: UInt64, _ b: UInt64) -> Double { Double(b >= a ? b - a : 0) }
func ticks(_ s: SystemCounters) -> [UInt64] { [s.cpu.0, s.cpu.1, s.cpu.2, s.cpu.3] }
func gib(_ value: Double) -> String { String(format: "%.2f GiB", value / 1073741824) }
func escape(_ name: String) -> String {
    name.replacingOccurrences(of: "|", with: " ").replacingOccurrences(of: "`", with: "").replacingOccurrences(of: "\n", with: " ")
}
func encode(_ object: Any, pretty: Bool = false) throws -> String {
    let data = try JSONSerialization.data(withJSONObject: object, options: pretty ? [.prettyPrinted, .sortedKeys] : [.sortedKeys])
    return String(decoding: data, as: UTF8.self)
}
func report(_ before: Sample, _ after: Sample) -> [String: Any] {
    let seconds = delta(before.time, after.time) / 1e9
    let cpuDelta = zip(ticks(before.system), ticks(after.system)).map { a, b in Double(UInt32(truncatingIfNeeded: b) &- UInt32(truncatingIfNeeded: a)) }
    let totalTicks = cpuDelta.reduce(0, +)
    let cpu = totalTicks > 0 ? 100 * (1 - cpuDelta[2] / totalTicks) : 0
    var rows: [[String: Any]] = []
    for (pid, reading) in after.processes {
        let r = reading.counters
        var row: [String: Any] = ["pid": pid, "name": reading.name, "footprint_bytes": r.footprint, "resident_bytes": r.resident]
        if let previous = before.processes[pid], previous.counters.start == r.start {
            let elapsed = delta(previous.time, reading.time) / 1e9
            row["cpu_percent"] = delta(previous.counters.cpu_ns, r.cpu_ns) / 1e9 / elapsed * 100
            row["disk_read_bytes_per_second"] = delta(previous.counters.read_bytes, r.read_bytes) / elapsed
            row["disk_write_bytes_per_second"] = delta(previous.counters.write_bytes, r.write_bytes) / elapsed
        } else {
            row["cpu_percent"] = NSNull()
            row["disk_read_bytes_per_second"] = NSNull()
            row["disk_write_bytes_per_second"] = NSNull()
        }
        rows.append(row)
    }
    rows.sort { ($0["footprint_bytes"] as! UInt64) > ($1["footprint_bytes"] as! UInt64) }
    let s = after.system
    let pressure = s.pressure_ok == 0 ? "unavailable" : ([1: "normal", 2: "warning", 4: "critical"][Int(s.pressure)] ?? "unknown")
    var warnings: [String] = []
    if pressure == "warning" || pressure == "critical" { warnings.append("macOS reports \(pressure) memory pressure.") }
    let excluded = after.enumerated - after.processes.count
    if excluded > 0 { warnings.append("\(excluded) processes inaccessible, exited, or kernel-only; rankings are incomplete.") }
    warnings.append("GPU counters unavailable. Disk rates cover readable processes and do not measure device latency or all system I/O.")
    return [
        "schema_version": 1, "timestamp": ISO8601DateFormatter().string(from: Date()), "sample_seconds": seconds,
        "cpu": ["busy_percent": cpu, "logical_cores": ProcessInfo.processInfo.activeProcessorCount, "process_percent_basis": "100 percent = one core"],
        "memory": ["total_bytes": s.total, "free_bytes": s.free, "compressed_physical_bytes": s.compressed, "wired_bytes": s.wired, "pressure": pressure,
                   "swap_used_bytes": s.swap_ok != 0 ? s.swap_used as Any : NSNull(), "swap_allocated_bytes": s.swap_ok != 0 ? s.swap_total as Any : NSNull(),
                   "swapin_bytes_per_second": delta(before.system.swapins, s.swapins) * Double(s.page_size) / seconds,
                   "swapout_bytes_per_second": delta(before.system.swapouts, s.swapouts) * Double(s.page_size) / seconds],
        "coverage": ["enumerated_processes": after.enumerated, "readable_processes": after.processes.count, "excluded_processes": excluded],
        "gpu": ["available": false, "reason": "No unprivileged supported collector implemented"],
        "processes": rows, "warnings": warnings
    ]
}
func markdown(_ r: [String: Any]) -> String {
    let cpu = r["cpu"] as! [String: Any], mem = r["memory"] as! [String: Any], coverage = r["coverage"] as! [String: Any]
    let rows = r["processes"] as! [[String: Any]]
    func number(_ value: Any?) -> Double { (value as? NSNumber)?.doubleValue ?? 0 }
    var text = "# Mac Scope\n\n\(r["timestamp"]!) · \(coverage["enumerated_processes"]!) processes\n\n"
    text += String(format: "**CPU:** %.1f%% busy · **Memory pressure:** %@\n\n", number(cpu["busy_percent"]), mem["pressure"] as! String)
    text += "**RAM:** \(gib(number(mem["total_bytes"]))) · **Compressed:** \(gib(number(mem["compressed_physical_bytes"]))) · **Swap used:** \(mem["swap_used_bytes"] is NSNull ? "unavailable" : gib(number(mem["swap_used_bytes"])))\n\n"
    text += String(format: "**Swap traffic:** %.2f MiB/s in · %.2f MiB/s out\n\n", number(mem["swapin_bytes_per_second"]) / 1048576, number(mem["swapout_bytes_per_second"]) / 1048576)
    for (title, key) in [("Largest memory footprints", "footprint_bytes"), ("CPU leaders (100% = one core)", "cpu_percent"), ("Disk write leaders", "disk_write_bytes_per_second")] {
        text += "## \(title)\n\n| Process | PID | Usage |\n| :--- | ---: | ---: |\n"
        for row in rows.sorted(by: { number($0[key]) > number($1[key]) }).prefix(10) {
            let value = row[key] is NSNull ? "—" : key == "footprint_bytes" ? gib(number(row[key])) : String(format: key == "cpu_percent" ? "%.1f%%" : "%.2f MiB/s", number(row[key]) / (key == "cpu_percent" ? 1 : 1048576))
            text += "| \(escape(row["name"] as! String)) | \(row["pid"]!) | \(value) |\n"
        }
        text += "\n"
    }
    text += "Footprint includes compressed/swapped allocations; it is not resident RAM. Do not sum footprints as physical usage.\n\n"
    text += (r["warnings"] as! [String]).map { "- " + $0 }.joined(separator: "\n")
    return text
}
let args = Array(CommandLine.arguments.dropFirst())
let valid = ["--help", "--watch", "--alfred", "--markdown"]
if args.contains(where: { !valid.contains($0) }) || Set(args).count != args.count || args.filter({ $0 != "--help" }).count > 1 {
    fputs("Use mac-scope [--watch | --alfred | --markdown | --help]\n", stderr); exit(2)
}
if args.contains("--help") {
    print("mac-scope: JSON snapshot (default), --watch: 1-second JSONL samples until Ctrl-C, --alfred: UI JSON actions, --markdown: readable report. No root required; restricted processes are excluded."); exit(0)
}
do {
    var before = try takeSample()
    repeat {
        Thread.sleep(forTimeInterval: 1)
        let after = try takeSample()
        let result = report(before, after)
        if args.contains("--alfred") {
            let cpu = result["cpu"] as! [String: Any]
            print(try encode(["update": ["ids": ["report": ["text": markdown(result), "behaviour": ["mode": "replace"]], "cpuBar": ["progress": (cpu["busy_percent"] as! Double) / 100]]]]))
        } else if args.contains("--markdown") { print(markdown(result)) }
        else { print(try encode(result, pretty: !args.contains("--watch"))) }
        fflush(stdout)
        before = after
    } while args.contains("--watch")
} catch {
    if args.contains("--alfred"), let json = try? encode(["update": ["ids": ["report": ["text": "# Sampling failed\n\n\(error.localizedDescription)"]]]]) { print(json) }
    fputs("mac-scope: \(error)\n", stderr); exit(1)
}
