import DeckCore
import Foundation

/// 진짜 맥의 책상. 맥에 물을 때마다 새로 읽고, 부탁받은 것만 한다. 무엇을 해도 되는지는 Host가 정한다. 따로 적지 않은 것은 판단하는 줄에서만 부른다.
/// 맥의 알림은 다시 읽을 때가 됐다는 신호로만 쓴다.
package final class MacDesk: Desk {
    /// 연동의 카드와 지켜보는 장비. 창에 보인다.
    package struct Board: Equatable { package var cards: [LinkCard] = [], nodes: [Node] = [] }

    /// 볼 사람이 있을 때와 없을 때 가끔 살피는 간격(ms)
    private static let brisk = 250, calm = 5000
    private static let appsEvery: Int64 = 3000, catalogEvery: Int64 = 300_000
    /// 앞 창을 이만큼 전에 봤으면 지금의 것으로 친다. 명령을 보내기 바로 전에는 다시 본다.
    private static let fresh: Int64 = 1000
    /// 늦게 답한 앱을 다시 기다려 보기까지. 그사이의 답은 알림으로 받는다.
    private static let tired: Int64 = 300
    /// 확인하는 키. USB 키보드가 보내는 왼쪽과 오른쪽 Shift의 번호
    private static let shift: Set<UInt16> = [0xE1, 0xE5]

    private let mac: Mac, setup: Setup, lan: Lan, programs: Programs, links: [Link]
    private let ports: Ports, foreground: Foreground, dial: Outposts.Dial, orca: () -> Quota.Spot?
    private weak var runner: Runner?
    private var eyes: Eyes!, outposts: Outposts!, quota: Quota!, recorder: Recorder!, loop: Loop!
    private var beat: DispatchWorkItem?, over = false

    // 알림으로 아는 상태
    private var session = (locked: false, dark: false), grant = Grant.none, connected = false, shown = false, watching = false, measuring = false, typing = false
    /// 절전에 들어간다는 알림을 받았다. 실제로 잠들기까지 몇 초가 걸리는데, 그사이에 다시 붙은 태블릿이 누른 것을 받지 않는다.
    /// 깨어난 알림이 오면 풀린다. 잠들지 못했을 때를 위해, 깨어 있는 채로 이 박자가 지나도 풀린다. 잠든 동안에는 박자가 뛰지 않는다.
    private var dozing = 0
    private let doze: Int
    private var sounds = Sounds(), sound = Sounds.Now.none, panes = Panes(), tap = Tap(MacDesk.shift), asked: Ask?
    private var lookedAt = Int64.min / 2, cataloguedAt = Int64.min / 2, touchedAt: Int64?, pressedAt = Int64.min / 2

    // 앞 창
    private struct State: Equatable { var key: Foreground.Key?, lock: String?, field: Scene.Field }
    /// 마지막으로 제대로 본 것, 받은 답 가운데 가장 늦게 물은 것의 차례, 바로 앞의 것과 앱이 같았던 답의 차례, 기다렸지만 답이 오지 않은 앱과 그때
    private var good: Look?, newest = 0, echoed = 0, missed: (hint: Int32?, at: Int64)?
    /// Host가 마지막으로 읽어 간 모습
    private var read = State(key: nil, lock: nil, field: .none)
    /// 앞에 있다고 Host에 마지막으로 답한 창. 명령은 이 창에만 보낸다. 답한 뒤에 다른 창이 보였어도 달라지지 않는다.
    private var judged: Foreground.Key?
    /// 지금 하는 판단을 시작할 때까지 앱에 물은 횟수. 보내기 바로 전에는 그 뒤에 물은 답만 믿는다.
    private var turn = 0

    private let lock = NSLock(); private var shownBoard = Board()
    /// 어느 스레드에서나 읽는다.
    package var board: Board { lock.lock(); defer { lock.unlock() }; return shownBoard }
    /// board가 달라졌다. 판단하는 줄에서 부른다. Runner를 만들기 전에 정한다.
    package var observed: () -> Void = {}

    /// orca는 깔린 Orca를 찾는다. own은 이 프로그램의 프로세스
    package init(_ mac: Mac, _ setup: Setup, _ lan: Lan, _ programs: Programs, _ links: [Link], dial: @escaping Outposts.Dial, orca: @escaping () -> Quota.Spot? = { nil }, own: Int32 = ProcessInfo.processInfo.processIdentifier, doze: Int = 40) {
        self.mac = mac; self.setup = setup; self.lan = lan; self.programs = programs; self.links = links; self.dial = dial; self.orca = orca; self.doze = doze
        ports = Ports(mac.usb(_:)); foreground = Foreground(own: own, stays: mac.stays)
    }

    package func begin(_ to: Runner) {
        runner = to; let loop = to.loop; self.loop = loop
        /// 다른 스레드의 알림을 판단하는 줄로 옮긴다.
        func hear<T>(_ w: @escaping (MacDesk, T) -> Void) -> (T) -> Void { { [weak self] x in loop.post { [weak self] in if let self, !over { w(self, x) } } } }
        func here(_ w: @escaping (MacDesk) -> Void) -> () -> Void { let h: (()) -> Void = hear { d, _ in w(d) }; return { h(()) } }
        eyes = Eyes(ahead: { [mac] in mac.ahead()?.process }, ask: mac.scene, told: hear { $0.take($1) })
        outposts = Outposts(loop, dial: dial) { [weak self] in self?.observe() }
        quota = Quota(place: orca) { [weak to] list in to?.post { $0.usage(list) } }
        recorder = Recorder { [weak to] c in to?.post { $0.captured(c) } }
        session = mac.session(); grant = mac.granted(); let key: ((UInt16, Bool, UInt32?)) -> Void = hear { $0.pressed($1.0, $1.1, $1.2) }
        mac.begin(MacEars(
            stirred: { [weak self] in self?.eyes.peek() }, plugged: here { $0.ports.stir(); $0.changed() },
            heard: hear { $0.sound = $0.sounds.read($1); $0.changed() }, changed: here { $0.check(); $0.changed() },
            sleep: here { $0.dozing = $0.doze; $0.hurry(); $0.changed(); $0.runner?.post { $0.shutdown("asleep") } }, wake: here { $0.dozing = 0; $0.check(); $0.changed() },
            key: { usage, up, at in key((usage, up, at)) }))
        let ears = Ears(loop: loop, linked: { [weak self] in self?.changed(); self?.runner?.appsChanged() }, jobs: { [weak self] in self?.observe() }, keys: { [weak self] in self?.learn() }, card: { [weak self] in self?.runner?.appsChanged(); self?.pin() }, live: { [weak self] in self?.show($0) })
        for l in links { l.begin(ears) }
        setup.listen(here { $0.set() }); set(); hurry()
    }
    package func end() { over = true; beat?.cancel(); mac.end(); outposts.end(); quota.end(); for l in links { l.end() } }

    /// 창이 열려 있다. 태블릿이 없어도 앱 목록과 지켜보는 장비를 살핀다. 어느 스레드에서나 부른다.
    package func showing(_ on: Bool) { loop?.post { [weak self] in if let self, shown != on { shown = on; hurry() } } }
    private func changed() { runner?.changed() }

    // ── 가끔 살핀다 ──

    /// 곧바로 한 번 살피고 다음 박자를 새로 센다.
    private func hurry() {
        beat?.cancel(); guard !over else { return }
        pulse()
        beat = loop.after(connected || shown || dozing > 0 ? MacDesk.brisk : MacDesk.calm) { [weak self] in
            guard let self else { return }
            // 태블릿이 붙고 떨어질 때마다 곧바로 살피는 것은 박자로 세지 않는다.
            if dozing > 0 { dozing -= 1; if dozing == 0 { changed() } }
            hurry()
        }
    }
    /// 알림이 오지 않는 것들
    private func pulse() {
        let now = Uptime.now(), alert = connected || shown
        check()
        if watching {
            let at = mac.touched()
            // 우리가 넣은 입력과 거의 같은 때의 것은 사람의 입력으로 세지 않는다.
            if let before = touchedAt, at != before, !(-30...60).contains(at - pressedAt) { runner?.post { $0.activity() } }
            touchedAt = at
        }
        quota.look(measuring, setup.now.metrics)
        if now - cataloguedAt >= (alert ? 1 : 4) * MacDesk.catalogEvery { cataloguedAt = now; lookedAt = now; programs.look(catalog: true); for l in links { l.look() } }
        guard alert else { return }
        if now - lookedAt >= MacDesk.appsEvery { lookedAt = now; programs.look(catalog: false) }
        if connected, !session.locked { eyes.peek() }
        outposts.look()
    }
    /// 잠금, 화면, 허용
    private func check() {
        let s = mac.session(), g = mac.granted(), told = g != grant
        if s != session || told { session = s; grant = g; changed(); if told { eyes.peek(); bar(); observed(); retreat() } }   // 앱에 물을 수 있는지도, 할 수 있는 일도, 창에 보이는 허용도 달라진다.
    }
    package func replugged() -> Set<String> { _ = ports.read(mac.usb(), sound.voices); return ports.replugged() }

    package func rest(_ host: DeckCore.Host) {
        let on = host.connected
        if on != connected { connected = on; mac.engaged(on); if on { lookedAt = Uptime.now(); programs.look(catalog: false) }; hurry() }
        let a = foreground.app.map { a in Ahead(process: a.key.process, app: a.app.id, key: a.key) { [weak self] in self?.foreground.app?.frame } }
        for l in links { l.watch(on || shown, a) }
        if host.watching != watching { watching = host.watching; touchedAt = nil }
        measuring = host.measuring; typing = host.typing
    }

    // ── 앞 창 ──

    /// 마지막으로 본 것이 enough면 그것으로 하고, 아니면 patience만큼만 기다리며 새로 묻는다. 거짓이면 제때 알 수 없었다.
    private func see(_ patience: Int, _ enough: (Look) -> Bool) -> Bool {
        // 답이 왔는데 알림이 아직 줄에서 기다리고 있을 수 있다. 그것부터 받는다.
        func have() -> Bool { if let l = eyes.last { take(l) }; guard let g = good, enough(g), still(g) else { return false }; foreground.look(g.scene, Uptime.now()); return true }
        if have() { return true }
        let hint = mac.ahead()?.process
        // 방금도 늦은 앱이면 판단하는 줄을 또 세워 두지 않는다.
        if let m = missed, m.hint == hint, Uptime.now() - m.at < MacDesk.tired { eyes.peek(); return false }
        for again in [true, false] {
            guard let l = eyes.look(within: patience) else { break }
            take(l); if l.scene.busy { break }
            if still(l) { return true }
            if !again || mac.ahead()?.process != l.hint { return false }
        }
        missed = (hint, Uptime.now()); return have()
    }
    /// 이번 판단을 시작한 뒤에 물은 것인가
    private func latest(_ l: Look) -> Bool { l.order > turn }
    /// 답이 오는 사이나 그 뒤에 다른 앱이 앞에 나오지 않았는가. 앱이 바뀐 것은 묻지 않아도 안다.
    /// 맥이 앞에 있다고 한 앱이 아닌 것이 키를 받을 때도 있다(Spotlight, 다른 앱 위에 뜨는 작은 창). 묻는 사이에 스쳐 간 앱도 똑같이 보이므로, 잇달아 같은 답이 와야 믿는다.
    private func still(_ l: Look) -> Bool { let p = mac.ahead()?.process; return p == l.scene.app?.process || p == l.hint && echoed == l.order }
    /// 답이 왔다. 기다리던 것이든 늦게 온 것이든 물은 차례대로만 받는다.
    private func take(_ l: Look) {
        guard l.order > newest else { return }
        newest = l.order; let now = Uptime.now()
        if !l.scene.busy { if let g = good, g.hint == l.hint, g.scene.app?.process == l.scene.app?.process { echoed = l.order }; good = l; missed = nil } else if let g = good, g.hint == l.hint, now - g.began < MacDesk.fresh { return }   // 한 번 늦은 것으로 잠그지 않는다.
        foreground.look(l.scene, now)
        if !session.locked, state != read { changed() }
    }
    private var why: String? { grant == .none ? "permission_denied" : foreground.lock }
    private var state: State { State(key: foreground.app?.key, lock: why, field: foreground.field) }

    package func front() -> Front? {
        judged = nil; turn = eyes.asked
        if session.locked { read = State(key: nil, lock: nil, field: .none); return nil }
        // 앱이 답하지 않아도 어느 앱인지는 안다. 답이 올 때까지 잠가 둔다.
        if !see(50, { Uptime.now() - $0.began <= MacDesk.fresh }) { foreground.look(Scene(app: mac.ahead(), busy: true), Uptime.now()) }
        read = state
        guard let a = foreground.app else { return nil }
        judged = a.key; let p = programs.of(a.app)
        guard let link = links.first(where: { $0.pack == p.pack }) else { return Front(window: a.key, ref: p.ref, name: p.name, pack: p.pack, root: a.root) }
        let (on, mode) = link.of(a.key.process)
        return Front(window: a.key, ref: p.ref, name: p.name, pack: p.pack, link: on, mode: mode, root: a.root)
    }
    package func input(exact: Bool) -> Input {
        if session.locked { return Input(text: false, ime: false, lock: nil) }                       // 화면 상태가 이미 막는다.
        let sure = !exact || see(150, latest)
        read = state; if !sure, read.lock == nil { read.lock = "app_busy" }
        guard typing || exact else { return Input(text: false, ime: false, lock: read.lock) }
        return Input(text: writes, ime: mac.ime(), lock: read.lock)
    }
    /// 글자를 쓰는 중인가. 앱이 말해 주지 않으면 그렇다고 본다. Blender와 Resolve는 화면을 스스로 그려서 어느 칸에 있는지 말하지 않는다. 그렇다고 단축키를 모두 막으면 쓸 수 없으므로 아니라고 본다.
    private var writes: Bool {
        switch foreground.field {
        case .text, .secret: return true
        case .none: return false
        case .unknown: return foreground.app.map { !["blender", "resolve"].contains(programs.of($0.app).pack) } ?? true
        }
    }
    package func held() -> [String] { Combination.held(mac.flags()) }

    // ── 그 밖의 상태 ──

    package var card: HostCard { let s = setup.now; return HostCard(id: s.id, name: s.name, os: "macos", form: mac.laptop ? "laptop" : "desktop", version: App.version) }
    package func now() -> Int64 { Uptime.now() }
    package func wall() -> Int64 { Int64(Date().timeIntervalSince1970 * 1000) }
    package func lang() -> String { App.lang(setup.now.lang) }
    package func network() -> String { lan.state }
    package func random() -> String { Chance.text(24) }
    package func addresses() -> [String] { lan.addresses }
    package func features() -> [String] { ["host.focus"] }
    package func devices() -> [UsbNode] { let all = ports.read(mac.usb(), sound.voices); if ports.waiting { changed() }; return all }
    package func screen() -> String { dozing > 0 ? "asleep" : session.locked ? "locked" : session.dark ? "asleep" : "ready" }
    package func audio() -> Heard { Heard(report: sound.report, node: sound.output.flatMap(ports.place(of:)), nodes: Set(sound.outputs.compactMap(ports.place(of:)))) }
    package func apps() -> [Seen] {
        programs.list().map { a in
            guard let l = links.first(where: { $0.pack == a.pack }) else { return a }
            return Seen(ref: a.ref, name: a.name, pack: a.pack, running: a.running, icon: a.icon, link: l.card.told(l.up))
        }
    }
    package func icon(_ app: String) -> String? { programs.icon(app) }
    package func metrics() -> Metrics? { setup.now.metrics ? mac.load() : nil }

    private func set() { outposts.set(setup.now.nodes); learn(); changed() }
    /// 연동이 알려 준 키 설정
    private func learn() {
        var keys: [String: String?] = [:]; for l in links { keys.merge(l.keys) { $1 } }
        runner?.post { [keys] in $0.learnKeys(keys) }
    }
    /// 지금의 허용으로는 할 수 없는 일. 맥에 키를 넣어야만 되는 것들이다. 앞에 있는 앱에 따라 되기도 하는 일은 막지 않고, 눌렀을 때 안 되면 까닭을 답한다.
    package static func barred(_ grant: Grant) -> Set<String> {
        let keys: Set = ["windows.desktop", "desktop.previous", "desktop.next", "media.toggle", "media.previous", "media.next", "screen.lock", "search.open"]
        return switch grant { case .all: []; case .some: keys; case .none: keys.union(["window.last", "emoji.open", "dictation.start"]) }
    }
    private func bar() { runner?.post { [grant] in $0.bar(MacDesk.barred(grant)) } }
    private func observe() { let jobs = links.flatMap(\.jobs), nodes = outposts.list(); runner?.post { $0.observed(jobs, nodes) }; pin() }
    /// 떨어져서 조종하는 앱의 지금 모습
    private func show(_ m: Live) { runner?.post { $0.live(m) } }
    package func teach() { learn(); bar(); observe(); for l in links { if let l = l as? LiveLink { show(l.now) } } }
    /// 창에 보일 것을 적어 둔다.
    private func pin() { let b = Board(cards: links.map(\.card), nodes: outposts.list()); lock.lock(); shownBoard = b; lock.unlock(); observed() }

    // ── 실행 ──

    package func execute(_ how: Way, _ a: ToHost.Action, _ done: @escaping (Done) -> Void) {
        switch how {
        case .keys(let c): done(type(c, a.name, judged))
        case .link: if Packs.owner(a.name) != nil { afar(a, done) } else { inside(a.name, done) }
        case .audio:
            guard let args = a.args, let id = sounds.device(a.name, args) else { return done(MacDesk.changedDevice) }
            mac.sound(a.name, id, args, then(done) { $0 ? Done("done") : Done("failed", code: "endpoint_changed") })
        case .host: deed(a, done)
        }
    }
    private static let changedDevice = Done("cancelled", code: "endpoint_changed"), refused = Done("failed", code: "app_refused"), away = Done("cancelled", code: "focus_changed"), denied = Done("cancelled", code: "permission_denied")
    /// 이 맥의 자판으로는 누를 수 없는 조합
    private static let missing = Done("failed", code: "unsupported_os")
    /// 부탁받고 이만큼(ms) 안에는 답한다. 태블릿은 3초가 지나면 되었는지 모르는 일로 친다. 맥이 앱을 켜느라 그보다 오래 말이 없으면 켜는 중이라고 먼저 답하고, 늦게 온 답은 버린다.
    private static let patience = 2200
    private func soon(_ done: @escaping (Done) -> Void) -> (Done) -> Void {
        var said = false; func say(_ r: Done) { if !said { said = true; done(r) } }
        let limit = loop.after(MacDesk.patience) { say(Done("sent")) }
        return { limit.cancel(); say($0) }
    }
    /// 다른 스레드에서 온 답을 판단하는 줄에서 알린다.
    private func then<T>(_ done: @escaping (Done) -> Void, _ how: @escaping (T) -> Done) -> (T) -> Void { { [loop] r in loop!.post { done(how(r)) } } }

    /// to가 아직 앞에 있는가. 그대로면 nil, 아니면 보내지 않는 까닭. 판단하면서 물은 답이 있으면 그것으로 보고, 없으면 지금 묻는다. typing은 글자가 될 수 있는 키다.
    private func moved(_ to: Foreground.Key?, typing: Bool = false) -> Done? {
        if grant == .none { return MacDesk.denied }
        let sure = see(60, latest)
        // 앱이 늦게 답한다. 앞에 있는 앱이 그대로면 단축키는 진짜 키보드로 누른 것처럼 그 앱의 차례를 기다린다. 글자가 될 수 있는 것은 보내지 않는다.
        guard let to, foreground.app?.key == to, sure || mac.ahead()?.process == to.process else { return MacDesk.away }
        if let why { return Done("cancelled", code: why) }
        if typing, !sure || writes { return Done("cancelled", code: sure ? "text_input" : "app_busy") }
        return sure && !foreground.sure ? MacDesk.away : nil
    }
    private func type(_ c: Chord, _ name: String, _ to: Foreground.Key?) -> Done {
        guard let to else { return MacDesk.away }
        let strokes = Strokes.of(c, mac.places())
        if let no = moved(to, typing: c.typing && Packs.action(name)?.command != true) { return no }
        // 확인 직후 앱이 바뀌어도 조합의 일부가 다음 앱으로 넘어가지 않게 한다. 시스템 키만 세션으로 보낸다.
        guard let strokes else { return MacDesk.missing }
        return press(strokes, to.process)
    }
    private func press(_ s: [Stroke], _ to: Int32? = nil) -> Done { let ok = mac.press(s, to: to); pressedAt = Uptime.now(); return ok ? Done("sent") : Done("failed", code: "send_blocked") }

    private func far(_ pack: String) -> LiveLink? { links.first { $0.pack == pack } as? LiveLink }
    /// 다른 앱을 쓰는 동안에도 부리는 앱. 앞에 있는 창은 상관없다. 달라진 모습을 먼저 보내고 결과를 보낸다.
    private func afar(_ a: ToHost.Action, _ done: @escaping (Done) -> Void) {
        let (pack, name) = Packs.split(a.name)
        if let l = far(pack) { l.press(name, a.args ?? ToHost.Args(), then(done) { $0 }) } else { done(Done("failed", code: "link_lost")) }
    }
    package func shot(_ pack: String, _ item: String, _ done: @escaping (String?) -> Void) {
        if let l = far(pack) { l.shot(item) { [loop] jpg in loop!.post { done(jpg) } } } else { done(nil) }
    }
    /// 앱 안의 연동에 부탁한다. 글자 칸이나 대화상자가 열렸는지는 판단하는 쪽이 바로 앞에서 새로 물었다. 그사이에 창이 바뀌었는지만 본다.
    private func inside(_ action: String, _ done: @escaping (Done) -> Void) {
        guard let link = links.first(where: { $0.pack == Packs.split(action).pack }) else { return done(Done("failed", code: "link_lost")) }
        let to = judged; if let no = moved(to) { return done(no) }
        link.run(to!.process, action) { [weak self] r in done(r.state == "key" ? self?.hand(to!, link, action) ?? r : r) }
    }
    /// 옮기는 도중에 회전을 부탁한 것처럼, 앱이 지금은 키로만 받는 때
    private func hand(_ key: Foreground.Key, _ link: Link, _ action: String) -> Done {
        turn = eyes.asked                                                                            // 답을 기다린 뒤다. 새로 본다.
        guard let own = link.keys[action] ?? Packs.action(action)?.mac, let c = Chord(own, .macos), !c.blocked else { return MacDesk.refused }
        if let k = held().first { return Done("cancelled", code: "modifiers_held", key: k) }
        return c.composing && mac.ime() ? Done("cancelled", code: "ime_active") : type(c, action, key)
    }

    private func deed(_ a: ToHost.Action, _ done: @escaping (Done) -> Void) {
        func open(_ what: String) { mac.open(what, then(soon(done)) { $0.map { $0 ? Done("done") : MacDesk.refused } ?? Done("sent") }) }
        /// 시스템 단축키. 꺼 두었거나 맥에 키를 넣을 수 없으면 같은 일을 하는 앱을 연다.
        func system(_ k: SystemKey, _ other: String? = nil) { if let s = k.strokes(mac.shortcuts()), grant == .all || other == nil { done(shortcut(s)) } else if let other { open(other) } else { done(MacDesk.refused) } }
        func chord(_ s: String) { done(Strokes.of(Chord(s, .macos)!, mac.places()).map(shortcut) ?? MacDesk.missing) }
        func media(_ key: Int32) { if grant != .all { return done(MacDesk.denied) }; let ok = mac.media(key); pressedAt = Uptime.now(); done(ok ? Done("sent") : Done("failed", code: "send_blocked")) }
        switch a.name == "host.focus" || a.name == "host.open" || a.name == "host.output.open" ? a.name : Packs.action(a.name)?.host {
        case "host.focus":
            guard let p = a.args?.ref.flatMap(programs.program) else { return done(MacDesk.refused) }
            mac.focus(p, then(soon(done)) { result in
                guard let result else { return Done("cancelled", code: "app_closed") }
                return result ? Done("done") : MacDesk.refused
            })
        case "host.open": if let p = a.args?.ref.flatMap(programs.program) { open(p.path) } else { done(MacDesk.refused) }
        case "host.output.open": open("x-apple.systempreferences:com.apple.Sound-Settings.extension")
        case "folder.work": open(setup.now.folder ?? FileManager.default.homeDirectoryForCurrentUser.path)
        case "window.last": last(soon(done))
        case "windows.overview": system(.overview, "/System/Applications/Mission Control.app")
        case "windows.desktop": system(.desktop)
        case "window.left": arrange(.left, soon(done))
        case "window.right": arrange(.right, soon(done))
        case "window.maximize": arrange(.full, soon(done))
        case "window.minimize": if let no = moved(judged) { done(no) } else { mac.minimize(judged!, then(soon(done)) { $0 ? Done("done") : MacDesk.refused }) }
        case "desktop.previous": system(.previous)
        case "desktop.next": system(.next)
        case "media.toggle": media(16)
        case "media.previous": media(18)
        case "media.next": media(17)
        case "screen.lock": chord("Ctrl+Cmd+Q")
        case "search.open": system(.search)
        case "emoji.open":
            // 맥이 듣는 키가 아니라 앞에 있는 앱의 메뉴에 있는 키다. 그 앱에만 넣어도 된다.
            if let to = judged { done(held().first.map { Done("cancelled", code: "modifiers_held", key: $0) } ?? type(Chord("Ctrl+Cmd+Space", .macos)!, a.name, to)) } else { chord("Ctrl+Cmd+Space") }
        case "capture.region": system(.region, "/System/Applications/Utilities/Screenshot.app")
        case "capture.video": system(.video, "/System/Applications/Utilities/Screenshot.app")
        case "dictation.start":
            if grant == .none { return done(MacDesk.denied) }
            let keys = SystemKey.dictation.strokes(mac.shortcuts()), no = grant == .all ? MacDesk.refused : MacDesk.denied, from = Uptime.now(), done = soon(done)
            // 메뉴에 묻느라 오래 걸렸으면 사용자가 이미 다른 일을 한다. 그때는 조합을 누르지 않는다.
            mac.dictate { [weak self] ok in self?.loop.post { [weak self] in done(ok ? Done("done") : (Uptime.now() - from < MacDesk.fresh ? keys : nil).flatMap { self?.shortcut($0) } ?? no) } }
        default: done(Done("failed", code: "update_host"))
        }
    }
    /// 맥이 듣는 키를 누른다. 어느 앱이 앞에 있든 상관없지만, 다른 수정 키가 눌려 있으면 뜻이 달라진다. 일부 앱만 허용됐으면 맥에는 넣을 수 없다.
    private func shortcut(_ s: [Stroke]) -> Done {
        if grant != .all { return MacDesk.denied }
        if let k = held().first { return Done("cancelled", code: "modifiers_held", key: k) }
        return press(s)
    }
    private func arrange(_ p: Panes.Place, _ done: @escaping (Done) -> Void) {
        if let no = moved(judged) { return done(no) }
        guard let a = foreground.app, let box = a.box, let to = panes.target(a.key, box, p, mac.screens()) else { return done(MacDesk.refused) }
        mac.arrange(a.key, to) { [weak self] after in self?.loop.post { [weak self] in
            guard let after else { return done(MacDesk.refused) }
            self?.panes.placed(a.key, box, after, p); done(Done("done"))
        } }
    }
    /// 바로 앞에 쓰던 창으로 돌아간다.
    private func last(_ done: @escaping (Done) -> Void) {
        if grant == .none { return done(MacDesk.denied) }
        _ = see(60, latest); let now = foreground.app?.key
        back(foreground.trail.filter { $0 != now && mac.stays($0) }[...], Done("cancelled", code: "no_window"), Uptime.now(), done)
    }
    /// 닫은 창을 한동안 화면의 목록에 남겨 두는 앱이 있다. 가져올 수 없으면 그 앞에 쓰던 창으로 간다. 오래 걸렸으면 사용자가 이미 다른 일을 한다.
    private func back(_ to: ArraySlice<Foreground.Key>, _ no: Done, _ from: Int64, _ done: @escaping (Done) -> Void) {
        guard let first = to.first, Uptime.now() - from < MacDesk.fresh else { return done(no) }
        mac.raise(first) { [weak self] ok in self?.loop.post { [weak self] in if ok { done(Done("done")) } else { self?.back(to.dropFirst(), MacDesk.refused, from, done) } } }
    }

    // ── 사용자가 이 컴퓨터에서 답할 때 ──

    package func ask(_ what: Ask?) {
        func confirms(_ a: Ask?) -> Bool { if case .confirm = a { true } else { false } }
        func records(_ a: Ask?) -> Bool { if case .record = a { true } else { false } }
        let before = asked
        if records(what) && !records(before) { check() }
        asked = what
        if confirms(what) != confirms(before) { tap.reset(held: held().contains("Shift")); mac.listen(confirms(what)) }
        if records(what) != records(before) {
            let on = records(what); recorder.listen(on, held: held(), mac.places())
            // 듣지 못하면서 기다리게 하지 않는다. 일부 앱만 허용됐으면 길목에 서기는 해도 키가 지나가지 않는다.
            if !mac.record(on && grant == .all ? recorder : nil) || grant != .all, on { runner?.post { $0.recordDenied("permission_denied") } }
        }
    }
    /// 기록하는 동안 허용을 거두었다. 길목에 그대로 서 있으면 이 맥의 모든 앱에 키가 가지 않을 수 있어 곧바로 비킨다.
    private func retreat() { if grant != .all, case .record = asked { runner?.post { $0.recordDenied("permission_denied") } } }
    /// 직접 고르기를 확인하는 키. 공유 키보드가 이 컴퓨터에 있으면 그 키보드로 누른 것만 받는다.
    private func pressed(_ usage: UInt16, _ up: Bool, _ at: UInt32?) {
        guard case .confirm = asked, tap.feed(usage, up: up, Uptime.now()), held().allSatisfy({ $0 == "Shift" }) else { return }   // 묻기 전부터 눌려 있던 것은 듣지 못했다.
        let place = at.flatMap(ports.place(at:)); runner?.post { $0.tapped(place) }
    }
}
