import DeckCore
import DeckHost
import Foundation

/// 흉내 낸 화면과 메뉴 막대. 부탁받은 것을 적어 둔다. 화면 줄이 아닌 곳에서 부르면 시험이 멈춘다.
final class FakeShell: Shell {
    /// 창 하나. 받은 구획을 진짜 화면처럼 모아 둔다.
    final class Page: View {
        let small: Bool, ears: ViewEars, ui: DispatchQueue
        var at: Box?
        private(set) var theme: Theme, raw: [String] = [], lines: [Ordered<Json>] = [], state = Ordered<Json>(), fronts = 0, fits = 0, shut = false
        fileprivate init(_ ui: DispatchQueue, _ small: Bool, _ at: Box?, _ theme: Theme, _ ears: ViewEars) { self.ui = ui; self.small = small; self.at = at; self.theme = theme; self.ears = ears }
        private func here() { dispatchPrecondition(condition: .onQueue(ui)); precondition(!shut, "닫은 창을 건드렸다") }
        var box: Box? { here(); return at }
        func post(_ text: String) {
            here(); let m = try! Json.parse(text), p = m["patch"]!.map!; precondition(m["m"] == "state")
            raw.append(text); lines.append(p); for (k, v) in p { state[k] = v }
        }
        func wear(_ theme: Theme) { here(); self.theme = theme }
        func front() { here(); fronts += 1 }
        func fit() { here(); precondition(small && !lines.isEmpty, "보일 것이 없는 창을 띄웠다"); fits += 1 }
        func close() { here(); shut = true }
    }
    private let ui: DispatchQueue
    init(_ ui: DispatchQueue) { self.ui = ui }
    private func here() { dispatchPrecondition(condition: .onQueue(ui)) }

    var theme = Theme(dark: false, contrast: false, clear: true, still: false), title = 28.0
    var screens = [Panes.Screen(whole: Box(0, 0, 1728, 1117), visible: Box(0, 38, 1728, 1010))]
    private(set) var pages: [Page] = [], bars: [Bar?] = [], said: [String] = [], told: [String] = [], grants: [String] = [], quits = 0
    private(set) var folders: [(title: String, done: (String?) -> Void)] = [], saves: [(name: String, text: String, done: (Bool) -> Void)] = []
    /// 아직 없는 허용. stubborn이면 저절로 켜기를 바꾸지 못한다.
    var lacks: [Lack] = [], stubborn = false
    /// 지금 모자란 허용을 정한다.
    func lack(_ g: Grant = .all, picks: Bool = false, reads: Bool = true, asked: Bool = false) { lacks = Lack.all(g, macOS: 14, picks: picks, reads: reads, asked: asked) }
    var autostart = false { didSet { here(); if stubborn { autostart = oldValue } } }
    /// 열려 있는 창
    var main: Page? { pages.last { !$0.small && !$0.shut } }
    var small: Page? { pages.last { $0.small && !$0.shut } }

    private func add(_ p: Page) -> Page { here(); precondition(!pages.contains { $0.small == p.small && !$0.shut }, "같은 창이 둘이다"); pages.append(p); return p }
    func open(_ at: Box, _ theme: Theme, _ ears: ViewEars) -> View { add(Page(ui, false, at, theme, ears)) }
    func small(_ theme: Theme, _ ears: ViewEars) -> View { add(Page(ui, true, nil, theme, ears)) }
    func bar(_ bar: Bar?) { here(); bars.append(bar) }
    func say(_ text: String) { here(); said.append(text) }
    func tell(_ text: String, close: String) { here(); told.append(text + " [" + close + "]") }
    func folder(_ title: String, _ done: @escaping (String?) -> Void) { here(); folders.append((title, done)) }
    func save(_ name: String, _ text: String, _ done: @escaping (Bool) -> Void) { here(); saves.append((name, text, done)) }
    func lacking() -> [Lack] { here(); return lacks }
    func grant(_ id: String, apps: [String]) { here(); grants.append(([id] + apps.sorted()).joined(separator: " ")) }
    func quit() { here(); quits += 1 }
}

/// 흉내 낸 맥에 이어진 프로그램과 그 창들
final class Office {
    let room: Room, ui = DispatchQueue(label: "화면"), shell: FakeShell, center: Center
    init(_ room: Room, patience: Int = 15_000) {
        self.room = room; room.setup.change { $0.lang = "ko" }
        let ui = ui, shell = FakeShell(ui); self.shell = shell; center = ui.sync { Center(ui, shell, room.body, patience: patience) }
    }
    static func with<T>(ports: @escaping (Int) -> Bool? = { _ in true }, patience: Int = 15_000, _ world: (inout FakeMac.World) -> Void = { _ in }, _ work: (Office) throws -> T) throws -> T { let o = Office(try Room(ports: ports, world), patience: patience); defer { o.end() }; return try work(o) }
    func end() { on { center.end() }; room.ended(); room.end() }

    func on<T>(_ w: () throws -> T) rethrows -> T { try ui.sync(execute: w) }
    /// 판단하는 줄에서 창까지 가는 길에 밀린 것이 없을 때까지 기다린다. 창에는 30 ms마다 모아 보낸다.
    func settle() { for _ in 0..<2 { room.on {}; Thread.sleep(forTimeInterval: 0.05 * Double(RuntimeTrials.crowd)); room.on {}; on {} } }
    /// 곧 맞아야 한다. 붐비는 컴퓨터에서는 밀린 일이 창까지 가는 데 더 걸리므로 맞을 때까지 거듭 본다. 정한 시간이 지나도 틀리면 마지막에 틀린 것을 알린다.
    func soon(_ ms: Int = 1000, _ check: () throws -> Void) throws {
        let end = Uptime.now() + Int64(ms * RuntimeTrials.crowd)
        while true { do { return try check() } catch { if Uptime.now() > end { throw error }; Thread.sleep(forTimeInterval: 0.02) } }
    }
    func until(_ what: @autoclosure () -> String, _ ms: Int = 3000, _ ok: () -> Bool) throws { try RuntimeTrials.until(what(), ms) { on(ok) } }
    func say(_ p: FakeShell.Page, _ m: Json) { on { p.ears.heard(m.line) } }
    /// 화면이 준비됐다고 하고 첫 상태를 받는다.
    @discardableResult func ready(_ p: FakeShell.Page) throws -> FakeShell.Page { say(p, ["t": "ready"]); try until("첫 상태") { !p.lines.isEmpty }; return p }
    func open(_ at: String? = nil) throws -> FakeShell.Page { try ready(on { center.open(at); return shell.main! }) }
    /// 뜰 작은 창
    func small() throws -> FakeShell.Page { try until("작은 창") { shell.small != nil }; return on { shell.small! } }
    func see(_ p: FakeShell.Page, _ part: String) -> Json { on { p.state[part] ?? .null } }
}

