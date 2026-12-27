import Foundation

/// OBS의 설정 파일에 적힌 WebSocket 서버. password는 OBS가 묻지 않기로 했으면 nil. 글로 옮겨도 비밀번호는 나오지 않는다.
package struct ObsServer: Equatable, Sendable, CustomStringConvertible, CustomDebugStringConvertible, CustomReflectable {
    package let enabled: Bool, port: Int, password: String?
    package init(enabled: Bool, port: Int, password: String?) { self.enabled = enabled; self.port = port; self.password = password }
    package var description: String { "ObsServer(\(enabled), \(port))" }
    package var debugDescription: String { description }
    package var customMirror: Mirror { Mirror(self, children: ["enabled": enabled, "port": port]) }
    /// 비밀번호는 바이트로 견준다. 모양이 같은 글자도 OBS에게는 다른 비밀번호일 수 있다.
    package static func == (a: Self, b: Self) -> Bool { a.enabled == b.enabled && a.port == b.port && a.password.map { Array($0.utf8) } == b.password.map { Array($0.utf8) } }

    /// obs-websocket의 config.json. 적혀 있지 않은 것은 OBS의 기본값이다. 읽을 수 없으면 nil
    package static func read(_ text: String) -> ObsServer? {
        guard let o = try? Json.parse(text), o.map != nil else { return nil }
        let port = o.whole("server_port").flatMap { (1...65535).contains($0) ? Int($0) : nil } ?? 4455
        return ObsServer(enabled: o.flag("server_enabled") ?? false, port: port, password: o.flag("auth_required") == false ? nil : o.word("server_password") ?? "")
    }
}

/// OBS와 말하는 기계(Obs)가 시키는 일. 부르는 동안에 기계를 다시 부르지 않고 나중에 답한다.
package protocol ObsOut: AnyObject {
    /// OBS의 설정 파일을 읽어 Obs.config로 알린다.
    func read()
    /// 이 컴퓨터의 이 포트에 붙는다(WebSocket, obswebsocket.json). 붙으면 Obs.opened, 붙지 못했거나 끊겼으면 Obs.closed로 알린다.
    func dial(_ port: Int)
    func send(_ text: String)
    /// 줄을 놓는다. 붙는 중이면 그만둔다. 놓은 줄에 대해서는 아무것도 알리지 않는다.
    func hang()
    /// OBS가 아직 켜져 있는지, 묻는 창을 띄워 두었는지 살펴 Obs.app으로 알린다.
    func look()
    func live(_ live: Live)
    /// Obs.jobs가 달라졌다.
    func jobs()
    /// Obs.card가 달라졌다.
    func card()
}

