import DeckCore
import DeckHost
import Foundation

/// 시험 대신 컴퓨터 노릇을 한다. 서버와 판단은 진짜이고 그 아래의 맥만 흉내 낸 것이다. 다른 언어로 만든 태블릿이 진짜 소켓 위에서 이 서버와 이어지는지 본다(scripts/test_macos.py --net).
/// 소켓과 암호는 Tests/Net/front.py가 맡는다. 표준 입력과 출력으로 말을 주고받는다: 종류 한 글자, 줄의 번호와 길이(4바이트씩, 작은 자리부터), 내용
enum Rig {
    /// Trial --serve <이름표> <이름> <자료 폴더> <키 이름> <알릴 주소>
    static func act() {
        let a = CommandLine.arguments; guard a.count == 7, a[1] == "--serve" else { return }
        do { try serve(id: a[2], name: a[3], URL(fileURLWithPath: a[4]), key: a[5], at: a[6]) } catch { FileHandle.standardError.write(Data("\(error)\n".utf8)); exit(1) }
        exit(0)
    }

    /// front.py와 오가는 말. 듣는 것은 판단하는 줄에서 한다.
    private final class Front: Doorway, @unchecked Sendable {
        private let lock = NSLock(), out = FileHandle.standardOutput; private var ear: (met: (Cable) -> Void, told: (Listening) -> Void)?, open: [UInt32: Line] = [:]
        /// 태블릿이 찾아올 진짜 포트. 규약의 포트는 시험 여럿이 함께 쓸 수 없다.
        private(set) var port = 0, lines = 0; var loop: Loop!, opened: (Int) -> Void = { _ in }

        func send(_ kind: Character, _ id: UInt32 = 0, _ body: [UInt8] = []) {
            let n = UInt32(body.count), head = [kind.asciiValue!] + [id, n].flatMap { v in (0..<4).map { UInt8(truncatingIfNeeded: v >> (8 * UInt32($0))) } }
            lock.lock(); try? out.write(contentsOf: Data(head + body)); lock.unlock()
        }
        func listen(_ loop: Loop, _ port: Int, _ met: @escaping (Cable) -> Void, _ told: @escaping (Listening) -> Void) -> () -> Void {
            ear = (met, told); send("l", UInt32(port)); return { [weak self] in self?.ear = nil; self?.send("u") }
        }
        func announce(_ sign: Sign?) {}
        func take(_ kind: Character, _ id: UInt32, _ body: [UInt8]) {
            switch kind {
            case "l": if let ear { port = Int(String(decoding: body, as: UTF8.self)) ?? 0; ear.told(port > 0 ? .open : .shut); if port > 0 { opened(port) } }
            case "o": if let ear { let l = Line(self, id); open[id] = l; ear.met(l) } else { send("c", id) }
            case "d": open[id]?.take(body)
            case "e": open[id]?.take(nil)
            case "s": open[id]?.went(body == [1])
            default: break
            }
        }

        private final class Line: Cable {
            private unowned let front: Front; private let id: UInt32
            private var coming: [[UInt8]] = [], ended = false, want: (([UInt8]?) -> Void)?, sent: [(Bool) -> Void] = [], said = false
            init(_ front: Front, _ id: UInt32) { self.front = front; self.id = id }
            func take(_ b: [UInt8]?) { if let b { coming.append(b) } else { ended = true }; give() }
            private func give() {
                guard let w = want, !coming.isEmpty || ended else { return }
                want = nil; w(coming.isEmpty ? nil : coming.removeFirst())
            }
            func read(_ got: @escaping ([UInt8]?) -> Void) { want = got; if !coming.isEmpty || ended { front.loop.queue.async { [weak self] in self?.give() } } }
            func write(_ bytes: [UInt8], _ sent: @escaping (Bool) -> Void) {
                if !said { said = true; if bytes.starts(with: Array("HTTP/1.1 101".utf8)) { front.lines += 1 } }
                self.sent.append(sent); front.send("d", id, bytes)
            }
            func went(_ ok: Bool) { if !sent.isEmpty { sent.removeFirst()(ok) } }
            func finish() { front.send("f", id) }
            func cut() { want = nil; sent = []; front.send("c", id); front.open[id] = nil }
        }
    }

    /// 이 이름의 열쇠. 없으면 만든다. 인증서는 진짜 프로그램이 만드는 그대로다.
    private static func identity(_ folder: URL, _ name: String) throws -> (spki: String, pem: String) {
        let file = folder.appendingPathComponent(name + ".key"), key: Signer
        if let d = try? Data(contentsOf: file) { key = Signer(Array(d)) } else { key = Signer(); try Data(key.secret).write(to: file) }
        let open = Proof.decode(key.publicKey)!, secret = key.secret, paper = Certificate.make(open, serial: (0..<16).map { _ in UInt8.random(in: 0...255) }, now: Date()) { key.sign($0) }
        // SEC 1의 ECPrivateKey: 판, 비밀값, 곡선(P-256), 공개키
        let sec1 = [0x30, 0x77, 2, 1, 1, 4, 32] + secret.suffix(32) + [0xA0, 10, 6, 8, 0x2A, 0x86, 0x48, 0xCE, 0x3D, 3, 1, 7, 0xA1, 0x44, 3, 0x42, 0] + secret.prefix(65)
        func pem(_ what: String, _ b: [UInt8]) -> String { "-----BEGIN \(what)-----\n\(Data(b).base64EncodedString(options: [.lineLength64Characters, .endLineWithLineFeed]))\n-----END \(what)-----\n" }
        return (Proof.hash(open), pem("EC PRIVATE KEY", sec1) + pem("CERTIFICATE", paper))
    }