/// 메뉴 막대와 창(Center)
enum CenterTrials {
    private static func rest(_ ms: Int) { Thread.sleep(forTimeInterval: Double(ms) / 1000) }
    private static func word(_ id: String) -> String { App.say(id).ko }
    /// 화면의 계약(contract/host-ui.ts)에 적힌 칸의 이름
    private static func fields(_ kind: String, required: Bool = false) throws -> Set<String> {
        let all = try String(contentsOf: Contract.folder.appendingPathComponent("host-ui.ts"), encoding: .utf8).replacingOccurrences(of: "\r\n", with: "\n")
        guard let from = all.range(of: "export interface \(kind) {\n"), let to = all.range(of: "\n}", range: from.upperBound..<all.endIndex) else { throw Failed("계약에 없는 형식 \(kind)") }
        return Set(all[from.upperBound..<to.lowerBound].split(separator: "\n").compactMap { l in
            guard l.hasPrefix("  "), let c = l.dropFirst(2).first, c.isLetter, let end = l.firstIndex(of: ":") else { return nil }
            let name = String(l[l.index(l.startIndex, offsetBy: 2)..<end])
            if required && name.hasSuffix("?") { return nil }
            return name.replacingOccurrences(of: "?", with: "")
        })
    }
    private static func keys(_ j: Json?) -> Set<String> { Set(j?.map?.keys ?? []) }

    // ── 창을 열고 닫기 ──

    static func opens() throws -> String? {
        try Office.with { o in
            let r = o.room, shell = o.shell; try equal(Bar(.idle, App.name + " · " + word("tipNone")), o.on { shell.bars.last! }!, "처음의 메뉴 막대"); o.settle(); try expect(o.on { shell.pages.isEmpty && shell.said.isEmpty }, "부탁하지 않은 창이나 알림")
            // 화면이 준비됐다고 할 때까지 아무것도 보내지 않고, 준비되면 계약의 모든 구획을 한 번에 준다.
            let p = o.on { () -> FakeShell.Page in o.center.open(); return shell.main! }; try equal(Box(374, 179, 980, 728), o.on { p.at }!, "처음 여는 자리"); r.setup.change { $0.name = "준비 전" }; r.runner.post { $0.pause(true) }; o.settle(); try expect(o.on { p.lines.isEmpty }, "준비되기 전에 보냈다"); r.runner.post { $0.pause(false) }; o.settle()
            try o.ready(p); let s = o.on { p.state }; try equal(1, o.on { p.lines.count }, "첫 상태의 횟수"); try equal(try fields("HostState"), Set(s.keys), "구획")
            for (part, kind) in [("meta", "HostMeta"), ("status", "HostStatus"), ("pairing", "HostPairing"), ("monitor", "MonitorSettings"), ("settings", "HostSettings")] { try equal(try fields(kind), keys(s[part]), part) }
            try equal(try fields("AppLink"), keys(s["links"]?.list?.first), "연동")
            let requiredApp = try fields("HostApp", required: true), allowedApp = try fields("HostApp")
            try expect(s["apps"]?.list?.isEmpty == false, "앱 목록이 비었다")
            for app in s["apps"]?.list ?? [] {
                let actual = keys(app)
                try expect(requiredApp.isSubset(of: actual), "앱의 필수 칸이 빠졌다")
                try expect(actual.isSubset(of: allowedApp), "앱에 계약에 없는 칸이 있다")
                if let conflicts = app["conflicts"] {
                    guard let items = conflicts.list else { throw Failed("충돌 목록이 배열이 아니다") }
                    for item in items {
                        try equal(["label", "chord"], keys(item), "충돌의 칸")
                        try equal(["ko", "en"], keys(item["label"]), "충돌 이름의 칸")
                        try expect(item["chord"]?.text != nil && item["label"]?["ko"]?.text != nil && item["label"]?["en"]?.text != nil, "충돌의 글")
                    }
                }
            }
            try same(.object(["product": App.name, "version": App.version, "os": "macos", "window": "main", "view": "overview", "lang": "ko", "skin": "silver", "synced": false, "dark": false, "contrast": false, "material": true, "motion": "full"]), s["meta"], "창"); try same(.whole(["autostart": false, "lang": "ko", "skin": "tablet", "appearance": "system", "showInTray": true, "workFolder": nil, "firewall": nil]), s["settings"], "설정"); try equal("준비 전", s["status"]?.str("computer"), "이름"); try equal([], s["permissions"]?.list, "허용")
            // 그 뒤에는 달라진 구획만 간다.
            o.say(p, ["t": "computer.rename", "name": " 작업실\n 맥 "]); try o.until("새 이름") { p.state["status"]?["computer"] == "작업실 맥" }; o.settle(); let more = o.on { Set(p.lines.dropFirst().flatMap(\.keys)) }; try expect(more.isSubset(of: ["meta", "status"]), "달라지지 않은 구획까지 보냈다: \(more)")
            let still = o.on { p.lines.count }; r.runner.changed(); o.on { o.center.returned() }; o.settle(); try equal(still, o.on { p.lines.count }, "달라진 것이 없는데 보냈다")
            // 화면이 다시 준비됐다고 하면 모든 구획을 새로 준다. 그 전에는 조각을 보내지 않는다.
            let gate = DispatchSemaphore(value: 0), held = DispatchSemaphore(value: 0); r.runner.loop.post { held.signal(); gate.wait() }; held.wait(); o.say(p, ["t": "ready"]); r.setup.change { $0.metrics = false }; rest(20); o.on {}; try equal(still, o.on { p.lines.count }, "첫 상태보다 먼저 조각을 보냈다"); gate.signal(); try o.until("다시 준 상태") { p.lines.count > still }
            let again = o.on { p.lines[still] }
            try equal(try fields("HostState"), Set(again.keys), "다시 준 상태의 모든 구획")
            try equal(false, o.see(p, "monitor").flag("metrics"), "다시 준 상태의 공유 해제")
            try equal([], again["agents"]?.list, "공유 해제한 사용량")
            // 다시 열면 앞으로 가져오고, 보여 줄 화면이 있으면 그리로 간다.
            o.on { o.center.open() }; try equal([1, 1], o.on { [shell.pages.count, p.fronts] }, "이미 열린 창"); o.on { o.center.open("settings") }; try equal("settings", o.see(p, "meta").str("view"), "보여 줄 화면"); try equal(2, o.on { p.fronts }, "보여 줄 화면이 있을 때"); o.say(p, ["t": "view", "view": "apps"]); o.say(p, ["t": "view", "view": "없는 화면"]); try equal("apps", o.see(p, "meta").str("view"), "사용자가 고른 화면")
            // 닫으면 자리를 기억하고, 닫은 창의 말은 듣지 않는다.
            try RuntimeTrials.until("창이 열린 동안의 연동") { r.on { r.link.watching } }; o.on { p.at = Box(300, 120, 1000, 728); p.ears.shut() }; try expect(o.on { p.shut && shell.main == nil }, "닫은 창"); try equal([300, 120, 1000, 700], r.setup.now.place, "창의 자리"); try RuntimeTrials.until("창이 닫힌 뒤의 연동") { r.on { !r.link.watching } }
            o.say(p, ["t": "ready"]); o.say(p, ["t": "computer.rename", "name": "유령"]); o.on { p.ears.shut(); p.ears.fell() }; o.settle(); try equal([1, 1], o.on { [shell.pages.count, shell.pages.filter(\.shut).count] }, "닫은 창이 한 말"); try equal("작업실 맥", r.setup.now.name, "닫은 창이 한 말")
            let q = try o.open(); try equal(Box(300, 120, 1000, 728), o.on { q.at }!, "다시 여는 자리"); try equal("apps", o.see(q, "meta").str("view"), "보던 화면"); o.on { q.at = nil; q.ears.shut() }; try equal([300, 120, 1000, 700], r.setup.now.place, "최소화한 채로 닫은 창")
            // 첫 상태를 기다리는 동안 닫았다. 닫은 창에는 아무것도 보내지 않는다.
            let z = o.on { () -> FakeShell.Page in o.center.open(); return shell.main! }; r.runner.loop.post { held.signal(); gate.wait() }; held.wait(); o.say(z, ["t": "ready"]); o.on { z.ears.shut() }; gate.signal(); o.settle(); try expect(o.on { z.lines.isEmpty && z.shut }, "닫은 창에 보냈다"); return nil
        }
    }

