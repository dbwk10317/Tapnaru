import DeckCore
import Foundation

/// Blender 안의 애드온(addons/blender)과 이어진 줄. 켜져 있는 Blender마다 하나씩이다.
package final class BlenderLink: Link {
    package struct Pace {
        /// 이만큼 지나도록 Blender가 시작하지 못하면 하지 않는다. 사용자는 이미 다른 일을 하고 있다.
        package var late: Int64 = 800
        /// 시작했다는 말이 오는 데 드는 시간
        package var transit: Int64 = 200
        /// 시작한 일이 이보다 오래 걸리면 보냈다고만 알린다. 태블릿이 기다리는 시간보다 짧다.
        package var long: Int64 = 2500
        /// 줄이 끊긴 뒤 애드온이 다시 이어 오기를 기다리는 시간. 애드온은 2초마다 찾는다.
        package var grace: Int64 = 10_000
        package var board = Board.Pace()
        package init() {}
    }
    private static let name = "Blender"
    /// 시작하지 않은 까닭. 그 밖의 까닭은 Blender가 거절한 것이다.
    private static let unstarted: Set<String> = ["wrong_area", "wrong_mode", "unsupported_version", "unfinished"]

    package let pack = "blender"
    package private(set) var card = LinkCard("blender", BlenderLink.name, "not_found")
    package private(set) var up = false
    package private(set) var keys: [String: String?] = [:]
    package var jobs: [Job] { board.list }

    private let file: URL, addon: Addon, pace: Pace
    private lazy var board = Board(pace.board, alive: alive) { [weak self] in self?.ears }
    private let alive: (Int32) -> Bool
    private var ears: Ears?
    /// 애드온이 붙는 통로. 문을 여는 쪽이 이어진 줄을 넘긴다.
    package private(set) var inlet: Inlet?
    private var peers: [Int32: Peer] = [:]
    /// 방금 끊긴 Blender → 기다리는 끝
    private var lost: [Int32: Int64] = [:]
    private var connected = false, ahead: Ahead?, ids: Int64 = 0
    /// 이어진 Blender가 하나도 없기 시작한 때
    private var alone: Int64 = 0

    /// folder는 프로그램의 자료 폴더. 애드온이 여기서 통로를 찾는다.
    package init(_ folder: URL, _ addon: Addon, _ pace: Pace = Pace(), alive: @escaping (Int32) -> Bool) { file = folder.appendingPathComponent("link.json"); self.addon = addon; self.pace = pace; self.alive = alive }

    package func begin(_ ears: Ears) {
        self.ears = ears
        addon.changed = { [weak self] in ears.loop.post { self?.show() } }
        inlet = Inlet(file, ears.loop) { [weak self] line, hello in self?.join(line, hello) }
        wait(); look()
    }
    package func end() { inlet?.end(); addon.end() }
    package func look() { addon.look() }
    package func act(_ action: String) { addon.act(action) }

    private func wait() { alone = Uptime.now(); ears?.after(pace.grace) { [weak self] in self?.show() } }
    private func show() {
        let peer = peers.values.first { $0.ready }; up = peer != nil
        var next = addon.card(peer?.addon, peer?.app, waited: Uptime.now() - alone >= pace.grace); next.id = pack; next.name = BlenderLink.name
        if next != card { card = next; ears?.card() }
    }

    // ── 이어진 Blender ──

    private func join(_ line: Inlaid, _ hello: Json) -> InlaidEar? {
        guard hello["v"]?.int == 1, let n = hello["pid"]?.int, let pid = Int32(exactly: n), pid > 0 else { return nil }
        func short(_ name: String) -> String { HostWire.tidy(hello[name]?.text ?? "", 16) }
        let p = Peer(self, line, pid, short("app"), short("addon"))
        let old = peers.updateValue(p, forKey: pid); old?.leave()
        return p
    }

    private final class Peer: InlaidEar {
        private unowned let link: BlenderLink; private let line: Inlaid
        let process: Int32, app: String, addon: String
        /// 모드를 알렸다. 그 전에는 이어지지 않은 것으로 본다.
        private(set) var ready = false
        private(set) var mode: String?, keys: [String: String?]?
        private final class Call { let done: (Done) -> Void; var started = false; init(_ done: @escaping (Done) -> Void) { self.done = done } }
        private struct Seen: Equatable { let on: Bool, ahead: Bool, frame: Frame? }
        private var calls: [Int64: Call] = [:], said: Seen?

        init(_ link: BlenderLink, _ line: Inlaid, _ process: Int32, _ app: String, _ addon: String) { self.link = link; self.line = line; self.process = process; self.app = app; self.addon = addon }

        /// 앞에 있는가, 앞에 있는 창은 어디에 있는가. 달라졌을 때만 알린다.
        func watch() {
            let front = link.connected ? link.ahead.flatMap { $0.process == process ? $0 : nil } : nil
            let now = Seen(on: link.connected, ahead: front != nil, frame: front?.frame())
            guard now != said else { return }
            said = now
            line.send(.whole(["t": "watch", "on": now.on, "ahead": now.ahead, "frame": now.frame.map { [$0.x, $0.width, $0.height] }, "child": now.frame?.child, "nth": now.frame.flatMap { f in f.nth.map { [$0, f.same] } }]))
        }

        func run(_ action: String, _ done: @escaping (Done) -> Void) {
            watch()                                                                      // 창을 방금 옮겼을 수도 있다.
            link.ids += 1; let id = link.ids, pace = link.pace; calls[id] = Call(done)
            line.send(.object(["t": "run", "id": id, "action": action, "by": Int64(Date().timeIntervalSince1970 * 1000) + pace.late]))
            link.ears?.after(pace.late + pace.transit) { [weak self] in if let self, calls[id]?.started == false { end(id, Done("cancelled", code: "app_busy")) } }
            link.ears?.after(pace.long) { [weak self] in self?.end(id, Done("sent")) }
        }
        private func end(_ id: Int64, _ r: Done) { calls.removeValue(forKey: id)?.done(r) }

        func hear(_ m: Json) {
            let id = m["id"]?.int
            switch m["t"]?.text {
            case "state":
                let now = m["mode"]?.text; if ready, now == mode { break }
                ready = true; mode = now; link.lost[process] = nil; link.show(); link.ears?.linked()
            case "start": if let id { calls[id]?.started = true }
            case "result": if let id { end(id, Peer.said(m["why"]?.text)) }
            case "keys":
                guard let all = m["keys"]?.map else { break }
                var next: [String: String?] = [:]
                for name in Packs.all[link.pack]!.actions.keys { if let v = all[name] { next.updateValue(v.text, forKey: "\(link.pack).\(name)") } }
                keys = next; link.learn(self)
            case "job":
                guard let id, let state = m["state"]?.text, ["running", "done", "cancelled", "failed"].contains(state) else { break }
                func count(_ name: String) -> Int? { m[name]?.int.flatMap { (0...10_000_000).contains($0) ? Int($0) : nil } }
                let took = m["elapsed"]?.int.flatMap { $0 >= 0 ? $0 : nil }, age = min(max(m["age"]?.int ?? 0, 0), 2 * link.pace.board.keep)
                link.board.put(process, Job(id: "blender:\(process):\(id)", app: BlenderLink.name, kind: "render", state: state, done: count("done"), total: count("total"), unit: "frame", elapsedMs: took, ageMs: 0), age: age)
            default: break
            }
        }
        private static func said(_ why: String?) -> Done {
            switch why {
            case nil: Done("done")
            case "key": Done("key")
            case "expired": Done("cancelled", code: "app_busy")
            case let w?: unstarted.contains(w) ? Done("cancelled", code: w) : Done("failed", code: "app_refused")
            }
        }

        func closed() { if link.peers[process] === self { link.peers[process] = nil; link.left(self) }; leave() }
        /// 하던 부탁을 끝낸다. 실행됐는지는 알 수 없다.
        func leave() { line.close(); for id in calls.keys.sorted() { end(id, Done("failed", code: "link_lost")) } }
    }

    private func left(_ p: Peer) {
        guard p.ready, let ears else { return }
        let process = p.process; lost[process] = Uptime.now() + pace.grace
        ears.after(pace.grace) { [weak self] in if let self { if let until = lost[process], Uptime.now() >= until { lost[process] = nil }; ears.linked() } }
        if peers.isEmpty { wait() }
        show(); ears.linked()
        board.lost(process) { [weak self] in self?.peers[process] != nil }
    }

    // ── 묻고 부탁하는 쪽 ──

    package func of(_ process: Int32) -> (state: String, mode: String?) {
        if let p = peers[process], p.ready { return ("on", p.mode) }
        return lost[process].map { Uptime.now() < $0 } == true ? ("lost", nil) : ("none", nil)
    }
    package func run(_ process: Int32, _ action: String, _ done: @escaping (Done) -> Void) {
        guard let p = peers[process], p.ready else { return done(Done("failed", code: "link_lost")) }
        p.run(String(action.dropFirst(pack.count + 1)), done)
    }
    package func watch(_ connected: Bool, _ ahead: Ahead?) {
        guard !peers.isEmpty else { return }
        let moved = self.ahead?.key != ahead?.key
        self.connected = connected; self.ahead = ahead
        for p in peers.values { p.watch() }
        if moved, let ahead, let front = peers[ahead.process] { learn(front) }
    }
    /// 판이 다른 Blender가 함께 켜져 있으면 키 설정도 다를 수 있다. 앞에 있는 것을 따른다.
    private func learn(_ p: Peer) {
        guard let next = p.keys else { return }
        if peers.count > 1, let a = ahead, a.process != p.process, peers[a.process] != nil { return }
        if next != keys { keys = next; ears?.keys() }
    }
}
