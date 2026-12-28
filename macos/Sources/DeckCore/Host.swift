/// 컴퓨터 쪽 프로그램의 판단 전부. 기준은 android/host의 Kotlin 구현이고 순서까지 그대로 따른다.
/// contract/vectors/host.json의 기록을 되풀이해 한 글자까지 같은지 확인한다.
///
/// 스레드 하나에서만 부른다. 운영체제의 알림은 changed로 모은다. 알림의 내용을 믿지 않고 상태를 새로 읽는다.
/// 명령을 실행하기 직전과 확인 요청에 답할 때도 새로 읽는다. 알림이 늦거나 프로그램이 멈췄다 깨어나도 옛 상태로 실행하지 않는다.
/// 밖에서 부르는 함수는 모두 settle로 끝난다.
package final class Host {
    static let version = [1, 0]
    /// 직접 고르기를 확인하는 키. 혼자 누르면 앞에 있는 앱에서 아무 일도 일어나지 않는 키여야 한다.
    package static let confirmKey = "Shift"
    private static let metricsEvery: Int64 = 1000, quiet: Int64 = 2000
    private static let mostEntries = 50, appsPerPart = 120, mostProposals = 100

    private let machine: Machine, spki: String, save: (HostSaved) -> Void
    package private(set) var saved: HostSaved
    private let keymap: Keymap, gate: Gate
    private var sessions: [Session] = []
    private var leases = Ordered<HostLease>()

    // 마지막으로 읽은 상태
    package private(set) var usb: UsbWatch!
    private var screen = "ready"
    package private(set) var paused = false
    private var ahead: AnyHashable?
    /// 앞에 왔던 창과 그때의 epoch. 마지막에 온 것이 뒤에 있다.
    private var known: [(root: AnyHashable, first: Int64)] = []
    private var focus = Focus(epoch: 0, window: 0, app: nil, link: "none", mode: nil, modeEpoch: 0, map: 0)
    private var input = Input(text: false, ime: false, lock: nil)
    private var audio: AudioReport?
    /// 공유 스피커가 여기 있어야 하는데 보이지 않기 시작한 시각
    private var missingAt: Int64?
    private(set) var apps: [App] = []
    private var appsRev = 0
    private var jobs: [Job] = []
    private var nodes: [Node] = []
    private var observedAt: Int64 = 0
    /// 코딩 에이전트의 사용량과 그것을 받은 때. 아직 모르면 nil
    private var agents: [Agent]?
    private var agentsAt: Int64 = 0
    private(set) var usageRevision: Int64 = 0
    func currentAgents() -> [Agent]? {
        let more = machine.now() - agentsAt
        return agents?.map { $0.after(more) }
    }
    /// 떨어져서 조종하는 앱의 팩 → 지금 모습. 연동을 켜지 않았어도 그렇다고 알려 준다.
    private var lives = Packs.far.reduce(into: Ordered<Live>()) { $0[$1.id] = Live(pack: $1.id, link: "none", code: "link_off") }
    private var accepted: [Int64] = []

    private struct Sheet { let app: Focus.App?, linked: Bool, rev: Int, items: Ordered<MapItem>, typing: Bool }
    /// 앱 → 동작표. 등록하지 않은 앱이 함께 쓰는 공통 표의 이름은 빈 문자열이다.
    private var sheets = Ordered<Sheet>()
    private var revs = 0

    package init(_ machine: Machine, spki: String, saved: HostSaved, save: @escaping (HostSaved) -> Void) {
        self.machine = machine; self.spki = spki; self.save = save; self.saved = saved
        keymap = Keymap(Os(id: machine.card.os)); gate = Gate(keymap)
        learnUser()
        usb = UsbWatch(saved.boundary, report: { [unowned self] in control?.send(.calReport($0)) }, save: { [unowned self] b in store { $0.boundary = b } })
        read(); _ = list()
    }

    private var card: HostCard { machine.card }
    private func store(_ change: (inout HostSaved) -> Void) { var next = saved; change(&next); saved = next; save(next) }
    private func learnUser() { for (id, k) in saved.user { keymap.user[id] = k } }

    // ── 상태 읽기 ──

    /// 무엇이든 바뀌었다는 알림. 새로 읽고 달라진 것만 보낸다. replugged는 그 사이 떨어졌다 붙은 USB 장치
    package func changed(replugged: Set<String> = []) { read(replugged: replugged); publish(); settle() }
    package func appsChanged() { if list() { for s in sessions { s.apps() } } }
    /// 앞에 있는 앱의 표에 문자 단축키가 있고 그것을 보는 태블릿이 있는가. 아니면 글자 칸과 한글 상태를 살피지 않아도 된다.
    package var typing: Bool { connected && sheets.contains { $0.value.rev == focus.map && $0.value.typing } }
    /// 등록한 태블릿이 붙어 있는가
    package var connected: Bool { sessions.contains(where: \.ready) }
    /// 앱이 하는 일과 지켜보는 장비. ageMs는 지금 이 순간의 값이다.
    package func observed(_ jobs: [Job], _ nodes: [Node]) {
        if jobs == self.jobs, nodes == self.nodes { return }
        self.jobs = jobs; self.nodes = nodes; observedAt = machine.now()
        for s in sessions { s.info() }
    }
    /// 부하와 사용량을 보고 있는 태블릿이 있는가. 아니면 재거나 묻지 않아도 된다.
    package var measuring: Bool { sessions.contains(where: \.measuring) }
    /// 이 컴퓨터가 아는 코딩 에이전트의 사용량. 읽을 수 없는 컴퓨터는 빈 목록이다.
    package func usage(_ agents: [Agent]) {
        if agents.isEmpty, self.agents?.isEmpty == true { return }
        self.agents = agents; agentsAt = machine.now(); usageRevision += 1
        for s in sessions where s.ready { s.send(.agents(agents)) }
    }

    /// 떨어져서 조종하는 앱의 모습이 달라졌다.
    package func live(_ m: Live) {
        guard let before = lives[m.pack], before != m else { return }
        lives[m.pack] = m
        for s in sessions where s.ready { s.send(.live(m)) }
    }
    func live(of pack: String) -> Live { lives[pack]! }

    /// action은 지금 실행하려는 동작
    private func read(replugged: Set<String> = [], action: String? = nil) {
        usb.seen(machine.devices(), machine.now(), replugged: replugged)
        screen = machine.screen()
        look(machine.front())
        input = machine.input(exact: action.map { keymap.typing($0, focus.app?.pack, linked: focus.link == "on") } ?? false)
        // 소리와 상관없는 명령은 소리를 읽느라 늦어지지 않는다.
        if action?.hasPrefix("host.") != false { hear() }
        env()
    }
    /// 공유 스피커는 허브보다 늦게 나타난다. 기다리는 동안과 끝내 오지 않은 것을 구별해 알린다.
    private func hear() {
        let now = machine.now(), h = machine.audio(), id = usb.speakerId
        let there = id.map(h.nodes.contains) ?? false
        if !usb.speakerDue || there { missingAt = nil } else if missingAt == nil { missingAt = now }
        var next = h.report
        next.output?.shared = id != nil && h.node == id
        next.speaker = there ? "here" : missingAt.map { now - $0 < Limits.speaker ? "pending" : "absent" } ?? "none"
        audio = next
    }
    private func env() {
        let env = HostEnv(paused: paused, screen: screen, cal: usb.usb.cal, basis: usb.boundary?.basis ?? "hub", hub: usb.usb.hub, keyboard: usb.usb.keyboard, gen: usb.usb.gen)
        for l in leases.values { l.update(env) }
    }

    private func look(_ f: Front?) {
        let app = f.map { Focus.App(ref: $0.ref, name: $0.name, pack: $0.pack, state: saved.apps[$0.ref] ?? "available") }
        let link = f?.link ?? "none", sheet = sheet(of: app, linked: link == "on")
        let epoch = focus.epoch + (f?.window == ahead ? 0 : 1); var first: Int64 = 0
        if let f {
            first = known.firstIndex { $0.root == f.root }.map { known.remove(at: $0).first } ?? epoch
            known.append((f.root, first)); if known.count > Limits.windows { known.removeFirst() }
        }
        focus = Focus(epoch: epoch, window: first, app: app, link: link, mode: f?.mode,
                      modeEpoch: focus.modeEpoch + (link != focus.link || f?.mode != focus.mode ? 1 : 0), map: sheet.rev)
        ahead = f?.window
    }
    /// 앱 하나의 동작표. 내용이 달라질 때만 새 번호를 준다.
    @discardableResult
    private func sheet(of app: Focus.App?, linked: Bool) -> Sheet {
        let own = app.flatMap { Keymap.apart($0) ? $0 : nil }
        let items = keymap.items(own, linked: linked && own?.state == "active"), name = own?.ref ?? ""
        if let old = sheets[name], old.items == items { return old }
        revs += 1
        let s = Sheet(app: own, linked: linked, rev: revs, items: items, typing: items.contains { keymap.typing($0.value) })
        sheets[name] = s
        return s
    }
    /// 단축키나 앱의 등록 상태가 바뀌었다. 태블릿이 이미 받은 표까지 다시 계산한다.
    private func keysChanged() {
        // 표는 처음 만든 순서대로 다시 센다. 번호와 보내는 순서가 구현마다 같아야 한다.
        for s in sheets.values {
            let app = s.app.map { Focus.App(ref: $0.ref, name: $0.name, pack: $0.pack, state: saved.apps[$0.ref] ?? "available") }
            if let app, !Keymap.apart(app) { sheets[app.ref] = nil } else { sheet(of: app, linked: s.linked) }
        }
        look(machine.front()); publish()
    }

    private func list() -> Bool {
        let seen = machine.apps()
        // 운영체제에 딸린 앱은 사용자가 고르지 않아도 전용 배열을 쓴다. 처음 본 때 적어 두고 그 뒤로는 사용자가 정한 대로 둔다.
        let given = seen.filter { saved.apps[$0.ref] == nil && Packs.of($0.pack)?.always == true }
        if !given.isEmpty { store { s in for a in given { s.apps[a.ref] = "active"; s.names[a.ref] = a.name } }; keysChanged() }
        let next = seen.map { App(ref: $0.ref, name: $0.name, pack: $0.pack, icon: $0.icon, state: saved.apps[$0.ref] ?? "available", running: $0.running, link: $0.link) }
        if next == apps { return false }
        apps = next; appsRev += 1
        return true
    }

    private func publish() { for s in sessions { s.publish() } }

    // ── 연결 ──

    /// 새 연결. 돌려준 Session으로 받은 글자와 끊김을 알린다.
    package func connect(_ socket: Socket) -> Session {
        let s = Session(self, socket)
        // 인사를 마치지 않은 연결이 쌓이면 오래된 것부터 끊는다. 사용자가 숫자를 견주고 있는 연결은 밀려나지 않는다.
        let strangers = sessions.filter { !$0.settled }
        if strangers.count >= Limits.strangers { strangers[0].end() }
        sessions.append(s)
        s.send(.challenge(v: Self.version, host: card.id, nonce: s.nonce))
        return s
    }
    var tabletLook: (skin: String, dark: Bool)? { control?.look }
    private var control: Session? { sessions.first { $0.tablet?.role == "control" } }

    package final class Session {
        private let host: Host
        private let socket: Socket
        fileprivate let nonce: String
        package fileprivate(set) var tablet: PairedTablet?
        fileprivate var ready: Bool { tablet != nil }
        /// 인사를 마쳤거나 사용자가 숫자를 견주고 있다.
        fileprivate var settled: Bool { ready || host.window?.session === self }
        private let openedAt: Int64
        private var heardAt: Int64, saidAt: Int64, seq: Int64 = 0, metricsAt: Int64 = 0, activityAt = Int64.min / 2
        private var sent: Context?
        private var maps: [String: Int] = [:]
        /// 실행한 명령과 그 결과. 결과가 nil이면 앱의 답을 기다리는 중
        private var done: [(action: ToHost.Action, result: ActionResult?)] = []
        fileprivate var look: (skin: String, dark: Bool)?
        private var want = (metrics: false, activity: false)
        /// 장면의 모습을 찍는 중이다. 한 번에 한 장만 찍는다.
        private var shooting = false

        fileprivate init(_ host: Host, _ socket: Socket) {
            self.host = host; self.socket = socket
            nonce = host.machine.random()
            openedAt = host.machine.now(); heardAt = openedAt; saidAt = openedAt
        }
        private var open: Bool { host.sessions.contains { $0 === self } }
        private var lease: HostLease { host.leases[tablet!.id]! }

        fileprivate var wakeAt: Int64 { settled ? min(heardAt + Limits.silent, saidAt + Limits.beat, want.metrics ? metricsAt + Host.metricsEvery : .max) : openedAt + Limits.hello }

        fileprivate func send(_ m: FromHost) { if open { saidAt = host.machine.now(); socket.send(m.json.line) } }
        /// 끊는 사이에 바뀐 목록에서 빠졌으면 true
        private func leave() -> Bool { guard let i = host.sessions.firstIndex(where: { $0 === self }) else { return false }; host.sessions.remove(at: i); return true }
        fileprivate func end() { if leave() { gone(); socket.close() } }
        fileprivate func bye(_ code: String) { send(.bye(code: code)); end() }
        private func reject(_ code: String) { send(.reject(code: code)); end() }

        package func closed() { if leave() { gone() }; host.settle() }
        private func gone() {
            // 끊긴 연결의 자격, 기록, 비교는 그 자리에서 끝난다.
            if let t = tablet {
                host.leases[t.id]?.close()
                if let i = host.saved.tablets.firstIndex(where: { $0.id == t.id }) {
                    let at = host.machine.wall()
                    host.store { $0.tablets[i].seen = at }
                    // 같은 태블릿이 새 연결로 바꿔 탔으면 끊긴 것이 아니다.
                    if !host.up(t.id) { host.note("link", "down", name: t.name) }
                }
            }
            if host.recording?.session === self { host.recording = nil }
            if let w = host.window, w.session === self { host.window = Pairing(token: w.token, until: w.until) }
        }

        fileprivate func tick(_ now: Int64) {
            if !settled { if now >= openedAt + Limits.hello { end() } } else if now - heardAt >= Limits.silent { end() } else {
                if want.metrics, now >= metricsAt + Host.metricsEvery { metricsAt = now; send(.metrics(host.machine.metrics())) }
                if now - saidAt >= Limits.beat { send(.beat) }
            }
        }

        package func text(_ text: String) {
            guard open else { return }
            heardAt = host.machine.now()
            let m: ToHost?
            do { m = try HostWire.read(text, limit: ready ? Limits.messageBytes : Limits.helloBytes) } catch { end(); host.settle(); return }
            guard let m else { return }
            if ready { known(m) } else { stranger(m) }
            host.settle()
        }

        // 아직 누구인지 모른다.
        private func stranger(_ m: ToHost) {
            switch m {
            case .hello(let h):
                if let old = Self.older(h.v) { reject(old); return }
                guard var t = host.saved.tablets.first(where: { $0.id == h.tablet }), Proof.verify(key: t.key, proof: h.proof, "deck.1 hello", host.card.id, t.id, nonce, host.spki) else {
                    host.note("security", "stranger", within: Host.quiet); reject("unpaired"); return
                }
                t.name = Host.clean(h.name); welcome(t)
            case .pair(let p): pair(p)
            case .pairNonce(let n):
                guard let w = host.window, w.session === self, w.theirs == nil, Proof.plain(n) else { return }
                host.window!.theirs = n
                send(.pairReveal(nonce: w.nonce!))
            case .pairAccept:
                guard let w = host.window, w.session === self, w.theirs != nil else { return }
                host.window!.accepted = true
                host.compared()
            default: break
            }
        }
        private static func older(_ v: [Int]) -> String? { v.first == Host.version[0] ? nil : (v.first ?? 0) > Host.version[0] ? "update_host" : "update_tablet" }

        private func pair(_ m: ToHost.Pair) {
            if let old = Self.older(m.v) { reject(old); return }
            guard let w = host.window else { reject("pair_expired"); return }
            guard Proof.plain(m.tablet), Proof.verify(key: m.key, proof: m.proof, "deck.1 pair", host.card.id, m.tablet, nonce, host.spki, m.token ?? "") else { reject("pair_denied"); return }
            let t = PairedTablet(id: m.tablet, name: Host.clean(m.name), key: m.key, role: "")
            if let token = m.token {
                // 토큰은 짐작할 수 없을 만큼 길다. 틀린 연결만 끊고 창은 그대로 둔다. 닫으면 옆 기기가 등록을 방해할 수 있다.
                if Proof.same(token, w.token) { register(t) } else { reject("pair_expired") }
                return
            }
            if w.session != nil { reject("pair_denied"); return }
            let mine = host.machine.random()
            host.window!.session = self; host.window!.tablet = t; host.window!.nonce = mine
            send(.pairCommit(Proof.commit(spki: host.spki, keyHash: Proof.hash(Proof.decode(t.key)!), hostNonce: mine)))
        }

        fileprivate func register(_ t: PairedTablet) {
            var t = t; let at = host.machine.wall()
            host.store {
                $0.tablets.removeAll { $0.id == t.id }
                t.role = $0.tablets.contains { $0.role == "control" } ? "observe" : "control"; t.paired = at
                $0.tablets.append(t)
            }
            host.window = nil; host.last = Outcome(step: "done", tablet: t.name, code: nil); host.note("security", "paired", name: t.name)
            // 태블릿은 이 연결을 닫고 새로 인사한다. 등록과 평소 연결이 같은 길을 지난다.
            send(.paired); end()
        }

        private func welcome(_ t: PairedTablet) {
            tablet = t
            let others = host.sessions.filter { $0 !== self && $0.tablet?.id == t.id }
            if others.isEmpty { host.note("link", "up", name: t.name) }
            if let i = host.saved.tablets.firstIndex(where: { $0.id == t.id }), host.saved.tablets[i] != t { host.store { $0.tablets[i].name = t.name } }
            for s in others { s.bye("replaced") }
            if host.leases[t.id] == nil {
                host.leases[t.id] = HostLease(nonce: { [unowned host] in host.machine.random() }, key: { Host.confirmKey }, send: { [unowned host] m in host.sessions.first { $0.tablet?.id == t.id }?.send(m) })
            }
            host.read()
            send(.welcome(session: host.machine.random(), role: t.role, epoch: lease.highest, host: host.card, addresses: host.machine.addresses(), features: host.machine.features()))
            for l in host.lives.values { send(.live(l)) }
            publish(full: true)
            apps(); info()
            if let list = host.currentAgents() { send(.agents(list)) }
        }

        // ── 상태 알리기 ──

        /// 달라진 구획만 보낸다. 단축키 표는 그 번호를 쓰는 상태보다 먼저 간다.
        fileprivate func publish(full: Bool = false, probe: String? = nil) {
            guard ready else { return }
            for (name, s) in host.sheets where maps[name] != s.rev && (name.isEmpty || maps[name] != nil || s.rev == host.focus.map) {
                maps[name] = s.rev
                send(.map(ref: name.isEmpty ? nil : name, rev: s.rev, items: s.items))
            }
            let old = full ? nil : sent, now = Context(full: true, usb: host.usb.usb, screen: host.screen, paused: host.paused, focus: host.focus, input: host.input, audio: host.audio)
            var c = Context(full: full, probe: probe)
            if probe != nil || now.usb != old?.usb { c.usb = now.usb }
            if probe != nil || now.screen != old?.screen { c.screen = now.screen }
            if now.paused != old?.paused { c.paused = now.paused }
            if now.focus != old?.focus { c.focus = now.focus }
            if now.input != old?.input { c.input = now.input }
            if now.audio != old?.audio { c.audio = now.audio }
            if c == Context(full: false) { return }
            sent = now
            seq += 1; c.seq = seq
            send(.context(c))
        }
        fileprivate func apps() {
            guard ready else { return }
            let all = host.apps, parts = max(1, (all.count + Host.appsPerPart - 1) / Host.appsPerPart)
            for i in 0..<parts { send(.apps(rev: host.appsRev, part: i + 1, parts: parts, items: Array(all.dropFirst(i * Host.appsPerPart).prefix(Host.appsPerPart)))) }
        }
        fileprivate func info() {
            guard ready else { return }
            let more = host.machine.now() - host.observedAt                     // 나이는 보내는 순간의 값이다.
            send(.info(jobs: host.jobs.map { var j = $0; j.ageMs += more; return j }, nodes: host.nodes.map { var n = $0; n.ageMs = n.ageMs.map { $0 + more }; return n }))
        }
        fileprivate var watching: Bool { ready && want.activity }
        fileprivate var measuring: Bool { ready && want.metrics }
        fileprivate func activity(_ now: Int64) { if watching, now - activityAt >= 1000 { activityAt = now; send(.activity) } }

        // ── 태블릿의 요청 ──

        private func known(_ message: ToHost) {
            let now = host.machine.now(), mine = tablet!.role == "control"
            switch message {
            case .resync: for name in maps.keys { maps[name] = 0 }; publish(full: true)
            case .probe(let id):
                host.read()
                for s in host.sessions where s !== self { s.publish() }
                publish(probe: id)
            case let .want(metrics, activity, skin, dark):
                if metrics, !want.metrics { metricsAt = now - Host.metricsEvery }
                want = (metrics, activity)
                if mine, let skin, let dark, Presentation.skins[skin] != nil { look = (skin, dark) } else { look = nil }
            case .iconGet(let ref): send(.icon(ref: ref, png: host.machine.icon(ref)))
            case let .shotGet(pack, ref): shoot(pack, ref)
            case let .leaseRequest(epoch, basis):
                guard mine else { send(.leaseRefused(epoch: epoch, code: "observe_only")); return }
                host.read(); host.publish(); lease.request(epoch, basis, now)
            case let .leaseAnswer(epoch, nonce): lease.answer(epoch, nonce, now)
            case let .leaseRelease(epoch): lease.release(epoch)
            case .action(let a): act(a, now)
            case .recordCancel(let req): if let r = host.recording, r.session === self, r.req == req { host.recording = nil }
            // 아래는 제어 태블릿만 할 수 있다.
            case let .appSet(ref, state) where mine: host.setApp(ref, state)
            case let .record(req, label, ref) where mine: host.begin(self, req, label, ref, now)
            case .shortcutPropose(let items) where mine: host.propose(items)
            case .calBegin(let run) where mine && Proof.plain(run): host.read(); host.usb.begin(run, now); host.publish()
            case let .calMark(run, leg) where mine: host.read(); host.usb.mark(run, leg, now); host.publish()
            case let .calEnd(run, accept, basis) where mine: host.usb.end(run, accept: accept, basis: basis); host.env(); host.publish()
            default: break
            }
        }

        private func shoot(_ pack: String, _ ref: String) {
            guard !shooting, let live = host.lives[pack], live.link == "on", live.list.contains(where: { $0.ref == ref }) else { send(.shot(pack: pack, ref: ref, jpg: nil)); return }
            shooting = true
            host.machine.shot(pack, ref) { [self] jpg in
                guard shooting else { return }
                shooting = false; send(.shot(pack: pack, ref: ref, jpg: jpg.flatMap { $0.utf8.count <= LiveLimits.shot ? $0 : nil }))
            }
        }

        private func act(_ a: ToHost.Action, _ now: Int64) {
            if let before = done.first(where: { $0.action.id == a.id }) {
                if before.action != a { send(.result(ActionResult(id: a.id, state: "cancelled", code: "duplicate_mismatch"))) } else if let r = before.result { send(.result(r)) }
                return
            }
            host.read(action: a.name); host.publish()
            host.accepted.removeAll { now - $0 >= 1000 }
            let verdict = host.gate.judge(a, lease: tablet!.role == "control" ? lease.check(a.epoch, a.nonce, now) : "observe_only",
                                          Now(focus: host.focus, input: host.input, held: host.machine.held(), apps: host.saved.apps, audio: host.audio, recent: host.accepted.count, lives: host.lives))
            done.append((a, nil))
            if done.count > Limits.results { done.removeFirst() }
            let app = a.name == "host.focus" || a.name == "host.open" ? host.apps.first(where: { $0.ref == a.args?.ref })?.name :
                a.name.hasPrefix("host.") ? nil : Packs.owner(a.name)?.name.ko ?? host.focus.app?.name
            let text = host.named(a)
            var waiting = true
            func finish(_ r: Done) {
                guard waiting else { return }
                waiting = false
                let m = ActionResult(id: a.id, state: r.state, code: r.code, key: r.key)
                if let i = done.firstIndex(where: { $0.action.id == a.id }) { done[i].result = m }
                host.note("command", a.name, text: text, result: r.state, code: r.code, app: app, key: r.key, within: Host.quiet); send(.result(m))
            }
            switch verdict {
            case let .no(code, key): finish(Done("cancelled", code: code, key: key))
            case .run(let way): host.accepted.append(now); host.machine.execute(way, a, finish)
            }
        }
    }

    // ── 등록 ──

    /// 등록 창. session은 숫자를 비교하고 있는 연결 하나, yes는 컴퓨터에서 같다고 했다, accepted는 태블릿에서 같다고 했다.
    struct Pairing { let token: String, until: Int64; var session: Session?, tablet: PairedTablet?, nonce: String?, theirs: String?, yes = false, accepted = false }
    /// 끝난 등록의 결과. 창에서 닫을 때까지 보여 준다.
    struct Outcome { let step: String, tablet: String?, code: String? }
    private(set) var window: Pairing?
    private(set) var last: Outcome?
    package var pairingOpen: Bool { window != nil }

    /// 등록 창을 연다. 돌려주는 글자열을 QR로 보여 준다.
    @discardableResult
    package func openPairing() -> String {
        window?.session?.end()
        last = nil
        let w = Pairing(token: machine.random(), until: machine.now() + Limits.pair)
        window = w; settle()
        return link(of: w)
    }
    func link(of w: Pairing) -> String {
        "deck://pair?v=1&h=\(card.id)&n=\(Self.escape(card.name))&o=\(card.os)&a=\(machine.addresses().prefix(4).joined(separator: ","))&k=\(spki)&t=\(w.token)"
    }
    private static func escape(_ s: String) -> String {
        let hex = Array("0123456789ABCDEF".utf8); var out: [UInt8] = []
        for c in s.utf8 {
            switch c {
            case 0x30...0x39, 0x41...0x5A, 0x61...0x7A, 0x2D, 0x2E, 0x5F, 0x7E: out.append(c)
            default: out.append(0x25); out.append(hex[Int(c >> 4)]); out.append(hex[Int(c & 15)])
            }
        }
        return String(decoding: out, as: UTF8.self)
    }
    /// 사용자가 등록 창이나 그 결과를 닫았다.
    package func closePairing() { shut(nil); settle() }
    private func shut(_ code: String?) {
        let w = window
        window = nil; last = w == nil || code == nil ? nil : Outcome(step: "failed", tablet: w!.tablet?.name, code: code)
        if last != nil { note("security", "pair", code: code) }
        if let s = w?.session { s.send(.reject(code: code ?? "pair_expired")); s.end() }
    }
    /// 사용자가 이 컴퓨터에서 숫자가 같다고(다르다고) 했다.
    package func match(_ same: Bool) {
        guard window?.theirs != nil else { return }
        if same { window!.yes = true; compared() } else { shut("pair_denied") }
        settle()
    }
    private func compared() { if let w = window, w.yes, w.accepted { w.session!.register(w.tablet!) } }

    package func role(_ id: String, _ role: String) {
        guard let t = saved.tablets.first(where: { $0.id == id }) else { return }
        if role != t.role { note("security", role, name: t.name) }
        store { s in for i in s.tablets.indices { if s.tablets[i].id == id { s.tablets[i].role = role } else if role == "control" { s.tablets[i].role = "observe" } } }
        // 역할은 인사할 때 정해진다. 바뀐 태블릿은 다시 붙게 한다.
        for s in sessions { if let mine = s.tablet, saved.tablets.contains(where: { $0.id == mine.id && $0.role != mine.role }) { s.bye("replaced") } }
        settle()
    }
    package func remove(_ id: String) {
        guard let t = saved.tablets.first(where: { $0.id == id }) else { return }
        store { $0.tablets.removeAll { $0.id == id } }; note("security", "removed", name: t.name)
        for s in sessions where s.tablet?.id == id { s.bye("unpaired") }
        leases[id] = nil
        settle()
    }

    // ── 직접 고르기, 멈춤, 활동 ──

    package func pause(_ on: Bool) { if on != paused { paused = on; note("control", on ? "pause" : "resume"); env(); publish() }; settle() }
    package func confirm(_ yes: Bool) { read(); decide(yes); publish(); settle() }
    /// 확인하는 키를 혼자 눌렀다 뗐다. place는 그 키보드가 달린 USB 장치(UsbNode.id)이고 모르면 nil이다.
    /// 공유 키보드가 이 컴퓨터에 와 있으면 그것으로 누른 것만 승인이다. 키보드가 정말 여기 있다는 증거가 되어야 하기 때문이다.
    package func tapped(_ place: String?) { read(); if usb.keyboards.isEmpty || place.map(usb.keyboards.contains) == true { decide(true) }; publish(); settle() }
    private func decide(_ yes: Bool) { leases.values.first(where: \.confirming)?.confirm(yes, machine.now()) }
    /// 사용자가 이 컴퓨터의 키보드나 마우스를 직접 썼다. 태블릿이 보낸 입력은 세지 않는다.
    package func activity() { let now = machine.now(); for s in sessions { s.activity(now) } }
    /// 실제 입력이 있었는지 알고 싶어 하는 태블릿이 있는가. 아니면 입력 장치를 보지 않는다.
    package var watching: Bool { sessions.contains(where: \.watching) }

    // ── 앱과 단축키 ──

    /// 앱에서 읽은 사용자의 키 설정(동작 → 단축키, 지웠으면 nil)과 작업 폴더를 정했는지
    package func learnKeys(_ changed: [String: String?]) { if keymap.set(changed) { keysChanged() } }
    /// 맥이 아직 허용하지 않아 할 수 없는 일. 눌러 보기 전에 까닭과 함께 잠가 둔다.
    package func bar(_ deeds: Set<String>) { if keymap.bar(deeds) { keysChanged() } }

    package func setApp(_ app: String, _ state: String) {
        guard ["active", "excluded", "blocked", "available"].contains(state), state == "available" || apps.contains(where: { $0.ref == app }) || saved.apps[app] != nil else { return }
        let name = apps.first { $0.ref == app }?.name ?? saved.names[app]
        // 지우기로 한 앱은 기록한 단축키까지 지운다.
        store { s in
            if state == "available" {
                s.apps[app] = nil; s.names[app] = nil
                s.user = s.user.keeping { $0.value.ref != app }; s.proposals = s.proposals.keeping { $0.value.ref != app }
            } else { s.apps[app] = state; if let name { s.names[app] = name } }
        }
        keymap.user = [:]; learnUser()
        keysChanged(); appsChanged()
    }

    struct Recorder {
        let session: Session, req: Int, ref: String?, label: String, until: Int64
        /// 사용자가 누른 조합과 받을 수 없는 이유
        var chord: Chord?, code: String?
    }
    private(set) var recording: Recorder?

    /// 단축키를 더 저장할 수 있는 수. 승인을 기다리는 것의 자리도 남겨 둔다.
    private var room: Int { max(0, Limits.shortcuts - saved.user.count - saved.proposals.count) }
    private func begin(_ s: Session, _ req: Int, _ label: String, _ ref: String?, _ now: Int64) {
        if let no = ref != nil && saved.apps[ref!] == nil ? "not_approved" : room == 0 ? "rec_full" : nil { s.send(.recordState(req: req, state: "failed", code: no)); return }
        recording = Recorder(session: s, req: req, ref: ref, label: Self.clean(label), until: now + Limits.record)
        s.send(.recordState(req: req, state: "waiting"))
    }
    /// 기록 창이 떠 있는 동안 사용자가 이 컴퓨터의 키보드로 누른 조합. 받을 만한 조합을 보인 뒤에는 Enter가 승인, Esc가 취소다.
    package func captured(_ chord: String) {
        guard let r = recording else { return }
        if let c = r.chord, r.code == nil {
            if chord == "Enter" { recorded(c.text); return }
            if chord == "Esc" { recordDenied(); return }
        }
        let c = Chord(chord, keymap.os)
        recording!.chord = c; recording!.code = refusal(c, chord)
        settle()
    }
    package func retry() { recording?.chord = nil; recording?.code = nil; settle() }
    /// 읽을 수 없는 조합은 수정 키만 눌렀거나, Win처럼 앱이 쓰지 않는 수정 키를 함께 누른 것이다.
    private func refusal(_ c: Chord?, _ chord: String) -> String? {
        if let c { return c.blocked ? "rec_os_combo" : nil }
        let last = chord.split(separator: "+", omittingEmptySubsequences: false).last.map(String.init) ?? ""
        return last == "Win" || keymap.os.modifiers.contains(last) ? "rec_modifier_only" : "rec_os_combo"
    }
    /// 사용자가 받아들인 조합을 저장한다. 쓸 수 없는 조합이면 이유를 돌려주고 계속 기다린다.
    @discardableResult
    package func recorded(_ chord: String) -> String? {
        guard let r = recording else { return "rec_timeout" }
        let c = Chord(chord, keymap.os)
        if let code = refusal(c, chord) { return code }
        let id = "user." + String(machine.random().prefix(10)), text = c!.text
        store { $0.user[id] = UserKey(chord: text, label: r.label, ref: r.ref) }; learnUser()
        recording = nil; note("security", "recorded", name: r.label)
        keysChanged()                                                          // 새 단축키가 담긴 표가 먼저 간다.
        r.session.send(.recordState(req: r.req, state: "saved", chord: text, action: id))
        settle()
        return nil
    }
    /// 사용자가 그만두었다. code가 있으면 이 컴퓨터가 키를 읽을 수 없는 까닭이다.
    package func recordDenied(_ code: String? = nil) {
        if let r = recording { recording = nil; r.session.send(.recordState(req: r.req, state: code == nil ? "denied" : "failed", code: code ?? "rec_denied")) }
        settle()
    }

    private func propose(_ items: [ToHost.Proposal]) {
        var next = saved.proposals
        for i in items {
            guard i.name.hasPrefix("user."), Proof.plain(String(i.name.dropFirst(5))), saved.user[i.name] == nil, Chord(i.chord, keymap.os)?.blocked == false,
                  i.ref == nil || saved.apps[i.ref!] != nil || apps.contains(where: { $0.ref == i.ref }) else { continue }
            next[i.name] = UserKey(chord: i.chord, label: Self.clean(i.label), ref: i.ref)
        }
        let most = min(Self.mostProposals, room + saved.proposals.count)
        store { $0.proposals = next.last(most) }
    }
    package func approve(_ id: String, _ allow: Bool) {
        guard let k = saved.proposals[id] else { return }
        store { $0.proposals[id] = nil; if allow { $0.user[id] = k } }; learnUser()
        note("security", allow ? "approved" : "denied", name: k.label)
        if allow { keysChanged() }
        settle()
    }
    /// 사용자가 이 컴퓨터의 창에서 단축키를 지웠다. 태블릿의 단추는 남지만 더는 눌리지 않는다.
    package func forget(_ id: String) {
        guard let k = saved.user[id] else { return }
        store { $0.user[id] = nil }; keymap.user[id] = nil
        note("security", "forgotten", name: k.label); keysChanged(); settle()
    }

    // ── 시간 ──

    /// 다음에 tick을 불러야 하는 시각
    package var wakeAt: Int64? {
        var next: Int64?
        func least(_ at: Int64?) { if let at, at < next ?? .max { next = at } }
        least(window?.until); least(recording?.until); least(usb.wakeAt)
        if audio?.speaker == "pending" { least(missingAt! + Limits.speaker) }
        for l in leases.values { least(l.wakeAt) }
        for s in sessions { least(s.wakeAt) }
        return next
    }

    package func tick() {
        let now = machine.now()
        usb.tick(now)
        for l in leases.values { l.tick(now) }
        for s in sessions { s.tick(now) }
        if let w = window, now >= w.until { shut("pair_expired") }
        if audio?.speaker == "pending", now >= missingAt! + Limits.speaker { hear(); publish() }
        if let r = recording, now >= r.until { recording = nil; r.session.send(.recordState(req: r.req, state: "failed", code: "rec_timeout")) }
        settle()
    }

    package func shutdown(_ code: String) { for s in sessions { s.bye(code) }; settle() }

    private var asked: Ask?
    private var holder: String?
    /// 한 번의 부름이 끝날 때마다. 제어가 시작되거나 끝난 것을 적고, 지금 물어야 할 것 하나만 띄운다.
    private func settle() {
        let held = leases.first { $0.value.holding != nil }?.key
        if held != holder {
            if let holder { note("control", "end", name: named(holder), code: leases[holder]?.ended) }
            if let held { note("control", "begin", name: named(held)) }
            holder = held
        }
        let next: Ask?
        if let w = window, w.theirs != nil { next = .compare(tablet: w.tablet!.name, code: code(of: w)) }
        else if let id = leases.first(where: { $0.value.confirming })?.key { next = .confirm(tablet: named(id) ?? "", key: Self.confirmKey) }
        else if let r = recording { next = .record(app: apps.first { $0.ref == r.ref }?.name, label: r.label) }
        else { next = nil }
        if next != asked { asked = next; machine.ask(next) }
    }
    func code(of w: Pairing) -> String { Proof.code(spki: spki, keyHash: Proof.hash(Proof.decode(w.tablet!.key)!), tabletNonce: w.theirs!, hostNonce: w.nonce!) }
    private func named(_ tablet: String) -> String? { saved.tablets.first { $0.id == tablet }?.name }

    /// 제어를 맡은 태블릿
    package var controller: PairedTablet? { saved.tablets.first { $0.role == "control" } }
    package func up(_ tablet: String) -> Bool { sessions.contains { $0.tablet?.id == tablet } }
    package func lease(of tablet: String) -> HostLease? { leases[tablet] }

    // ── 기록 ──

    /// 기록 화면의 한 줄. 새것이 앞에 온다. 창 제목과 입력 내용은 담지 않는다.
    struct Entry { let id: Int, what: String; var at: Int64; let kind: String; var text: Text, result: String?, code: String?, app: String?, key: String? }
    private(set) var entries: [Entry] = []
    private var noted = 0
    /// within(ms) 안에 같은 일이 잇달아 일어나면 줄을 늘리지 않고 마지막 줄을 고친다.
    private func note(_ kind: String, _ what: String, name: String? = nil, text: Text? = nil, result: String? = nil, code: String? = nil, app: String? = nil, key: String? = nil, within: Int64 = 0) {
        let at = machine.wall(), text = text ?? Texts.log(what, name)
        if let last = entries.first, last.kind == kind, last.what == what, at - last.at < within {
            entries[0] = Entry(id: last.id, what: what, at: at, kind: kind, text: text, result: result, code: code, app: app, key: key); return
        }
        noted += 1
        entries.insert(Entry(id: noted, what: what, at: at, kind: kind, text: text, result: result, code: code, app: app, key: key), at: 0)
        if entries.count > Self.mostEntries { entries.removeLast() }
    }
    /// 기록에 적을 이름. 끄라고 한 동작은 끄는 이름으로, 고른 장면은 장면의 이름으로 적는다.
    private func named(_ a: ToHost.Action) -> Text {
        if let u = saved.user[a.name] { return Text(u.label, u.label) }
        guard !a.name.contains(":"), let known = Packs.action(a.name) else { return Texts.action(a.name) }
        if known.list, let c = lives[Packs.split(a.name).pack]?.list.first(where: { $0.ref == a.args?.ref }) { return Text(c.name, c.name) }
        return a.args?.on == false ? known.lit ?? known.label : known.label
    }

    private static func clean(_ name: String) -> String { let s = HostWire.tidy(name, 24); return s.isEmpty ? "-" : s }
}