    private static func usb(_ at: UInt32, _ product: Int, _ kind: Int, _ name: String, _ parts: Ports.Fact.Part...) -> Ports.Fact { Ports.Fact(at: at, vendor: 0x1111, product: product, kind: kind, name: name, parts: parts) }
    /// 맥에 붙어 있는 키보드, 그리고 모니터의 허브와 그 아래의 것들
    private static let own = [usb(0x0210_0000, 1, 0, "Keyboard", .init(3, 1, 1))], shared = [usb(0x0110_0000, 2, 9, "Hub", .init(9, 0, 0)), usb(0x0111_0000, 3, 0, "Receiver", .init(3, 1, 1), .init(3, 1, 2)), usb(0x0112_0000, 4, 0, "Speaker", .init(1, 1, 0), .init(1, 2, 0)), usb(0x0113_0000, 5, 0, "Tablet", .init(6, 1, 1))]

    private static func serve(id: String, name: String, _ folder: URL, key: String, at: String) throws {
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true); let me = try identity(folder, key), front = Front(), mac = FakeMac(), link = FakeLink()
        // 이름표는 시험이 정한다. 처음 켤 때만 적는다.
        let v = try Vault(folder); if v.load("settings", Settings.read) == nil { v.save("settings", Settings(id: id, salt: Chance.text(24), name: name).line); _ = v.flush(3000) }
        let all = [FakeMac.blender, FakeMac.affinity, FakeMac.memo].map { Found(id: $0.id, name: $0.name, path: $0.path, version: "1.0") }
        var next: UInt64 = 1, executed: [String] = []; nonisolated(unsafe) var level = 0.4, muted = false
        func plug(_ all: [Ports.Fact]) -> [UInt64: Ports.Fact] { Dictionary(uniqueKeysWithValues: all.map { next += 1; return (next, $0) }) }
        mac.turn { $0.app = nil; $0.pane = nil; $0.usb = plug(own) }
        var p = Body.Parts(mac: mac, way: front, apps: .init(shelf: { all }, open: { all }, picture: { _ in nil }), dial: { _, _, _, _ in RuntimeTrials.Rope(Loop("없는 장비")) }); p.links = { _, _ in [link] }; p.only = at; p.own = FakeMac.own.process
        let speaker = Sounds.Device(id: "내장", name: "MacBook Pro 스피커", kind: "speaker", usb: false), mic = Sounds.Device(id: "마이크", name: "MacBook Pro 마이크", kind: "speaker", usb: false)
        func sound() { mac.ears.heard(Sounds.Fact(outputs: [speaker], output: speaker.id, sound: .init(volume: level, muted: muted, canVolume: true, canMute: true), mic: mic, voice: .init(volume: 0.5, muted: false, canVolume: true, canMute: true))) }
        mac.sounding = { name, a in if name == "host.volume", let v = a.value { level = Double(v) / 100 } else if name == "host.mute", let on = a.on { muted = on }; sound() }
        front.send("k", 0, Array(Json.object(["pem": me.pem, "spki": me.spki]).line.utf8))
        let body = try Body(folder, name: name, spki: me.spki, mark: Mark(folder, boot: Chance.text(8)), p), loop = body.runner.loop; front.loop = loop; front.opened = { body.lan.opened($0) }
        try RuntimeTrials.until("맥의 준비") { mac.ears != nil }; sound()

        func post<T>(_ work: @escaping (DeckCore.Host) -> T) -> T { let done = DispatchSemaphore(value: 0); nonisolated(unsafe) var r: T?; body.runner.post { r = work($0); done.signal() }; done.wait(); return r! }
        func answer(_ q: Json) -> Json {
            switch q.str("do") {
            case "hub": let on = q["on"]?.bool == true; mac.turn { $0.usb = plug(own + (on ? shared : [])) }; mac.ears.plugged(); return .null
            case "open": let to = [FakeMac.blender, FakeMac.affinity].first { "macos:" + $0.name.lowercased() == q.str("ref") } ?? FakeMac.memo; mac.stir { $0.app = to; $0.pane = FakeMac.pane(1) }; return .null
            case "volume": level = Double(q["value"]!.int!) / 100; sound(); return .null
            case "executed": executed += mac.took().filter { $0.hasPrefix("누름") }; return .list((loop.queue.sync { link.ran } + executed).map { .text($0) })
            case "count": return Json.object(["lines": loop.queue.sync { front.lines }, "fell": 0])
            case "pair": return .text(post { $0.openPairing() })
            default: return .text("모르는 부탁")
            }
        }
        var raw: [UInt8] = []; let from = FileHandle.standardInput
        while case let d = from.availableData, !d.isEmpty {
            raw += d; var i = 0
            while raw.count - i >= 9 {
                func num(_ at: Int) -> UInt32 { (0..<4).reduce(0) { $0 | UInt32(raw[at + $1]) << (8 * UInt32($1)) } }
                let n = Int(num(i + 5)); if raw.count - i - 9 < n { break }
                let kind = Character(UnicodeScalar(raw[i])), id = num(i + 1), said = Array(raw[(i + 9)..<(i + 9 + n)]); i += 9 + n
                if kind == "q" { front.send("a", 0, Array(Json.object(["r": answer(try Json.parse(String(decoding: said, as: UTF8.self)))]).line.utf8)) } else { loop.queue.async { front.take(kind, id, said) } }
            }
            raw.removeFirst(i)
        }
        body.end()
    }
}
