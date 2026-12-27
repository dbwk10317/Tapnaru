import DeckCore
import DeckHost
import Foundation
import IOKit

/// 이 컴퓨터의 부하. 태블릿이 보고 있는 동안에만 1초마다 잰다. 그래픽 메모리와 온도는 맥이 알려 주지 않아 비워 둔다.
final class Gauge {
    private static let every = 1000, first = 200, lull: Int64 = 4000
    private let queue = DispatchQueue(label: "부하", qos: .utility), lock = NSLock(), host = mach_host_self()
    private var now = Metrics(), askedAt = Int64.min / 2, on = false
    // 재는 줄만 만진다.
    private var before: [UInt32]?

    /// 마지막으로 잰 값. 한동안 묻지 않았으면 비어 있고, 다음 물음부터 새 값이 나온다.
    func read() -> Metrics {
        lock.lock(); defer { lock.unlock() }
        askedAt = Uptime.now()
        if !on { on = true; now = Metrics(); queue.async { [self] in before = ticks() }; again(Gauge.first) }
        return now
    }
    private func again(_ ms: Int) { queue.asyncAfter(deadline: .now() + .milliseconds(ms)) { [weak self] in self?.turn() } }
    private func turn() {
        let next = Metrics(cpu: cpu(), gpu: gpu(), ram: ram(), disk: disk())
        lock.lock(); defer { lock.unlock() }
        now = next; on = Uptime.now() - askedAt <= Gauge.lull; if on { again(Gauge.every) }
    }

    /// 켠 뒤로 CPU가 보낸 시간: 앱, 시스템, 쉼, 양보한 앱
    private func ticks() -> [UInt32]? {
        var v = host_cpu_load_info(), n = mach_msg_type_number_t(MemoryLayout<host_cpu_load_info>.size / MemoryLayout<integer_t>.size)
        let ok = withUnsafeMutablePointer(to: &v) { $0.withMemoryRebound(to: integer_t.self, capacity: Int(n)) { host_statistics(host, HOST_CPU_LOAD_INFO, $0, &n) } }
        return ok == KERN_SUCCESS ? [v.cpu_ticks.0, v.cpu_ticks.1, v.cpu_ticks.2, v.cpu_ticks.3] : nil
    }
    /// 앞의 물음 뒤로 CPU가 일한 비율
    private func cpu() -> Int? {
        guard let next = ticks() else { return nil }
        defer { before = next }
        // 32비트로 세다가 처음으로 돌아가는 수다.
        guard let spent = before.map({ b in next.indices.map { Double(next[$0] &- b[$0]) } }), case let all = spent.reduce(0, +), all > 0 else { return nil }
        return Int((100 * (all - spent[2]) / all).rounded())
    }
    /// 활성 상태 보기의 ‘사용된 메모리’와 같은 셈: 앱이 쓰는 것, 옮길 수 없는 것, 압축한 것
    private func ram() -> [Double]? {
        var v = vm_statistics64(), n = mach_msg_type_number_t(MemoryLayout<vm_statistics64>.size / MemoryLayout<integer_t>.size)
        let ok = withUnsafeMutablePointer(to: &v) { $0.withMemoryRebound(to: integer_t.self, capacity: Int(n)) { host_statistics64(host, HOST_VM_INFO64, $0, &n) } }
        guard ok == KERN_SUCCESS else { return nil }
        let used = Double(v.internal_page_count) - Double(v.purgeable_count) + Double(v.wire_count) + Double(v.compressor_page_count)
        func gb(_ bytes: Double) -> Double { (bytes / 1_073_741_824 * 10).rounded() / 10 }
        return [gb(max(used, 0) * Double(vm_kernel_page_size)), gb(Double(ProcessInfo.processInfo.physicalMemory))]
    }
    /// 그래픽 장치가 여러 개면 가장 바쁜 것
    private func gpu() -> Int? {
        var found: io_iterator_t = 0, most: Int?
        guard IOServiceGetMatchingServices(kIOMainPortDefault, IOServiceMatching("IOAccelerator"), &found) == KERN_SUCCESS else { return nil }
        defer { IOObjectRelease(found) }
        while case let one = IOIteratorNext(found), one != 0 {
            let facts = IORegistryEntryCreateCFProperty(one, cf("PerformanceStatistics"), kCFAllocatorDefault, 0)?.takeRetainedValue() as? [String: Any]
            if let n = (facts?["Device Utilization %"] as? NSNumber)?.intValue { most = max(most ?? 0, min(max(n, 0), 100)) }
            IOObjectRelease(one)
        }
        return most
    }
    /// 지울 수 있는 캐시는 빈 공간으로 친다. Finder가 말하는 것과 같다.
    private func disk() -> Int? {
        guard let v = try? URL(fileURLWithPath: "/").resourceValues(forKeys: [.volumeTotalCapacityKey, .volumeAvailableCapacityForImportantUsageKey]), let all = v.volumeTotalCapacity, all > 0, let free = v.volumeAvailableCapacityForImportantUsage else { return nil }
        let used = 1 - Double(free) / Double(all)
        return min(max(Int((100 * used).rounded()), 0), 100)
    }
}
