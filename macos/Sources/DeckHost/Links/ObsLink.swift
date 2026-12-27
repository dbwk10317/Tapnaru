import DeckCore
import Dispatch
import Foundation

/// OBS Studio와 이어진 줄(obs-websocket). 언제 붙고 무엇을 묻고 정말 되었는지는 Obs가 정한다. 여기서는 그 말대로 파일을 읽고 소켓을 다룬다.
/// 사용자가 이 컴퓨터에서 켠 뒤에만 붙는다. 비밀번호는 붙을 때마다 OBS의 설정 파일에서 읽어 쓰고, 저장하거나 적거나 보이지 않는다.
package final class ObsLink: LiveLink {
    /// 이 사용자가 켜 둔 OBS나 깔린 OBS. run은 켤 때마다 다른 값이고, 꺼져 있으면 nil. asking이면 사람이 답할 창이 떠 있다. 알 수 없으면 false다.
    package struct Spot: Equatable { package let version: String?, run: String?, asking: Bool; package init(version: String?, run: String?, asking: Bool = false) { self.version = version; self.run = run; self.asking = asking } }
    /// 설정 파일이 이보다 크면 OBS의 것이 아니다.
    private static let most = 1 << 16

    package let pack = Obs.pack, keys: [String: String?] = [:]
    package private(set) var card = LinkCard(Obs.pack, Obs.name, "not_found")
    package private(set) var now = Live(pack: Obs.pack, link: "none", code: "link_off")
    package var up: Bool { card.state == "connected" }
    package var jobs: [Job] { obs.jobs(Uptime.now()) }

    private let file: URL, setup: Setup, dial: Outposts.Dial, find: () -> Spot?
    private let looker = DispatchQueue(label: "OBS 살피기", qos: .utility), waiting = Flag()
    private var hand: Hand!, obs: Obs!, ears: Ears?, line: Line?, over = false
    /// 태블릿이 붙어 있는가, 앞에 있는 것을 본 마지막 프로세스
    private var wanted = false, met: Int32?
    /// 이어져 있지 않은 동안 다시 살피는 간격(ms). 앱 목록만 보아서는 두 번 살피는 사이에 꺼졌다 켜진 것을 모른다. OBS는 줄을 닫고도 몇 초 뒤에야 사라지기도 한다.
    private let every: Int64
    /// 다시 살피기로 해 두었다.
    private var hoping = false
    /// 기계가 깨워 달라고 한 때
    private var alarm: DispatchSourceTimer?, armed: Int64?

    /// file은 OBS의 WebSocket 설정(config.json). find는 OBS를 찾는다. 뒤에서 부른다.
    package init(_ file: URL, _ setup: Setup, every: Int64 = 5000, dial: @escaping Outposts.Dial, find: @escaping () -> Spot?) {
        self.file = file; self.setup = setup; self.every = every; self.dial = dial; self.find = find
        hand = Hand(self); obs = Obs(hand)
    }
    package func begin(_ ears: Ears) {
        self.ears = ears; let loop = ears.loop
        // 늦지 않게 깬다. 맥은 그냥 둔 알람을 기다린 시간의 1할까지 늦춘다.
        let t = DispatchSource.makeTimerSource(flags: .strict, queue: loop.queue); alarm = t
        t.setEventHandler { [weak self] in loop.now { if let self { self.armed = nil; self.tell { self.obs.tick($0) } } } }
        t.schedule(deadline: .distantFuture); t.activate()
        tell { obs.enable(on, $0) }; look()
    }
    package func end() { over = true; alarm?.cancel(); alarm = nil; line?.drop(); line = nil }

    private var on: Bool { setup.now.linked.contains(pack) }
    /// 볼 사람이 있는데 이어져 있지 않다.
    private var alone: Bool { wanted && !up && on }
    package func act(_ action: String) {
        let on = action == "enable"
        setup.change { [pack] s in s.linked.removeAll { $0 == pack }; if on { s.linked.append(pack) } }
        ears?.loop.post { [weak self] in if let self { tell { self.obs.enable(self.on, $0) } } }
    }
    /// 기계에 알리고, 다음에 다시 불러야 하는 때를 맞춘다.
    private func tell(_ what: (Int64) -> Void) {
        guard !over else { return }
        what(Uptime.now())
        if alone, !hoping { hoping = true; ears?.after(every) { [weak self] in if let self { hoping = false; if alone, !over { look(); tell { _ in } } } } }
        let at = obs.wakeAt
        guard at != armed else { return }
        armed = at
        alarm?.schedule(deadline: at.map { .now() + .milliseconds(Int(min(max($0 - Uptime.now(), 1), 60_000))) } ?? .distantFuture, leeway: .nanoseconds(0))
    }

    // ── 살피기 ──

    /// 깔렸는지, 켜져 있는지 본다. 뒤에서 하나씩 한다. 밀린 것은 한 번에 하고, 먼저 본 것이 나중에 전해지는 일이 없다.
    package func look() {
        guard let loop = ears?.loop, waiting.raise() else { return }
        looker.async { [weak self] in
            guard let self else { return }
            _ = waiting.take(); let s = find()
            loop.post { [weak self] in if let self { tell { self.obs.app(s != nil, s?.version, s?.run, asking: s?.asking == true, $0) } } }
        }
    }
    package func watch(_ connected: Bool, _ ahead: Ahead?) {
        if connected != wanted { wanted = connected; tell { obs.want(connected, $0) } }
        // 앱 목록은 몇 초마다 살핀다. 앞에 나온 OBS는 그보다 먼저 안다.
        guard let ahead, ahead.process != met else { return }
        met = ahead.process; if Packs.ofProgram(ahead.app)?.id == pack { look() }
    }

    // ── 태블릿이 시키는 일 ──

    package func press(_ name: String, _ args: ToHost.Args, _ done: @escaping (Done) -> Void) { tell { obs.press(name, args, $0, done) } }
    package func shot(_ item: String, _ done: @escaping (String?) -> Void) { tell { obs.shot(item, $0, done) } }
    /// OBS의 동작은 앞에 있는 창과 상관없다. 지금 모습은 now에 있다.
    package func of(_ process: Int32) -> (state: String, mode: String?) { ("none", nil) }
    package func run(_ process: Int32, _ action: String, _ done: @escaping (Done) -> Void) { done(Done("failed", code: "update_host")) }

    // ── 기계가 시키는 일 ──

    private final class Hand: ObsOut {
        private unowned let link: ObsLink
        init(_ link: ObsLink) { self.link = link }
        func read() { link.fetch() }
        func dial(_ port: Int) { if let loop = link.ears?.loop { link.line = Line(link, loop, port) } }
        func send(_ text: String) { link.line?.send(text) }
        func hang() { link.line?.drop(); link.line = nil }
        /// 줄이 먼저 끊기고 프로세스는 조금 뒤에 사라진다.
        func look() { link.look(); for ms in [1000, 2500] as [Int64] { link.ears?.after(ms) { [weak link] in link?.look() } } }
        func live(_ live: Live) { link.now = live; link.ears?.live(live) }
        func jobs() { link.ears?.jobs() }
        func card() { link.show() }
    }
    private func show() {
        let c = obs.card, next = LinkCard(pack, Obs.name, c.state, appVersion: c.version, steps: c.steps.map(App.say), action: c.state == "not_found" ? nil : c.state == "off" ? "enable" : "disable")
        if next != card { card = next; ears?.card() }
    }
    private func fetch() {
        guard let loop = ears?.loop else { return }
        DispatchQueue.global(qos: .userInitiated).async { [weak self, file] in
            let s = ObsLink.server(file)
            loop.post { [weak self] in if let self { tell { self.obs.config(s, $0) } } }
        }
    }
    private static func server(_ file: URL) -> ObsServer? {
        guard let h = try? FileHandle(forReadingFrom: file) else { return nil }
        defer { try? h.close() }
        guard var b = (try? h.read(upToCount: most + 1)).map(Array.init), b.count <= most else { return nil }
        if b.starts(with: [0xEF, 0xBB, 0xBF]) { b.removeFirst(3) }                        // 메모장으로 고치면 붙는 표시
        return String(strict: b).flatMap(ObsServer.read)
    }

    // ── 줄 ──

    private func from(_ l: Line, _ what: (Obs, Int64) -> Void) { if l === line { tell { what(obs, $0) } } }
    private func lost(_ l: Line, _ code: Int?) { if l === line { line = nil; tell { obs.closed(code, $0) } } }

    /// OBS로 가는 줄 하나. 판단하는 줄에서만 움직인다. 놓은 줄에 대해서는 아무것도 알리지 않는다.
    private final class Line {
        /// 한 번에 받는 글의 크기. 이보다 큰 것을 보내는 것은 OBS가 아니다.
        private static let most = 4 << 20
        /// 닫자고 하고 끊기까지(ms)
        private static let farewell = 500
        private static let home = "127.0.0.1", name = "obswebsocket.json"

        private enum Stage { case greeting, open, leaving, over }
        private weak var link: ObsLink?
        private let loop: Loop, pipe: Cable, key = Data((0..<16).map { _ in UInt8.random(in: 0...255) }).base64EncodedString()
        private var stage = Stage.greeting, head: [UInt8] = [], frames = Frames(longest: Line.most, masked: false), limit: DispatchWorkItem?

        init(_ link: ObsLink, _ loop: Loop, _ port: Int) {
            self.link = link; self.loop = loop; pipe = link.dial(loop, Line.home, port, false)
            put(Greeting.ask(Line.home, port, Line.name, key)); read()
        }
        func send(_ text: String) { if stage == .open { put(Frames.text(text, masked: true)) } }
        /// 놓는다. 이어져 있었으면 닫자고 하고, 그 답을 듣거나 조금 기다린 뒤에 끊는다.
        func drop() { if stage == .open { put(Frames.close(masked: true)); leave() } else if stage == .greeting { cut() } }

        private func put(_ bytes: [UInt8]) { pipe.write(bytes) { [self] ok in if !ok { loop.now { ended(nil) } } } }
        private func read() {
            pipe.read { [self] got in
                loop.now {
                    if stage == .over { return }
                    guard let got else { return ended(nil) }
                    if stage == .greeting { greet(got) } else { hear(got) }
                    if stage != .over { read() }
                }
            }
        }
        private func greet(_ got: [UInt8]) {
            let before = head.count; head += got
            guard let end = Greeting.end(head, from: before) else { if head.count >= Greeting.longest { ended(nil) }; return }
            guard end <= Greeting.longest, Greeting.accepted(head[..<end], Line.name, key) else { return ended(nil) }
            // 받아들인다는 답 바로 뒤에 첫말이 붙어 오기도 한다.
            let more = Array(head[(end + 4)...]); head = []; stage = .open
            link?.from(self) { $0.opened($1) }; hear(more)
        }
        private func hear(_ got: [UInt8]) {
            guard let pieces = try? frames.feed(got) else { return ended(nil) }
            for p in pieces {
                switch p {
                case .text(let s): if stage == .open { link?.from(self) { $0.heard(s, $1) } }   // 앞의 말을 듣고 놓았으면 뒤의 말은 듣지 않는다.
                case .ping(let b): if stage == .open { put(Frames.pong(b, masked: true)) }
                case .close(let code): if stage == .open { put(Frames.close(masked: true)); leave(); link?.lost(self, code) } else { cut() }; return
                }
            }
        }
        private func ended(_ code: Int?) { let known = stage == .greeting || stage == .open; cut(); if known { link?.lost(self, code) } }
        private func leave() { stage = .leaving; limit = loop.after(Line.farewell) { [self] in cut() } }
        private func cut() { if stage == .over { return }; stage = .over; limit?.cancel(); limit = nil; pipe.cut() }
    }
}
