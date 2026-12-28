import DeckCore

/// 판단하는 줄이 Machine에 더해 쓰는 것. 모두 그 줄에서 부른다.
package protocol Desk: Machine {
    /// 한 번 부른다. 이때부터 무엇이든 달라지면 Runner.changed를 부른다.
    func begin(_ runner: Runner)
    /// 지난번 뒤로 떨어졌다 붙은 USB 장치
    func replugged() -> Set<String>
    /// 한 차례의 일이 끝났다. 무엇을 더 살펴야 하는지 host에 묻고 정한다.
    func rest(_ host: Host)
    /// 새로 만든 Host는 아무것도 모른다. 달라질 때만 알리던 것(앱의 키 설정, 하고 있는 작업, 지켜보는 장비)을 알린다.
    func teach()
    func end()
}

/// 이어진 줄에서 온 것을 듣는 쪽. 판단하는 줄에서만 부른다.
package protocol Ear: AnyObject { func text(_ text: String); func closed() }

/// 판단하는 줄. Host는 여기서만 부른다. 다른 스레드의 알림은 표시만 남기고, 밀린 일을 마친 뒤 한 번 새로 읽는다.
/// 고칠 수 없는 오류가 나면 프로그램이 통째로 끝나고 launchd가 저장한 것에서 다시 켠다(Startup).
package final class Runner {
    /// 태블릿이 붙어 있는 동안에는 알림이 없어도 이만큼마다 새로 읽는다.
    private static let recheck: Int64 = 1000
    /// 창에 보내는 간격. 그 사이에 바뀐 것은 모아서 한 번에 보낸다.
    private static let frame: Int64 = 30

    package let loop = Loop("판단")
    private let desk: Desk
    private var host: Host?, screen: HostScreen?
    private var wires: [ObjectIdentifier: Wire] = [:]
    private var readAt = Int64.min / 2, shownAt = Int64.min / 2, showing = false
    private let dirty = Flag(true), listed = Flag(true)

    /// 달라진 구획. 창이 닫혀 있으면 메뉴 막대와 작은 창이 쓰는 것만 온다. 판단하는 줄에서 부른다.
    package var show: ((Ordered<Json>) -> Void)?

    package init(_ desk: Desk, spki: String, _ vault: Vault) {
        self.desk = desk
        loop.idle = { [unowned self] in rest() }
        loop.post { [self] in
            desk.begin(self)
            let h = Host(desk, spki: spki, saved: vault.load("host", HostSaved.read) ?? HostSaved()) { vault.save("host", $0.json.line) }
            host = h; screen = HostScreen(h, desk, includeAvailable: true); desk.teach()
        }
    }
    /// 이어진 태블릿에 까닭을 알리고 끝낸다.
    package func stop() {
        loop.queue.sync { host?.shutdown("shutdown"); host = nil; screen = nil; desk.end() }
    }

    // ── 다른 스레드에서 부른다 ──

    package func post(_ work: @escaping (Host) -> Void) { loop.post { [self] in if let host { work(host) } } }
    /// 무엇이든 달라졌다. 몇 번을 불러도 한 번 새로 읽는다.
    package func changed() { if dirty.raise() { loop.post {} } }
    /// 앱 목록이 달라졌다.
    package func appsChanged() { if listed.raise() { loop.post {} } }
    /// 모든 구획을 보이는 창이 열려 있는가
    package func showing(_ on: Bool) { loop.post { [self] in showing = on } }
    /// 지금의 모든 구획을 한 번 준다. 그 뒤에는 여기서 달라진 것만 show로 온다. 열린 창이 모두 이것을 받아야 한다. 판단하는 줄에서 부른다.
    package func whole(_ give: @escaping (Ordered<Json>) -> Void) {
        loop.post { [self] in
            guard let screen else { return give([:]) }
            give(screen.whole()); shownAt = desk.now()
        }
    }
    /// 처음 인사할 때 알리는 것(이름)이 달라졌다. 줄을 끊으면 태블릿이 곧바로 다시 인사한다.
    package func regreet() { loop.post { [self] in for w in Array(wires.values) { w.closed(); w.socket.close() } } }
    /// 창에서 온 뜻. 여기서 정하지 않는 것이면 버린다.
    package func intent(_ intent: Json) { loop.post { [self] in _ = screen?.intent(intent) } }

    /// 새로 이어진 줄. 판단하는 줄에서 부른다.
    package func connect(_ socket: Socket) -> Ear {
        let w = Wire(self, socket)
        guard let host else { socket.close(); return w }
        wires[ObjectIdentifier(w)] = w; w.session = host.connect(socket)
        return w
    }
    private final class Wire: Ear {
        unowned let runner: Runner; let socket: Socket; var session: Host.Session?
        init(_ runner: Runner, _ socket: Socket) { self.runner = runner; self.socket = socket }
        func text(_ text: String) { session?.text(text) }
        func closed() { runner.wires[ObjectIdentifier(self)] = nil; let s = session; session = nil; s?.closed() }
    }

    // ── 한 차례가 끝날 때 ──

    private func rest() -> Int64? {
        guard let host, let screen else { return nil }
        if listed.take() { host.appsChanged() }
        if dirty.take() || !wires.isEmpty && desk.now() - readAt >= Runner.recheck { readAt = desk.now(); host.changed(replugged: desk.replugged()) }
        if let at = host.wakeAt, at <= desk.now() { host.tick() }
        desk.rest(host)
        let now = desk.now(); var next = min(host.wakeAt ?? .max, wires.isEmpty ? .max : readAt + Runner.recheck)
        if let show { if now - shownAt < Runner.frame { next = min(next, shownAt + Runner.frame) } else if let p = screen.patch(all: showing) { shownAt = now; show(p) } }
        return next == .max ? nil : max(next - now, 0)
    }
}
