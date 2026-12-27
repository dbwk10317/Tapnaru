import DeckCore
import Foundation

/// DaVinci Resolve의 지금 페이지와 렌더링 진행. Resolve에 딸린 스크립트 도구(fuscript)로 addons/resolve/watch.lua를 돌려 듣기만 한다.
/// 태블릿이 붙어 있거나 창이 열려 있고 Resolve가 켜져 있는 동안에만 돈다. 동작은 모두 단축키로 보낸다.
package final class ResolveLink: Link {
    package struct Pace {
        /// Resolve가 켜지는 중이거나 받지 않을 때 다시 물어보는 간격
        package var retry: Int64 = 3000
        /// 쓸 일이 없어져도 이만큼은 돌려 둔다. 태블릿이 잠깐 끊겼다 이어지는 일이 잦다.
        package var linger: Int64 = 30_000
        /// 줄이 끊긴 뒤 다시 이어지기를 기다리는 시간
        package var grace: Int64 = 10_000
        /// Resolve가 켜져 있는데 이만큼 이어지지 않으면 설정을 바꿔야 하는 것이다. 켜지는 데 오래 걸리는 앱이라 넉넉히 둔다.
        package var deaf: Int64 = 60_000
        /// 1초마다 오는 신호가 이만큼 없으면 멈춘 것으로 본다. 큰 프로젝트를 여는 동안에는 Resolve가 오래 답하지 않는다.
        package var silent: Int64 = 120_000
        package var board = Board.Pace()
        package init() {}
    }
    /// 깔린 Resolve. process는 켜져 있으면 그 프로세스
    package struct Spot: Equatable { package let tool: URL, version: String; package var process: Int32?; package init(tool: URL, version: String, process: Int32?) { self.tool = tool; self.version = version; self.process = process } }
    private static let name = "DaVinci Resolve", states: Set<String> = ["running", "done", "cancelled", "failed"]

    package let pack = "resolve"
    package private(set) var card = LinkCard("resolve", ResolveLink.name, "not_found")
    package private(set) var up = false
    package let keys: [String: String?] = [:]
    package var jobs: [Job] { board.list }

    private let folder: URL, script: URL, setup: Setup, pace: Pace, find: () -> Spot?, alive: (Int32) -> Bool
    private lazy var board = Board(pace.board, alive: alive) { [weak self] in self?.ears }
    private var ears: Ears?, helper: Tool.Teller?, limit: DispatchWorkItem?
    /// 켤 때마다 다른 번호. 앞서 켠 도구가 남긴 말을 가려낸다.
    private var turn = 0
    private var wanted = false, waiting = false, opened = false, process: Int32 = 0, page: String?, version: String?
    private var lostAt = Int64.min / 2, triedAt = Int64.min / 2, deafSince: Int64?
    private var job: (id: String, at: Int64)?, spot: Spot?

    /// find는 깔린 Resolve를 찾는다. 뒤에서 부른다. folder는 도구가 일하는 폴더
    package init(_ folder: URL, script: URL, _ setup: Setup, _ pace: Pace = Pace(), alive: @escaping (Int32) -> Bool, find: @escaping () -> Spot?) { self.folder = folder; self.script = script; self.setup = setup; self.pace = pace; self.alive = alive; self.find = find }

    package func begin(_ ears: Ears) { self.ears = ears; look() }
    package func end() { limit?.cancel(); helper?.end(last: true); helper = nil }

    private var on: Bool { !setup.now.unlinked.contains(pack) }
    package func act(_ action: String) {
        let on = action == "enable"
        setup.change { [pack] s in s.unlinked.removeAll { $0 == pack }; if !on { s.unlinked.append(pack) } }
        ears?.loop.post { [weak self] in guard let self else { return }; if on { decide() } else { drop(); lostAt = .min / 2; ears?.linked() }; show() }
    }

    // ── 살피기 ──

    /// 깔렸는지, 켜져 있는지 본다. 뒤에서 한다.
    package func look() {
        DispatchQueue.global(qos: .utility).async { [weak self, find] in
            let next = find()
            guard let self else { return }
            ears?.loop.post { [weak self] in guard let self, next != spot else { return }; spot = next; decide(); show() }
        }
    }
    private func show() {
        let state = spot == nil ? "not_found" : !on ? "off" : up ? "connected" : "installed"
        let steps = state == "installed" && deafSince.map { Uptime.now() - $0 >= pace.deaf } == true ? App.say("resolveScript") : nil
        let next = LinkCard(pack, ResolveLink.name, state, appVersion: spot.map { version ?? $0.version }, steps: steps, action: spot == nil ? nil : on ? "disable" : "enable")
        if next != card { card = next; ears?.card() }
    }

    // ── 도구를 켜고 끄기 ──

    package func watch(_ connected: Bool, _ ahead: Ahead?) {
        // 앱 목록은 몇 초마다 살핀다. 앞에 나온 Resolve는 그보다 먼저 안다.
        if let ahead, spot != nil, spot?.process != ahead.process, Packs.ofProgram(ahead.app)?.id == pack { spot?.process = ahead.process; opened = true }
        guard connected != wanted || opened else { return }
        wanted = connected; opened = false
        if wanted { decide() } else { ears?.after(pace.linger) { [weak self] in if let self, !wanted { drop() } } }
    }
    /// 돌아야 하는데 돌고 있지 않으면 켠다.
    private func decide() {
        guard let spot, let open = spot.process, alive(open) else { deafSince = nil; return }
        guard wanted, on, helper == nil, !waiting, let ears else { return }
        let left = triedAt + pace.retry - Uptime.now()
        if left > 0 { return again(left) }
        triedAt = Uptime.now(); process = open
        if deafSince == nil { deafSince = triedAt; ears.after(pace.deaf) { [weak self] in self?.show() } }
        turn += 1; let mine = turn, heard = Heard()
        // 도구가 하는 말은 전용 줄에서 온다. 그사이에 끄거나 다시 켰으면 듣지 않는다.
        let tell = { [weak self] (what: @escaping (ResolveLink) -> Void) in ears.loop.post { if let self, self.turn == mine, self.helper != nil { what(self) } } }
        helper = Tool.Teller(spot.tool, ["-q", "-l", "lua", script.path], in: folder, line: { l in
            heard.at = Uptime.now()
            if l != "beat", (1..<200).contains(l.utf8.count) { tell { $0.hear(l) } }
        }, ended: { tell { $0.ended() } })
        if helper == nil { again(pace.retry) } else { listen(heard, mine, pace.silent) }
    }
    private func again(_ ms: Int64) { waiting = true; ears?.after(ms) { [weak self] in self?.waiting = false; self?.decide() } }
    private final class Heard {
        private let lock = NSLock(); private var last = Uptime.now()
        var at: Int64 { get { lock.lock(); defer { lock.unlock() }; return last } set { lock.lock(); last = newValue; lock.unlock() } }
    }
    /// 오래 말이 없으면 끈다. 필요하면 다시 켠다.
    private func listen(_ heard: Heard, _ mine: Int, _ ms: Int64) {
        limit?.cancel()
        limit = ears?.loop.after(Int(ms) + 1) { [weak self] in
            guard let self, turn == mine, helper != nil else { return }
            let left = heard.at + pace.silent - Uptime.now()
            if left > 0 { listen(heard, mine, left) } else { ended() }
        }
    }
    private func drop() { deafSince = nil; guard let h = helper else { return }; helper = nil; h.end(); left() }
    private func ended() { helper?.end(); helper = nil; left(); decide() }
    private func left() {
        guard up, let ears else { return show() }
        up = false; lostAt = Uptime.now()
        ears.after(pace.grace, ears.linked); board.lost(process) { [weak self] in self?.up == true }; show(); ears.linked(); look()
    }

    private func hear(_ line: String) {
        let w = line.split(separator: " ", omittingEmptySubsequences: false).map(String.init)
        func number(_ s: String) -> Int64? { s.utf8.allSatisfy { (48...57).contains($0) } ? Int64(s) : nil }
        switch (w[0], w.count) {
        case ("app", 2):
            version = HostWire.tidy(w[1].split(separator: ".", omittingEmptySubsequences: false).prefix(3).joined(separator: "."), 16)
            deafSince = nil; page = nil; up = true; show(); ears?.linked()
        case ("page", 2): page = w[1] == "-" ? nil : HostWire.tidy(w[1], 16); ears?.linked()
        case ("job", 4...):
            guard ResolveLink.states.contains(w[2]), let percent = number(w[3]) else { break }
            let tick = Uptime.now(); if job?.id != w[1] { job = (w[1], tick) }
            let took = w.count == 5 ? number(w[4]) : nil
            board.put(process, Job(id: "resolve:" + HostWire.tidy(w[1], 40), app: ResolveLink.name, kind: "export", state: w[2], done: Int(min(percent, 100)), total: 100, unit: "percent", elapsedMs: took ?? tick - job!.at, ageMs: 0))
        default: break
        }
    }

    package func of(_ process: Int32) -> (state: String, mode: String?) { up ? ("on", page) : Uptime.now() - lostAt < pace.grace ? ("lost", nil) : ("none", nil) }
    /// Resolve의 동작은 모두 단축키로 보낸다.
    package func run(_ process: Int32, _ action: String, _ done: @escaping (Done) -> Void) { done(Done("failed", code: "update_host")) }
}
