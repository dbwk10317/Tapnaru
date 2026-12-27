import DeckCore
import DeckHost
import Foundation

/// 키를 읽는 법, 앞 창, 앱 목록, 지켜보는 장비. 맥이 하는 말을 흉내 내어 판단만 본다.
enum DeskTrials {
    static func until(_ what: @autoclosure () -> String, _ ms: Int = 5000, _ ok: () -> Bool) throws { try RuntimeTrials.until(what(), ms, ok) }

    // ── 키 ──

    static func taps() throws -> String? {
        // USB 키보드가 보내는 번호. 왼쪽 Shift, 오른쪽 Shift, K
        let shift: UInt16 = 0xE1, right: UInt16 = 0xE5, k: UInt16 = 0x0E
        func last(_ all: (UInt16, Bool, Int64)...) -> Bool { var t = Tap([shift, right]), r = false; for (c, up, at) in all { r = t.feed(c, up: up, at) }; return r }
        try expect(last((shift, false, 0), (shift, true, 80)) && last((right, false, 0), (right, true, 80)) && last((shift, false, 0), (shift, true, 1000)), "혼자 눌렀다 뗐다")
        try expect(!last((shift, false, 0), (shift, true, 1001)), "오래 눌렀다"); try expect(!last((shift, true, 80)), "누른 것을 보지 못했다")
        try expect(last((shift, false, 0), (shift, false, 500), (shift, false, 530), (shift, true, 600)), "누르고 있으면 되풀이된다"); try expect(!last((shift, false, 0), (shift, false, 900), (shift, true, 1100)), "되풀이된 때부터 세면 안 된다")
        try expect(!last((shift, false, 0), (k, false, 40), (k, true, 90), (shift, true, 120)) && !last((shift, false, 0), (k, false, 40), (shift, true, 120)), "대문자를 썼다")
        try expect(!last((k, false, 0), (shift, false, 40), (k, true, 60), (shift, true, 90)), "다른 키를 떼는 것도 섞인 것이다")
        try expect(last((shift, false, 0), (k, false, 40), (k, true, 60), (shift, true, 90), (shift, false, 300), (shift, true, 380)), "다음에 혼자 누른 것은 된다")
        try expect(!last((k, false, 0), (shift, false, 500), (shift, true, 580)) && !last((k, false, 0), (shift, false, 500), (shift, true, 580), (shift, false, 700), (shift, true, 780)), "다른 키를 누르고 있다")
        try expect(last((k, false, 0), (k, true, 100), (shift, false, 500), (shift, true, 580)), "다른 키를 떼고 눌렀다")
        // 듣기 전부터 누르고 있던 것은 세지 않는다. 다시 들으면 앞의 것을 잊는다.
        var t = Tap([shift, right]); t.reset(held: true); try expect(!t.feed(shift, up: false, 10) && !t.feed(shift, up: true, 60), "듣기 전부터 눌려 있었다"); _ = t.feed(shift, up: false, 200); try expect(t.feed(shift, up: true, 260), "그 뒤에 누른 것")
        _ = t.feed(k, up: false, 300); t.reset(held: false); _ = t.feed(shift, up: false, 400); try expect(t.feed(shift, up: true, 460), "다시 들었다")
        return nil
    }