    // ── 등록 ──

    /// 같은 네트워크에서 찾아온 태블릿. QR 없이 등록을 청하고, 사람이 여섯 자리를 비교할 때까지 스스로 간다.
    private final class Guest: Socket {
        private let room: Room, name: String, key = Signer(), lock = NSLock(); private var said: [Json] = [], ear: Ear?, over = false
        init(_ room: Room, _ name: String) { self.room = room; self.name = name; room.on { ear = room.runner.connect(self) } }
        /// 비교할 때까지 기다린다.
        static func ready(_ room: Room, _ name: String) throws -> Guest { let g = Guest(room, name); try g.hear("pair.reveal"); return g }
        func send(_ text: String) {
            let m = try! Json.parse(text); lock.lock(); said.append(m); lock.unlock()
            switch m.str("t") {
            case "challenge": say(.object(["t": "pair", "v": [1, 0] as Json, "tablet": name, "name": "거실 태블릿", "app": "1.0.0", "key": key.publicKey, "proof": key.sign("deck.1 pair", room.setup.now.id, name, m.str("nonce"), "spki", "")]))
            case "pair.commit": say(["t": "pair.nonce", "nonce": "guest-nonce-0123456789"])
            default: break
            }
        }
        func close() { lock.lock(); over = true; lock.unlock() }
        var closed: Bool { lock.lock(); defer { lock.unlock() }; return over }
        func say(_ m: Json) { room.runner.loop.post { [self] in ear?.text(m.line) } }
        @discardableResult func hear(_ kind: String) throws -> Json { nonisolated(unsafe) var got: Json?; try RuntimeTrials.until("\(kind)") { lock.lock(); defer { lock.unlock() }; got = said.last { $0.str("t") == kind }; return got != nil }; return got! }
    }

    static func pairs() throws -> String? {
        try Office.with { o in
            let r = o.room, shell = o.shell; o.on { o.center.chose("pair") }; let p = try o.ready(o.on { shell.main! }); func step(_ p: FakeShell.Page) -> String { o.see(p, "pairing").str("step") }
            try equal("tablets", o.see(p, "meta").str("view"), "등록 화면"); try o.until("QR") { p.state["pairing"]?["step"] == "open" }
            // 등록 주소는 화면에 가지 않는다. 그려 놓은 칸만 간다.
            nonisolated(unsafe) var link = ""; let got = DispatchSemaphore(value: 0); r.runner.whole { link = $0["pairing"]!.str("link"); got.signal() }; got.wait(); let want = Qr.encode(link)!, qr = o.see(p, "pairing")["qr"]!
            try equal([want.size, want.cells.count], [qr.num("size"), want.size * want.size], "QR의 크기"); try equal(want.cells, qr.str("cells"), "QR의 칸"); try expect(link.hasPrefix("deck://pair?") && !o.on { p.raw.contains { $0.contains("deck:") || $0.contains("spki") } }, "등록 주소가 화면에 갔다")
            o.on { o.center.chose("pair") }; o.settle(); try equal(qr, o.see(p, "pairing")["qr"], "메뉴에서 다시 골랐을 때의 QR")
            // 태블릿이 읽고 있던 QR은 단추를 다시 눌러도 그대로다. 닫았다 열어야 새것이다.
            o.say(p, ["t": "pair.open"]); o.settle(); try equal(qr, o.see(p, "pairing")["qr"], "창에서 다시 눌렀을 때의 QR"); o.say(p, ["t": "pair.close"]); o.say(p, ["t": "pair.open"]); try o.until("새 QR") { p.state["pairing"]?["qr"] != qr && p.state["pairing"]?["step"] == "open" }; r.runner.whole { link = $0["pairing"]!.str("link"); got.signal() }; got.wait(); try equal(Qr.encode(link)!.cells, o.see(p, "pairing")["qr"]?.str("cells"), "새 QR의 칸")
            // 큰 창이 열려 있으면 거기서 비교한다. 닫으면 작은 창이 이어받고, 다시 열면 돌려준다.
            let g = try Guest.ready(r, "guest-0001"); try o.until("비교") { p.state["pairing"]?["step"] == "compare" }; o.settle(); try expect(o.on { shell.small == nil }, "큰 창이 있는데 작은 창을 띄웠다"); let code = o.see(p, "pairing").str("code"); try expect(code.count == 6 && code.allSatisfy(\.isNumber), "숫자 \(code)"); try equal(.null, o.see(p, "pairing")["qr"], "비교할 때의 QR"); o.on { o.center.chose("pair") }; o.settle(); try equal(code, o.see(p, "pairing").str("code"), "메뉴에서 다시 골랐을 때의 비교")
            o.on { p.ears.shut() }; let s = try o.small(); try equal(0, o.on { s.fits }, "내용이 없는 창을 띄웠다"); try o.ready(s); try equal(["compare", code, "거실 태블릿", "overlay"], [step(s), o.see(s, "pairing").str("code"), o.see(s, "pairing").str("tablet"), o.see(s, "meta").str("window")], "작은 창"); try expect(o.on { s.fits > 0 } && !g.closed, "작은 창이 뜨지 않았거나 등록이 끊겼다")
            let q = try o.open(); try o.until("작은 창 거두기") { s.shut }; try equal("compare", step(q), "돌려받은 비교"); o.on { q.ears.shut() }; let t = try o.ready(o.small())
            // 같다고 하면 태블릿을 기다리고, 끝났다는 것까지 작은 창이 보여 준다.
            o.say(t, ["t": "pair.match", "same": true]); try o.until("같다고 한 뒤") { t.state["pairing"]?["matched"] == true }; g.say(["t": "pair.accept"]); try g.hear("paired"); try o.until("끝") { t.state["pairing"]?["step"] == "done" }; o.settle(); try expect(o.on { !t.shut }, "끝났다는 것을 보이기 전에 닫았다"); try equal(["거실 태블릿"], r.host { $0.saved.tablets.map(\.name) }, "등록한 태블릿")
            o.say(t, ["t": "close"]); o.settle(); try expect(o.on { t.shut && shell.small == nil }, "닫은 창이 다시 떴다"); let w = try o.open(); try equal("closed", step(w), "작은 창에서 닫은 결과"); o.on { w.ears.shut() }
            // 답하지 않고 닫으면 거절이다.
            r.runner.post { _ = $0.openPairing() }; let bad = try Guest.ready(r, "guest-0002"), u = try o.ready(o.small()); o.on { u.ears.shut() }; try RuntimeTrials.until("거절") { bad.closed }; o.settle(); try expect(o.on { shell.small == nil && shell.main == nil }, "거절한 창이 다시 떴다"); try equal(1, r.host { $0.saved.tablets.count }, "거절한 태블릿")
            // 비교하지 않는 등록은 창을 띄우지 않는다. 큰 창을 닫으면 등록도 그만둔다.
            let v = try o.open(); o.say(v, ["t": "pair.open"]); try o.until("QR") { v.state["pairing"]?["step"] == "open" }; o.on { v.ears.shut() }; try RuntimeTrials.until("등록 그만두기") { r.host { !$0.pairingOpen } }; o.settle(); try expect(o.on { shell.small == nil }, "QR만 보던 창"); return nil
        }
    }

