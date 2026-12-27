import DeckCore
import Dispatch
import Foundation

/// 암호가 풀린 바이트가 오가는 줄. 부르는 것도 알리는 것도 판단하는 줄(Loop.queue)에서만 한다.
package protocol Cable: AnyObject {
    /// 다음 바이트를 한 번 받는다. 다시 불러야 더 온다. nil이면 끝났거나 끊겼다.
    func read(_ got: @escaping ([UInt8]?) -> Void)
    /// 차례로 내보낸다. 내보냈으면 true, 못 보냈으면 false로 한 번 알린다.
    func write(_ bytes: [UInt8], _ sent: @escaping (Bool) -> Void)
    /// 적은 것이 모두 나간 뒤에 이쪽은 더 보낼 것이 없다고 알린다.
    func finish()
    /// 곧바로 끊는다. 이 뒤에는 아무것도 알리지 않아도 된다.
    func cut()
    /// 상대가 찾아온 이쪽의 주소. 이어지기 전이거나 알 수 없으면 nil
    var here: String? { get }
}
package extension Cable { var here: String? { nil } }

/// 태블릿이 붙는 문. 규약은 contract/protocol.ts의 머리글이다. 여기서는 형식만 보고, 누구인지는 Host가 묻는다.
/// 요청은 한 가지뿐이라 웹 서버를 쓰지 않는다. 그 한 가지와 조금이라도 다르면 답하고 끊는다.
package final class Server {
    /// 인사에 주는 시간, 인사하지 않은 연결의 수, 보내지 못하고 쌓인 말의 수, 마지막 말이 나간 뒤 상대가 끊기를 기다리는 시간, 마지막 말이 나가기를 기다리는 시간
    private static let greeting = 5000, doorstep = 16, backlog = 512, linger = 500, last = 3000

    private let loop: Loop, connect: (Socket) -> Ear, ours: (String) -> Bool
    /// 아직 이어지지 않은 연결. 넘치면 오래된 것부터 끊는다.
    private var waiting: [Line] = []
    private var lines: [Line] = []
    private var settled: (() -> Void)?

    /// connect는 판단하는 줄에서 부른다. ours는 태블릿에 알려 준 집 안 주소인지 묻는다. VPN처럼 다른 길로 들어온 연결은 받지 않는다.
    package init(_ loop: Loop, _ connect: @escaping (Socket) -> Ear, ours: @escaping (String) -> Bool = { _ in true }) { self.loop = loop; self.connect = connect; self.ours = ours }

    /// 새 연결. 암호를 맞추는 일이 끝나지 않았어도 된다. 판단하는 줄에서 부른다.
    package func accept(_ pipe: Cable) {
        let l = Line(self, pipe)
        if waiting.count >= Server.doorstep { waiting.removeFirst().drop() }
        waiting.append(l); l.begin()
    }
    /// 이미 닫기로 한 줄이 마지막 말을 마칠 때까지 잠깐 기다렸다가 모두 끊는다. 다른 스레드에서 부른다.
    package func end(_ ms: Int = 300) {
        let over = DispatchSemaphore(value: 0)
        loop.post { [self] in
            for l in waiting { l.drop() }
            waiting = []
            if lines.isEmpty { over.signal() } else { settled = { over.signal() } }
        }
        _ = over.wait(timeout: .now() + .milliseconds(ms))
        loop.post { [self] in settled = nil; for l in lines { l.drop() }; lines = [] }
    }

    private final class Line: Socket {
        private enum Stage { case greeting, open, closing, over }
        private unowned let server: Server; private let pipe: Cable, loop: Loop
        private var stage = Stage.greeting, head: [UInt8] = [], frames = Frames(), ear: Ear?, pending = 0, limit: DispatchWorkItem?

        init(_ server: Server, _ pipe: Cable) { self.server = server; self.pipe = pipe; loop = server.loop }
        func begin() {
            limit = loop.after(Server.greeting) { [weak self] in self?.drop() }
            read()
        }
        private func read() {
            pipe.read { [self] got in
                loop.now {
                    guard stage != .over else { return }
                    guard let got, stage != .greeting || pipe.here.map(server.ours) ?? true else { return drop() }
                    if stage == .greeting { greet(got) } else { hear(got) }
                    if stage != .over { read() }
                }
            }
        }

        // ── 인사말 ──

        private func greet(_ got: [UInt8]) {
            let before = head.count; head += got
            guard let end = Greeting.end(head, from: before) else { if head.count >= Greeting.longest { drop() }; return }
            // 답을 받기 전에는 아무것도 보내지 않는 것이 규칙이다. 먼저 보낸 것이 있으면 상대가 이 규약을 쓰지 않는다.
            let (code, key) = end + 4 == head.count && end <= Greeting.longest ? Greeting.judge(head[..<end]) : (400, "")
            head = []; server.waiting.removeAll { $0 === self }; limit?.cancel(); limit = nil
            server.lines.append(self)
            guard code == 101 else { leave(Greeting.answer(code, key)); return pipe.finish() }
            put(Greeting.answer(code, key)); stage = .open; ear = server.connect(self)
        }

        // ── 이어진 줄 ──

        private func hear(_ got: [UInt8]) {
            guard stage == .open else { return closing(got) }
            let pieces: [Frames.Piece]
            do { pieces = try frames.feed(got) } catch { return drop() }
            for p in pieces {
                switch p {
                case .text(let s): if stage == .open { ear?.text(s) }                    // 앞의 말을 듣고 닫기로 했으면 뒤의 말은 듣지 않는다.
                case .ping(let b): if stage == .open { put(Frames.pong(b)) }
                case .close: if stage == .open { put(Frames.close()); pipe.finish() }; return drop(later: true)
                }
            }
        }
        /// 닫자고 한 뒤. 상대가 마지막 말을 받고 답하기만 기다린다. 답이 오면 이쪽도 말을 마친다. 요청을 거절한 뒤에 온 것은 보지 않는다.
        private func closing(_ got: [UInt8]) {
            guard ear != nil else { return }
            guard let said = try? frames.feed(got) else { return drop() }
            if said.contains(where: { if case .close = $0 { true } else { false } }) { pipe.finish(); drop(later: true) }
        }
        private func put(_ bytes: [UInt8], _ sent: (() -> Void)? = nil) {
            pending += 1
            pipe.write(bytes) { [self] ok in pending -= 1; if ok { sent?() } else { loop.now { drop() } } }
        }
        /// 마지막 말을 보내고 닫는다. 이쪽에서 먼저 끊으면 이미 보낸 말까지 사라질 수 있어서, 상대가 받고 답하거나 끊기를 잠깐 기다린다.
        /// 닫자는 말 바로 뒤에 말을 마치지도 않는다(RFC 6455 7.1.1). 그 답을 쓰다가 끊기는 상대가 있다.
        private func leave(_ word: [UInt8]) {
            stage = .closing; wait(Server.last)
            put(word) { [self] in if stage == .closing { wait(Server.linger) } }
        }
        private func wait(_ ms: Int) { limit?.cancel(); limit = loop.after(ms) { [weak self] in self?.drop() } }

        // 판단하는 줄에서 부른다. 곧바로 돌아오고, 그 안에서 Host를 부르지 않는다.
        func send(_ text: String) {
            guard stage == .open else { return }
            if pending >= Server.backlog { return drop() }                              // 받지 않는 상대에게 쌓아 두지 않는다.
            put(Frames.text(text))
        }
        /// 보낸 말이 나간 뒤에 닫는다.
        func close() { if stage == .open { leave(Frames.close()) } }

        /// 끝났다. 듣던 쪽에는 이번 일을 마친 뒤에 알린다. later면 적은 것이 나갈 시간을 준다.
        func drop(later: Bool = false) {
            guard stage != .over else { return }
            stage = .over; limit?.cancel(); limit = nil; head = []
            if later { loop.after(Server.linger) { [pipe] in pipe.cut() } } else { pipe.cut() }
            server.waiting.removeAll { $0 === self }; server.lines.removeAll { $0 === self }
            if let ear { self.ear = nil; loop.post { ear.closed() } }
            if server.lines.isEmpty, let s = server.settled { server.settled = nil; s() }
        }
    }
}
