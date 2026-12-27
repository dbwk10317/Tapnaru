#if canImport(WinSDK)
import DeckCore
import DeckHost
import Foundation
import WinSDK

/// 켜져 있는 진짜 OBS에 붙어 본다. Trial --obs <OBS의 config.json>
/// 다른 시험은 OBS 노릇을 하는 줄로 한다. 여기서는 우리가 만든 인사와 프레임을 진짜 OBS가 알아듣는지 본다. 줄(소켓)만 시험의 것이라 맥 없이 Windows에서 해 볼 수 있다.
/// 장면이 셋 이상 있어야 하고 짧은 녹화를 한 번 한다. 켠 것은 끝에 모두 되돌린다.
enum ObsReal {
    static func act() {
        let a = CommandLine.arguments; guard a.count == 3, a[1] == "--obs" else { return }
        do { try whole(URL(fileURLWithPath: a[2])); print("모두 통과") } catch { print("실패 \(error)"); exit(1) }
        exit(0)
    }

    /// 막히는 소켓 하나. 읽기와 쓰기를 저마다의 줄에서 하고 판단하는 줄에 알린다.
    private final class Wire: Cable, @unchecked Sendable {
        private static let started: Int32 = { var d = WSADATA(); return WSAStartup(0x0202, &d) }()
        private let loop: Loop, reads = DispatchQueue(label: "진짜 OBS 읽기", qos: .userInitiated), writes = DispatchQueue(label: "진짜 OBS 쓰기", qos: .userInitiated), ready = DispatchSemaphore(value: 0)
        private var s = INVALID_SOCKET, over = false