    // ── 지금 답해야 하는 일 ──

    private static let shift: UInt16 = 0xE1
    private static let hub = Ports.Fact(at: 0x0110_0000, vendor: 0x1111, product: 0x0001, kind: 9, name: "Hub", parts: [.init(9, 0, 0)])

    static func asks() throws -> String? {
        try Office.with { o in
            let r = o.room, shell = o.shell, mac = r.mac, pad = try Pad(r); func asked() -> Int { o.on { shell.pages.count } }
            func deny(_ from: Int) throws { try pad.hear("거절", from: from) { $0.str("t") == "lease.refused" } }
            // 직접 고르기. 작은 창에서 묻고, 답하면 스스로 닫힌다.
            try pad.take(basis: "manual"); var s = try o.small(); try equal(0, o.on { s.fits }, "내용이 없는 창을 띄웠다"); try o.ready(s); try equal(["Shift", "시험 태블릿"], [o.see(s, "confirm").str("key"), o.see(s, "confirm").str("tablet")], "묻는 것"); try expect(o.on { s.fits > 0 }, "창을 띄우지 않았다"); try expect(o.see(s, "confirm").num("expiresInMs") > 15_000, "남은 시간")
            mac.ears.key(shift, false, nil); mac.ears.key(shift, true, nil); try RuntimeTrials.until("확인") { pad.holds }; try o.until("답한 뒤에 닫기") { s.shut }; try equal(Bar(.control, App.name + " · " + word("tipHere")), o.on { shell.bars.last! }!, "제어 중의 메뉴 막대")
            // 닫으면 거절이다. 거절이 전해지기 전에 다른 소식이 와도 다시 묻지 않는다.
            pad.say(["t": "lease.release", "epoch": 2]); rest(20); try pad.take(basis: "manual"); s = try o.ready(o.small()); var n = pad.count; var count = asked()
            let gate = DispatchSemaphore(value: 0), held = DispatchSemaphore(value: 0); r.runner.loop.post { held.signal(); gate.wait() }; held.wait(); let show = r.runner.show!; o.on { s.ears.shut() }; show(["log": .list([])]); o.on {}; try equal(count, asked(), "거절했는데 다시 물었다"); gate.signal(); try deny(n); o.settle(); try equal(count, asked(), "거절한 뒤에 다시 물었다")
            // 큰 창이 열려 있어도 작은 창에서 묻고, 화면의 단추로도 거절한다. 큰 창은 그대로다.
            let p = try o.open(); try pad.take(basis: "manual"); s = try o.ready(o.small()); n = pad.count; o.say(s, ["t": "confirm.deny"]); try deny(n); try o.until("거절한 창") { s.shut }; try expect(o.on { !p.shut }, "큰 창까지 닫았다")
            // 큰 창에서 숫자를 비교하는 동안 작은 창의 물음을 거절해도 비교는 그대로다.
            r.runner.post { _ = $0.openPairing() }; let g = try Guest.ready(r, "guest-0003"); try o.until("비교") { p.state["pairing"]?["step"] == "compare" }; try pad.take(basis: "manual"); s = try o.ready(o.small()); n = pad.count; o.on { s.ears.shut() }; try deny(n); o.settle(); try expect(!g.closed && o.see(p, "pairing").str("step") == "compare", "보고 있던 비교까지 거절했다"); o.on { p.ears.shut() }; s = try o.small(); o.on { s.ears.shut() }; try RuntimeTrials.until("거절") { g.closed }
            // 단축키 기록. 태블릿이 그만두면 스스로 닫히고, 창을 닫으면 태블릿에 그만뒀다고 한다.
            func record(_ req: Int) { pad.say(["t": "record", "req": .int(Int64(req)), "label": "내 단축키", "ref": .null]) }
            record(1); s = try o.ready(o.small()); try equal(["waiting", "내 단축키"], [o.see(s, "recorder").str("state"), o.see(s, "recorder").str("label")], "기록"); let fits = o.on { s.fits }
            try RuntimeTrials.until("기록 시작") { mac.recorder != nil }; _ = mac.recorder!.feed(.flags(55, 0x100108)); _ = mac.recorder!.feed(.down(40)); _ = mac.recorder!.feed(.up(40)); _ = mac.recorder!.feed(.flags(55, 0x100)); try o.until("누른 조합") { s.state["recorder"]?["state"] == "captured" }; try expect(o.on { s.fits > fits }, "달라진 내용에 크기를 맞추지 않았다"); pad.say(["t": "record.cancel", "req": 1]); try o.until("그만둔 기록") { s.shut }
            record(2); s = try o.ready(o.small()); n = pad.count; count = asked(); o.on { s.ears.shut() }; try equal("denied", pad.hear("그만둔 기록", from: n) { $0.str("t") == "record.state" }.str("state"), "창을 닫은 기록"); o.settle(); try equal(count, asked(), "그만둔 기록을 다시 물었다"); return nil
        }
    }

    // ── 화면이 죽을 때 ──

