import DeckCore
import DeckHost
import Foundation

/// 이 컴퓨터에 깔린 Blender와 Resolve를 부려서 하는 일. 진짜 대신, 같은 말을 알아듣는 가짜(Fake)를 켠다.
enum OutsideTrials {
    private static let crowd = Int64(RuntimeTrials.crowd)
    private static func rest(_ ms: Int64) { Thread.sleep(forTimeInterval: Double(ms) / 1000) }

    // ── Blender의 애드온 ──

    /// 깔린 Blender 하나
    private struct Blender {
        let tool: URL, home: URL
        var manifest: URL { home.appendingPathComponent("extensions/user_default/deck_link/blender_manifest.toml") }
        var has: String? { (try? String(contentsOf: manifest, encoding: .utf8))?.split(separator: "\n").first { $0.hasPrefix("version") }?.split(separator: "\"").dropFirst().first.map(String.init) }
        var runs: [String] { Fake.runs(tool) }
        /// 이제부터 명령을 받으면 이렇게 한다.
        func way(_ what: String) throws { try Fake.say("Blender\n\(what)\n\(home.path)", tool) }
        /// 기다리게 한 것을 놓아준다.
        func go() throws { try Data().write(to: tool.deletingPathExtension().appendingPathExtension("go")) }
        /// 전에 넣은 애드온
        func put(_ version: String) throws { try FileManager.default.createDirectory(at: manifest.deletingLastPathComponent(), withIntermediateDirectories: true); try "id = \"deck_link\"\nversion = \"\(version)\"\n".write(to: manifest, atomically: true, encoding: .utf8) }
    }
    /// 깔린 Blender들과 그것을 살피는 쪽
    private final class Yard: @unchecked Sendable {
        let folder: URL, addon: Addon, told = Tally()
        private let lock = NSLock(); private var list: [Addon.Spot] = [], since: Int64?
        var zip: URL { folder.appendingPathComponent("deck_link.zip") }

        init(_ folder: URL, patience: Int64 = 20_000) {
            self.folder = folder; var pace = Addon.Pace(); pace.patience = patience * crowd; pace.settling = 250 * crowd; pace.again = 20
            nonisolated(unsafe) var me: () -> Yard? = { nil }
            addon = Addon(folder, pace, places: { me()?.places() ?? [] }, running: { me()?.running($0) ?? false }); me = { [weak self] in self }; addon.changed = { [told] in told.add("바뀜") }
        }
        private func places() -> [Addon.Spot] { told.add("물음"); lock.lock(); defer { lock.unlock() }; return list }
        private func running(_ ms: Int64) -> Bool { lock.lock(); defer { lock.unlock() }; return since.map { Uptime.now() - $0 >= ms } ?? false }
        /// Blender가 켜져 있다.
        var open: Bool { get { running(0) } set { lock.lock(); since = newValue ? Uptime.now() : nil; lock.unlock() } }

        func install(_ version: String, home: String? = nil, used: Bool = true) throws -> Blender {
            let b = Blender(tool: try Fake.make("blender" + version, in: folder), home: folder.appendingPathComponent("설정 " + (home ?? version))); try b.way("한다")
            if used { try FileManager.default.createDirectory(at: b.home, withIntermediateDirectories: true) }
            lock.lock(); list.append(Addon.Spot(exe: b.tool, version: Version(version)!, home: b.home)); lock.unlock(); return b
        }
        /// 창에 보이는 것. 상태, 까닭, 단추, 애드온의 판, Blender의 판
        func card(_ has: String? = nil, _ app: String? = nil, waited: Bool = false) -> String {
            let c = addon.card(has, app, waited: waited), notes = ["Installing", "Removing", "Close", "CloseRemove", "First", "Failed", "FailedRemove", "More", "Off", "Old"]
            return [c.state, c.steps.map { s in notes.first { App.say("blender" + $0) == s } ?? "모르는 까닭" }, c.action, c.version, c.appVersion].map { $0 ?? "-" }.joined(separator: " ")
        }
        func shows(_ want: String, _ what: String, _ ok: () -> Bool = { true }) throws { try RuntimeTrials.until("\(what): \(want), 지금은 \(card())", 20_000) { card() == want && ok() } }
        func sees(_ want: String, _ what: String) throws { addon.look(); try shows(want, what) }
        /// 단추를 눌러 b에 명령이 한 번 가고 이렇게 끝난다.
        func does(_ action: String, _ b: Blender, _ want: String, _ what: String) throws { let n = b.runs.count; addon.act(action); try shows(want, what) { b.runs.count == n + 1 }; try expect(!FileManager.default.fileExists(atPath: zip.path), what + ": 묶음이 남았다") }
    }

