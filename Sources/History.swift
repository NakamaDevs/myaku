import Darwin
import Foundation

/// Bounded local snapshots. This does not start a background collector.
struct History {
    static let maxBytes = 10 * 1024 * 1024
    static let maxAge: TimeInterval = 7 * 24 * 60 * 60
    static let interval: TimeInterval = 60
    let directory: URL

    init() {
        if let path = ProcessInfo.processInfo.environment["MYAKU_HISTORY_DIR"] {
            directory = URL(fileURLWithPath: path, isDirectory: true)
        } else {
            directory = FileManager.default.homeDirectoryForCurrentUser
                .appendingPathComponent(
                    "Library/Application Support/Myaku/history", isDirectory: true)
        }
    }

    func locked<T>(_ body: () throws -> T) throws -> T {
        let fm = FileManager.default
        try fm.createDirectory(
            at: directory, withIntermediateDirectories: true,
            attributes: [.posixPermissions: 0o700])
        let fd = open(directory.appendingPathComponent(".lock").path, O_CREAT | O_RDWR, 0o600)
        guard fd >= 0 else { throw failure("Cannot open history lock") }
        defer { close(fd) }
        guard lockf(fd, F_TLOCK, 0) == 0 else { throw failure("History is busy; retry shortly") }
        defer { _ = lockf(fd, F_ULOCK, 0) }
        return try body()
    }

    func failure(_ message: String) -> NSError {
        NSError(domain: "Myaku history", code: 1, userInfo: [NSLocalizedDescriptionKey: message])
    }

    func files() throws -> [URL] {
        try FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: [.fileSizeKey, .isRegularFileKey, .isSymbolicLinkKey]
        )
        .filter { $0.pathExtension == "json" }
        .sorted { $0.lastPathComponent < $1.lastPathComponent }
    }

    func timestamp(_ url: URL) -> TimeInterval? {
        Double(url.deletingPathExtension().lastPathComponent).map { $0 / 1000 }
    }

    func prune(now: Date) throws {
        var remaining: [(URL, Int)] = []
        for url in try files() {
            let values = try url.resourceValues(forKeys: [
                .fileSizeKey, .isRegularFileKey, .isSymbolicLinkKey,
            ])
            guard values.isRegularFile == true, values.isSymbolicLink != true,
                let time = timestamp(url)
            else { continue }
            let size = values.fileSize ?? 0
            if now.timeIntervalSince1970 - time > Self.maxAge || size > Self.maxBytes {
                try FileManager.default.removeItem(at: url)
            } else {
                remaining.append((url, size))
            }
        }
        var bytes = remaining.reduce(0) { $0 + $1.1 }
        for (url, size) in remaining where bytes > Self.maxBytes {
            try FileManager.default.removeItem(at: url)
            bytes -= size
        }
    }

    func compact(_ report: [String: Any]) -> [String: Any] {
        let rows = report["processes"] as? [[String: Any]] ?? []
        let keys = [
            "cpu_percent", "footprint_bytes", "disk_read_bytes_per_second",
            "disk_write_bytes_per_second",
        ]
        var selected: [Int: [String: Any]] = [:]
        var leaders: [String: [Int]] = [:]
        for key in keys {
            let top = rows.filter { $0[key] is NSNumber }.sorted {
                let a = ($0[key] as? NSNumber)?.doubleValue ?? 0
                let b = ($1[key] as? NSNumber)?.doubleValue ?? 0
                let firstPID = ($0["pid"] as? NSNumber)?.intValue ?? 0
                let secondPID = ($1["pid"] as? NSNumber)?.intValue ?? 0
                return a == b ? firstPID < secondPID : a > b
            }.prefix(5)
            leaders[key] = top.compactMap { ($0["pid"] as? NSNumber)?.intValue }
            for row in top {
                if let pid = (row["pid"] as? NSNumber)?.intValue { selected[pid] = row }
            }
        }
        var result = report
        result["processes"] = selected.keys.sorted().compactMap { selected[$0] }
        result["leaders"] = leaders
        result["observed_disk"] = Dictionary(
            uniqueKeysWithValues: keys.suffix(2).map { key in
                (key, rows.reduce(0.0) { $0 + (($1[key] as? NSNumber)?.doubleValue ?? 0) })
            })
        result["myaku_version"] = BuildInfo.version
        result["history_schema_version"] = 1
        return result
    }

    @discardableResult
    func record(_ report: [String: Any], now: Date = Date()) throws -> Bool {
        try locked {
            if let last = try files().last, let time = timestamp(last),
                now.timeIntervalSince1970 - time < Self.interval
            {
                return false
            }
            try prune(now: now)
            let data = try JSONSerialization.data(
                withJSONObject: compact(report), options: [.sortedKeys])
            guard data.count <= Self.maxBytes else {
                throw failure("History sample exceeds size limit")
            }
            let name = String(format: "%016.0f.json", floor(now.timeIntervalSince1970 * 1000))
            let url = directory.appendingPathComponent(name)
            try data.write(to: url, options: .atomic)
            try FileManager.default.setAttributes(
                [.posixPermissions: 0o600], ofItemAtPath: url.path)
            try prune(now: now)
            return true
        }
    }

    func export() throws -> [String: Any] {
        try locked {
            try prune(now: Date())
            let samples = try files().compactMap { url -> Any? in
                let values = try url.resourceValues(forKeys: [
                    .isRegularFileKey, .isSymbolicLinkKey,
                ])
                guard values.isRegularFile == true, values.isSymbolicLink != true,
                    timestamp(url) != nil
                else { return nil }
                return try JSONSerialization.jsonObject(with: Data(contentsOf: url))
            }
            return [
                "schema_version": 1, "exported_at": ISO8601DateFormatter().string(from: Date()),
                "retention": [
                    "max_age_days": 7, "max_bytes": Self.maxBytes, "minimum_interval_seconds": 60,
                ],
                "notes": [
                    "Samples cover observed windows, not continuous activity. Gaps do not mean idle time.",
                    "Processes are the union of the top five per metric, not a complete process list.",
                    "PID can be reused between samples; process names do not identify a unique instance.",
                    "CPU 100 percent means one core for processes; system busy percent covers all cores.",
                    "Footprints include compressed/swapped allocations and must not be summed as physical RAM.",
                    "Disk totals cover readable processes, not device throughput or latency. GPU is unavailable.",
                    "Process names are included. No command arguments, executable paths or host identifiers are collected.",
                ],
                "samples": samples,
            ]
        }
    }

    func clear() throws {
        try locked {
            for url in try files() where timestamp(url) != nil {
                try FileManager.default.removeItem(at: url)
            }
        }
    }
}