    static func falls() throws -> String? {
        try Office.with { o in
            let shell = o.shell, at = Box(200, 100, 900, 728); var p = try o.open(); o.on { p.at = at }
            for i in 1...3 { let old = p; o.on { old.ears.fell() }; p = try o.ready(o.on { shell.main! }); try expect(p !== old && o.on { old.shut && p.at == at }, "\(i)번째로 다시 띄운 창") }
            // 되풀이되면 그만두고 까닭을 말한다. 사용자가 다시 열면 연다.
            o.on { p.ears.fell() }; try expect(o.on { p.shut && shell.main == nil }, "되풀이되는데 또 띄웠다"); try equal([word("viewFailed") + " [닫기]"], o.on { shell.told }, "까닭"); try RuntimeTrials.until("닫힌 창") { o.room.on { !o.room.link.watching } }; _ = try o.open()
        }
        return try Office.with { o in
            let shell = o.shell, pad = try Pad(o.room); try pad.take(basis: "manual")
            for _ in 1...3 { let s = try o.ready(o.small()); o.on { s.ears.fell() }; try expect(o.on { s.shut && shell.small != nil }, "묻던 창을 다시 띄우지 않았다") }
            let last = try o.small(); o.on { last.ears.fell() }; try expect(o.on { shell.small == nil && shell.told.count == 1 }, "되풀이되는데 또 띄웠다"); o.room.setup.change { $0.name = "다른 소식" }; o.room.runner.changed(); o.settle(); try expect(o.on { shell.small == nil }, "띄울 수 없는 창을 또 띄웠다")
            // 창이 없어도 키보드로 확인할 수 있다. 다음에 물을 때는 다시 띄워 본다.
            o.room.mac.ears.key(shift, false, nil); o.room.mac.ears.key(shift, true, nil); try RuntimeTrials.until("창 없이 확인") { pad.holds }; o.settle(); pad.say(["t": "lease.release", "epoch": 2]); rest(20); try pad.take(basis: "manual"); _ = try o.ready(o.small()); return nil
        }
    }

    /// 화면이 준비됐다고 하지 않으면 죽은 것과 같다. 말을 한 화면은 오래 두어도 건드리지 않는다.
    static func mute() throws -> String? {
        try Office.with(patience: 500) { o in
            let shell = o.shell; o.on { o.center.open() }; let first = o.on { shell.main! }; try o.until("말이 없는 창을 다시 띄운다") { first.shut && shell.main != nil }
            let p = try o.ready(o.on { shell.main! }); rest(700); try equal([2, 1], o.on { [shell.pages.count, shell.pages.filter(\.shut).count] }, "말을 한 창"); o.on { p.ears.shut() }
            // 닫은 창을 뒤늦게 살피지 않는다. 되풀이되면 그만두고 까닭을 말한다.
            o.on { o.center.open(); shell.main!.ears.shut() }; rest(700); try equal([3, 3], o.on { [shell.pages.count, shell.pages.filter(\.shut).count] }, "준비되기 전에 닫은 창"); try expect(o.on { shell.told.isEmpty }, "닫은 창을 두고 알렸다")
            o.on { o.center.open() }; try o.until("되풀이된다") { shell.main == nil && !shell.told.isEmpty }; rest(700); try equal([6, 6, 1], o.on { [shell.pages.count, shell.pages.filter(\.shut).count, shell.told.count] }, "그만둔 뒤"); return nil
        }
    }

    // ── 사용자의 뜻 ──