    /// 맥의 키보드. 수정 키를 누르거나 떼면 그 키의 번호와, 그 뒤에 눌려 있는 것들의 비트가 온다.
    private struct Board {
        static let bits: [UInt16: (one: UInt64, both: UInt64)] = [59: (0x1, 0x40000), 62: (0x2000, 0x40000), 58: (0x20, 0x80000), 61: (0x40, 0x80000), 56: (0x2, 0x20000), 60: (0x4, 0x20000), 55: (0x8, 0x100000), 54: (0x10, 0x100000)]
        var c = Combination(), on = Set<UInt16>()
        /// 다른 프로그램이 넣은 키에는 왼쪽과 오른쪽을 가르는 비트가 없다.
        var plain = false
        private var flags: UInt64 { on.reduce(0x100) { $0 | Board.bits[$1]!.both | (plain ? 0 : Board.bits[$1]!.one) } }
        mutating func down(_ k: UInt16) -> (swallow: Bool, chord: String?) { if Board.bits[k] != nil { on.insert(k); return c.feed(.flags(k, flags)) }; return c.feed(.down(k)) }
        mutating func up(_ k: UInt16) -> (swallow: Bool, chord: String?) { if Board.bits[k] != nil { on.remove(k); return c.feed(.flags(k, flags)) }; return c.feed(.up(k)) }
    }
    static func combinations() throws -> String? {
        let ctrl: UInt16 = 59, right: UInt16 = 62, opt: UInt16 = 58, shift: UInt16 = 56, cmd: UInt16 = 55, k: UInt16 = 40, f13: UInt16 = 105, enter: UInt16 = 36, kana: UInt16 = 104
        func same(_ want: (Bool, String?), _ got: (swallow: Bool, chord: String?), _ at: String) throws { try expect(want.0 == got.swallow && want.1 == got.chord, "\(at): \(want)이어야 하는데 \(got)") }
        for plain in [false, true] {
            var b = Board(); b.plain = plain; b.c.reset([])
            try same((true, nil), b.down(ctrl), "Ctrl"); try same((true, "Ctrl+K"), b.down(k), "Ctrl+K"); try same((true, nil), b.down(k), "누르고 있어 되풀이됐다"); try same((true, nil), b.up(k), "K를 뗀다"); try same((true, nil), b.up(ctrl), "조합에 쓴 수정 키는 따로 알리지 않는다")
            try same((true, "K"), b.down(k), "혼자 누른 K"); _ = b.up(k); try same((true, "F13"), b.down(f13), "F13"); _ = b.up(f13)
            // 누른 순서와 상관없이 정해진 차례로 적는다.
            for m in [shift, cmd, opt, ctrl] { try same((true, nil), b.down(m), "\(m)") }; try same((true, "Ctrl+Opt+Shift+Cmd+Enter"), b.down(enter), "모두 함께"); _ = b.up(enter); for m in [shift, cmd, opt, ctrl] { try same((true, nil), b.up(m), "\(m) 떼기") }
            // 수정 키만 눌렀다 뗀다.
            _ = b.down(ctrl); _ = b.down(shift); try same((true, "Ctrl+Shift"), b.up(shift), "수정 키만"); try same((true, nil), b.up(ctrl), "마저 뗀다")
            // 기록하기 전부터 눌려 있던 것
            b.on = [ctrl]; b.c.reset(["Ctrl"]); try same((true, "K"), b.down(k), "눌려 있던 Ctrl은 조합이 아니다"); try same((false, nil), b.up(ctrl), "앱도 뗀 것을 알아야 한다"); _ = b.up(k); _ = b.down(ctrl); try same((true, "Ctrl+K"), b.down(k), "다시 누른 Ctrl"); _ = b.up(k); _ = b.up(ctrl)
            b.c.reset([]); try same((false, nil), b.up(k), "기록하기 전부터 눌려 있던 글자 키를 뗀다"); try same((false, nil), b.down(kana), "이름이 없는 키는 그대로 보낸다"); try same((false, nil), b.up(kana), "이름이 없는 키를 뗀다")
            _ = b.down(ctrl); _ = b.down(k); b.on = []; b.c.reset([]); try same((true, "K"), b.down(k), "다시 시작하면 앞의 것을 잊는다")
        }
        // 왼쪽과 오른쪽을 함께 누르고 하나를 떼도 아직 눌려 있는 것으로 읽는다.
        var b = Board(); b.c.reset([]); _ = b.down(ctrl); _ = b.down(right); _ = b.up(ctrl); try same((true, "K"), b.down(k), "왼쪽을 떼면 조합에서 빠진다")
        // Caps Lock과 fn은 앱에 그대로 간다. 다른 수정 키의 비트가 켜져 있어도 그렇다.
        try same((false, nil), b.c.feed(.flags(57, 0x10000)), "Caps Lock"); try same((false, nil), b.c.feed(.flags(63, 0x800000 | 0x20002)), "fn")
        try equal(["Ctrl", "Opt", "Shift", "Cmd"], Combination.held(0x1E0000), "모두 눌렸다"); try equal([], Combination.held(0x810100), "Caps Lock과 fn"); try equal(["Cmd"], Combination.held(0x100010), "오른쪽 Cmd")
        return nil
    }