/// OBS(obs-websocket 5)와 나누는 말. 언제 붙을지, 무엇을 물을지, 누른 것이 되었는지를 모두 여기서 정한다.
/// 줄과 파일과 프로세스는 부르는 쪽이 다루고 시각도 부르는 쪽이 준다. 기준은 android/host의 Obs.kt이고 contract/vectors/obs.json으로 같은지 본다.
///
/// 부탁은 하나씩 보내고 답을 들은 뒤에 다음 것을 보낸다. OBS는 한꺼번에 받은 부탁을 여러 스레드에서 차례 없이 처리한다.
/// OBS가 보내는 알림은 다시 읽으라는 신호로만 쓴다. 태블릿에 보이는 것은 언제나 물어서 들은 값이다.
package final class Obs {
    /// 창에 보일 상태(contract/host-ui.ts의 AppLink). steps는 contract/native-text.json의 이름
    package struct Sign: Equatable, Sendable { package let state: String, steps: String?, version: String? }

    private unowned let to: ObsOut
    package init(_ to: ObsOut) { self.to = to }

    // ── 바깥의 사정 ──

    private var on = false, wanted = false, installed = false
    private var lingerUntil: Int64 = 0
    private var found: String?
    /// 켜져 있는 OBS. 다시 켜면 다른 값이다.
    private var run: String?

    // ── 줄 ──

    /// rest: 붙지 않았다, look: 설정 파일을 읽는 중, dial: 붙는 중, hello: 인사를 기다린다, login: 비밀번호를 보냈다, up: 이어졌다
    private enum Phase: Int { case rest, look, dial, hello, login, up }
    private var phase = Phase.rest, phaseAt: Int64 = 0, tryAt: Int64 = 0
    /// 이어지기를 기다리기 시작한 때. 이어져 있거나 그럴 일이 없으면 nil
    private var waitingAt: Int64?
    private var asked = false
    private var server: ObsServer?
    /// OBS가 비밀번호를 받지 않은 설정
    private var denied: ObsServer?
    private var old = false
    /// OBS가 끝나는 중이라고 했다.
    private var leaving = false
    private var version: String?

    // ── 묻고 답하기 ──

    private struct Ask {
        let type: String, data: Json?
        init(_ type: String, _ data: KeyValuePairs<String, (any Jsonable)?>? = nil) { self.type = type; self.data = data.map(Json.object) }
    }
    /// data는 OBS가 되었다고 답했을 때만 있다.
    private struct Reply { let code: Int64, data: Json? }
    /// 답을 기다리는 부탁 하나
    private struct Flight { let id: String, at: Int64, got: ([Reply], Int64) -> Void }
    private var flight: Flight?
    private var ids = 0
    private var again = false
    private var readAt: Int64 = 0, retryAt: Int64 = 0

    private final class Press {
        /// target은 방송에 내보내라는 장면, nth는 누른 차례
        let name: String, args: ToHost.Args, at: Int64, target: String?, nth: Int, done: (Done) -> Void
        init(_ name: String, _ args: ToHost.Args, _ at: Int64, _ target: String?, _ nth: Int, _ done: @escaping (Done) -> Void) { self.name = name; self.args = args; self.at = at; self.target = target; self.nth = nth; self.done = done }
        var on: Bool { args.on == true }
        /// 미리 보기에 올리라는 장면
        var raise: String? { name == "scene" && target == nil ? args.ref : nil }
        /// 앞의 장면이 다 나가기를 기다렸다.
        var held = false
        /// OBS가 받은 때
        var took: Int64 = 0
        /// 시작하기를 기다리며 OBS가 창을 띄웠는지 살펴 달라고 한 횟수, 창을 보았는가
        var looks = 0, asked = false
    }
    private var pressed = 0
    private var queue: [Press] = []
    /// 보냈지만 아직 답이 없는 것
    private var sent: Press?
    /// OBS가 받은 것. 정말 그렇게 되었는지 살핀다.
    private var checks: [Press] = []

    private struct Shot { let ref: String, at: Int64, done: (String?) -> Void }
    private var shots: [Shot] = []
    private var shooting: Shot?
    private var shotId: String?
    private var shotAt: Int64 = 0

    // ── 읽은 것 ──

    /// 함께 켜고 끄는 것 하나. ref는 이름이나 자리
    private struct Part { let ref: String, scene: String, id: Int64, open: Bool }
    private final class View {
        /// 물은 때와 그때까지의 Obs.flips
        let asked: Int64, flips: Int
        init(_ asked: Int64, _ flips: Int) { self.asked = asked; self.flips = flips }
        var scenes: [Live.Choice] = [], now: String?, next: String?, studio = false
        var record = false, paused = false, pausable = true, recorded: Int64 = 0
        var stream = false, streamed: Int64 = 0
        /// 방송 서버와 끊겨 다시 붙어 보는 중이다. 이때도 방송하고 있다고 답한다.
        var retrying = false
        /// nil이면 쓸 수 없다.
        var replay: Bool?, camera: Bool?
        var sounds: [Part] = [], mics: [Part] = [], cameras: [Part] = []
    }
    private var view: View?
    /// OBS가 멈춰 있었다. 다시 읽을 때까지 예전에 읽은 것을 보이지 않는다.
    private var stale = false
    private var scenes: [Live.Choice] = []
    /// 마지막으로 켜져 있던 것들. 끌 때는 모두 끄고 켤 때는 이것만 되돌린다. 일부러 꺼 둔 마이크나 카메라까지 켜지 않는다.
    /// 카메라는 장면마다 따로 기억한다.
    private var last: [String: Set<String>] = [:]

    /// 장면이 바뀌기 시작한 때. 다 바뀌었으면 nil.
    /// 스튜디오 모드의 OBS는 바뀌는 중에 다른 장면을 내보내라고 하면 내보내지 않고도 내보냈다고 하고, 그 뒤로도 그 장면이 나가고 있다고 답한다. 그래서 끝나기를 기다렸다가 보낸다.
    private var moving: Int64?
    /// 바뀌기 시작했다는 알림의 수
    private var starts = 0
    /// OBS는 여러 스레드에서 알리므로 가까이 붙은 두 알림은 앞뒤가 바뀔 수 있다.
    /// early는 바뀌고 있지 않은데 다 바뀌었다고 한 때다. 아주 짧은 전환은 시작했다는 알림이 뒤에 온다.
    /// extra는 바뀌는 중에 또 바뀌기 시작했다고 한 때다. 앞의 것이 끝났다는 알림이 뒤에 온다.
    private var early: Int64?, extra: Int64?
    /// 내보내라는 말을 OBS가 받은 때. 바뀌기 시작했다는 알림이 아직 오지 않았다.
    private var taken: Int64?
    /// 바뀌는 중에 미리 보기에 올린 장면. OBS는 다 바뀌면 앞에 나가던 장면을 미리 보기로 되돌려 놓는다. 그 뒤에 다시 올린다. nth는 누른 차례
    private var pick: (ref: String, nth: Int)?
    /// 마지막으로 보낸 내보내기의 차례. 스튜디오 모드를 끄는 것도 같다. 그보다 먼저 고른 미리 보기는 지나간 것이다.
    private var passed = 0
    /// 누른 사람이 지금 미리 보기에 있다고 여기는 장면. OBS는 미리 보기에 올리라는 말에 답부터 하고 창이 한가해지면 올린다.
    /// 그사이에 누른 장면 전환은 방금 고른 것을 내보내라는 뜻이다.
    private var chosen: String? {
        var scene = view?.next, nth = passed
        for p in queue + checks + (sent.map { [$0] } ?? []) { if let up = p.raise, p.nth > nth { scene = up; nth = p.nth } }
        if let c = pick, c.nth > nth { return c.ref }
        return scene
    }
    /// 스튜디오 모드를 켜거나 껐다고 들은 횟수. 읽은 것보다 많으면 지금 켜져 있는지 모른다.
    private var flips = 0
    /// 다른 장면을 내보낼 수 없다.
    private var turning: Bool { moving != nil && view.map { $0.studio || $0.flips != flips } == true }
    /// 내보내고 있다. 바뀌기 시작했다고 듣기 전도 마찬가지다.
    private var airing: Bool { turning || taken != nil }

    /// OBS가 내보내는 것 하나
    private final class Output {
        let kind: String?, patience: Int64
        init(_ kind: String?, _ patience: Int64) { self.kind = kind; self.patience = patience }
        /// starting, stopping. 그 밖에는 nil
        var stage: String?, since: Int64 = 0
        /// 끝내라는 말이 있었다. 그런 말 없이 끝나면 실패한 것이다.
        var ending = false
        var ran = false
        /// 끝났다는 알림보다 먼저 멈춘 것을 보았다.
        var quietAt: Int64?
        /// 끝났다고 알려 온 때. OBS는 그 뒤로도 파일을 마무리하는 동안에는 하는 중이라고 답한다. 그 답을 듣고 되살리지 않는다.
        var overAt: Int64?
        /// 그 뒤에 물어서 들은 시간. 마무리하는 동안에는 늘지 않는다.
        var overSpan: Int64?
        /// 시작하기를 기다리며 OBS가 창을 띄웠는지 살펴 달라고 한 횟수, 창을 보았는가
        var looks = 0, asked = false
        /// 끊겼다가 다시 붙은 적이 있다. OBS는 그때부터 시간을 처음부터 다시 센다. OBS의 창에 보이는 것처럼 이어서 센다.
        var loose = false
        // 작업으로 보일 때(kind가 있을 때)
        var state: String?, elapsed: Int64 = 0, at: Int64 = 0
        /// 하고 있거나 멈춰 둔 작업이 있다.
        var busy: Bool { state != nil && state != "failed" }
        /// 지금까지 흐른 시간
        func span(_ now: Int64) -> Int64 { state == nil ? 0 : state == "paused" ? elapsed : elapsed + now - at }
    }
    // 파일로 내보내는 것은 바로 시작하거나 바로 실패한다. 방송은 서버에 붙기까지 오래 걸리기도 한다.
    private let record = Output("record", Obs.wait), stream = Output("stream", 60_000), replay = Output(nil, Obs.wait), camera = Output(nil, Obs.wait)
    private var outputs: [Output] { [record, stream, replay, camera] }
    private func output(event type: String) -> Output? {
        switch type { case "RecordStateChanged": record; case "StreamStateChanged": stream; case "ReplayBufferStateChanged": replay; case "VirtualcamStateChanged": camera; default: nil }
    }
    private func output(press name: String) -> Output? {
        switch name { case "record": record; case "stream": stream; case "replay": replay; case "virtualCamera": camera; default: nil }
    }
    private var upAt: Int64 = 0
    /// 하던 작업을 남기고 줄이 끊긴 때
    private var goneAt: Int64?

    private var told: Live?
    private var shown: Sign?
    private var clock: Int64 = 0

    // ── 부르는 쪽이 알리는 것 ──

    /// 사용자가 연동을 켜거나 껐다.
    package func enable(_ on: Bool, _ now: Int64) {
        if self.on != on {
            self.on = on
            if on { denied = nil; old = false; tryAt = now } else { scenes = []; last = [:]; for o in outputs { o.state = nil }; to.jobs() }
        }
        settle(now)
    }
    /// 태블릿이 붙어 있거나 창이 열려 있다. 그럴 일이 없어져도 얼마 동안은 붙어 있는다.
    package func want(_ wanted: Bool, _ now: Int64) {
        if self.wanted, !wanted { lingerUntil = now + Self.linger }
        self.wanted = wanted
        settle(now)
    }
    /// 깔린 OBS와 켜져 있는 OBS. run은 프로세스마다 다른 값이고 꺼져 있으면 nil. asking이면 사람이 닫아야 하는 창이 OBS에 떠 있다.
    package func app(_ installed: Bool, _ version: String?, _ run: String?, asking: Bool, _ now: Int64) {
        self.installed = installed; found = version
        if run != self.run { self.run = run; leaving = false; denied = nil; old = false; asked = false; server = nil; waitingAt = nil; self.version = nil; tryAt = now }
        if asking {
            for p in checks where p.looks > 0 { p.asked = true }
            for o in outputs where o.stage == "starting" && o.looks > 0 { o.asked = true }
        }
        settle(now)
    }
    /// ObsOut.read의 답. 파일이 없거나 읽을 수 없으면 nil
    package func config(_ s: ObsServer?, _ now: Int64) {
        guard phase == .look else { return }
        asked = true; server = s
        if let s, s.enabled, s != denied { enter(.dial, now); to.dial(s.port) } else { enter(.rest, now) }
        settle(now)
    }
    package func opened(_ now: Int64) { if phase == .dial { enter(.hello, now) }; settle(now) }
    /// 줄이 끊겼거나 붙지 못했다. code는 WebSocket을 닫은 까닭
    package func closed(_ code: Int?, _ now: Int64) {
        guard phase.rawValue >= Phase.dial.rawValue else { return }
        if code == Self.refused { denied = server }
        if phase == .up { to.look() }
        ended(now)
        settle(now)
    }
    /// OBS가 보낸 글 하나. 알아들을 수 없는 것은 버린다.
    package func heard(_ text: String, _ now: Int64) {
        guard let m = try? Json.parse(text), let d = m.part("d") else { return }
        clock = now
        switch m.whole("op") {
        case 0: hello(d, now)
        case 2: if phase == .login { enter(.up, now); upAt = now; waitingAt = nil; again = true; retryAt = now }
        case 5: if phase == .up { event(d, now) }
        case 9: if phase == .up { answer(d, now) }
        default: break
        }
        settle(now)
    }

    /// 태블릿이 누른 것. 이름은 팩 안의 이름이고 on은 바라는 상태다. 결과는 wait 안에 한 번 알린다.
    package func press(_ name: String, _ args: ToHost.Args, _ now: Int64, _ done: @escaping (Done) -> Void) {
        if phase == .up, view != nil { pressed += 1; queue.append(Press(name, args, now, name == "transition" ? chosen : name == "scene" && args.on == true ? args.ref : nil, pressed, done)) } else { done(Done("cancelled", code: "link_lost")) }
        settle(now)
    }
    /// 장면의 지금 모습. base64 JPEG를 wait 안에 한 번 알린다. 찍을 수 없으면 nil
    package func shot(_ scene: String, _ now: Int64, _ done: @escaping (String?) -> Void) {
        if phase != .up || view == nil { done(nil) } else { shots.append(Shot(ref: scene, at: now, done: done)) }
        settle(now)
    }

    package func tick(_ now: Int64) { settle(now) }

    /// 때가 지난 것들을 끝낸다.
    private func expire(_ now: Int64) {
        if phase == .look, now - phaseAt >= Self.greet { enter(.rest, now) }
        if phase == .dial || phase == .hello || phase == .login, now - phaseAt >= Self.greet { to.hang(); ended(now) }
        // 답이 이만큼 없으면 줄이 잘못된 것이다. 새로 붙는다.
        if let f = flight, now - f.at >= Self.dead { to.hang(); ended(now) }
        if let f = flight, now - f.at >= Self.stuck { stale = true }
        if shotId != nil, now - shotAt >= Self.dead { shotId = nil }

        if let at = moving, now - at >= Self.stopping { moving = nil }
        if let at = taken, now - at >= Self.soon { taken = nil }

        // 오래 기다린 것은 보내지 않는다. 늦게 실행되느니 실행하지 않는 편이 낫다.
        while let p = queue.first, now - p.at >= Self.late { queue.removeFirst(); p.done(Done("cancelled", code: p.held ? "working" : "app_busy")) }
        if let p = sent, now - p.at >= Self.wait { sent = nil; p.done(Done("sent")) }
        for p in take({ now - $0.at >= Self.wait }) { p.done(overdue(p, now)) }
        var look = false
        for p in checks { while let at = peek(p), now >= at { p.looks += 1; look = true } }
        for o in outputs { while let at = peek(o), now >= at { o.looks += 1; look = true } }
        if look { to.look() }
        blocked(now)
        if let s = shooting, now - s.at >= Self.wait { shooting = nil; s.done(nil) }
        while let s = shots.first, now - s.at >= Self.wait { shots.removeFirst(); s.done(nil) }

        for o in outputs { if let at = o.quietAt, now - at >= Self.hush { o.quietAt = nil; o.ran = false; o.ending = false; if o.busy { o.state = nil; to.jobs() } } }
        if let at = goneAt, now - at >= Self.back { gone(now, fell: run == nil) }
        for o in outputs where o.state == "failed" && now - o.at >= Self.keep { o.state = nil; to.jobs() }
    }
    /// 시작하라고 했는데 아직 시작하지 않았을 때 창을 띄워 묻고 있는지 다음에 볼 때. 다 보았으면 nil
    private func peek(_ p: Press) -> Int64? { p.on && output(press: p.name) != nil && p.looks < Self.peeks.count ? p.at + Self.peeks[p.looks] : nil }
    private func peek(_ o: Output) -> Int64? { o.stage == "starting" && o.looks < Self.peeks.count ? o.since + Self.peeks[o.looks] : nil }
    /// checks에서 골라 꺼낸다.
    private func take(_ which: (Press) -> Bool) -> [Press] { let taken = checks.filter(which); checks.removeAll { p in taken.contains { $0 === p } }; return taken }

    /// 다음에 tick을 불러야 하는 때. 부를 일이 없으면 nil
    package var wakeAt: Int64? {
        var next: Int64?
        func at(_ t: Int64?) { if let t, t < next ?? .max { next = t } }
        if phase == .rest, due(clock), !old { at(tryAt) }
        if phase != .rest, !wanted { at(lingerUntil) }
        if phase != .rest, phase != .up { at(phaseAt + Self.greet) }
        if let since = waitingAt, clock - since < Self.deaf { at(since + Self.deaf) }
        if let f = flight { at(clock - f.at < Self.stuck ? f.at + Self.stuck : f.at + Self.dead) }
        if phase == .up, flight == nil { at(again ? max(retryAt, clock) : readAt + pace) }
        at(queue.first.map { $0.at + Self.late })
        at(sent.map { $0.at + Self.wait }); for c in checks { at(peek(c) ?? c.at + Self.wait) }
        at(moving.map { $0 + (turning && clock - $0 < Self.slow ? Self.slow : Self.stopping) }); at(taken.map { $0 + Self.soon })
        at(shooting.map { $0.at + Self.wait }); at(shots.first.map { $0.at + Self.wait })
        if shotId != nil { at(shotAt + Self.dead) }
        for o in outputs {
            if o.stage != nil, clock - o.since < Self.soon { at(o.since + Self.soon) }
            at(peek(o)); at(o.quietAt.map { $0 + Self.hush }); if o.state == "failed" { at(o.at + Self.keep) }
        }
        at(goneAt.map { $0 + Self.back })
        return next
    }

    /// 지금 하고 있는 녹화와 방송, 실패로 끝난 것. 새로 달라진 것이 앞에 온다.
    package func jobs(_ now: Int64) -> [Job] {
        outputs.filter { $0.state != nil }.enumerated().sorted { ($0.element.at, $1.offset) > ($1.element.at, $0.offset) }.map { _, o in
            Job(id: "obs:" + o.kind!, app: Self.name, kind: o.kind!, state: o.state!, done: nil, total: nil, unit: "percent", elapsedMs: o.elapsed, ageMs: max(0, now - o.at))
        }
    }

    package var card: Sign {
        let t = trouble(clock)
        let state = !installed && run == nil ? "not_found" : !on ? "off" : view != nil ? "connected" : t == "obsPassword" || t == "obsOld" ? "failed" : "installed"
        return Sign(state: state, steps: state == "off" ? "obsWhat" : state == "connected" || state == "not_found" ? nil : t, version: version ?? found)
    }

    // ── 붙고 끊기 ──

    private func enter(_ next: Phase, _ now: Int64) { phase = next; phaseAt = now }
    private func due(_ now: Int64) -> Bool { on && !leaving && run != nil && (wanted || now < lingerUntil) }

    /// 붙어 있어야 하면 붙고 그럴 일이 없으면 놓는다. 이어져 있는 동안에는 프로세스 목록보다 줄을 믿는다.
    private func attend(_ now: Int64) {
        if !due(now) {
            waitingAt = nil
            if phase == .up, on, !leaving, wanted || now < lingerUntil { return }
            if phase != .rest, phase != .look { to.hang(); ended(now, mine: true) } else { enter(.rest, phaseAt) }
        } else if phase != .up {
            waitingAt = waitingAt ?? now
            if phase == .rest, !old, now >= tryAt { enter(.look, now); tryAt = now + Self.retry; to.read() }
        }
    }

    /// 줄이 없어졌다. 기다리던 것을 모두 끝낸다. 보낸 것은 실행됐는지 알 수 없다. mine이면 쓸 일이 없어 스스로 놓은 것이다.
    private func ended(_ now: Int64, mine: Bool = false) {
        enter(.rest, now)
        flight = nil; again = false; view = nil; stale = false; moving = nil; taken = nil; early = nil; extra = nil; pick = nil
        let waiting = queue, doubtful = (sent.map { [$0] } ?? []) + checks, pictures = (shooting.map { [$0] } ?? []) + shots
        queue = []; sent = nil; checks = []; shooting = nil; shots = []; shotId = nil
        // 끝났다고 들은 것(overAt)은 잊지 않는다. 곧바로 다시 붙으면 아직 마무리하고 있을 수 있다.
        for o in outputs { o.stage = nil; o.ran = false; o.ending = false; o.quietAt = nil; o.loose = false }
        if outputs.contains(where: \.busy) { if leaving || mine { gone(now, fell: false) } else { goneAt = now } }
        for p in waiting { p.done(Done("cancelled", code: "link_lost")) }
        for p in doubtful { p.done(Done("failed", code: "link_lost")) }
        for s in pictures { s.done(nil) }
    }
    /// 끊긴 뒤로 다시 이어지지 않았다. 스스로 끝낸 것이 아닌데 OBS가 사라졌으면 하던 것이 끝까지 가지 못한 것이다.
    private func gone(_ now: Int64, fell: Bool) {
        goneAt = nil
        if view != nil { return }
        for o in outputs where o.busy { if fell { fail(o, now) } else { o.state = nil } }
        to.jobs()
    }

    private func hello(_ d: Json, _ now: Int64) {
        guard phase == .hello else { return }
        version = d.word("obsStudioVersion").map { HostWire.tidy($0, 16) }
        // 장면을 이름이 아니라 바뀌지 않는 값으로 가리키는 것은 5.4부터, 설정 파일이 지금 자리에 있는 것은 5.5(OBS 30.2)부터다.
        if Self.below(d.word("obsWebSocketVersion"), 5, 5) { old = true; to.hang(); ended(now); return }
        let auth = d.part("authentication"), salt = auth?.word("salt"), challenge = auth?.word("challenge")
        enter(.login, now)
        to.send(Json.object(["op": 1, "d": Json.object([
            "rpcVersion": 1, "eventSubscriptions": Self.events,
            "authentication": salt.flatMap { s in challenge.map { Self.hash(Self.hash((server?.password ?? "") + s) + $0) } },
        ])]).line)
    }
    /// 그 판보다 낮은가. 판을 모르면 낮다고 본다.
    private static func below(_ version: String?, _ major: Int32, _ minor: Int32) -> Bool {
        let v = (version ?? "").split(separator: ".", omittingEmptySubsequences: false).map { Int32($0) ?? 0 }
        return v[0] < major || v[0] == major && (v.count > 1 ? v[1] : 0) < minor
    }
    private static func hash(_ text: String) -> String { Data(Proof.sha256(Array(text.utf8))).base64EncodedString() }

    /// 켜져 있는데 이어지지 않는 까닭. contract/native-text.json의 이름
    private func trouble(_ now: Int64) -> String? {
        guard let since = waitingAt else { return nil }
        if old { return "obsOld" }
        if let s = server { if s == denied { return "obsPassword" }; if !s.enabled { return "obsServer" } }
        if now - since < Self.deaf { return nil }
        // 옛 OBS는 설정 파일을 남기지 않는다. 새 OBS인데 파일을 읽지 못한 것을 옛것이라고 하지는 않는다.
        return asked && server == nil && Self.below(found, 30, 2) ? "obsOld" : "obsDeaf"
    }

    // ── 보내기 ──

    private func request(_ asks: [Ask]) -> String {
        ids += 1; let id = String(ids)
        to.send(Json.object(["op": 8, "d": Json.object([
            "requestId": id, "requests": asks.map { Json.object(["requestType": $0.type, "requestData": $0.data]) },
        ])]).line)
        return id
    }
    private func fly(_ asks: [Ask], _ now: Int64, _ got: @escaping ([Reply], Int64) -> Void) { flight = Flight(id: request(asks), at: now, got: got) }

    private func answer(_ d: Json, _ now: Int64) {
        guard let id = d.word("requestId") else { return }
        let replies = d.rows("results").map { r -> Reply in let code = r.part("requestStatus")?.whole("code") ?? 0; return Reply(code: code, data: code == Self.ok ? r.part("responseData") : nil) }
        if id == shotId {
            shotId = nil
            if let s = shooting { shooting = nil; s.done(replies.count == 1 ? Self.picture(replies[0].data?.word("imageData")) : nil) }
        } else if let f = flight, f.id == id { flight = nil; f.got(replies, now) }
    }
    private static func picture(_ data: String?) -> String? {
        guard let data, data.utf8.starts(with: prefix.utf8) else { return nil }
        let base64 = data.utf8.dropFirst(prefix.utf8.count), size = base64.count
        return size > LiveLimits.blank && size <= LiveLimits.shot ? String(Substring(base64)) : nil
    }

    /// 보낼 것이 있으면 하나를 보낸다. 누른 것이 읽는 것보다 먼저다.
    private func next(_ now: Int64) {
        guard phase == .up else { return }
        if view != nil, shotId == nil, !shots.isEmpty {
            let s = shots.removeFirst(); shooting = s; shotAt = now
            shotId = request([Ask("GetSourceScreenshot", ["sourceUuid": s.ref, "imageFormat": "jpg", "imageHeight": LiveLimits.shotHeight, "imageCompressionQuality": LiveLimits.shotQuality])])
        }
        while flight == nil, let v = view {
            // 지금 나가고 있는 장면을 또 내보내라는 말은 두 번 눌린 것이다. 기다렸다가 하면 앞의 장면으로 되돌아간다.
            if turning, v.studio, let i = queue.firstIndex(where: { $0.target != nil && $0.target == v.now }) { queue.remove(at: i).done(Done("cancelled", code: "working")); continue }
            if airing { for q in queue where q.target != nil { q.held = true } }
            guard let i = queue.firstIndex(where: { !$0.held || !airing }) else { break }
            let p = queue.remove(at: i)
            guard let asks = asks(p, v) else { p.done(Done("cancelled", code: "update_host")); continue }
            if asks.isEmpty { checks.append(p); again = true; continue }
            sent = p
            // 내보내려고 기다리는 동안 고른 것은 그 장면이 나간 뒤에도 남아야 한다. 그보다 먼저 고른 것은 잊는다.
            if let up = p.raise { pick = airing ? (up, p.nth) : nil }
            else if p.name == "scene" || p.name == "transition" || p.name == "studio" && !p.on { passed = max(passed, p.nth); if let c = pick, c.nth <= passed { pick = nil } }
            let before = starts
            fly(asks, now) { [unowned self] replies, at in
                if p.target != nil, v.studio, starts == before { taken = at }
                replied(p, asks, replies, at)
            }
        }
        if flight == nil, again && now >= retryAt || now - readAt >= pace { again = false; readAt = now; look() }
    }

    /// 누른 것을 OBS의 말로 옮긴다. 뒤집으라는 말(Toggle…)은 쓰지 않는다. 모르는 것이면 nil, 할 일이 없으면 빈 목록
    private func asks(_ p: Press, _ v: View) -> [Ask]? {
        func mute(_ parts: [Part]) -> [Ask] { turn(parts, p.name, off: p.on).map { Ask("SetInputMute", ["inputName": $0.ref, "inputMuted": p.on]) } }
        switch p.name {
        case "scene":
            guard let scene = p.args.ref else { return nil }
            return [p.on ? Self.onAir(scene) : Ask("SetCurrentPreviewScene", ["sceneUuid": scene])]
        case "studio": return [Ask("SetStudioModeEnabled", ["studioModeEnabled": p.on])]
        case "transition": return [p.target.map(Self.onAir) ?? Ask("TriggerStudioModeTransition")]
        case "record": return [Ask(p.on ? "StartRecord" : "StopRecord")]
        case "pause": return [Ask(p.on ? "PauseRecord" : "ResumeRecord")]
        case "chapter": return [Ask("CreateRecordChapter")]
        case "stream": return [Ask(p.on ? "StartStream" : "StopStream")]
        case "replay": return [Ask(p.on ? "StartReplayBuffer" : "StopReplayBuffer")]
        case "replaySave": return [Ask("SaveReplayBuffer")]
        case "virtualCamera": return [Ask(p.on ? "StartVirtualCam" : "StopVirtualCam")]
        case "muteSound": return mute(v.sounds)
        case "muteMic": return mute(v.mics)
        case "hideCamera": return turn(v.cameras, Self.cameraKey(v.now), off: p.on).map { Ask("SetSceneItemEnabled", ["sceneUuid": $0.scene, "sceneItemId": $0.id, "sceneItemEnabled": !p.on]) }
        default: return nil
        }
    }
    /// 장면을 내보낸다. 스튜디오 모드에서도 고른 전환으로 바뀌고 앞의 장면이 미리 보기로 돌아온다.
    /// 전환하라는 말(TriggerStudioModeTransition)은 그때 올라와 있는 것을 내보내므로 쓰지 않는다. 바로 앞에 올리라고 한 것이 아직 올라오지 않았으면 엉뚱한 장면이 나간다.
    private static func onAir(_ scene: String) -> Ask { Ask("SetCurrentProgramScene", ["sceneUuid": scene]) }
    private static func cameraKey(_ scene: String?) -> String { "camera:" + (scene ?? "") }
    private func turn(_ parts: [Part], _ key: String, off: Bool) -> [Part] {
        guard !off, let open = last[key] else { return parts }
        let some = parts.filter { open.contains($0.ref) }
        return some.isEmpty ? parts : some
    }

    private func replied(_ p: Press, _ asks: [Ask], _ replies: [Reply], _ now: Int64) {
        let told = sent !== p
        sent = nil; again = true; retryAt = now
        if p.name == "studio" { flips += 1 }
        if told { return }                                                               // 늦어서 이미 알렸다.
        func code(_ i: Int) -> Int64 { i < replies.count ? replies[i].code : 0 }
        let bad = asks.indices.first { let c = code($0); return c != Self.ok && c != Self.already(asks[$0].type) }
        // 끝나는 중에 시작하라거나 시작하는 중에 끝내라는 말도 이미 그렇다는 답을 받는다.
        let midway = output(press: p.name).map { p.on ? $0.stage == "stopping" || $0.ending : $0.stage == "starting" } ?? false
        let no: String?
        if let bad {
            // 여러 개 가운데 하나라도 되었으면 된 것이다. 나머지는 그사이 없어진 것이다.
            no = asks.count > 1 && replies.contains { $0.code == Self.ok } ? nil : why(p, code(bad))
        } else { no = midway && replies.contains { $0.code != Self.ok } ? "working" : nil }
        if let no { p.done(Done(no == "app_busy" ? "cancelled" : "failed", code: no)) } else { p.took = now; checks.append(p) }
    }
    private func why(_ p: Press, _ code: Int64) -> String {
        switch (code, p.name) {
        case (Self.changing, _): "app_busy"
        case (501, "chapter"): "not_recording"
        case (501, "replaySave"): "replay_off"
        case (506, _): "studio_off"
        case (600, "scene"), (600, "transition"): "choice_gone"
        case (600, "muteSound"), (600, "muteMic"): "no_source"
        case (600, "hideCamera"): "no_camera"
        case (604, "replay"), (604, "replaySave"): "replay_unavailable"
        case (604, "virtualCamera"): "camera_unavailable"
        case (702, "chapter"): view?.paused == true ? "record_paused" : "no_chapters"
        default: "app_refused"
        }
    }
    /// 이미 바란 대로라는 답
    private static func already(_ type: String) -> Int64 {
        switch type {
        case "StartRecord", "StartStream", "StartReplayBuffer", "StartVirtualCam": 500
        case "StopRecord", "StopStream", "StopReplayBuffer", "StopVirtualCam": 501
        case "PauseRecord": 502
        case "ResumeRecord": 503
        default: ok
        }
    }

    /// OBS가 받은 뒤에 읽은 모습이 바란 대로인가. 받았다는 답만으로는 되었는지 알 수 없는 것들이 있다.
    private func met(_ p: Press, _ v: View) -> Bool {
        switch p.name {
        case "record": !p.on || v.record
        case "pause": v.paused == p.on
        case "stream": !p.on || v.stream
        case "replay": !p.on || v.replay == true
        case "virtualCamera": !p.on || v.camera == true
        case "replaySave": false                                                         // 저장했다는 알림이 온다.
        // 올라온 것을 보았거나 그 뒤에 누른 것이 대신했으면 끝난 것이다. 사람이 OBS에서 곧바로 다른 것을 올렸을 수도 있으므로 오래 기다리지 않는다.
        case "scene": p.raise == nil || !v.studio || p.raise == v.next || p.nth < passed || checks.contains { $0.raise != nil && $0.nth > p.nth } || v.asked - p.took >= Self.rise
        default: true
        }
    }
    /// 기다려도 확인하지 못했다. 되지 않은 것을 보았을 때만 되지 않았다고 한다.
    private func overdue(_ p: Press, _ now: Int64) -> Done {
        let o = output(press: p.name)
        if p.name == "replaySave" { return Done("sent") }
        if o == nil, p.name != "pause" { return Done("done") }
        if p.on, o?.ran == true { return Done("done") }                                  // 시작했다는 알림은 들었다.
        // 방송 서버에 아직 붙어 보는 중이거나 OBS가 답하지 않아 볼 수 없었다.
        if o === stream && stream.stage == "starting" || flight.map({ now - $0.at >= Self.pause }) == true { return Done("sent") }
        if o?.stage == "starting" { o?.stage = nil }
        return Done("failed", code: "not_applied")
    }
    /// 시작하라고 했는데 끝내 시작하지 않고 창을 띄웠다. 디스크가 모자란다거나 방송 설정이 없다는 창이다. OBS는 그럴 때 아무것도 알리지 않는다.
    /// 다른 일로 떠 있는 창일 수도 있으므로 마지막으로 볼 때까지 기다린다. 창은 사람이 벌써 닫았을 수도 있다.
    private func blocked(_ now: Int64) {
        for o in outputs where !o.ran {
            let mine = take { [self] in output(press: $0.name) === o && $0.asked && $0.looks == Self.peeks.count }
            if mine.isEmpty, o.stage != "starting" || !o.asked || o.looks < Self.peeks.count { continue }
            if o.stage == "starting" { o.stage = nil }
            if mine.isEmpty, o.kind != nil { fail(o, now); to.jobs() }
            for p in mine { p.done(Done("failed", code: "app_asking")) }
        }
    }

    // ── 읽기 ──

    /// 다시 읽는 간격. 누른 것이 되기를 기다리는 동안에는 알림이 오지 않더라도 자주 본다.
    private var pace: Int64 { checks.contains { $0.name != "replaySave" } ? Self.haste : Self.every }

    /// 세 번에 나누어 읽는다. 앞의 답을 알아야 다음에 물을 것이 정해진다. 장면 모음을 바꾸는 동안에는 OBS가 답하지 않는다.
    private func look() { let v = View(clock, flips); fly(view == nil ? Self.first : Self.status, clock) { [unowned self] r, now in read(r, v, now) } }
    private func read(_ r: [Reply], _ v: View, _ now: Int64) {
        func data(_ i: Int) -> Json { (i < r.count ? r[i].data : nil) ?? .null }
        guard r.first?.code == Self.ok, !Self.shifting(r) else { later(now); return }
        let list = data(0), found = list.rows("scenes")
        if found.contains(where: { $0.word("sceneUuid") == nil }) { old = true; to.hang(); ended(now); return }
        // OBS는 화면에 보이는 것과 거꾸로 알려 준다.
        v.scenes = found.reversed().prefix(LiveLimits.list).map { s in
            let name = HostWire.tidy(s.word("sceneName") ?? "", LiveLimits.name); return Live.Choice(ref: s.word("sceneUuid")!, name: name.isEmpty ? "…" : name)
        }
        v.now = list.word("currentProgramSceneUuid"); v.studio = data(1).flag("studioModeEnabled") == true
        v.next = v.studio ? list.word("currentPreviewSceneUuid") ?? v.now : nil
        v.record = data(2).flag("outputActive") == true; v.recorded = data(2).span("outputDuration")
        v.paused = v.record && data(2).flag("outputPaused") == true
        v.stream = data(3).flag("outputActive") == true; v.retrying = v.stream && data(3).flag("outputReconnecting") == true; v.streamed = data(3).span("outputDuration")
        v.replay = data(4).flag("outputActive"); v.camera = data(5).flag("outputActive")
        v.pausable = Self.pausable(r.dropFirst(7).map { $0.data?.word("parameterValue") ?? "" })
        // 이어지기 전에 바뀌기 시작한 것은 알림을 듣지 못했다. 처음에 한 번 묻는다. 장면마다 따로 정해 둔 전환은 물어도 알려 주지 않는다.
        if moving == nil, early == nil, case let at = data(Self.status.count).real("transitionCursor"), at > 0, at < 1 { moving = v.asked }
        let special = data(6)
        details(v, Self.desktops.compactMap(special.word), Self.microphones.compactMap(special.word))
    }
    private func details(_ v: View, _ sounds: [String], _ mics: [String]) {
        var asks = (sounds + mics).map { Ask("GetInputMute", ["inputName": $0]) }
        if let scene = v.now { asks.append(Ask("GetSceneItemList", ["sceneUuid": scene])) }
        if asks.isEmpty { finish(v, clock); return }
        fly(asks, clock) { [unowned self] r, now in
            if Self.shifting(r) { later(now); return }
            func data(_ i: Int) -> Json { (i < r.count ? r[i].data : nil) ?? .null }
            func parts(_ names: [String], _ from: Int) -> [Part] { names.enumerated().compactMap { i, name in data(from + i).flag("inputMuted").map { Part(ref: name, scene: "", id: 0, open: !$0) } } }
            v.sounds = parts(sounds, 0); v.mics = parts(mics, sounds.count)
            let items = data(sounds.count + mics.count).rows("sceneItems")
            v.cameras = Self.cameras(items, v.now ?? "")
            // 켜져 있는 묶음과 장면 안까지 본다. 카메라를 따로 만든 장면에 두고 여러 장면에서 불러 쓰는 일이 많다.
            var seen = Set<String>(), inner: [(ref: String, group: Bool)] = []
            for i in items where i.flag("sceneItemEnabled") == true && i.word("sourceType") == "OBS_SOURCE_TYPE_SCENE" {
                if inner.count < Self.inner, let ref = i.word("sourceUuid"), seen.insert(ref).inserted { inner.append((ref, i.flag("isGroup") == true)) }
            }
            if inner.isEmpty { finish(v, now); return }
            fly(inner.map { Ask($0.group ? "GetGroupSceneItemList" : "GetSceneItemList", ["sceneUuid": $0.ref]) }, now) { [unowned self] more, then in
                if Self.shifting(more) { later(then); return }
                for (i, x) in inner.enumerated() where i < more.count { v.cameras += Self.cameras(more[i].data?.rows("sceneItems") ?? [], x.ref) }
                finish(v, then)
            }
        }
    }
    private static func cameras(_ items: [Json], _ scene: String) -> [Part] {
        items.compactMap { i in
            guard let kind = i.word("inputKind"), kinds.contains(kind), let id = i.whole("sceneItemId") else { return nil }
            return Part(ref: "\(scene)/\(id)", scene: scene, id: id, open: i.flag("sceneItemEnabled") == true)
        }
    }
    /// 장면 모음을 바꾸는 중이라는 답이 섞여 있다.
    private static func shifting(_ r: [Reply]) -> Bool { r.contains { $0.code == changing } }
    private func later(_ now: Int64) { again = true; retryAt = now + Self.pause }

    /// OBS와 같은 셈. 방송과 같은 인코더로 녹화하면 멈출 수 없다. 처음 깔았을 때의 설정이 그렇다.
    private static func pausable(_ p: [String]) -> Bool {
        guard p.count >= 5 else { return true }
        func same(_ a: String, _ b: String) -> Bool { a.lowercased() == b.lowercased() }
        let mode = p[0], quality = p[1], type = p[2], encoder = p[3], toFile = p[4]
        return !same(mode, "Advanced") ? quality != "Stream" : same(type, "FFmpeg") ? !same(toFile, "true") : !same(encoder, "none")
    }

    private func finish(_ v: View, _ now: Int64) {
        view = v; scenes = v.scenes; readAt = now; stale = false
        if !v.studio { pick = nil }
        for (key, parts) in [("muteSound", v.sounds), ("muteMic", v.mics), (Self.cameraKey(v.now), v.cameras)] where parts.contains(where: \.open) { last[key] = Set(parts.filter(\.open).map(\.ref)) }
        // 없어진 장면의 것까지 끝없이 기억하지 않는다.
        for key in Array(last.keys) where key.hasPrefix("camera:") && key != Self.cameraKey(v.now) && !v.scenes.contains(where: { key == Self.cameraKey($0.ref) }) { last[key] = nil }
        goneAt = nil
        track(record, v.record, v.paused ? "paused" : "running", v.recorded, v.asked, now); track(stream, v.stream, v.retrying ? "reconnecting" : "running", v.streamed, v.asked, now)
        track(replay, v.replay == true, "running", 0, v.asked, now); track(camera, v.camera == true, "running", 0, v.asked, now)
        show(now)
        for p in take({ [self] in met($0, v) }) { p.done(Done("done")) }
    }

    // ── 내보내는 것들 ──

    private func track(_ o: Output, _ active: Bool, _ state: String, _ elapsed: Int64, _ asked: Int64, _ now: Int64) {
        if let over = o.overAt {
            // 끝났다고 듣기 전에 물은 것은 끝나기 전의, 어쩌면 시작하기도 전의 모습이다. 들은 뒤에 다시 읽는다.
            if asked < over { return }
            // 시간이 늘면 마무리하는 것이 아니라 하고 있는 것이다. 끝나자마자 다시 시작해서 알림의 앞뒤가 바뀐 때가 그렇다.
            let going = now - over >= Self.stopping || o.overSpan.map { elapsed > $0 } == true
            if active, !going {
                o.overSpan = elapsed
                // 시간을 알려 주지 않는 것은 가릴 수 없다. 끝났는지 계속 묻되 누르지 못하게 오래 붙잡지는 않는다.
                if o.kind == nil, now - over >= Self.back { o.stage = nil }
                let then = now + (now - over < Self.brief ? Self.calm : Self.haste)
                retryAt = again ? min(retryAt, then) : then; again = true
                return
            }
            o.overAt = nil; if o.stage == "stopping" { o.stage = nil }
        }
        if o.stage == "starting" {
            if active { o.stage = nil } else if now - o.since >= o.patience {
                // 시작한다고 해 놓고 되지도 끝나지도 않았다. 설정이 모자라면 OBS는 창만 띄우고 알리지 않는다.
                o.stage = nil; if o === stream { fail(o, now); to.jobs() }
            }
        }
        if o.stage == "stopping", !active || now - o.since >= Self.stopping { o.stage = nil }
        if active {
            o.ran = true; o.quietAt = nil
            if o.kind == nil { return }
            if state == "reconnecting" { o.loose = true }
            let ours = o.span(now), real = o.loose && o.busy ? ours : elapsed
            if o.state == state, abs(ours - real) <= Self.drift { return }
            o.state = state; o.elapsed = real; o.at = now; to.jobs()
        } else if o.ran, o.quietAt == nil { o.quietAt = now } else if !o.ran, o.busy { o.state = nil; to.jobs() }
    }
    private func fail(_ o: Output, _ now: Int64) { o.elapsed = o.span(now); o.state = "failed"; o.at = now }

    private func event(_ d: Json, _ now: Int64) {
        guard let type = d.word("eventType") else { return }
        if let o = output(event: type) {
            switch d.part("eventData")?.word("outputState") {
            case "OBS_WEBSOCKET_OUTPUT_STARTING": o.stage = "starting"; o.since = now; o.looks = 0; o.asked = false; o.loose = false; o.ending = false; o.overAt = nil; if o.state == "failed" { o.state = nil; to.jobs() }
            // 끝났다고 들은 바로 뒤에, 시작한다는 말도 없이 시작했다고 하면 앞뒤가 바뀐 것이다. 시작하자마자 끝났다.
            case "OBS_WEBSOCKET_OUTPUT_STARTED" where o.kind != nil && o.overAt.map { now - $0 < Self.calm } == true: break
            case "OBS_WEBSOCKET_OUTPUT_STARTED": o.stage = nil; o.loose = false; o.ending = false; o.ran = true; o.quietAt = nil; o.overAt = nil
            case "OBS_WEBSOCKET_OUTPUT_STOPPING": o.stage = "stopping"; o.since = now; o.ending = true
            case "OBS_WEBSOCKET_OUTPUT_STOPPED": stopped(o, now)
            case "OBS_WEBSOCKET_OUTPUT_RECONNECTING", "OBS_WEBSOCKET_OUTPUT_RECONNECTED": o.loose = true
            default: break
            }
        }
        switch type {
        case "ReplayBufferSaved": if let i = checks.firstIndex(where: { $0.name == "replaySave" }) { checks.remove(at: i).done(Done("done")) }
        case "SceneTransitionStarted":
            starts += 1; taken = nil
            if early.map({ now - $0 < Self.calm }) != true { extra = moving == nil ? nil : now; moving = now }
            early = nil
        case "SceneTransitionEnded":
            if let at = extra, now - at < Self.calm { extra = nil; break }
            if moving == nil { early = now }
            moving = nil
            if let c = pick {
                pick = nil
                if !queue.contains(where: { $0.nth > c.nth && ($0.target != nil || $0.name == "scene") }) { queue.append(Press("scene", .init(ref: c.ref, on: false), now, nil, c.nth) { _ in }) }
            }
        case "CurrentSceneCollectionChanged": moving = nil; pick = nil
        case "StudioModeStateChanged": flips += 1
        case "ExitStarted": leaving = true; to.hang(); ended(now); return
        default: break
        }
        guard Self.news.contains(type) else { return }
        // 첫 알림에는 곧바로 읽고, 알림이 쏟아지면 쉬어 가며 읽는다. 장면 모음이나 스튜디오 모드가 바뀐 것과 누른 것이 되었는지는 기다리지 않는다.
        let whole = type == "CurrentSceneCollectionChanged" || type == "StudioModeStateChanged", soon = whole || !checks.isEmpty ? now : max(now, readAt + Self.calm)
        retryAt = again && !whole ? max(retryAt, soon) : soon
        again = true
    }
    private func stopped(_ o: Output, _ now: Int64) {
        // 붙자마자 온 것은 끝내라는 말을 우리가 듣지 못했을 뿐일 수 있다.
        let fell = !o.ending && now - upAt >= Self.back && (o.ran || o.stage == "starting" && now - o.since >= Self.wait)
        if o.kind != nil { if fell { fail(o, now) } else if o.state != "failed" { o.state = nil }; to.jobs() }
        // 마무리가 끝나 멈췄다고 답할 때까지는 끝나는 중이다.
        if o.stage != "stopping" { o.stage = "stopping"; o.since = now }
        o.overAt = now; o.overSpan = nil; o.loose = false; o.ending = false; o.ran = false; o.quietAt = nil
        for p in take({ [self] in $0.on && output(press: $0.name) === o }) { p.done(Done("failed", code: "not_applied")) }
    }

    // ── 보이기 ──

    private func settle(_ now: Int64) { clock = now; expire(now); attend(now); next(now); show(now) }
    private func show(_ now: Int64) {
        clock = now
        let live = compose(now); if live != told { told = live; to.live(live) }
        let sign = card; if sign != shown { shown = sign; to.card() }
    }
    private func compose(_ now: Int64) -> Live {
        if !on { return Live(pack: Self.pack, link: "none", code: "link_off") }
        guard let v = view, !stale else {
            return Live(pack: Self.pack, link: "lost", code: leaving || run == nil && view == nil ? "app_closed" : trouble(now) != nil ? "link_closed" : stale ? "app_busy" : "observing", list: scenes)
        }
        // 금방 끝나는 것은 하는 중이라고 하지 않는다. 화면이 깜박일 뿐이다.
        func busy(_ o: Output) -> String? { o.stage != nil && now - o.since >= Self.soon ? "working" : nil }
        func bunch(_ parts: [Part], _ none: String) -> Live.Item { parts.isEmpty ? .init(nil, none) : .init(!parts.contains(where: \.open)) }
        let still = v.record ? nil : "not_recording"
        // 오래 걸리는 전환이 끝날 때까지 다른 것을 내보낼 수 없다. 미리 보기에 올리는 것은 된다.
        let hold = v.studio && moving.map { now - $0 >= Self.slow } == true ? "working" : nil
        return Live(pack: Self.pack, link: "on", code: nil, items: [
            "scene": .init(nil, hold),
            "studio": .init(v.studio),
            "transition": .init(nil, v.studio ? hold : "studio_off"),
            "record": .init(v.record, busy(record)),
            "pause": .init(v.paused, busy(record) ?? still ?? (!v.pausable && !v.paused ? "pause_unavailable" : nil)),
            "chapter": .init(nil, busy(record) ?? still ?? (v.paused ? "record_paused" : nil)),
            "stream": .init(v.stream, busy(stream)),
            "replay": .init(v.replay, v.replay == nil ? "replay_unavailable" : busy(replay)),
            "replaySave": .init(nil, v.replay == nil ? "replay_unavailable" : busy(replay) ?? (v.replay == false ? "replay_off" : v.paused ? "record_paused" : nil)),
            "virtualCamera": .init(v.camera, v.camera == nil ? "camera_unavailable" : busy(camera)),
            "muteSound": bunch(v.sounds, "no_source"), "muteMic": bunch(v.mics, "no_source"), "hideCamera": bunch(v.cameras, "no_camera"),
        ], list: v.scenes, now: v.now, next: v.next)
    }

    package static let pack = "obs", name = "OBS Studio"
    /// 누른 것의 결과를 이 안에 알린다. 태블릿은 3초까지 기다린다.
    package static let wait: Int64 = 2500
    /// 이만큼 기다리고도 보내지 못한 것은 보내지 않는다.
    private static let late: Int64 = 1000
    /// 시작하라고 한 지 이만큼 지나도록 시작하지 않으면 OBS가 창을 띄워 묻고 있는지 본다. 뜨자마자 닫는 사람도 있으므로 여러 번 보고 마지막에 정한다.
    private static let peeks: [Int64] = [150, 800, 2000]
    /// 붙어 보는 간격, 인사까지 기다리는 시간, 이어지지 않는 까닭을 말하기까지
    private static let retry: Int64 = 3000, greet: Int64 = 5000, deaf: Int64 = 20_000
    /// 쓸 일이 없어져도 붙어 있는 시간. 태블릿이 잠깐 끊겼다 이어지는 일이 잦다.
    private static let linger: Int64 = 30_000
    /// 알림이 없어도 이만큼마다 다시 읽는다. 장면의 차례를 바꾸면 OBS는 알리지 않는다.
    private static let every: Int64 = 5000, haste: Int64 = 250
    /// 알림이 이어질 때 다시 읽는 간격
    private static let calm: Int64 = 50
    /// 파일을 마무리하는 동안 calm마다 다시 묻는 시간. 대개는 몇 밀리초면 끝난다. 더 걸리면 haste마다 묻는다.
    private static let brief: Int64 = 1000
    /// 장면 모음을 바꾸는 중일 때 다시 묻기까지
    private static let pause: Int64 = 500
    /// 답이 이만큼 없으면 OBS가 멈춘 것, 이만큼 없으면 줄이 잘못된 것
    private static let stuck: Int64 = 3000, dead: Int64 = 20_000
    /// 하는 중이라고 보이기까지. 장면 전환은 대개 0.3초쯤 걸리므로 더 기다린다.
    private static let soon: Int64 = 200, slow: Int64 = 500
    /// 미리 보기에 올라오기를 기다리는 시간. 대개는 1밀리초도 걸리지 않지만 OBS의 창이 바쁘면 늦는다.
    private static let rise: Int64 = 500
    /// 끝내는 데 이만큼 걸리면 다시 끝내 볼 수 있게 한다. OBS는 두 번째에는 마무리를 기다리지 않는다. 장면이 바뀌는 데 이만큼 걸리면 끝났다는 알림을 놓친 것이다.
    private static let stopping: Int64 = 60_000
    /// 줄이 끊긴 뒤 다시 이어지기를 기다리는 시간, 끝났다는 알림을 기다리는 시간, 실패를 보여 두는 시간
    private static let back: Int64 = 3000, hush: Int64 = 1000, keep: Int64 = 3_600_000
    private static let drift: Int64 = 1000

    private static let inner = 20
    private static let ok: Int64 = 100, changing: Int64 = 207
    /// 비밀번호가 틀렸다며 줄을 닫을 때의 값
    private static let refused = 4009
    /// 일반, 설정, 장면, 입력, 전환, 출력, 장면의 항목, 화면의 알림
    private static let events = 1 | 2 | 4 | 8 | 16 | 64 | 128 | 1024
    private static let prefix = "data:image/jpg;base64,"
    private static let news: Set<String> = [
        "CurrentProgramSceneChanged", "CurrentPreviewSceneChanged", "SceneListChanged", "SceneCreated", "SceneRemoved", "SceneNameChanged", "StudioModeStateChanged", "SceneTransitionStarted", "SceneTransitionEnded",
        "RecordStateChanged", "StreamStateChanged", "ReplayBufferStateChanged", "VirtualcamStateChanged", "InputMuteStateChanged", "InputCreated", "InputRemoved", "InputNameChanged",
        "SceneItemEnableStateChanged", "SceneItemCreated", "SceneItemRemoved", "CurrentSceneCollectionChanged", "CurrentProfileChanged",
    ]
    private static func setting(_ category: String, _ name: String) -> Ask { Ask("GetProfileParameter", ["parameterCategory": category, "parameterName": name]) }
    private static let status = [
        Ask("GetSceneList"), Ask("GetStudioModeEnabled"), Ask("GetRecordStatus"), Ask("GetStreamStatus"), Ask("GetReplayBufferStatus"), Ask("GetVirtualCamStatus"), Ask("GetSpecialInputs"),
        setting("Output", "Mode"), setting("SimpleOutput", "RecQuality"), setting("AdvOut", "RecType"), setting("AdvOut", "RecEncoder"), setting("AdvOut", "FFOutputToFile"),
    ]
    private static let first = status + [Ask("GetCurrentSceneTransitionCursor")]
    private static let desktops = ["desktop1", "desktop2"], microphones = ["mic1", "mic2", "mic3", "mic4"]
    private static let kinds: Set<String> = ["dshow_input", "av_capture_input", "av_capture_input_v2", "macos-avcapture", "macos-avcapture-fast", "v4l2_input"]
}

/// 바깥에서 온 JSON을 믿지 않고 읽는다. 없거나 종류가 다르면 nil이다.
private extension Json {
    func part(_ key: String) -> Json? { self[key].flatMap { $0.map != nil ? $0 : nil } }
    func word(_ key: String) -> String? { self[key]?.text }
    func flag(_ key: String) -> Bool? { self[key]?.bool }
    /// 소수점이나 지수가 없는 수만 읽는다.
    func whole(_ key: String) -> Int64? { self[key]?.int }
    func real(_ key: String) -> Double { if case .real(let v)? = self[key] { v } else { Double(whole(key) ?? 0) } }
    func span(_ key: String) -> Int64 { min(max(whole(key) ?? 0, 0), 1_000_000_000_000) }
    func rows(_ key: String) -> [Json] { (self[key]?.list ?? []).filter { $0.map != nil } }
}