    static func acts() throws -> String? {
        try Office.with { o in
            let r = o.room, shell = o.shell, pad = try Pad(r), p = try o.open(); func say(_ m: Json) { o.say(p, m) }; func set() -> Settings { r.setup.now }
            // 이름. 이어진 태블릿이 다시 인사하고, 같은 네트워크에도 새 이름으로 알린다.
            _ = r.mac.took(); say(["t": "computer.rename", "name": " "]); say(["t": "computer.rename", "name": "시험 맥"]); say(["t": "computer.rename"]); o.settle(); try expect(!r.mac.took().contains("놓아줌"), "바뀌지 않은 이름에 끊었다"); say(["t": "computer.rename", "name": "거실 맥"]); try RuntimeTrials.until("다시 인사") { r.mac.took().contains("놓아줌") }; try RuntimeTrials.until("새 이름") { r.on { r.way.signs.last??.name } == "거실 맥" }; try pad.greet()
            // 말, 메뉴 막대, 저절로 켜기
            say(["t": "setting", "key": "lang", "value": "en"]); try o.until("영어") { p.state["meta"]?["lang"] == "en" && p.state["settings"]?["lang"] == "en" }; try o.until("영어 메뉴 막대") { ["tipHere", "tipElsewhere"].contains { App.name + " · " + App.say($0).en == shell.bars.last!?.tip } }; for odd in ["invalid-test", 3, .null] as [Json] { say(["t": "setting", "key": "lang", "value": odd]) }; try equal("en", set().lang, "모르는 말"); say(["t": "setting", "key": "lang", "value": "ko"])
            say(["t": "setting", "key": "showInTray", "value": false]); try o.until("감춘 아이콘") { shell.bars.last! == nil }; say(["t": "setting", "key": "showInTray", "value": true]); try o.until("보인 아이콘") { shell.bars.last! != nil }
            say(["t": "setting", "key": "skin", "value": "space"])
            try o.until("스페이스 글라스") { p.state["meta"]?["skin"] == "space" && p.state["meta"]?["dark"] == true }
            say(["t": "setting", "key": "skin", "value": "aurora"])
            try o.until("오로라 글라스") { p.state["meta"]?["skin"] == "aurora" && p.state["meta"]?["dark"] == false }
            say(["t": "setting", "key": "skin", "value": "tablet"])
            try o.until("태블릿 설정으로 복귀") { p.state["settings"]?["skin"] == "tablet" }
            say(["t": "setting", "key": "autostart", "value": true]); try equal([true, true], [o.on { shell.autostart }, o.see(p, "settings").flag("autostart")], "저절로 켜기"); o.on { shell.stubborn = true }; let n = o.on { p.lines.filter { $0["settings"] != nil }.count }; say(["t": "setting", "key": "autostart", "value": false]); try equal([true, true], [o.on { p.lines.filter { $0["settings"] != nil }.count == n + 1 }, o.see(p, "settings").flag("autostart")], "바꾸지 못했으면 화면의 스위치도 되돌린다")
            // 허용. 없는 것만 보이고, 보이는 것만 묻는다.
            o.on { shell.lack(.none, reads: false, asked: true) }; say(["t": "permission.recheck"]); let need = o.see(p, "permissions").list!; try equal(try fields("Permission"), keys(need.first), "허용의 칸"); try equal(["accessibility missing true", "input restart false"], need.map { "\($0.str("id")) \($0.str("state")) \($0.flag("required"))" }, "없는 허용"); try equal(word("inputWhy"), need[1]["why"]?.str("ko"), "까닭")
            let mine = " com.canva.affinity org.blenderfoundation.blender"; for id in ["input", "firewall", "automation", ""] { say(["t": "permission.open", "id": .text(id)]) }; try equal(["input" + mine], o.on { shell.grants }, "물은 허용")
            o.on { shell.lack(.some, picks: true) }; say(["t": "permission.recheck"]); let some = o.see(p, "permissions").list!; try equal(["accessibility missing false"], some.map { "\($0.str("id")) \($0.str("state")) \($0.flag("required"))" }, "일부만 허용"); try equal([word("overrideTitle"), word("overrideSome")], [some[0]["title"]?.str("ko"), some[0]["why"]?.str("ko")], "일부만 허용"); say(["t": "permission.open", "id": "accessibility"]); try equal("accessibility" + mine, o.on { shell.grants.last }, "앱을 더 고르기"); o.on { shell.lacks = []; o.center.returned() }; try equal([], o.see(p, "permissions").list, "허용한 뒤")
            r.mac.turn { $0.grant = .none }; o.on { shell.lack(.none) }; r.mac.ears.changed(); try o.until("거둔 허용이 저절로 보인다") { p.state["permissions"]?.list?.count == 1 }; r.mac.turn { $0.grant = .all }; o.on { shell.lacks = [] }; r.mac.ears.changed(); try o.until("돌아온 허용") { p.state["permissions"]?.list?.isEmpty == true }
            // 연동의 단추
            r.on { r.link.card = LinkCard("blender", "Blender", "not_installed", appVersion: "5.3.1", steps: Text("가", "a"), action: "install"); r.link.ears.card() }; try o.until("바뀐 카드") { p.state["links"]?.list?.first?["action"] == "install" }; try same(.whole(["id": "blender", "name": "Blender", "state": "not_installed", "version": nil, "appVersion": "5.3.1", "steps": Json.object(["ko": "가", "en": "a"]), "action": "install"]), o.see(p, "links").list?[0], "카드"); say(["t": "link", "id": "blender", "action": "install"]); try RuntimeTrials.until("설치") { r.on { r.link.calls["install"] == 1 } }
            // 지켜보기. 주소와 폴더의 자리는 화면에 가지 않는다.
            say(["t": "monitor.metrics", "on": false]); try o.until("끈 부하") { p.state["monitor"]?["metrics"] == false }; for odd in ["file:///etc", "http://a:b@nas/", "", "nas local"] { say(["t": "node.add", "kind": "web", "url": .text(odd)]) }; try equal(0, set().nodes.count, "쓸 수 없는 주소"); say(["t": "node.add", "kind": "web", "url": "http://nas.local:5000/비밀"])
            say(["t": "node.add", "kind": "folder"]); say(["t": "folder.choose"]); try equal([word("folderWatch")], o.on { shell.folders.map(\.title) }, "대화상자는 한 번에 하나"); o.on { shell.folders[0].done("/Volumes/NAS/영상/") }; try o.until("지켜보는 곳") { p.state["monitor"]?["nodes"]?.list?.map { $0.str("name") + " " + $0.str("kind") } == ["nas.local web", "영상 folder"] }; try equal(["id", "name", "kind", "state"], keys(o.see(p, "monitor")["nodes"]?.list?.first), "지켜보는 곳의 칸")
            let ids = set().nodes.map(\.id); say(["t": "node.rename", "id": .text(ids[0]), "name": " 나스 "]); say(["t": "node.rename", "id": .text(ids[1]), "name": ""]); say(["t": "node.rename", "id": "없음", "name": "가"]); try equal(["나스", "영상"], set().nodes.map(\.name), "지켜보는 곳의 이름"); say(["t": "node.remove", "id": .text(ids[0])]); say(["t": "node.remove"]); try equal(["영상"], set().nodes.map(\.name), "지운 곳")
            for i in 0..<40 { say(["t": "node.add", "kind": "web", "url": .text("http://10.0.0.\(i)/")]) }; try equal(HostLimits.nodes, set().nodes.count, "지켜보는 곳의 수"); say(["t": "node.add", "kind": "folder"]); try equal(1, o.on { shell.folders.count }, "다 찼는데 폴더를 물었다")
            // 작업 폴더. 고르지 않으면 그대로다.
            say(["t": "folder.choose"]); o.on { shell.folders[1].done("/Users/a/작업") }; try o.until("작업 폴더") { p.state["settings"]?["workFolder"] == "작업" }; say(["t": "folder.choose"]); o.on { shell.folders[2].done(nil) }; try equal("/Users/a/작업", set().folder, "고르지 않은 폴더"); say(["t": "folder.clear"]); try o.until("지운 폴더") { p.state["settings"]?["workFolder"] == .null }
            try expect(!o.on { p.raw.contains { $0.contains("/Users") || $0.contains("/Volumes") || $0.contains("비밀") || $0.contains("5000") } }, "자리나 주소가 화면에 갔다")
            // 기록 내보내기
            say(["t": "log.export", "name": "../기록:1.txt", "text": "가\r\n나\n"]); say(["t": "log.export", "name": "b", "text": "나"]); try equal(["기록1.txt", "가\n나\n"], o.on { shell.saves.flatMap { [$0.name, $0.text] } }, "저장할 것"); o.on { shell.saves[0].done(false) }; try equal([word("logFailed") + " [닫기]"], o.on { shell.told }, "저장하지 못했을 때"); say(["t": "log.export", "name": "a", "text": ""]); say(["t": "log.export", "name": "a", "text": .text(String(repeating: "가", count: HostLimits.log + 1))]); try equal(1, o.on { shell.saves.count }, "비었거나 너무 긴 기록"); say(["t": "log.export", "name": "a", "text": .text(String(repeating: "가", count: HostLimits.log))]); o.on { shell.saves[1].done(true) }; try equal(1, o.on { shell.told.count }, "잘 저장했다")
            // 나머지는 판단하는 줄에 넘긴다. 모르는 말과 망가진 말에는 멈추지 않는다.
            say(["t": "app.state", "ref": "macos:affinity", "state": "excluded"]); try RuntimeTrials.until("넘긴 뜻") { r.host { $0.saved.apps["macos:affinity"] } == "excluded" }; let before = set(); for odd in ["", "[]", "3", "{", "null", #"{"t":3}"#, #"{"t":"없는 말"}"#, #"{"t":"setting"}"#, #"{"t":"node.add"}"#, #"{"t":"log.export","text":3}"#, #"{"t":"app.state"}"#, #"{"t":"notice.close"}"#, #"{"t":"\ud800"}"#] { o.on { p.ears.heard(odd) } }; o.settle(); try equal(before, set(), "망가진 말"); try expect(o.on { !p.shut && shell.quits == 0 }, "망가진 말에 닫혔다")
            say(["t": "quit"]); try equal(1, o.on { shell.quits }, "끝내기"); return nil
        }
    }

    // ── 알림과 메뉴 막대, 모양 ──

    static func tells() throws -> String? {
        // 오류로 끝난 뒤에 다시 켜졌다. 창이 닫혀 있으면 메뉴 막대에서 말하고, 창을 열면 띠로 보인다.
        let old = try Room(); old.setup.change { $0.lang = "ko" }; old.crash(); nonisolated(unsafe) var busy = true; let o = Office(try Room(at: old.folder, ports: { _ in !busy })), shell = o.shell, r = o.room; defer { o.end() }
        try equal([word("restarted")], o.on { Array(shell.said.prefix(1)) }, "다시 켜졌다는 말"); try o.until("막힌 문") { shell.said.last == word("portsBusy") }; var p = try o.open(); try same(.object(["id": "portsBusy", "text": Json.object(["ko": App.say("portsBusy").ko, "en": App.say("portsBusy").en]), "tone": "warn"]), o.see(p, "notice"), "띠")
        r.on { busy = false }; try o.until("풀린 문") { p.state["notice"] == .null }
        // 저장하지 못했다. 창이 열려 있으면 메뉴 막대에서는 말하지 않는다. 문이 풀려도 다른 까닭의 띠는 그대로다.
        let said = o.on { shell.said.count }, stuck = r.folder.appendingPathComponent("settings.json.new"); func jam(_ on: Bool) throws { if on { try FileManager.default.createDirectory(at: stuck, withIntermediateDirectories: true) } else { try FileManager.default.removeItem(at: stuck) } }
        r.on { busy = true; r.way.tries.last!.told(.shut) }; try o.until("다시 막힌 문") { p.state["notice"]?["id"] == "portsBusy" }; try jam(true); r.setup.change { $0.tray = false }; try o.until("저장하지 못했다는 띠") { p.state["notice"]?["id"] == "saveFailed" }; r.on { busy = false }; try RuntimeTrials.until("다시 풀린 문") { !r.body.door.full }; o.settle()
        o.say(p, ["t": "notice.close", "id": "restarted"]); try equal("saveFailed", o.see(p, "notice").str("id"), "다른 띠를 닫았다"); o.say(p, ["t": "notice.close", "id": "saveFailed"]); try equal(.null, o.see(p, "notice"), "닫은 띠"); try equal(said, o.on { shell.said.count }, "창이 열려 있는데 메뉴 막대에서도 말했다")
        // 창이 닫혀 있으면 메뉴 막대에서 한 번만 말한다.
        o.on { p.ears.shut() }; for on in [true, false, true] { r.setup.change { $0.tray = on }; r.body.vault.flush(500); o.settle() }; try equal([word("saveFailed")], o.on { Array(shell.said.dropFirst(said)) }, "저장하지 못했다는 말"); try jam(false); r.setup.change { $0.metrics.toggle() }; p = try o.open()
        // 메뉴 막대의 아이콘과 메뉴
        func items() -> [String] { o.on { o.center.menu.map { $0.map { $0.id + " " + $0.text } ?? "-" } } }; func bar() -> Bar? { o.on { shell.bars.last! } }
        try equal(["open " + word("trayOpen"), "apps " + word("trayApps"), "log " + word("trayLog"), "settings " + word("traySettings"), "-", "pause " + word("pause"), "pair " + word("pair"), "-", "quit " + word("trayQuit")], items(), "메뉴"); let pad = try Pad(r); try o.until("제어 중") { shell.bars.last! == Bar(.control, App.name + " · " + word("tipHere")) }
        o.on { o.center.chose("pause") }; try o.until("멈춤") { shell.bars.last! == Bar(.paused, App.name + " · " + word("tipPaused")) }; try equal("resume " + word("resume"), items()[5], "멈춘 뒤의 메뉴"); o.on { o.center.chose("resume") }; try o.until("다시 받기") { shell.bars.last! != Bar(.paused, App.name + " · " + word("tipPaused")) }; try o.until("자격 없이 이어진 태블릿") { shell.bars.last! == Bar(.idle, App.name + " · " + word("tipElsewhere")) || pad.holds }; _ = bar()
        // 모양
        let n = o.on { p.lines.count }; o.on { o.center.worn() }; try equal(n, o.on { p.lines.count }, "그대로인 모양"); let dark = Theme(dark: true, contrast: true, clear: true, still: true); o.on { shell.theme = dark; o.center.worn() }; try equal(dark, o.on { p.theme }, "창의 모양"); try equal([true, true, false, "reduced"], ["dark", "contrast", "material", "motion"].map { o.see(p, "meta")[$0]! }, "화면에 알린 모양"); try equal([true, false, false], [Theme(dark: false, contrast: false, clear: true, still: false), Theme(dark: false, contrast: false, clear: false, still: false), Theme(dark: false, contrast: true, clear: true, still: false)].map(\.material), "반투명 재질을 까는 때")
        // 끝낸다. 자리를 저장하고 모두 거둔다. 그 뒤에는 움직이지 않는다.
        o.on { p.at = Box(10, 60, 800, 628); o.center.chose("quit") }; try equal(1, o.on { shell.quits }, "끝내기"); o.on { o.center.end() }; try expect(o.on { p.shut && shell.bars.last! == nil } && r.on { r.way.signs.last! == nil } && r.mac.took().last == "끝", "끝낸 뒤에 남은 것"); try equal([10, 60, 800, 600], r.setup.now.place, "창의 자리"); try expect(!FileManager.default.fileExists(atPath: r.folder.appendingPathComponent("running").path), "제대로 끝냈는데 표시가 남았다")
        let pages = o.on { shell.pages.count }; o.on { o.center.open(); o.center.chose("open"); o.center.chose("pair"); o.center.worn(); o.center.returned(); p.ears.heard(#"{"t":"ready"}"#); p.ears.shut(); p.ears.fell(); o.center.end() }; rest(100); try equal(pages, o.on { shell.pages.count }, "끝낸 뒤에 연 창"); return nil
    }

    // ── 자리와 이름 ──

    static func places() throws -> String? {
        let one = Panes.Screen(whole: Box(0, 0, 1728, 1117), visible: Box(0, 38, 1728, 1010)), two = Panes.Screen(whole: Box(1728, -200, 2560, 1440), visible: Box(1728, -162, 2560, 1402)), tiny = Panes.Screen(whole: Box(0, 0, 900, 640), visible: Box(0, 24, 900, 600))
        let cases: [(String, [Int]?, [Panes.Screen], Box)] = [
            ("처음", nil, [one, two], Box(374, 179, 980, 728)), ("보고 있는 화면이 둘째", nil, [two, one], Box(2518, 175, 980, 728)), ("둘째 화면에 둔 창", [2000, 0, 1100, 800], [one, two], Box(2000, 0, 1100, 828)), ("화면이 없어졌다", [2000, 0, 1100, 800], [one], Box(374, 179, 980, 728)),
            ("아래로 넘친 창", [1500, 900, 980, 700], [one], Box(748, 320, 980, 728)), ("왼쪽으로 넘친 창", [-150, 300, 980, 700], [two, one], Box(0, 300, 980, 728)), ("메뉴 막대에 가린 창", [100, 10, 980, 700], [one], Box(100, 38, 980, 728)), ("작은 화면", nil, [tiny], Box(0, 24, 900, 600)), ("화면이 없다", nil, [], Box(0, 0, 980, 728)),
            ("너무 큰 값", [0, 0, 5000, 700], [one], Box(374, 179, 980, 728)), ("너무 작은 값", [0, 40, 700, 700], [one], Box(374, 179, 980, 728)), ("모자란 값", [1, 2, 3], [one], Box(374, 179, 980, 728)), ("넘치는 값", [Int.max, Int.min, 980, 700], [one], Box(374, 179, 980, 728)),
        ]
        for (name, saved, screens, want) in cases { try equal(want, Framing.main(saved, screens, 28), name) }
        try equal([10, -20, 1100, 560], Framing.keep(Box(10.4, -20.6, 3000, 100), 28), "저장하는 값"); let d = Dice(7); for _ in 0..<500 { let w = 720 + d.next(381), h = 588 + d.next(241), b = Box(Double(d.next(1728 - w + 1)), Double(38 + d.next(1010 - h + 1)), Double(w), Double(h)); try equal(b, Framing.main(Framing.keep(b, 28), [one], 28), "닫은 자리에 그대로 연다") }
        for (tall, at, want) in [(nil, nil, Box(634, 66, 460, 420)), (300, nil, Box(634, 66, 460, 300)), (5000, nil, Box(634, 66, 460, 420)), (0, nil, Box(634, 66, 460, 420)), (250, Box(20, 30, 460, 420), Box(20, 30, 460, 250))] as [(Double?, Box?, Box)] { try equal(want, Framing.overlay(tall, at, [one]), "작은 창 \(tall as Any)") }
        for (name, want) in [("StreamDeck 기록 2026-12-25.txt", "StreamDeck 기록 2026-12-25.txt"), (#"..\..\a/b:c*?"<>|.txt"#, "abc.txt"), ("", App.name + ".txt"), (" . ", App.name + ".txt"), ("a\u{202E}\n.txt", "a.txt"), (".숨김", "숨김")] { try equal(want, Center.file(name), "파일 이름 \(name)") }
        try expect(Center.file(String(repeating: "가", count: 300)).count <= 80, "긴 파일 이름"); return "\(cases.count)가지"
    }

    // ── 제멋대로 ──

    /// 창을 여닫고, 묻고 거절하고, 화면이 죽는 일이 뒤섞여도 창은 한 벌뿐이고 보이는 것이 지금의 상태와 같다.
    static func storm() throws -> String? {
        let t = Tally(), seeds = Dice.seeds(1...12)
        try Trials.each(seeds, { "씨앗 \($0)" }) { seed in
            try Office.with { o in
                let d = Dice(seed), r = o.room, shell = o.shell, pad = try Pad(r); var falls = 0, req = 100, guests: [Guest] = []
                func visit() { req += 1; r.runner.post { _ = $0.openPairing() }; guests.append(Guest(r, "guest-\(seed)-\(req)")) }
                func record() { req += 1; pad.say(["t": "record", "req": .int(Int64(req)), "label": "키", "ref": .null]) }
                for _ in 0..<120 {
                    let open = o.on { shell.pages.filter { !$0.shut } }; t.add("걸음")
                    switch d.next(13) {
                    case 0: o.on { o.center.open(d.next(3) == 0 ? d.pick(["tablets", "settings", "log"]) : nil) }
                    case 1: if let p = open.first(where: { !$0.small }), d.next(2) == 0 { o.on { if !p.shut { p.ears.shut() } } }
                    case 2, 3: for p in open where o.on({ p.lines.isEmpty }) { o.say(p, ["t": "ready"]) }
                    case 4: if falls < 3, let p = open.last { falls += 1; o.on { if !p.shut { p.ears.fell() } } }
                    case 5: pad.request(basis: "manual"); t.add("직접 고르기")
                    case 6: if let p = open.first(where: \.small) { o.on { if !p.shut { p.ears.shut() } }; t.add("거절") }
                    case 7: record()
                    case 8: if d.next(2) == 0 { r.runner.post { _ = $0.openPairing() } } else { visit() }
                    case 9: r.runner.post { $0.confirm(d.next(2) == 0) }
                    case 10: let on = d.next(2) == 0; r.runner.post { $0.pause(on) }
                    case 11: r.setup.change { $0.name = "이름 \(d.next(5))" }
                    default: if let p = open.last { o.say(p, d.pick([["t": "close"], ["t": "pair.open"], ["t": "pair.close"], ["t": "pair.match", "same": true], ["t": "recorder.cancel"], ["t": "confirm.deny"], ["t": "view", "view": "log"]])) }
                    }
                    if d.next(3) == 0 { rest(d.next(25)) }
                }
                // 물음을 남긴 채로 끝나는 때도 본다.
                switch seed % 4 { case 1: pad.request(basis: "manual"); case 2: record(); case 3: if let p = o.on({ shell.main }) { o.on { p.ears.shut() } }; visit(); default: break };
                func left() -> [FakeShell.Page] { o.on { shell.pages.filter { !$0.shut } } }
                // 남은 시간은 묻는 때마다 다르다. QR은 칸으로 바뀌어 간다.
                func plain(_ j: Json?) -> Json { guard case .map(var m)? = j else { return j ?? .null }; for k in ["expiresInMs", "link", "qr"] { m[k] = nil }; return .map(m) }
                var step: Json?
                try o.soon {
                    // 막 뜬 창은 아직 아무것도 받지 못했다. 진짜 화면처럼 준비됐다고 한다.
                    let fresh = left().filter { p in o.on { p.lines.isEmpty } }; fresh.forEach { o.say($0, ["t": "ready"]) }; o.settle(); try expect(fresh.isEmpty, "막 뜬 창이 있다")
                    nonisolated(unsafe) var whole = Ordered<Json>(); let got = DispatchSemaphore(value: 0); r.runner.whole { whole = $0; got.signal() }; got.wait(); o.on {}
                    for p in left() { for (name, v) in whole where !p.small || ["status", "pairing", "recorder", "confirm"].contains(name) { try same(plain(v), plain(o.see(p, name)), "창의 \(name)") } }
                    step = whole["pairing"]?["step"]; let need = whole["confirm"] != .null || whole["recorder"] != .null
                    if need { try expect(o.on { shell.small != nil }, "물어야 하는데 창이 없다") } else if step != "compare" && step != "done" && step != "failed" { try expect(o.on { shell.small == nil }, "물을 것이 없는데 창이 있다") }
                    if step == "compare" { try expect(o.on { shell.main != nil || shell.small != nil }, "비교할 창이 없다") }
                }
                left().forEach { t.add($0.small ? "남은 작은 창" : "남은 큰 창") }; if step == "compare" { t.add("비교") }
                t.add("한 창", o.on { shell.pages.count })
            }
        }
        return ["걸음", "직접 고르기", "거절", "비교", "남은 큰 창", "남은 작은 창"].map { "\($0) \(t[$0])" }.joined(separator: " · ")
    }
}
