import DeckCore
import Dispatch
import Foundation

/// 프로그램의 부품을 이어 붙인다. 창이 없어도 돈다. 맥에 닿는 것은 모두 밖에서 받는다. 따로 적지 않은 것은 어느 스레드에서나 부른다.
package final class Body {
    package struct Parts {
        package let mac: Mac, way: Doorway, apps: Programs.Source, dial: Outposts.Dial
        /// 깔린 Orca를 찾는다. 연동들을 만든다.
        package var orca: () -> Quota.Spot? = { nil }, links: (Setup, Programs) -> [Link] = { _, _ in [] }
        /// 시험할 때 바꾸는 것. only는 이 컴퓨터 안에서만 쓰는 주소, own은 이 프로그램의 프로세스
        package var only: String?, own = ProcessInfo.processInfo.processIdentifier, doze = 40, door = Door.Pace()
        package init(mac: Mac, way: Doorway, apps: Programs.Source, dial: @escaping Outposts.Dial) { self.mac = mac; self.way = way; self.apps = apps; self.dial = dial }
    }
    package let vault: Vault, setup: Setup, lan: Lan, programs: Programs, desk: MacDesk, runner: Runner, door: Door
    /// 연동, 지켜보는 장비, 허용, 문 가운데 달라진 것이 있다. 아무 스레드에서나 울린다.
    package let changed = Bell()
    /// 앞서 돌던 것이 제대로 끝나지 못하고 다시 켜졌다. 컴퓨터가 꺼졌던 것은 세지 않는다.
    package let fell: Bool
    private let server: Server, links: [Link], mark: Mark
    /// 다 이어 붙이기 전에 다른 스레드에서 온 알림은 버린다. 다 붙인 뒤에 한 번 새로 읽는다.
    private final class Later {
        private let lock = NSLock(); private weak var to: Body?
        var body: Body? { get { lock.lock(); defer { lock.unlock() }; return to } set { lock.lock(); to = newValue; lock.unlock() } }
    }

    /// folder는 설정을 두는 곳, name은 처음에 쓸 이 컴퓨터의 이름, spki는 이 컴퓨터의 신원, mark는 이번에 켜면서 남긴 표시
    package init(_ folder: URL, name: String, spki: String, mark: Mark, _ p: Parts) throws {
        let own = HostWire.tidy(name, HostLimits.name), later = Later(), changed = changed
        vault = try Vault(folder); self.mark = mark; fell = mark.fell
        setup = Setup(vault, name: own.isEmpty ? "Mac" : own)
        lan = Lan(only: p.only) { later.body?.runner.changed() }
        // 켜지거나 꺼진 앱이 연동하는 앱일 수 있다.
        programs = Programs(salt: setup.now.salt, p.apps) { if let b = later.body { b.runner.appsChanged(); b.look() } }
        links = p.links(setup, programs)
        desk = MacDesk(p.mac, setup, lan, programs, links, dial: p.dial, orca: p.orca, own: p.own, doze: p.doze); desk.observed = changed.ring
        runner = Runner(desk, spki: spki, vault)
        server = Server(runner.loop, { later.body?.runner.connect($0) ?? Deaf() }, ours: lan.ours)
        door = Door(runner.loop, p.way, lan, setup, p.door, met: server.accept, changed.ring)
        later.body = self; runner.appsChanged(); runner.changed()
    }
    private final class Deaf: Ear { func text(_ text: String) {}; func closed() {} }

    package var board: MacDesk.Board { desk.board }
    /// 창이 열리거나 닫혔다.
    package func shown(_ on: Bool) { desk.showing(on); runner.showing(on); if on { look() } }
    /// 깔린 앱이 달라졌을 수 있다.
    private func look() { runner.loop.post { [links] in for l in links { l.look() } } }
    /// 연동의 카드에 있는 단추를 눌렀다. 그사이 상태가 바뀌었으면 단추도 바뀌었다. 사용자가 본 것과 다른 일은 하지 않는다.
    package func link(_ id: String, _ action: String) { runner.loop.post { [links] in if let l = links.first(where: { $0.card.id == id }), l.card.action == action { l.act(action) } } }

    /// 태블릿에 알리고, 밀린 저장을 마치고 끝낸다.
    package func end() { door.end(); runner.stop(); server.end(); runner.loop.stop(); vault.flush(3000); mark.clear() }
}

/// 돌고 있다는 표시. 켜지면 가장 먼저 남기고, 제대로 끝나면 지운다. 다시 켜졌을 때 남아 있고 그사이 컴퓨터가 꺼지지 않았으면 오류로 끝난 것이다.
package final class Mark {
    /// 이 시간(ms) 안에 이 횟수를 넘겨 넘어지면 그만 켠다. launchd는 오류로 끝난 것을 10초마다 끝없이 다시 켠다. Windows의 Runner와 같은 규칙이다.
    private static let falls = 3, lately: Int64 = 60_000
    private let at: URL
    package let fell: Bool, stuck: Bool

    /// boot은 컴퓨터를 켤 때마다 다른 값. 파일에는 그 값과 오류 뒤에 다시 켜진 때들을 한 줄씩 적는다.
    package init(_ folder: URL, boot: String, _ now: Int64 = Uptime.now()) {
        at = folder.appendingPathComponent("running")
        let old = ((try? String(contentsOf: at, encoding: .utf8)) ?? "").split(separator: "\n", omittingEmptySubsequences: false)
        fell = old[0] == boot && !boot.isEmpty
        let times = fell ? old.dropFirst().compactMap { Int64($0) }.filter { (0..<Mark.lately).contains(now - $0) } + [now] : []
        stuck = times.count > Mark.falls
        try? Data(([boot] + times.map(String.init)).joined(separator: "\n").utf8).write(to: at)
    }
    package func clear() { try? FileManager.default.removeItem(at: at) }
}