        init(_ loop: Loop, _ port: Int) {
            self.loop = loop; precondition(Wire.started == 0)
            reads.async { [self] in
                let t = socket(AF_INET, SOCK_STREAM, 0); var a = sockaddr_in(), on: Int32 = 1
                a.sin_family = ADDRESS_FAMILY(AF_INET); a.sin_port = UInt16(port).bigEndian; a.sin_addr.S_un.S_addr = UInt32(0x7F00_0001).bigEndian
                _ = withUnsafeBytes(of: &on) { setsockopt(t, Int32(IPPROTO_TCP.rawValue), TCP_NODELAY, $0.baseAddress!.assumingMemoryBound(to: CChar.self), 4) }
                let r = withUnsafePointer(to: &a) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { connect(t, $0, Int32(MemoryLayout<sockaddr_in>.size)) } }
                if r == 0 { s = t } else { closesocket(t) }
                ready.signal()
            }
        }
        func read(_ got: @escaping ([UInt8]?) -> Void) {
            reads.async { [self] in
                var b = [CChar](repeating: 0, count: 1 << 16); let n = s == INVALID_SOCKET ? 0 : Int(recv(s, &b, Int32(b.count), 0)), d = n > 0 ? b[..<n].map { UInt8(bitPattern: $0) } : nil
                loop.queue.async { [self] in if !over { got(d) } }
            }
        }
        func write(_ bytes: [UInt8], _ sent: @escaping (Bool) -> Void) {
            writes.async { [self] in
                ready.wait(); ready.signal(); let ok = s != INVALID_SOCKET && Int(send(s, bytes.map { CChar(bitPattern: $0) }, Int32(bytes.count), 0)) == bytes.count
                loop.queue.async { [self] in if !over { sent(ok) } }
            }
        }
        func finish() {}
        func cut() { over = true; writes.async { [self] in if s != INVALID_SOCKET { closesocket(s) } } }
    }

    private static func times(_ all: [Double]) -> String { let a = all.sorted(); return String(format: "p50 %.1f · p95 %.1f · 최대 %.1f ms (%d)", a[a.count / 2], a[Int(Double(a.count) * 0.95)], a.last!, a.count) }
    private static func clock() -> Double { Double(DispatchTime.now().uptimeNanoseconds) / 1e6 }

    private static func whole(_ file: URL) throws {
        try LinkTrials.folder { folder in
            let vault = try Vault(folder), setup = Setup(vault, name: "시험"), loop = Loop("진짜 OBS"), link = ObsLink(file, setup, dial: { loop, _, port, _ in Wire(loop, port) }, find: { .init(version: "33.0.3", run: "1/1") })
            nonisolated(unsafe) var seenAt = 0.0, lives = 0
            func on<T>(_ work: () throws -> T) rethrows -> T { try loop.queue.sync(execute: work) }
            func until(_ what: String, _ ms: Int = 5000, _ ok: () -> Bool) throws { try RuntimeTrials.until(what, ms, ok) }
            defer { on { link.end() }; Thread.sleep(forTimeInterval: 0.2); _ = vault.flush(2000) }
            on { link.begin(Ears(loop: loop, live: { _ in seenAt = clock(); lives += 1 })); link.watch(true, nil) }
            func now() -> Live { on { link.now } }
            func item(_ name: String) -> Live.Item? { now().items[name] }
            func press(_ name: String, _ scene: String? = nil, _ want: Bool? = nil) throws -> (done: Done, ms: Double, from: Double) {
                let ready = DispatchSemaphore(value: 0); nonisolated(unsafe) var r = Done(""), from = 0.0, to = 0.0
                on { from = clock(); link.press(name, .init(ref: scene, on: want)) { r = $0; to = clock(); ready.signal() } }
                guard ready.wait(timeout: .now() + 3) == .success else { throw Failed("태블릿이 기다리는 시간 안에 답이 없다: \(name)") }; return (r, to - from, from)
            }
            func act(_ name: String, _ scene: String? = nil, _ want: Bool? = nil, _ state: String = "done", _ code: String? = nil) throws { try equal(Done(state, code: code), try press(name, scene, want).done, "\(name) \(want.map(String.init) ?? "")") }

            try until("꺼진 연동") { on { link.card.state } == "off" }; let began = clock(); link.act("enable"); try until("이어지기") { on { link.up } }; print(String(format: "켜고 이어지기까지 %.0f ms", clock() - began), on { link.card.appVersion } ?? "")
            let first = now(), scenes = first.list.map(\.ref); print(first.list.map(\.name).joined(separator: ", ")); try expect(scenes.count > 2, "장면이 셋보다 적다"); try expect(first.now != nil, "나가는 장면을 모른다")

            var answers: [Double] = [], shows: [Double] = []
            for i in 0..<24 {
                let to = scenes[(i + 1) % 3], r = try press("scene", to, true); try equal(Done("done"), r.done, "장면"); answers.append(r.ms)
                try until("장면이 바뀐다") { now().now == to }; shows.append(on { seenAt } - r.from); Thread.sleep(forTimeInterval: 0.36)
            }
            print("장면을 누르고 결과까지 \(times(answers))\n장면을 누르고 새 모습까지 \(times(shows))")
            for i in 0..<7 { try act("scene", scenes[i % 3], true) }; try until("마지막에 누른 장면") { now().now == scenes[0] }; Thread.sleep(forTimeInterval: 0.5); try equal(scenes[0], now().now, "마지막에 누른 장면")

            try act("studio", nil, true); try expect(now().next != nil, "미리 보기가 없다"); try act("scene", scenes[2], false); try until("미리 보기") { now().next == scenes[2] }; try equal(scenes[0], now().now, "나가는 장면")
            try act("transition"); try until("전환") { now().now == scenes[2] }
            // 바뀌는 동안에 이어서 눌러도 나간다고 답한 것이 나가고, 마지막에 고른 미리 보기가 남는다. 정말로 무엇이 송출되는지는 C#의 시험이 OBS에 따로 물어본다.
            for round in 0..<6 {
                var air = now().now!, left = 0; let done = DispatchSemaphore(value: 0); nonisolated(unsafe) var sent: [(String, Done)] = []
                for (to, want) in [(scenes[round % 3], true), (scenes[(round + 1) % 3], true), (scenes[(round + 2) % 3], false)] {
                    on { link.press("scene", .init(ref: to, on: want)) { if want { sent.append((to, $0)) }; done.signal() } }; left += 1; Thread.sleep(forTimeInterval: Double(20 + 30 * round) / 1000)
                }
                for _ in 0..<left { guard done.wait(timeout: .now() + 3) == .success else { throw Failed("겹쳐 누른 것에 답이 없다") } }
                for (to, d) in sent { try expect(d == Done("done") || d == Done("cancelled", code: "working"), "겹쳐 누른 결과 \(d)"); if d.state == "done" { air = to } }
                try until("겹쳐 누른 뒤의 장면 \(round)") { now().now == air && now().next == scenes[(round + 2) % 3] && now().items["scene"]?.code == nil }; Thread.sleep(forTimeInterval: 0.5); try equal(air, now().now, "나가는 장면"); try equal(scenes[(round + 2) % 3], now().next, "고른 미리 보기")
            }
            try act("studio", nil, false); try equal(nil, now().next, "끝난 스튜디오 모드")
            if item("muteSound")?.code == nil, let was = item("muteSound")?.on { try act("muteSound", nil, !was); try equal(!was, item("muteSound")?.on, "소리"); try act("muteSound", nil, was); try equal(was, item("muteSound")?.on, "소리") }

            try equal("not_recording", item("pause")?.code, "녹화 전"); let start = try press("record", nil, true); try equal(Done("done"), start.done, "녹화"); print(String(format: "녹화를 누르고 시작까지 %.1f ms", start.ms)); try equal(["running"], on { link.jobs.map(\.state) }, "하는 일")
            // OBS는 멈춤과 이어서가 한 프레임 안에 겹치면 녹화를 다시 흘리지도 끝내지도 못한다(33.0.3에서 되풀이해 확인). 손가락은 그렇게 빠르지 않다. 여기서도 손가락만큼 쉰다.
            Thread.sleep(forTimeInterval: 1.2); try act("pause", nil, true); try equal(["paused"], on { link.jobs.map(\.state) }, "멎은 일"); Thread.sleep(forTimeInterval: 0.12)
            try act("pause", nil, false); try equal(["running"], on { link.jobs.map(\.state) }, "이어진 일"); Thread.sleep(forTimeInterval: 0.12)
            let stop = try press("record", nil, false); try equal(Done("done"), stop.done, "녹화 끝"); print(String(format: "녹화를 끝내기까지 %.1f ms", stop.ms)); try until("끝난 녹화") { item("record")?.on == false && on { link.jobs.isEmpty } }
            try act("replaySave", nil, nil, "failed", "replay_off"); try act("chapter", nil, nil, "failed", "not_recording")

            let ready = DispatchSemaphore(value: 0); nonisolated(unsafe) var jpg: String?; let asked = clock(); on { link.shot(scenes[0]) { jpg = $0; ready.signal() } }; guard ready.wait(timeout: .now() + 3) == .success else { throw Failed("그림에 답이 없다") }
            print("그림 \(jpg.map { "\($0.utf8.count)자" } ?? "없음(한 가지 색)")", String(format: "%.1f ms", clock() - asked)); try expect((jpg?.utf8.count ?? 0) <= 45_000, "큰 그림")
            try act("scene", first.now, true); try until("처음 장면") { now().now == first.now }

            let calm = on { lives }; Thread.sleep(forTimeInterval: 7); try equal(calm, on { lives }, "달라진 것이 없는데 알렸다"); try expect(on { link.up }, "쉬는 동안 끊겼다")
            link.act("disable"); try until("끊기") { now().link == "none" }
        }
    }
}
#endif