    static func addon() throws -> String? {
        try LinkTrials.folder { f in
            let y = Yard(f), new = Addon.newest; try equal("not_found - - - -", y.card(), "살피기 전"); y.addon.look(); try RuntimeTrials.until("살피기") { y.told["물음"] == 1 }; rest(20); try equal("not_found - - - -", y.card(), "깔려 있지 않다"); try equal(0, y.told["바뀜"], "달라진 것이 없다")
            let old = try y.install("4.1.9"); try y.sees("not_found Old - - -", "너무 낮은 판")
            let a = try y.install("5.3.1"); try y.sees("not_installed - install - 5.3.1", "애드온이 없다")

            // 넣고 지운다. Blender의 명령줄이 하고, 넣은 것은 이 프로그램에 든 것과 같다.
            try y.does("install", a, "installed - remove \(new) 5.3.1", "넣기"); try equal(["--command extension install-file -r user_default -e " + y.zip.path], a.runs, "넣는 명령")
            for m in App.module("blender") { try equal(Data(m.data), try Data(contentsOf: a.manifest.deletingLastPathComponent().appendingPathComponent(m.name)), m.name) }
            try y.does("remove", a, "not_installed - install - 5.3.1", "지우기"); try equal("--command extension remove deck_link", a.runs.last, "지우는 명령")

            // 켜져 있으면 닫힐 때까지 기다린다. 그동안에는 그만둘 수 있다.
            var n = a.runs.count; y.open = true; y.addon.act("install"); try y.shows("not_installed Close cancel - 5.3.1", "닫기를 기다린다"); y.addon.act("cancel"); try y.shows("not_installed - install - 5.3.1", "그만두기"); y.open = false; rest(150); try equal(n, a.runs.count, "그만둔 일")
            y.open = true; y.addon.act("install"); try y.shows("not_installed Close cancel - 5.3.1", "닫기를 기다린다"); rest(80); try equal(n, a.runs.count, "켜져 있는 동안"); y.open = false; try y.shows("installed - remove \(new) 5.3.1", "닫히면 저절로 넣는다")
            y.open = true; y.addon.act("remove"); try y.shows("installed CloseRemove cancel \(new) 5.3.1", "닫기를 기다린다"); y.open = false; try y.shows("not_installed - install - 5.3.1", "닫히면 저절로 지운다"); try equal(n + 2, a.runs.count, "명령의 수")

            // 되지 않았으면 까닭을 말하고, 다시 누르면 다시 한다. 됐다고 했어도 들어 있지 않으면 안 된 것이다.
            for w in ["못 한다", "하는 척"] { try a.way(w); try y.does("install", a, "failed Failed install - 5.3.1", w) }; try a.way("한다"); try y.does("install", a, "installed - remove \(new) 5.3.1", "다시 넣기")
            for w in ["못 한다", "하는 척"] { try a.way(w); try y.does("remove", a, "installed FailedRemove remove \(new) 5.3.1", w) }; try a.way("한다"); try y.does("remove", a, "not_installed - install - 5.3.1", "다시 지우기")
            // 하는 동안 마음을 바꾸면 그 일을 이어서 한다.
            try a.way("기다린다"); n = a.runs.count; y.addon.act("install"); try y.shows("not_installed Installing - - 5.3.1", "하는 동안") { a.runs.count == n + 1 }; y.addon.act("remove"); try a.go(); try y.shows("not_installed - install - 5.3.1", "마음을 바꿨다") { a.runs.count == n + 2 }; try expect(a.has == nil, "지우지 않았다"); try a.way("한다")

            // 판
            try a.put("0.0.1"); try y.sees("outdated - update 0.0.1 5.3.1", "낡은 애드온"); try y.does("update", a, "installed - remove \(new) 5.3.1", "업데이트"); try equal("connected - remove \(new) 5.3.1", y.card(new, "5.3.1"), "이어져 있다"); try equal("outdated - update 0.0.1 5.3.1", y.card("0.0.1", "5.3.1"), "이어져 있는 것이 낡았다")
            try "version = 5\n".write(to: a.manifest, atomically: true, encoding: .utf8); try y.sees("not_installed - install - 5.3.1", "망가진 목록"); try a.put("99.0"); try y.sees("installed - remove 99.0 5.3.1", "더 높은 판"); try a.put(new)
            // 나중에 깐 Blender에는 아직 없다. 한 번도 켜지 않은 것은 건드리지 않는다.
            let b = try y.install("5.4"), c = try y.install("5.5", used: false); try y.sees("outdated More update \(new) 5.5", "새로 깐 Blender"); try equal("connected - remove \(new) 5.3.1", y.card(new, "5.3.1"), "이어져 있는 동안에는 말하지 않는다"); try equal("outdated - update 0.0.1 5.3.1", y.card("0.0.1", "5.3.1"), "이어져 있는 동안에는 말하지 않는다")
            try b.put("0.0.1"); try y.sees("outdated - update 0.0.1 5.5", "하나만 낡았다"); try y.does("update", b, "installed - remove \(new) 5.5", "함께 넣기")
            try expect(b.has == new && a.has == new && c.runs.isEmpty && !FileManager.default.fileExists(atPath: c.home.path), "켜지 않은 Blender의 설정을 만들었다")
            // 설정 폴더가 같은 둘 가운데서는 높은 판이 한다.
            let d = try y.install("5.3.9", home: "5.3.1"); n = a.runs.count; y.addon.look(); try y.does("remove", d, "not_installed - install - 5.5", "설정이 같은 Blender"); try expect(a.runs.count == n && a.has == nil && b.has == nil, "다른 것이 했거나 남았다"); try equal([], old.runs, "낮은 판")

            // 켜진 지 오래됐는데 이어 오지 않으면 꺼 둔 것이다. 이어 올 틈은 준다.
            try y.does("install", d, "installed - remove \(new) 5.5", "넣기"); let asked = y.told["물음"]; y.open = true; y.addon.look(); try RuntimeTrials.until("살피기") { y.told["물음"] > asked }; try equal("installed - remove \(new) 5.5", y.card(waited: true), "아직 모른다")
            try RuntimeTrials.until("꺼 둔 애드온: \(y.card(waited: true))") { y.card(waited: true) == "installed Off remove \(new) 5.5" }; try equal("installed - remove \(new) 5.5", y.card(waited: false), "기다리는 동안")

            // 프로그램을 지우기 전에 거둔다.
            n = b.runs.count; try expect(!y.addon.clear() && b.runs.count == n && d.has == new, "켜져 있는데 건드렸다"); y.open = false; try expect(y.addon.clear() && b.has == nil && d.has == nil, "남았다"); try equal(n + 1, b.runs.count, "거두는 명령"); try expect(y.addon.clear() && b.runs.count == n + 1, "없는 것을 거뒀다"); try b.put(new); try b.way("못 한다"); try expect(!y.addon.clear(), "거두지 못했다")
            // 끝낸 뒤에는 기다리던 일도 하지 않는다.
            y.open = true; y.addon.act("install"); try RuntimeTrials.until("닫기를 기다린다") { y.card().contains("Close") }; n = d.runs.count; y.addon.end(); y.open = false; rest(150); try equal(n, d.runs.count, "끝낸 뒤")
            return nil
        }
    }
    /// 답하지 않는 Blender를 끝없이 기다리지 않는다. 쓴 적이 없는 Blender에는 넣지 않고 까닭을 말한다.
    static func stuck() throws -> String? {
        try LinkTrials.folder { f in
            let y = Yard(f, patience: 800), a = try y.install("5.3.1", used: false); try y.sees("not_installed First - - 5.3.1", "켠 적이 없다"); y.addon.act("install"); rest(100); try y.shows("not_installed First - - 5.3.1", "켠 적이 없다"); try equal([], a.runs, "켠 적이 없다")
            try FileManager.default.createDirectory(at: a.home, withIntermediateDirectories: true); try y.sees("not_installed - install - 5.3.1", "켰다가 닫았다"); try a.way("멈춤"); let at = Date(); try y.does("install", a, "failed Failed install - 5.3.1", "답하지 않는다"); try expect(Date().timeIntervalSince(at) < 20, "60초를 기다렸다")
            let z = Yard(try { let g = f.appendingPathComponent("또"); try FileManager.default.createDirectory(at: g, withIntermediateDirectories: true); return g }()), b = try z.install("5.3.1"); try b.way("멈춤"); z.addon.act("install"); try RuntimeTrials.until("켜기", 20_000) { b.runs.count == 1 }; let ended = Date(); z.addon.end(); _ = z.addon.clear(); try expect(Date().timeIntervalSince(ended) < 10 * Double(crowd), "끝낸 뒤에도 기다렸다")
            return nil
        }
    }

