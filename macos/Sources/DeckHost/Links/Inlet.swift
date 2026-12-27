import DeckCore
import Foundation

/// 통로로 이어진 모듈 하나
package protocol Inlaid: AnyObject { func send(_ message: Json); func close() }
/// 모듈이 하는 말을 듣는 쪽
package protocol InlaidEar: AnyObject { func hear(_ message: Json); func closed() }

/// 앱 안의 모듈이 붙는 통로. 이 컴퓨터 안에서만 열리고, 사용자 폴더의 파일에 적힌 열쇠를 아는 프로그램만 통과한다.
/// 서로 열쇠를 안다는 증거만 보인다. 한 줄에 JSON 하나씩 주고받는다. 규약은 addons/blender/wire.py와 같다. 모두 판단하는 줄에서 한다.
package final class Inlet {
    /// 인사에 주는 시간, 인사하지 않은 연결의 수, 보내지 못하고 쌓인 말의 수, 이쪽에서 닫은 뒤 상대가 끊기를 기다리는 시간, 한 줄의 최대 길이
    private static let greeting = 3000, doorstep = 8, backlog = 256, linger = 500, longest = 64 * 1024

    private let file: URL, key = Chance.text(43), loop: Loop, connect: (Inlaid, Json) -> InlaidEar?
    private var waiting: [Line] = [], lines: [Line] = []

    /// file은 포트와 열쇠를 적어 둘 파일. 이 사용자만 읽을 수 있는 폴더에 있어야 한다.
    /// connect는 열쇠를 확인한 모듈과 그 인사말을 받는다. 받지 않으려면 nil을 돌려준다.
    package init(_ file: URL, _ loop: Loop, _ connect: @escaping (Inlaid, Json) -> InlaidEar?) { self.file = file; self.loop = loop; self.connect = connect }

    /// 문이 이 포트에 열렸다. 모듈이 찾아올 수 있게 적어 둔다.
    package func open(_ port: Int) throws {
        let next = file.appendingPathExtension("new")
        try Disk.write(Data(Json.object(["port": port, "key": key]).line.utf8), next); try Disk.rename(next, file)
    }
    package func end() {
        for l in waiting + lines { l.drop() }
        // 뒤에 켜진 프로그램이 적어 둔 것이면 남긴다.
        if let text = try? String(contentsOf: file, encoding: .utf8), text.contains(key) { try? FileManager.default.removeItem(at: file) }
    }
    package func accept(_ cable: Cable) {
        let l = Line(self, cable)
        if waiting.count >= Inlet.doorstep { waiting[0].drop() }
        waiting.append(l); l.begin()
    }
    package static func prove(_ key: String, _ who: String, _ first: String, _ second: String) -> String {
        Proof.encode(Proof.seal(Array(key.utf8), Array(["deck.link.1", who, first, second].joined(separator: "\n").utf8)))
    }

    private final class Line: Inlaid {
        private enum Stage { case greeting, open, closing, over }
        private unowned let inlet: Inlet; private let cable: Cable, loop: Loop, mine = Chance.text(24)
        private var stage = Stage.greeting, raw: [UInt8] = [], pending = 0, ear: InlaidEar?, limit: DispatchWorkItem?

        init(_ inlet: Inlet, _ cable: Cable) { self.inlet = inlet; self.cable = cable; loop = inlet.loop }
        func begin() {
            limit = loop.after(Inlet.greeting) { [weak self] in self?.drop() }
            put(.object(["t": "hello", "v": 1, "n": mine])); read()
        }
        private func read() {
            cable.read { [self] got in
                loop.now {
                    guard stage != .over else { return }
                    guard let got else { return drop() }
                    feed(got)
                    if stage != .over { read() }
                }
            }
        }
        private func feed(_ got: [UInt8]) {
            var from = raw.count; raw += got
            while stage != .over, stage != .closing, let end = raw[from...].firstIndex(of: 10) {
                guard end < Inlet.longest, let text = String(strict: raw[..<end]), let m = try? Json.parse(text), m.map != nil else { return drop() }
                raw.removeSubrange(...end); from = 0
                if stage == .greeting { greet(m) } else { ear?.hear(m) }
            }
            if raw.count >= Inlet.longest { drop() }
        }
        /// 열쇠를 아는 상대만 들인다.
        private func greet(_ m: Json) {
            guard let theirs = m["n"]?.text, let proof = m["proof"]?.text, Proof.same(proof, Inlet.prove(inlet.key, "addon", mine, theirs)) else { return drop() }
            limit?.cancel(); limit = nil; stage = .open
            inlet.waiting.removeAll { $0 === self }; inlet.lines.append(self)
            put(.object(["t": "ready", "proof": Inlet.prove(inlet.key, "host", theirs, mine)]))
            ear = inlet.connect(self, m)
            if ear == nil { close() }
        }
        private func put(_ m: Json) {
            pending += 1
            cable.write(Array((m.line + "\n").utf8)) { [self] ok in pending -= 1; if !ok { loop.now { drop() } } }
        }
        /// 받지 않는 상대에게 쌓아 두지 않는다.
        func send(_ message: Json) { if stage == .open, pending < Inlet.backlog { put(message) } }
        /// 보낸 말이 나간 뒤에 닫는다.
        func close() {
            guard stage == .open else { return }
            stage = .closing; cable.finish()
            limit = loop.after(Inlet.linger) { [weak self] in self?.drop() }
        }
        /// 끝났다. 듣던 쪽에는 이번 일을 마친 뒤에 한 번 알린다.
        func drop() {
            guard stage != .over else { return }
            stage = .over; limit?.cancel(); limit = nil; raw = []; cable.cut()
            inlet.waiting.removeAll { $0 === self }; inlet.lines.removeAll { $0 === self }
            if let ear { self.ear = nil; loop.post { ear.closed() } }
        }
    }
}