    // ── 앞 창 ──

    static func foreground() throws -> String? {
        typealias A = Scene.App; typealias K = Foreground.Key
        var open = Set<K>(), now: Int64 = 1000
        let f = Foreground(own: 1) { open.contains($0) }
        func pane(_ n: Int, _ role: String = "AXWindow", _ sub: String = "AXStandardWindow", _ modal: Bool = false, main: Int? = nil) -> Scene.Pane { Scene.Pane(key: n, role: role, subrole: sub, modal: modal, main: main) }
        func see(_ s: Scene, _ later: Int64 = 10) { now += later; f.look(s, now) }
        func state(_ app: Int32?, _ window: Int?, _ lock: String?, _ at: String) throws {
            try expect(f.app?.key == app.map { K(process: $0, window: window) } && f.lock == lock, "\(at): \(String(describing: app)) \(String(describing: window)) \(lock ?? "-")이어야 하는데 \(String(describing: f.app?.key)) \(f.lock ?? "-")")
        }
        let notes = A(process: 20, id: "com.apple.Notes", name: "메모", path: "/n"), blender = A(process: 30, id: "org.blenderfoundation.blender", name: "Blender", path: "/b"), finder = A(process: 40, id: "com.apple.finder", name: "Finder", path: "/f")
        let spotlight = A(process: 50, id: "com.apple.Spotlight", name: "Spotlight", path: "/s"), mine = A(process: 1, id: "app.deck.host", name: "Deck", path: "/d")
        see(Scene()); try state(nil, nil, nil, "아무것도 없다"); see(Scene(), 1000); try state(nil, nil, nil, "계속 없다")
        for n in 1...3 { open.insert(K(process: 20, window: n)); open.insert(K(process: 30, window: n)) }
        see(Scene(app: notes, pane: pane(1), field: .text)); try state(20, 1, nil, "메모"); try expect(f.field == .text, "글자 칸")
        // 잠깐 가린 것은 앱이 바뀐 것이 아니다. 창이 남아 있으면 언제까지나 그렇다.
        for over in [spotlight, mine] { see(Scene(app: over, pane: pane(9))); try state(20, 1, "dialog_open", over.name); see(Scene(app: over, pane: pane(9)), 60_000); try state(20, 1, "dialog_open", over.name + " 한참"); try equal([K(process: 20, window: 1)], f.trail, "지나온 창") }
        // 창을 바꾸는 사이의 짧은 공백에는 그대로다. 길어지면 잠그고, 창이 닫혔으면 앞에 앱이 없다.
        see(Scene(app: notes, pane: pane(1))); try state(20, 1, nil, "돌아왔다"); see(Scene()); try state(20, 1, nil, "짧은 공백"); see(Scene(), 199); try state(20, 1, nil, "아직 짧다"); see(Scene(), 1); try state(20, 1, "app_busy", "앞에 무엇이 있는지 모른다")
        see(Scene(app: blender, pane: pane(1))); try state(30, 1, nil, "다른 앱"); open.remove(K(process: 30, window: 1)); see(Scene()); try state(30, 1, nil, "막 닫혔다"); see(Scene(), 250); try state(nil, nil, nil, "닫힌 채로 남았다")
        see(Scene(app: blender, pane: pane(2))); see(Scene(app: spotlight)); open.remove(K(process: 30, window: 2)); see(Scene(app: spotlight), 300); try state(nil, nil, nil, "가려진 사이에 닫혔다")
        // 답이 늦으면 보던 창이라고 보고 잠근다. 다른 앱이면 창을 모른다. 지나온 창에는 적지 않는다.
        see(Scene(app: notes, pane: pane(2), field: .none)); let trail = f.trail; see(Scene(app: notes, busy: true)); try state(20, 2, "app_busy", "늦은 답"); try expect(f.field == .unknown, "글자 칸을 모른다"); see(Scene(app: blender, busy: true)); try state(30, nil, "app_busy", "처음 보는 앱의 늦은 답"); try equal(trail, f.trail, "지나온 창")
        see(Scene(app: blender, pane: pane(3))); try state(30, 3, nil, "답이 왔다")
        // 무엇이 열려 있는가
        see(Scene(app: notes, pane: pane(1), menu: true)); try state(20, 1, "dialog_open", "메뉴"); see(Scene(app: notes, pane: pane(1), field: .secret, menu: true)); try state(20, 1, "dialog_open", "메뉴가 먼저다"); see(Scene(app: notes, pane: pane(1), field: .secret)); try state(20, 1, "secure_input", "암호 칸")
        for p in [pane(1, "AXWindow", "AXDialog", true), pane(1, "AXSheet", "AXUnknown"), pane(1, "AXWindow", "AXSystemDialog")] { see(Scene(app: notes, pane: p)); try state(20, 1, "dialog_open", p.role + p.subrole) }
        for p in [pane(1, "AXWindow", "AXDialog"), pane(1, "AXWindow", "AXFloatingWindow"), pane(1, "AXWindow", "AXUnknown")] { see(Scene(app: notes, pane: p)); try state(20, 1, nil, "막지 않는 창 " + p.subrole) }
        // 패널이 키를 받는 동안에도 딸린 창은 그대로다. 앱이 늦게 답해도 알던 것을 잊지 않는다.
        func root(_ n: Int?, _ what: String) throws { try equal(K(process: 20, window: n.map(AnyHashable.init)), f.app?.root, what) }
        see(Scene(app: notes, pane: pane(1, main: 1))); try root(1, "주 창"); see(Scene(app: notes, pane: pane(5, "AXWindow", "AXFloatingWindow", main: 1))); try state(20, 5, nil, "패널"); try root(1, "패널이 딸린 창"); see(Scene(app: notes, busy: true)); try root(1, "늦은 답"); see(Scene(app: notes, pane: pane(2))); try root(2, "주 창을 모르는 앱")
        see(Scene(app: notes)); try state(20, nil, nil, "창을 모두 닫은 앱도 메뉴의 단축키를 받는다"); try root(nil, "창이 없는 앱")
        // Finder는 창이 있을 때만 앱이다.
        see(Scene(app: finder, pane: pane(1))); try state(40, 1, nil, "Finder의 창"); see(Scene(app: finder)); try state(nil, nil, nil, "바탕 화면"); see(Scene(app: finder, pane: pane(8, "AXScrollArea", ""))); try state(nil, nil, nil, "바탕 화면을 눌렀다"); see(Scene(app: finder, busy: true)); try state(40, nil, "app_busy", "Finder의 늦은 답")
        // 지나온 창은 여덟 개까지, 같은 창은 한 번만 적는다.
        for n in 1...12 { see(Scene(app: notes, pane: pane(n))) }; see(Scene(app: notes, pane: pane(9))); try equal([9, 12, 11, 10, 8, 7, 6, 5], f.trail.map { $0.window as? Int }, "지나온 창")
        return nil
    }