    // ── DaVinci Resolve ──

    /// 깔린 Resolve와 그것에 딸린 도구
    private final class Suite: @unchecked Sendable {
        let loop = Loop("시험"), tool: URL, script: URL, setup: Setup, told = Tally(), pace: ResolveLink.Pace; private(set) var link: ResolveLink!
        private let vault: Vault, lock = NSLock(); private var spot: ResolveLink.Spot?, dead: Set<Int32> = [], said: [Int: Int] = [:]

        init(_ f: URL, _ how: String = "듣고 말하기") throws {
            tool = try Fake.make("fuscript", in: f); try Fake.say(how, tool); script = f.appendingPathComponent("watch.lua"); vault = try Vault(f.appendingPathComponent("자료")); setup = Setup(vault, name: "시험")
            var p = ResolveLink.Pace(); p.retry = 80; p.linger = 300 * crowd; p.grace = 400 * crowd; p.deaf = 500 * crowd; p.silent = 1000 * crowd; p.board.back = 300 * crowd; p.board.step = 20; pace = p
            link = ResolveLink(f, script: script, setup, p, alive: { [unowned self] p in !with { $0.dead }.contains(p) }, find: { [unowned self] in told.add("찾기"); return with { $0.spot } })
            on { link.begin(Ears(loop: loop, linked: { [told] in told.add("이음") }, jobs: { [told] in told.add("일") }, card: { [told] in told.add("카드") })) }
        }
        private func with<T>(_ w: (Suite) -> T) -> T { lock.lock(); defer { lock.unlock() }; return w(self) }
        func on<T>(_ work: () -> T) -> T { loop.queue.sync(execute: work) }
        /// 앱 목록에 이렇게 보인다. process가 nil이면 깔려 있지만 꺼져 있다.
        func now(_ process: Int32?, tool other: URL? = nil, tell: Bool = true) { lock.lock(); spot = ResolveLink.Spot(tool: other ?? tool, version: "21.2.2", process: process); lock.unlock(); if tell { on { link.look() } } }
        func dies(_ process: Int32) { lock.lock(); dead.insert(process); lock.unlock() }
        func watch(_ connected: Bool, _ process: Int32? = nil, _ app: String = Packs.of("resolve")!.macos[0]) { let a = process.map { Ahead(process: $0, app: app, key: AnyHashable("창")) { nil } }; on { link.watch(connected, a) } }
        var card: String { let c = on { link.card }; return [c.state, c.steps.map { $0 == App.say("resolveScript") ? "Script" : "모르는 까닭" }, c.action, c.appVersion].map { $0 ?? "-" }.joined(separator: " ") }
        func of(_ process: Int32 = 500) -> String { let s = on { link.of(process) }; return s.state + " " + (s.mode ?? "-") }
        var jobs: [String] { on { link.jobs }.map { "\($0.id) \($0.state) \($0.done ?? -1)" } }
        var runs: Int { Fake.runs(tool).count }
        func shows(_ want: String, _ what: String) throws { try RuntimeTrials.until("\(what): \(want), 지금은 \(card)") { card == want } }
        func turns(_ want: String, _ what: String) throws { try RuntimeTrials.until("\(what): \(want), 지금은 \(of())") { of() == want } }
        func starts(_ n: Int, _ what: String) throws { try RuntimeTrials.until("\(what): \(n)번째 도구, 지금은 \(runs)", 10_000) { runs == n } }
        /// n번째로 켠 도구가 이 줄들을 말한다.
        func say(_ n: Int, _ lines: String...) throws { for l in lines { let k = (said[n] ?? 0) + 1; said[n] = k; try Fake.tell(l, tool, n, k) } }
        /// n번째로 켠 도구가 아직 돌고 있는가
        func alive(_ n: Int, _ ms: Int64) throws -> Bool { try say(n, "beat"); let end = Uptime.now() + ms * crowd; while Uptime.now() < end { if Fake.told(tool, n, said[n]!) { return true }; rest(3) }; return false }
    }

