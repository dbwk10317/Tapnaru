import DeckCore
import Dispatch
import Foundation

/// 다른 프로그램을 켜고 끄는 일
package enum Tool {
    /// 켜고 끝날 때까지 기다린다. 켜지 못했거나, 시간(ms)이 지났거나, 그만두라고 했으면 nil
    package static func run(_ exe: URL, _ args: [String], in folder: URL, patience: Int64, _ stop: () -> Bool) -> Int32? {
        let p = make(exe, args, in: folder), over = DispatchSemaphore(value: 0)
        p.standardOutput = FileHandle.nullDevice; p.terminationHandler = { _ in over.signal() }
        guard (try? p.run()) != nil else { return nil }
        let until = Uptime.now() + patience
        while over.wait(timeout: .now() + .milliseconds(50)) == .timedOut {
            if Uptime.now() < until, !stop() { continue }
            p.terminate()
            if over.wait(timeout: .now() + .seconds(2)) == .timedOut { force(p) }
            return nil
        }
        return p.terminationReason == .exit ? p.terminationStatus : nil
    }
    /// 켜서 적는 글을 모두 받는다. 끝날 때까지 기다린다. 켜지 못했거나, 오류로 끝났거나, 시간(ms)이 지났거나, 글이 most 바이트를 넘으면 nil
    package static func read(_ exe: URL, _ args: [String], in folder: URL, patience: Int64, most: Int) -> [UInt8]? {
        let p = make(exe, args, in: folder), out = Pipe(), over = DispatchSemaphore(value: 0)
        p.standardOutput = out; p.terminationHandler = { _ in over.signal() }
        guard (try? p.run()) != nil else { return nil }
        let until = Uptime.now() + patience, limit = DispatchWorkItem { force(p) }
        DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + .milliseconds(Int(patience)), execute: limit)
        defer { limit.cancel() }
        var text: [UInt8] = []
        while let got = next(out.fileHandleForReading, until) { text += got; if text.count > most { force(p); return nil } }
        // 글은 다 받았다. 시간이 지나 끊긴 것이면 여기서 드러난다.
        if over.wait(timeout: .now() + .milliseconds(Int(max(until - Uptime.now(), 0)))) == .timedOut { force(p); return nil }
        return p.terminationReason == .exit && p.terminationStatus == 0 ? text : nil
    }
    /// 파이프에 온 만큼. 끝났거나 때(until)가 지났으면 nil. 켠 것이 다른 것을 또 켜서 그쪽이 파이프를 쥐고 있어도 때가 되면 돌아온다.
    fileprivate static func next(_ h: FileHandle, _ until: Int64? = nil) -> [UInt8]? {
#if canImport(Darwin)
        var b = [UInt8](repeating: 0, count: 4096)
        while true {
            if let until {
                var d = pollfd(fd: h.fileDescriptor, events: Int16(POLLIN), revents: 0)
                let left = until - Uptime.now(), n = left > 0 ? poll(&d, 1, Int32(min(left, 60_000))) : 0
                if n < 0, errno == EINTR { continue }
                if n == 0, Uptime.now() < until { continue }
                if n <= 0 { return nil }
            }
            let n = Darwin.read(h.fileDescriptor, &b, b.count)
            if n < 0, errno == EINTR { continue }
            return n > 0 ? Array(b[..<n]) : nil
        }
#else
        let d = h.availableData; return d.isEmpty ? nil : Array(d)
#endif
    }
    fileprivate static func make(_ exe: URL, _ args: [String], in folder: URL) -> Process {
        let p = Process()
        p.executableURL = exe; p.arguments = args; p.currentDirectoryURL = folder; p.standardInput = FileHandle.nullDevice; p.standardError = FileHandle.nullDevice
        return p
    }
    /// 곧바로 끝낸다.
    fileprivate static func force(_ p: Process) {
        guard p.isRunning else { return }
#if canImport(Darwin)
        kill(p.processIdentifier, SIGKILL)
#else
        p.terminate()
#endif
    }

    /// 켜 두고 하는 말을 한 줄씩 듣는다. 듣는 것은 전용 줄에서 한다.
    package final class Teller {
        /// 프로그램이 끝날 때 스스로 끝나기를 기다리는 시간(ms)
        private static let farewell: Int64 = 150
        private let child: Process, out = Pipe(), lock = NSLock()
        private var over = false

        /// line과 ended는 전용 줄에서 부른다. ended는 end를 부르지 않았을 때만, 한 번 온다. 켜지 못했으면 nil
        package init?(_ exe: URL, _ args: [String], in folder: URL, line: @escaping (String) -> Void, ended: @escaping () -> Void) {
            child = Tool.make(exe, args, in: folder); child.standardOutput = out
            guard (try? child.run()) != nil else { return nil }
            Thread.detachNewThread { [self] in
                var raw: [UInt8] = []
                while let got = Tool.next(out.fileHandleForReading) {
                    raw += got
                    while let end = raw.firstIndex(of: 10) { let l = String(decoding: raw[..<end], as: UTF8.self); raw.removeSubrange(...end); if live { line(l.hasSuffix("\r") ? String(l.dropLast()) : l) } }
                    if raw.count > 4096 { raw = [] }                                     // 규칙에 없는 긴 말
                }
                if live { end(); ended() }
            }
        }
        private var live: Bool { lock.lock(); defer { lock.unlock() }; return !over }
        /// 끈다. 이 뒤에는 아무것도 알리지 않는다. 프로그램이 끝나는 중이면(last) 나중에 하기로 한 일은 하지 못하므로, 잠깐만 기다렸다가 곧바로 끝낸다.
        package func end(last: Bool = false) {
            lock.lock(); let first = !over; over = true; lock.unlock()
            guard first, child.isRunning else { return }
            child.terminate()
            guard last else { return DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + .seconds(2)) { [child] in Tool.force(child) } }
            let until = Uptime.now() + Teller.farewell
            while child.isRunning, Uptime.now() < until { Thread.sleep(forTimeInterval: 0.005) }
            Tool.force(child)
        }
    }
}