    // ── 앱 목록 ──

    static func programs() throws -> String? {
        let t = Tally(); nonisolated(unsafe) var shelf: [Found] = [], running: [Found] = []
        let p = Programs(salt: "소금", .init(shelf: { t.add("폴더"); return shelf }, open: { t.add("켜진 것"); return running }, picture: { t.add("그림"); return $0.contains("큰") ? String(repeating: "A", count: 45_001) : $0.contains("없는") ? nil : "그림 " + $0 })) { t.add("바뀜") }
        func again(_ catalog: Bool = true) throws { let n = t["켜진 것"]; p.look(catalog: catalog); try until("다시 살피기") { t["켜진 것"] > n }; Thread.sleep(forTimeInterval: 0.02) }
        shelf = [
            Found(id: "org.blenderfoundation.blender", name: "Blender 옛것", path: "/A/옛 Blender.app", version: "4.5.0"), Found(id: "org.blenderfoundation.blender", name: "Blender", path: "/A/Blender.app", version: "5.3.1"), Found(id: "org.blenderfoundation.Blender", name: "Blender 시험판", path: "/A/알파.app", version: "5.4 alpha"),
            Found(id: "com.example.notes", name: "메모 10", path: "/A/10.app"), Found(id: "com.example.two", name: "메모 2", path: "/A/큰 2.app"), Found(id: "com.example.none", name: "  \u{0} ", path: "/A/없는 이름.app"), Found(id: "com.example.un", name: "Uninstall X", path: "/A/un.app"),
        ]
        running = [Found(id: "com.example.two", name: "메모 2", path: "/B/2.app"), Found(id: "org.blenderfoundation.blender", name: "Blender", path: "/B/Blender.app"), Found(id: "", name: "이름표 없는 앱", path: "/B/bare")]
        try again(); try until("처음 앱 목록") { p.list().count == 5 }; let all = p.list(); try equal(["-", "Blender", "메모 2", "메모 10", "이름표 없는 앱"].sorted(), all.map(\.name).sorted(), "이름"); try equal(["메모 2", "메모 10"], all.map(\.name).filter { $0.hasPrefix("메모") }, "수는 크기대로")
        let b = try all.first { $0.pack == "blender" } ?? { throw Failed("Blender가 없다") }(); try equal("macos:blender", b.ref, "팩이 있는 앱의 별칭"); try expect(b.running, "켜져 있다"); try equal("/A/Blender.app", p.program(b.ref)?.path, "가장 새것"); try equal(["/A/Blender.app", "/A/알파.app", "/A/옛 Blender.app", "/B/Blender.app"], p.places("blender"), "있는 자리")
        try equal(["Blender", "메모 2", "이름표 없는 앱"].sorted(), all.filter(\.running).map(\.name).sorted(), "켜진 앱"); try expect(all.filter { $0.pack == nil }.allSatisfy { $0.ref.hasPrefix("macos:") && $0.ref.utf8.count == 18 && !$0.ref.contains("example") }, "별칭: \(all.map(\.ref))")
        // 그림은 있는 것만 있다고 한다. 없거나 너무 크면 다시 만들지 않는다.
        try until("그림") { p.list().filter(\.icon).count == 3 }; try equal("그림 /A/Blender.app", p.icon(b.ref), "그림"); try equal(nil, p.list().first { $0.name == "메모 2" }.flatMap { p.icon($0.ref) }, "너무 큰 그림"); try equal(5, t["그림"], "그린 횟수"); let told = t["바뀜"]
        try again(); try again(false); try equal(5, t["그림"], "다시 그리지 않는다"); try equal(told, t["바뀜"], "그대로면 알리지 않는다"); try equal(2, t["폴더"], "켜진 것만 볼 때는 폴더를 읽지 않는다")
        // 앞에 있는 앱은 표에 없어도 곧바로 답하고, 표를 다시 만든다.
        let front = Scene.App(process: 9, id: "com.Example.Notes", name: "메모 10", path: "/A/10.app"), known = p.of(front); try equal(p.list().first { $0.name == "메모 10" }?.ref, known.ref, "대소문자가 다른 이름표"); let n = t["켜진 것"]
        running.append(Found(id: "com.example.new", name: "새 앱", path: "/B/new.app")); let new = p.of(Scene.App(process: 10, id: "com.example.new", name: "새 앱", path: "/B/new.app")); try equal("새 앱", new.name, "처음 보는 앱"); try until("표를 다시 만든다") { p.program(new.ref) == new }; try equal(n + 1, t["켜진 것"], "한 번만 살핀다")
        // 꺼지면 켜져 있지 않다고 하고, 폴더에 없던 앱은 목록에서 빠진다. 있던 자리는 기억한다.
        running = []; try again(false); try expect(p.list().allSatisfy { !$0.running }, "꺼졌다"); try equal(4, p.list().count, "남은 앱"); try equal(4, p.places("blender").count, "돌던 자리를 기억한다")
        // 설치마다 별칭이 다르다.
        let q = Programs(salt: "다른 소금", .init(shelf: { shelf }, open: { [] }, picture: { _ in nil })) {}; q.look(catalog: true); try until("다른 설치") { q.list().count == 4 }; try expect(Set(q.list().map(\.ref)).intersection(p.list().map(\.ref)) == ["macos:blender"], "별칭이 같다")
        return "\(all.count)개"
    }
    static func shelf() throws -> String? {
        try LinkTrials.folder { f in
            func app(_ at: String, _ info: [String: Any]?) throws { let c = f.appendingPathComponent(at + "/Contents"); try FileManager.default.createDirectory(at: c, withIntermediateDirectories: true); if let info { try PropertyListSerialization.data(fromPropertyList: info, format: at.contains("이진") ? .binary : .xml, options: 0).write(to: c.appendingPathComponent("Info.plist")) } }
            try app("가.app", ["CFBundleIdentifier": "a.b.c", "CFBundleShortVersionString": "1.2"]); try app("회사/이진.app", ["CFBundleIdentifier": "a.b.d"]); try app("회사/더/깊이.app", ["CFBundleIdentifier": "a.b.deep"]); try app("창 없음.app", ["CFBundleIdentifier": "a.b.e", "LSUIElement": true]); try app("뒤.app", ["CFBundleIdentifier": "a.b.f", "LSBackgroundOnly": "1"]); try app("나.app", ["CFBundleIdentifier": "a.b.g", "LSUIElement": "0"])
            try app("이름표 없음.app", ["CFBundleName": "x"]); try app("빈.app", nil); try app(".숨김.app", ["CFBundleIdentifier": "a.b.h"]); try app("가.app/Contents/안.app", ["CFBundleIdentifier": "a.b.inside"]); try Data("깨짐".utf8).write(to: f.appendingPathComponent("빈.app/Contents/Info.plist"))
            let all = Shelf.apps(in: [f, f, f.appendingPathComponent("없는 폴더")]); try equal(["a.b.c", "a.b.d", "a.b.g"], all.map(\.id).sorted(), "찾은 앱"); let one = all.first { $0.id == "a.b.c" }; try equal("1.2", one?.version, "판"); try equal("가", one?.name, "이름")
            return nil
        }
    }