    /// 프로그램이 끝날 때는 끝내 달라는 말을 듣지 않는 도구도 남기지 않는다. 그렇다고 오래 붙잡혀 있지도 않는다.
    static func stubborn() throws -> String? {
        try LinkTrials.folder { f in
            let s = try Suite(f, "버티며 말하기"); s.watch(true); s.now(500); try s.starts(1, "켜졌다"); try s.say(1, "app 21.2.2.5"); try s.turns("on -", "이어짐")
            let at = Uptime.now(); s.on { s.link.end() }; let spent = Uptime.now() - at; try expect(spent < 2000 * crowd, "끝내는 데 \(spent) ms"); try expect(try !s.alive(1, 300), "끝냈는데 도구가 돌고 있다"); return "끝내기까지 \(spent) ms"
        }
    }

    static func resolve() throws -> String? {
        try LinkTrials.folder { f in
            let s = try Suite(f); defer { s.on { s.link.end() } }
            try equal("not_found - - -", s.card, "깔려 있지 않다"); s.watch(true); s.now(nil); try s.shows("installed - disable 21.2.2", "꺼져 있다"); rest(200); try equal(0, s.runs, "꺼져 있는데 도구를 켰다")
            s.now(500, tool: f.appendingPathComponent("없는 도구")); rest(250); try equal("installed - disable 21.2.2", s.card, "도구가 없다")
            // 켜져 있으면 도구를 켜서 듣는다.
            s.now(500); try s.starts(1, "켜졌다"); try equal("-q -l lua " + s.script.path, Fake.runs(s.tool)[0], "도구에 넘긴 말"); try equal("none -", s.of(), "아직 이어지지 않았다")
            try s.say(1, "app 21.2.2.5"); try s.turns("on -", "이어짐"); try equal("connected - disable 21.2.2", s.card, "이어진 카드"); try s.say(1, "page edit"); try s.turns("on edit", "페이지"); try s.say(1, "page color"); try s.turns("on color", "페이지"); try s.say(1, "page -"); try s.turns("on -", "프로젝트 관리자")
            try s.say(1, "job 7f3a running 0"); try RuntimeTrials.until("렌더링: \(s.jobs)") { s.jobs == ["resolve:7f3a running 0"] }; rest(30); try s.say(1, "job 7f3a running 42"); try RuntimeTrials.until("렌더링: \(s.jobs)") { s.jobs == ["resolve:7f3a running 42"] }; try expect(s.on { s.link.jobs[0].elapsedMs ?? 0 } >= 25, "하는 동안 걸린 시간"); try s.say(1, "job 7f3a running 250"); try RuntimeTrials.until("넘치는 진행: \(s.jobs)") { s.jobs == ["resolve:7f3a running 100"] }
             try s.say(1, "job 7f3a done 100 5000"); try RuntimeTrials.until("끝난 렌더링") { s.jobs == ["resolve:7f3a done 100"] }; try equal(5000, s.on { s.link.jobs[0].elapsedMs }, "걸린 시간")
            // 규칙에 없는 말은 흘린다.
            try s.say(1, "", " ", "app", "app 1 2", "page", "page a b", "job", "job 9", "job 9 melted 50", "job 9 running x", "job 9 running -5", "job 9 running 1e3", "job 9 running 99999999999999999999", "page " + String(repeating: "x", count: 300), "말 한마디"); try expect(try s.alive(1, 3000), "도구가 끝났다"); rest(50); try equal("on -", s.of(), "규칙에 없는 말"); try s.say(1, "page deliver"); try s.turns("on deliver", "그 뒤의 말")
            try equal(["resolve:7f3a done 100"], s.jobs, "규칙에 없는 말"); try equal("connected - disable 21.2.2", s.card, "규칙에 없는 말"); nonisolated(unsafe) var done: Done?; s.on { s.link.run(500, "resolve.split") { done = $0 } }; try equal(Done("failed", code: "update_host"), done, "동작은 단축키로 보낸다")

            // 줄이 끊기면 곧 다시 켠다. 하던 렌더링은 다시 이어지면 그대로다.
            try s.say(1, "job b1 running 30", "끝"); try s.turns("lost -", "끊김"); try equal("installed - disable 21.2.2", s.card, "끊긴 카드"); try s.starts(2, "다시 켜기"); try s.say(2, "app 21.2.2.5", "page cut"); try s.turns("on cut", "다시 이어짐"); rest(s.pace.board.back * 3 / 2); try equal(["resolve:b1 running 30"], s.jobs, "다시 이어진 렌더링")
            // 태블릿이 잠깐 끊겼다 이어지는 동안에는 그대로 두고, 오래 쓸 일이 없으면 끈다.
            s.watch(false); rest(s.pace.linger / 3); s.watch(true); rest(s.pace.linger * 3 / 2); try equal("on cut", s.of(), "잠깐 끊긴 동안"); s.watch(false); try s.turns("lost -", "쉰다"); let at = s.told["이음"]; try expect(try !s.alive(2, 300), "쉬는데 도구가 돌고 있다"); try s.turns("none -", "기다리기를 그만둔다"); try RuntimeTrials.until("그만둔 것을 알린다") { s.told["이음"] > at }; s.now(501); rest(200); try equal(2, s.runs, "쉬는 동안"); s.now(500)
            // 껐다가 다시 켤 수 있고, 껐다는 것은 남는다.
            s.watch(true); try s.starts(3, "다시 쓴다"); try s.say(3, "app 21.2.2.5"); try s.turns("on -", "이어짐"); s.on { s.link.act("disable") }; try s.shows("off - enable 21.2.2", "끈 카드"); try equal("none -", s.of(), "끈 것은 기다리지 않는다"); try equal(["resolve"], s.setup.now.unlinked, "저장한 것"); try expect(try !s.alive(3, 300), "껐는데 도구가 돌고 있다")
            s.watch(false); s.watch(true, 500); s.now(500); rest(200); try equal(3, s.runs, "꺼 둔 동안"); s.on { s.link.act("enable") }; try s.starts(4, "다시 켰다"); try equal([], s.setup.now.unlinked, "저장한 것"); try s.shows("installed - disable 21.2.2", "다시 켠 카드")

            // 1초마다 오는 신호가 있으면 다른 말이 없어도 두고, 신호도 없으면 멈춘 것이니 끄고 다시 켠다.
            try s.say(4, "app 21.2.2.5"); try s.turns("on -", "이어짐"); rest(s.pace.silent * 2); try equal("on -", s.of(), "신호가 오는 동안"); try equal(4, s.runs, "신호가 오는 동안"); try s.say(4, "조용히"); try s.starts(5, "멈춘 도구"); try expect(try !s.alive(4, 300), "멈춘 도구가 남았다")
            // 켜져 있는데 오래 이어지지 않으면 바꿔야 할 설정을 말한다.
            try s.shows("installed Script disable 21.2.2", "이어지지 않는다"); try s.say(5, "app 21.2.2.5"); try s.shows("connected - disable 21.2.2", "설정을 바꿨다")
            // Resolve가 꺼지면 도구도 끝나고, 다시 켤 때까지 부르지 않는다. 하던 렌더링은 실패다. 앞에 나온 창은 앱 목록보다 먼저 안다.
            try s.say(5, "job c1 running 70"); try RuntimeTrials.until("렌더링") { s.jobs == ["resolve:c1 running 70"] }; s.dies(500); s.now(nil); try s.say(5, "끝"); try RuntimeTrials.until("실패한 렌더링: \(s.jobs)") { s.jobs == ["resolve:c1 failed 70"] }; try s.turns("none -", "꺼졌다"); s.watch(true, 77, "com.apple.finder"); rest(200); try equal(5, s.runs, "꺼진 동안"); s.now(900, tell: false); s.watch(true, 900); try s.starts(6, "앞에 나왔다"); try s.say(6, "app 21.3"); try s.shows("connected - disable 21.3", "새 판")
            // 끝낸 뒤에는 아무 말도 듣지 않는다.
            s.on { s.link.end() }; try expect(try !s.alive(6, 300), "끝냈는데 도구가 돌고 있다"); let before = s.told["이음"]; rest(200); try equal(before, s.told["이음"], "끝낸 뒤"); try equal(6, s.runs, "끝낸 뒤")
            // Resolve가 바깥의 스크립트를 받지 않으면 도구가 곧바로 끝난다. 쉬지 않고 되풀이하지 않으며, 바꿔야 할 설정을 말한다.
            let g = f.appendingPathComponent("또"); try FileManager.default.createDirectory(at: g, withIntermediateDirectories: true); let no = try Suite(g, ""); defer { no.on { no.link.end() } }; let from = Uptime.now(); no.now(500); no.watch(true); try no.shows("installed Script disable 21.2.2", "받지 않는 Resolve"); let n = no.runs, most = Int((Uptime.now() - from) / no.pace.retry) + 2; try expect((2...most).contains(n), "\(n)번 켰다. 많아야 \(most)번이다")
            return nil
        }
    }
}