    // ── 지켜보는 장비 ──

    private static func watched(_ id: String, _ kind: String, _ at: String, _ name: String? = nil) -> Settings.Watched { Settings.Watched(id: id, name: name ?? "이름 " + id, kind: kind, at: at) }
    private static func on<T>(_ l: Loop, _ w: () throws -> T) rethrows -> T { try l.queue.sync(execute: w) }

    static func outposts() throws -> String? {
        try LinkTrials.folder { f in
            let l = Loop("시험"); defer { l.stop() }; var ropes: [(String, Int, Bool, RuntimeTrials.Rope)] = [], told = 0
            let o = on(l) { Outposts(l, dial: { _, h, p, s in let r = RuntimeTrials.Rope(l); ropes.append((h, p, s, r)); return r }) { told += 1 } }
            func rope(_ host: String) -> RuntimeTrials.Rope { ropes.last { $0.0 == host }!.3 }
            func of(_ id: String) -> Node { on(l) { o.list().first { $0.id == id }! } }
            let webs = ["good": "http://a.lan/상태?x=가", "bad": "http://b.lan:8080/", "away": "https://c.lan", "noise": "http://d.lan/", "nobody": "http://e.lan/", "long": "http://f.lan/", "six": "http://[fd00::7]:81/"]
            let list = [watched("here", "folder", f.path), watched("gone", "folder", f.appendingPathComponent("없는 폴더").path), watched("ftp", "web", "ftp://127.0.0.1/"), watched("pass", "web", "http://me:secret@a.lan/")] + webs.map { watched($0.key, "web", $0.value) }.sorted { $0.id < $1.id }
            on(l) { o.set(list) }; try expect(on(l) { o.list().allSatisfy { $0.state == "unknown" && $0.ageMs == nil } && told == 1 }, "아직 모른다"); on(l) { o.look(); o.look() }
            try equal(7, on(l) { ropes.count }, "한 번씩만 잇는다"); try equal(["a.lan 80 false", "b.lan 8080 false", "c.lan 443 true", "d.lan 80 false", "e.lan 80 false", "f.lan 80 false", "fd00::7 81 false"], on(l) { ropes.map { "\($0.0) \($0.1) \($0.2)" }.sorted() }, "이을 곳")
            on(l) {
                let r = rope("a.lan"); for b in Array("HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n".utf8) { r.push([b]) }
                rope("b.lan").push(Array("HTTP/1.1 503 Busy\r\n\r\n".utf8)); rope("c.lan").push(Array("HTTP/1.1 302 Found\r\nLocation: http://192.0.2.1/\r\n\r\n".utf8)); rope("d.lan").push(Array("무슨 말인지 모를 답\r\n\r\n".utf8)); rope("e.lan").push(nil); rope("f.lan").push([UInt8](repeating: 72, count: 5000)); rope("fd00::7").push(Array("HTTP/1.0 200\n".utf8))
            }
            try until("모두 답했다") { on(l) { o.list().allSatisfy { $0.state != "unknown" } } }
            let states = Dictionary(uniqueKeysWithValues: on(l) { o.list().map { ($0.id, $0.state) } }); try equal(["here": "ok", "gone": "down", "ftp": "down", "pass": "down", "good": "ok", "bad": "down", "away": "ok", "noise": "down", "nobody": "down", "long": "down", "six": "ok"], states, "상태")
            try equal(12, on(l) { told }, "살필 때마다 한 번씩 알린다"); try expect((0...100).contains(of("here").storage ?? -1), "쓴 비율"); try equal("오류 503", of("bad").detail?.ko, "까닭"); try expect(on(l) { ropes.allSatisfy { $0.3.over } }, "줄을 남겼다")
            let asked = on(l) { String(decoding: rope("a.lan").out, as: UTF8.self) }; try expect(asked.hasPrefix("GET /%EC%83%81%ED%83%9C?x=%EA%B0%80 HTTP/1.1\r\nHost: a.lan\r\n") && asked.hasSuffix("\r\n\r\n"), asked); try expect(!asked.lowercased().contains("deck") && !asked.contains(NSUserName()), "무엇이 묻는지 밝히지 않는다"); try expect(on(l) { String(decoding: rope("fd00::7").out, as: UTF8.self).contains("\r\nHost: [fd00::7]:81\r\n") }, "여섯 번째 판의 주소")
            // 나이는 부를 때마다 새로 센다. 때가 되지 않았으면 다시 묻지 않는다.
            let age = of("good").ageMs!; Thread.sleep(forTimeInterval: 0.1); try expect(of("good").ageMs! - age >= 95, "나이"); on(l) { o.look() }; try equal(7, on(l) { ropes.count }, "때가 되지 않았다")
            // 이름만 바꾸거나 다른 것을 지워도 살핀 것은 남고, 주소가 달라지면 처음부터 다시 본다.
            on(l) { o.set([watched("good", "web", webs["good"]!, "새 이름"), watched("here", "web", "http://g.lan/")]) }; try equal(["새 이름", "ok"], [of("good").name, of("good").state], "이름만 바꿨다"); try equal("unknown", of("here").state, "자리가 달라졌다"); try equal(2, on(l) { o.list().count }, "지운 것")
            on(l) { o.look(); rope("g.lan").push(Array("HTTP/1.1 200 OK\r\n".utf8)) }; try until("새 자리") { of("here").state == "ok" }; try equal(8, on(l) { ropes.count }, "새 자리에만 묻는다")
            for (line, want) in [("HTTP/1.1 200 OK\r", 200), ("HTTP/1.0 404", 404), ("HTTP/2 200", nil), ("HTTP/1.1 99 x", nil), ("HTTP/1.1  200", nil), ("HTTP/1.1 +20", nil), ("HTTP/1.1 700", nil), ("", nil)] as [(String, Int?)] { try equal(want, Outposts.code(Array(line.utf8)), line) }
            return nil
        }
    }
    static func stuck() throws -> String? {
        let l = Loop("시험"), free = DispatchSemaphore(value: 0), asks = Tally(); defer { l.stop() }; var told = 0, mute: RuntimeTrials.Rope?
        let o = on(l) { Outposts(l, patience: 400, peek: { at in asks.add(at); if at == "빠름" { return (true, 97) }; free.wait(); return (true, 10) }, dial: { _, _, _, _ in let r = RuntimeTrials.Rope(l); mute = r; return r }) { told += 1 } }
        on(l) { o.set((0..<32).map { watched("s\($0)", "folder", "멈춤 \($0)") } + [watched("q", "folder", "빠름"), watched("m", "web", "http://a.lan/")]); o.look() }
        func count(_ state: String) -> Int { on(l) { o.list().filter { $0.state == state }.count } }
        try until("빠른 것은 곧바로 답한다", 300) { count("warn") == 1 }; try equal("저장 공간이 얼마 남지 않았습니다", on(l) { o.list().first { $0.id == "q" }?.detail?.ko }, "찬 디스크"); try until("모두 물었다") { (0..<32).allSatisfy { asks["멈춤 \($0)"] == 1 } }
        // 기다리다 늦다고 말하고, 돌아오면 바로잡는다. 그사이에 같은 곳에 겹쳐 묻지 않는다.
        try until("늦는 것") { count("down") == 33 }; try expect(on(l) { o.list().filter { $0.state == "down" }.allSatisfy { $0.detail?.ko == "응답이 늦습니다" } && mute!.over }, "까닭"); on(l) { o.look() }; Thread.sleep(forTimeInterval: 0.03); try expect((0..<32).allSatisfy { asks["멈춤 \($0)"] == 1 }, "겹쳐 물었다")
        for _ in 0..<32 { free.signal() }; try until("돌아왔다") { count("ok") == 32 }; try equal(10, on(l) { o.list()[0].storage }, "돌아온 값")
        // 답을 기다리는 동안 끝내면 더 알리지 않는다.
        on(l) { o.set([watched("n", "web", "http://b.lan/"), watched("t", "folder", "멈춤 t")]); o.look() }; let n = on(l) { o.end(); return told }; on(l) { mute!.push(Array("HTTP/1.1 200 OK\r\n".utf8)) }; free.signal(); Thread.sleep(forTimeInterval: 0.05); try equal(n, on(l) { told }, "끝낸 뒤에는 알리지 않는다")
        return nil
    }
}
