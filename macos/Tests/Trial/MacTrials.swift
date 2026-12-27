import DeckCore
import DeckHost
import Foundation

/// 맥의 책상(MacDesk)과 판단하는 줄(Runner). 흉내 낸 맥이 무엇이라 하든 엉뚱한 곳에 키를 넣지 않고, 하지 않은 까닭을 말하는지 본다.
enum MacTrials {
    private static let refused = Done("failed", code: "app_refused"), away = Done("cancelled", code: "focus_changed"), busy = Done("cancelled", code: "app_busy"), denied = Done("cancelled", code: "permission_denied")
    private static func until(_ what: @autoclosure () -> String, _ ms: Int = 5000, _ ok: () -> Bool) throws { try RuntimeTrials.until(what(), ms, ok) }
    private static func rest(_ ms: Int) { Thread.sleep(forTimeInterval: Double(ms) / 1000) }
    private static func spread(_ all: [Double]) -> String { let s = all.sorted(); return String(format: "p50 %.3f · p95 %.3f · 최대 %.3f ms", s[s.count / 2], s[s.count * 95 / 100], s.last!) }

    // ── 맥에 부탁하는 일 ──

    static func refuses() throws -> String? {
        try Room.with { r in
            try equal(Done("cancelled", code: "endpoint_changed"), r.ask(.audio, "host.volume", ["ref": "o99", "gen": 1, "value": 50]).done, "옛 손잡이의 소리")
            try equal(refused, r.ask(.host, "host.open", ["ref": "macos:none"]).done, "없는 앱")
            for odd in ["common.none", "none.none", "host.sleep", "common.", "common.clipboard"] { try equal(Done("failed", code: "update_host"), r.ask(.host, odd).done, odd) }
            try equal(Done("failed", code: "link_lost"), r.ask(.link, "resolve.play").done, "연동이 없는 앱"); try equal([], r.link.ran, "연동에 부탁한 것")
            _ = r.mac.took(); let all = try (0..<500).map { _ in try r.ask(.host, "common.none", judge: false).ms }; try equal([], r.mac.took(), "거절하면서 한 일")
            return "부탁하고 답을 듣기까지 " + spread(all)
        }
    }

    /// 기본 덱의 동작 하나하나가 맥에서 무엇을 하는가
    private static let deeds: [String: String] = [
        "windows": "누름 Ctrl+Up", "desktop": "누름 F11", "spaceLeft": "누름 Ctrl+Left", "spaceRight": "누름 Ctrl+Right", "search": "누름 Cmd+Space", "capture": "누름 Shift+Cmd+4", "record": "누름 Shift+Cmd+5", "lock": "누름 Ctrl+Cmd+Q", "emoji": "누름 Ctrl+Cmd+Space → 103",
        "play": "재생 키 16", "next": "재생 키 17", "previous": "재생 키 18", "dictate": "받아쓰기", "last": "앞으로 103 창 2",
        "left": "옮김 창 1 0 38 864 1010", "right": "옮김 창 1 864 38 864 1010", "maximize": "옮김 창 1 0 38 1728 1010", "minimize": "내림 창 1", "folder": "엶 " + FileManager.default.homeDirectoryForCurrentUser.path,
    ]
    static func host() throws -> String? {
        let mine = Packs.of("common")!.actions.filter { $0.value.host != nil && $0.value.os != "windows" }.map(\.key)
        try equal(Set(mine), Set(deeds.keys), "맥에서 하는 일의 목록")
        try Room.with({ $0.app = FakeMac.memo; $0.pane = FakeMac.pane(2) }) { r in
            let mac = r.mac; r.judge(exact: true); func back() { mac.stir { $0.pane = FakeMac.pane(1) }; rest(8); r.judge(exact: true); _ = mac.took() }
            for a in mine.sorted() {
                back(); let sent = ["누름", "재생"].contains { deeds[a]!.hasPrefix($0) }
                try equal(Done(sent ? "sent" : "done"), r.ask(.host, "common." + a).done, a); try equal([deeds[a]!], mac.took(), a)
            }
            // 맥이 받지 않으면 그렇다고 말한다.
            mac.turn { $0.takes = false; $0.opens = false; $0.raises = false; $0.dictates = false; $0.lands = { _ in nil } }
            for a in mine.sorted() where a != "minimize" { back(); try equal(["누름", "재생"].contains { deeds[a]!.hasPrefix($0) } ? Done("failed", code: "send_blocked") : refused, r.ask(.host, "common." + a).done, "\(a): 맥이 받지 않는다") }
            mac.turn { $0.takes = true; $0.opens = nil; $0.raises = true; $0.dictates = true; $0.lands = { $0 } }
            try equal(Done("sent"), r.ask(.host, "common.folder").done, "앞에 나왔는지 아직 모른다")
            func key(_ code: Int, _ flags: Int, on: Bool = true) -> [String: Any] { ["enabled": NSNumber(value: on), "value": ["type": "standard", "parameters": [NSNumber(value: 65535), NSNumber(value: code), NSNumber(value: flags)]] as [String: Any]] }
            // 맥이 앱을 켜느라 한참 말이 없으면 켜는 중이라고 먼저 답하고, 늦게 온 답은 버린다. 받아쓰기 메뉴가 늦었으면 정해 둔 조합이 있어도 누르지 않는다.
            mac.turn { $0.opens = true; $0.delay = 2600; $0.dictates = false; $0.table = ["164": key(2, 0x180000)] }; back(); let slow = ["folder", "last", "left", "minimize", "dictate"]; let late = Tally(), when = DispatchTime.now()
            for a in slow { r.runner.loop.post { r.desk.execute(.host, try! Room.action("common." + a)) { d in late.add(d == Done("sent") ? a : "\(a) \(d.state)"); late.add("답"); if DispatchTime.now().uptimeNanoseconds - when.uptimeNanoseconds > 2_800_000_000 { late.add("늦음") } } } }
            try until("늦은 답", 4000) { late["답"] == slow.count }; rest(900); try equal(slow.map { _ in 1 } + [slow.count, 0], slow.map { late[$0] } + [late["답"], late["늦음"]], "켜는 중이다"); try expect(!mac.took().contains { $0.hasPrefix("누름") }, "늦게 누르지 않는다")
            mac.turn { $0.opens = nil; $0.delay = 0; $0.dictates = true; $0.table = nil }
            r.setup.change { $0.folder = "/작업" }; _ = mac.took(); _ = try r.ask(.host, "common.folder"); try equal(["엶 /작업"], mac.took(), "정한 폴더")
            for ref in ["macos:blender", r.memo] { _ = try r.ask(.host, "host.open", ["ref": .text(ref)]) }; try equal(["엶 /A/Blender.app", "엶 /A/메모.app"], mac.took(), "앱 켜기")
            _ = try r.ask(.host, "host.output.open"); try equal(["엶 x-apple.systempreferences:com.apple.Sound-Settings.extension"], mac.took(), "소리 설정")

            // 사용자가 시스템 설정에서 바꾼 조합을 따른다. 끈 것은 누르지 않는다.
            mac.turn { $0.table = ["32": key(49, 0x80000), "64": key(3, 0x140000), "36": key(103, 0x800000, on: false), "79": key(123, 0x840000, on: false), "164": key(2, 0x180000)] }
            for (a, want) in ["windows": "누름 Opt+Space", "search": "누름 Ctrl+Cmd+F", "spaceRight": "누름 Ctrl+Right"] { back(); try equal(Done("sent"), r.ask(.host, "common." + a).done, a); try equal([want], mac.took(), a) }
            for a in ["desktop", "spaceLeft"] { back(); try equal(refused, r.ask(.host, "common." + a).done, "꺼 둔 \(a)"); try equal([], mac.took(), "꺼 둔 \(a)") }
            mac.turn { $0.table = ["32": key(126, 0x840000, on: false)]; $0.opens = true }; back(); try equal(Done("done"), r.ask(.host, "common.windows").done, "Mission Control의 키를 껐다"); try equal(["엶 /System/Applications/Mission Control.app"], mac.took(), "Mission Control의 키를 껐다")
            // 메뉴에 받아쓰기가 없는 앱에서는 정해 둔 조합을 누른다.
            mac.turn { $0.dictates = false; $0.table = ["164": key(2, 0x180000)] }; back(); try equal(Done("sent"), r.ask(.host, "common.dictate").done, "받아쓰기 조합"); try equal(["받아쓰기", "누름 Opt+Cmd+D"], mac.took(), "받아쓰기 조합")
            mac.turn { $0.table = nil }; back(); try equal(refused, r.ask(.host, "common.dictate").done, "받아쓰기 조합이 없다")

            // 수정 키가 눌려 있으면 다른 뜻이 된다. 허용이 없으면 앱을 여는 것 말고는 할 수 없다.
            mac.turn { $0.flags = 0x20102 }; for a in ["windows", "lock", "capture"] { back(); try equal(Done("cancelled", code: "modifiers_held", key: "Shift"), r.ask(.host, "common." + a).done, "\(a): Shift를 누르고 있다"); try equal([], mac.took(), a) }
            let opens = ["folder": "엶 /작업", "windows": "엶 /System/Applications/Mission Control.app", "capture": "엶 /System/Applications/Utilities/Screenshot.app", "record": "엶 /System/Applications/Utilities/Screenshot.app"]
            mac.turn { $0.flags = 0; $0.grant = .none; $0.dictates = true }; mac.ears.changed(); try until("허용이 풀린 것") { r.judge().input.lock == "permission_denied" }; _ = mac.took()
            for a in mine.sorted() { try equal(opens[a] == nil ? denied : Done("done"), r.ask(.host, "common." + a).done, "\(a): 허용이 없다"); try equal(opens[a].map { [$0] } ?? [], mac.took(), "\(a): 허용이 없을 때 한 일") }

            // 앞에 있는 앱만 골라 허용했다. 앱에 하는 일은 되고, 맥이 듣는 키는 누를 수 없다고 말한다.
            mac.turn { $0.grant = .some; $0.chosen = [FakeMac.memo.id]; $0.pane = FakeMac.pane(1) }; mac.ears.changed(); try until("고른 앱") { r.judge(exact: true).input.lock == nil }
            let inside = deeds.filter { ["emoji", "dictate", "left", "right", "maximize", "minimize", "last"].contains($0.key) }
            for a in mine.sorted() {
                back(); let did = opens[a] ?? inside[a]; try equal(did == nil ? denied : Done(a == "emoji" ? "sent" : "done"), r.ask(.host, "common." + a).done, "\(a): 고른 앱"); try equal(did.map { [$0] } ?? [], mac.took(), "\(a): 고른 앱에서 한 일")
            }
            mac.turn { $0.flags = 0x20102 }; back(); try equal(Done("cancelled", code: "modifiers_held", key: "Shift"), r.ask(.host, "common.emoji").done, "Shift를 누르고 있다"); mac.turn { $0.flags = 0; $0.dictates = false }; back(); try equal(denied, r.ask(.host, "common.dictate").done, "메뉴에 받아쓰기가 없다"); _ = mac.took()
            // 고르지 않은 앱이 앞에 있다.
            mac.turn { $0.chosen = [FakeMac.blender.id] }; mac.ears.stirred(); try until("고르지 않은 앱") { r.judge(exact: true).input.lock == "permission_denied" }; _ = mac.took()
            for a in mine.sorted() where a != "last" { try equal(opens[a] == nil ? denied : Done("done"), r.ask(.host, "common." + a).done, "\(a): 고르지 않은 앱"); try equal(opens[a].map { [$0] } ?? [], mac.took(), "\(a): 고르지 않은 앱에서 한 일") }
        }
        return "\(mine.count)가지"
    }

    /// macOS 27.3부터는 일부 앱만 골라 허용할 수 있다. 그때 맥에 넣은 키는 말없이 사라지므로, 고른 앱에는 직접 넣고 나머지는 까닭을 말한다.
    static func picked() throws -> String? {
        try Room.with({ $0.app = FakeMac.affinity; $0.grant = .some; $0.chosen = [FakeMac.affinity.id, FakeMac.blender.id] }) { r -> String? in
            let mac = r.mac, pad = try Pad(r); func show(_ a: Scene.App, _ n: Int? = 1, lock: String? = nil) throws { mac.stir { $0.app = a; $0.pane = n.map { FakeMac.pane($0) } }; let ref = r.programs.of(a).ref; try until("\(a.name): \(pad.now("focus").line) \(pad.now("input").line)") { pad.app == ref && pad.lock_ == lock }; rest(8); _ = mac.took() }
            func press(_ a: String) throws -> [String] { [try pad.press(a)] + mac.took() }
            try show(FakeMac.affinity); try equal(["sent", "누름 Cmd+S → 102"], press("common.save"), "고른 앱의 단축키"); try equal(["sent", "누름 B → 102"], press("affinity.brush"), "고른 앱의 글자 키"); try equal(["done", "옮김 창 1 0 38 864 1010"], press("common.left"), "고른 앱의 창")
            try show(FakeMac.blender); try equal("done", pad.press("blender.move"), "고른 앱의 연동"); try equal(["101 blender.move"], r.on { r.link.ran }, "고른 앱의 연동"); r.on { r.link.reply = { _ in Done("key") } }; try equal(["sent", "누름 G → 101"], press("blender.move"), "연동 대신 키")
            for a in ["common.play", "common.lock", "common.search"] { try equal(["cancelled permission_denied"], press(a), "맥이 듣는 키 \(a)") }
            // 고르지 않은 앱은 어느 앱인지 보이되 잠근다. 창을 몰라도 방금 쓰던 앱으로 돌아갈 수 있다.
            try show(FakeMac.memo, 5, lock: "permission_denied"); for a in ["common.save", "common.left"] { try equal(["cancelled permission_denied"], press(a), "고르지 않은 앱에 \(a)") }
            try equal(["done", "앞으로 101 창 1"], press("common.last"), "고르지 않은 앱에서 돌아가기"); try show(FakeMac.affinity, 2); try equal(["done", "앞으로 103 없음"], press("common.last"), "고르지 않은 앱으로 돌아가기")
            // Finder를 고르지 않았으면 화면에 보이는 창으로 바탕 화면인지 안다.
            try show(FakeMac.finder, 6, lock: "permission_denied"); mac.stir { $0.pane = nil }; try until("바탕 화면") { pad.app == nil && pad.lock_ == nil }
            // 새 단축키는 모든 앱을 허용해야 기록할 수 있다. 기다리게 하지 않고 말한다.
            let n = pad.count; pad.say(["t": "record", "req": 1, "label": "내 단축키", "ref": .null]); let no = try pad.hear("거절", from: n, ms: 1000) { $0.str("t") == "record.state" && $0.str("state") != "waiting" }; try equal("failed permission_denied", no.str("state") + " " + no.str("code"), "기록")
            // 쓰는 도중에 고르거나 거둔다. 다음에 물을 때부터 따른다.
            try show(FakeMac.affinity); mac.stir { $0.chosen = [] }; try until("거둔 앱") { pad.lock_ == "permission_denied" }; try equal(["cancelled permission_denied"], press("common.save"), "거둔 앱")
            mac.turn { $0.grant = .all }; try until("모두 허용한 것", 1200) { pad.lock_ == nil }; rest(8); _ = mac.took(); try equal(["sent", "누름 Cmd+S → 102"], press("common.save"), "모두 허용한 뒤"); try equal(["sent", "재생 키 16"], press("common.play"), "모두 허용한 뒤의 재생 키"); return nil
        }
    }

    /// 태블릿이 받은 표에서 잠긴 일과, 부탁했을 때 허용이 없어 하지 못하는 일이 같다. 보이는 까닭과 거절하는 까닭이 다르면 안 된다.
    static func barred() throws -> String? {
        let mine = Packs.of("common")!.actions.filter { $0.value.host != nil && $0.value.scope == "host" && $0.value.os != "windows" }.map(\.key).sorted(); try expect(mine.count > 12, "컴퓨터에 하는 일의 목록")
        // 허용이 없는 채로 켜지면 처음부터 잠겨 있다.
        _ = try Room.with({ $0.app = FakeMac.affinity; $0.grant = .none }) { r -> String? in
            let pad = try Pad(r), vias = pad.all().filter { $0.str("t") == "map" }.compactMap { $0["items"]?["common.lock"]?.str("via") }; try expect(!vias.isEmpty && Set(vias) == ["none"], "허용 없이 켜진 표: \(vias)"); return nil
        }
        return try Room.with({ $0.app = FakeMac.affinity; $0.chosen = [FakeMac.affinity.id] }) { r -> String? in
            let mac = r.mac, pad = try Pad(r); func table() -> Json { pad.all().last { $0.str("t") == "map" && $0["ref"]?.text == "macos:affinity" }?["items"] ?? .null }
            func shut(_ a: String) -> Bool { let i = table()["common." + a]; return i?["via"] == "none" && i?["code"] == "permission_denied" }
            for g in [Grant.some, .none, .all] {
                mac.turn { $0.grant = g }; try until("\(g)에 맞는 표", 1500) { shut("lock") == (g != .all) && shut("last") == (g == .none) }; r.judge(exact: true)
                for a in mine {
                    let done = try r.ask(.host, "common." + a).done; try equal(shut(a), done == Done("cancelled", code: "permission_denied"), "\(g) \(a): \(done)")
                    if shut(a) { try equal("cancelled permission_denied", pad.press("common." + a), "\(g) \(a)를 눌렀을 때"); try equal("none", table()["common." + a]?.str("via"), "\(g) \(a)") } else { try equal("host", table()["common." + a]?.str("via"), "\(g) \(a)") }
                }
            }
            // 새로 이어진 태블릿은 처음부터 잠긴 표를 받는다.
            mac.turn { $0.grant = .some }; try until("거둔 허용", 1500) { shut("lock") }; pad.leave(); let n = pad.count; try pad.greet(); try equal(["none"], Set(pad.all(from: n).filter { $0.str("t") == "map" }.compactMap { $0["items"]?["common.lock"]?.str("via") }), "새로 받은 표")
            // 달라진 것이 이것뿐이어도 곧바로 알린다.
            let now = r.host { h -> Int in h.bar([]); return pad.count }; try expect(!shut("lock"), "풀린 것을 바로 알리지 않았다"); r.host { $0.bar([]) }; try equal(now, pad.count, "그대로인데 또 보냈다"); return nil
        }
    }

    static func panes() throws -> String? {
        try Room.with({ $0.app = FakeMac.memo }) { r -> String? in
            let mac = r.mac; func go(_ a: String) throws -> [String] { mac.ears.stirred(); rest(8); r.judge(exact: true); _ = mac.took(); try equal(Done("done"), r.ask(.host, "common." + a).done, a); return mac.took() }
            // 화면 전체에 맞춘 창을 다시 맞추면 앞의 자리로 돌아간다. 글자 크기에 맞춰 스스로 줄이는 앱도 그렇다.
            mac.turn { $0.lands = { Box($0.x, $0.y, $0.width - 11, $0.height - 7) } }
            try equal(["옮김 창 1 0 38 1728 1010"], go("maximize"), "전체"); try equal(["옮김 창 1 100 80 1200 700"], go("maximize"), "되돌리기")
            mac.turn { $0.lands = { $0 } }; try equal(["옮김 창 1 0 38 864 1010"], go("left"), "왼쪽"); try equal(["옮김 창 1 0 38 1728 1010"], go("maximize"), "왼쪽에서 전체로"); try equal(["옮김 창 1 0 38 864 1010"], go("maximize"), "왼쪽으로 되돌리기")
            // 창이 더 많이 걸친 화면에 맞춘다.
            mac.turn { $0.screens.append(Panes.Screen(whole: Box(1728, -100, 2560, 1440), visible: Box(1728, -75, 2560, 1415))); $0.pane = FakeMac.pane(3, Box(1500, 100, 900, 500)) }
            try equal(["옮김 창 3 3008 -75 1280 1415"], go("right"), "둘째 화면")
            // 창이 없거나 자리를 말하지 않는 앱
            for pane in [nil, FakeMac.pane(4, nil)] { mac.stir { $0.pane = pane }; rest(8); r.judge(exact: true); _ = mac.took(); try equal(refused, r.ask(.host, "common.left").done, "옮길 수 없는 창"); try equal([], mac.took(), "옮길 수 없는 창") }
            return nil
        }
    }

    static func last() throws -> String? {
        try Room.with({ $0.app = FakeMac.memo; $0.pane = FakeMac.pane(1) }) { r -> String? in
            let mac = r.mac; func show(_ a: Scene.App?, _ n: Int?) { mac.stir { $0.app = a; $0.pane = n.map { FakeMac.pane($0) } }; rest(8); r.judge(exact: true); _ = mac.took() }
            func go() throws -> (Done, [String]) { let d = try r.ask(.host, "common.last").done; return (d, mac.took()) }
            show(FakeMac.memo, 1); try expect(try go() == (Done("cancelled", code: "no_window"), []), "앞서 쓰던 창이 없다")
            show(FakeMac.affinity, 2); show(FakeMac.blender, 3); try expect(try go() == (Done("done"), ["앞으로 102 창 2"]), "바로 앞에 쓰던 창")
            mac.turn { $0.closed = ["창 2"] }; try expect(try go() == (Done("done"), ["앞으로 103 창 1"]), "닫힌 창은 건너뛴다")
            mac.turn { $0.closed = []; $0.stuck = ["창 2"] }; try expect(try go() == (Done("done"), ["앞으로 102 창 2", "앞으로 103 창 1"]), "닫혔는데 목록에 남은 창"); mac.turn { $0.stuck = ["창 1", "창 2"] }; try expect(try go() == (refused, ["앞으로 102 창 2", "앞으로 103 창 1"]), "가져올 창이 없다"); mac.turn { $0.stuck = [] }
            // 작업 전환을 알리는 말이 빠졌어도 지금 앞에 있는 창으로 다시 가지 않는다.
            mac.turn { $0.closed = []; $0.app = FakeMac.affinity; $0.pane = FakeMac.pane(2) }; rest(35); let d = try r.ask(.host, "common.last", judge: false).done; try expect(d == Done("done") && mac.took() == ["앞으로 101 창 3"], "알림이 빠졌다: \(d)")
            // 바탕 화면에서는 마지막에 쓰던 창이다.
            show(FakeMac.finder, nil); try equal("앞으로 102 창 2", go().1.first, "바탕 화면에서"); return nil
        }
    }

    // ── 판단과 실행의 사이 ──

    /// 판단하고 나서 앞의 것이 달라졌다. 맥의 알림은 오지 않는다.
    private static let shifts: [(String, (inout FakeMac.World) -> Void, String)] = [
        ("같은 앱의 다른 창", { $0.pane = FakeMac.pane(9) }, "focus_changed"), ("다른 앱", { $0.app = FakeMac.memo; $0.pane = FakeMac.pane(8) }, "focus_changed"), ("바탕 화면", { $0.app = FakeMac.finder; $0.pane = nil }, "focus_changed"),
        ("펼친 메뉴", { $0.menu = true }, "dialog_open"), ("대화상자", { $0.pane = FakeMac.pane(1, modal: true) }, "dialog_open"), ("Spotlight", { $0.app = FakeMac.spotlight; $0.pane = nil }, "dialog_open"), ("이 프로그램의 창", { $0.app = FakeMac.own; $0.pane = FakeMac.pane(7) }, "dialog_open"),
        ("비밀번호 칸", { $0.field = .secret }, "secure_input"),
    ]
    static func moves() throws -> String? {
        var tried = 0
        try Room.with({ $0.app = FakeMac.affinity }) { r in
            let mac = r.mac, pad = try Pad(r), text: (String, (inout FakeMac.World) -> Void, String) = ("글자 칸", { $0.field = .text }, "text_input")
            /// 손대지 않은 세상으로 돌아가 태블릿이 그 모습을 볼 때까지 기다린다.
            func calm(_ app: Scene.App) throws { mac.stir { $0.app = app; $0.pane = FakeMac.pane(1); $0.menu = false; $0.field = .none }; let ref = r.programs.of(app).ref; try until("\(ref)이 앞에 나온 것: \(pad.now("focus").line) \(pad.now("input").line)") { pad.app == ref && pad.lock_ == nil && pad.now("input")["text"] == false && pad.holds }; rest(8); _ = mac.took(); r.link.ran = [] }
            // 단축키(다시 묻지 않고 판단한다), 글자가 될 수 있는 키(판단하면서 묻는다), 앱 안에서 하는 일, 창을 옮기는 일
            for (app, action, all) in [(FakeMac.affinity, "common.save", shifts), (FakeMac.affinity, "affinity.brush", shifts + [text]), (FakeMac.blender, "blender.move", shifts + [text]), (FakeMac.affinity, "common.left", shifts)] as [(Scene.App, String, [(String, (inout FakeMac.World) -> Void, String)])] {
                try calm(app); let good = try pad.press(action); try expect(["sent", "done"].contains(good), "\(action): \(good)"); try expect(!mac.took().isEmpty || !r.link.ran.isEmpty, "\(action)을 하지 않았다")
                for (what, change, code) in all {
                    // 태블릿은 달라지기 전의 모습을 보고 눌렀다.
                    try calm(app); var seen = pad.now("focus"); mac.turn(change); let got = try pad.press(action, seeing: seen); tried += 1
                    try equal("cancelled " + code, got, "\(action) 앞에서 \(what)"); try expect(mac.took().isEmpty && r.link.ran.isEmpty, "\(action) 앞에서 \(what): 그래도 했다")
                    // 앞 창을 읽은 바로 뒤, 글자 칸을 묻기 바로 앞에서 달라진다.
                    if action.hasPrefix("common") { continue }
                    try calm(app); rest(10); seen = pad.now("focus"); mac.next(change); let late = try pad.press(action, seeing: seen); tried += 1
                    try expect(late.hasPrefix("cancelled"), "\(action) 판단하는 사이의 \(what): \(late)"); try expect(mac.took().isEmpty && r.link.ran.isEmpty, "\(action) 판단하는 사이의 \(what): 그래도 했다")
                }
            }
            // 글자 칸에 있어도 Cmd가 든 단축키는 간다.
            try calm(FakeMac.affinity); mac.turn { $0.field = .text }; try equal("sent", pad.press("common.save"), "글자 칸에서 저장"); try equal(["누름 Cmd+S → 102"], mac.took(), "글자 칸에서 저장")
            // 연동이 지금은 키로 받겠다고 답하는 사이에 달라진다.
            for (what, change, code) in shifts + [text] {
                r.on { r.link.reply = { _ in nil } }; try calm(FakeMac.blender); let n = pad.count, i = pad.send("blender.move"); try until("연동에 간 것") { r.on { r.link.waiting.count == 1 } }
                mac.turn(change); r.runner.loop.post { r.link.waiting.removeFirst()(Done("key")) }; tried += 1
                try equal("cancelled " + code, pad.result(i, from: n), "연동의 답을 기다리는 사이의 \(what)"); try equal([], mac.took(), "연동의 답을 기다리는 사이의 \(what)")
            }
        }
        return "\(tried)번"
    }

    /// 앞에 있다고 알려진 앱이 아닌 것이 키를 받을 때가 있다. 묻는 사이에 스쳐 간 앱도 그렇게 보인다.
    static func passing() throws -> String? {
        try Room.with({ $0.app = FakeMac.affinity }) { r -> String? in
            let mac = r.mac, pad = try Pad(r)
            func calm() throws { mac.stir { $0 = FakeMac.World(); $0.app = FakeMac.affinity }; try until("Affinity") { pad.app == "macos:affinity" && pad.lock_ == nil && pad.holds }; rest(8); _ = mac.took() }
            // 메모가 앞에 나왔는데 묻는 사이에만 Affinity가 스쳐 갔다. 키를 받을 것은 메모다.
            let memo: (inout FakeMac.World) -> Void = { $0.app = FakeMac.memo; $0.pane = FakeMac.pane(8) }
            for action in ["common.save", "affinity.brush"] {
                try calm(); let seen = pad.now("focus"); mac.turn(memo); mac.next({ $0.app = FakeMac.affinity; $0.pane = FakeMac.pane(1) }, then: memo)
                let got = try pad.press(action, seeing: seen); try expect(got.hasPrefix("cancelled"), "\(action) 앞에서 스쳐 간 앱: \(got)"); try equal([], mac.took(), "\(action): 메모에 들어간 키")
            }
            // 다른 앱의 작은 창이 떠서 키를 받는 것은 잇달아 같은 답이 오므로 그 자리에서 믿는다. 닫히면 곧바로 앞의 앱이다.
            if RuntimeTrials.crowd == 1 { try calm(); mac.turn { $0.above = FakeMac.memo; $0.pane = FakeMac.pane(8) }; try equal(nil, r.judge(exact: true).input.lock, "작은 창이 뜬 바로 뒤에 묻는다") }
            try calm(); let n = pad.count; mac.stir { $0.above = FakeMac.memo; $0.pane = FakeMac.pane(8) }; try until("작은 창의 앱") { pad.app == r.memo && pad.lock_ == nil && pad.holds }; rest(8); _ = mac.took()
            if RuntimeTrials.crowd == 1 { try equal([], pad.all(from: n).compactMap { $0["input"]?["lock"]?.text }, "작은 창이 뜨는 동안 잠갔다") }
            try equal("sent", pad.press("common.save"), "작은 창에"); try equal(["누름 Cmd+S → 103"], mac.took(), "작은 창에")
            let seen = pad.now("focus"); mac.turn { $0.above = nil; $0.pane = FakeMac.pane(1) }; try equal("cancelled focus_changed", pad.press("common.save", seeing: seen), "작은 창이 닫힌 뒤"); try equal([], mac.took(), "작은 창이 닫힌 뒤")
            return nil
        }
    }

    static func late() throws -> String? {
        try Room.with({ $0.app = FakeMac.affinity }) { r in
            let mac = r.mac, pad = try Pad(r); func awake() throws { mac.stir { $0.slow = 0; $0.mute = false; $0.app = FakeMac.affinity; $0.pane = FakeMac.pane(1) }; try until("다시 답하는 앱") { pad.app == "macos:affinity" && pad.lock_ == nil && pad.holds }; rest(8); _ = mac.took() }
            // 앱이 바빠서 답이 늦다. 앞에 있는 앱이 그대로면 단축키는 진짜 키보드로 누른 것처럼 간다. 글자가 될 수 있는 키는 보내지 않는다.
            try awake(); mac.turn { $0.slow = 300 }; let from = DispatchTime.now(); try equal("sent", pad.press("common.save"), "바쁜 앱에 단축키"); let took = Double(DispatchTime.now().uptimeNanoseconds - from.uptimeNanoseconds) / 1e6; try expect(took < Double(110 * RuntimeTrials.crowd), "기다린 시간 \(took)")
            try equal(["누름 Cmd+S → 102"], mac.took(), "바쁜 앱에 단축키"); try equal("cancelled app_busy", pad.press("affinity.brush"), "바쁜 앱에 글자 키"); try equal([], mac.took(), "바쁜 앱에 글자 키")
            // 바쁜 사이에 다른 앱이 앞에 나왔다.
            try awake(); mac.turn { $0.slow = 300; $0.app = FakeMac.memo }; try expect(try pad.press("common.save").hasPrefix("cancelled"), "바쁜 사이에 바뀐 앱"); try equal([], mac.took(), "바쁜 사이에 바뀐 앱")
            // 앞서 묻던 것의 답이 기다리는 사이에 왔으면 그것을 쓴다. 여러 벌을 한꺼번에 돌리면 그 사이에 오지 못하기도 한다.
            try awake(); mac.stir { $0.slow = 90; $0.menu = true }; rest(40); let met = try pad.press("common.save"); try expect(met == "cancelled dialog_open" || RuntimeTrials.crowd > 1 && met == "sent", "늦게 온 답에 메뉴가 펼쳐져 있다: \(met)"); mac.turn { $0.menu = false }
            // 연동이 키로 받겠다고 하는 사이에 앱이 바빠졌다.
            r.on { r.link.reply = { _ in nil } }; mac.stir { $0.slow = 0; $0.app = FakeMac.blender }; try until("Blender") { pad.app == "macos:blender" && pad.lock_ == nil }; rest(320); let before = pad.count, i = pad.send("blender.move"); try until("연동에 간 것") { r.on { r.link.waiting.count == 1 } }
            mac.turn { $0.slow = 200 }; r.runner.loop.post { r.link.waiting.removeFirst()(Done("key")) }; try equal("cancelled app_busy", pad.result(i, from: before), "바쁜 앱에 글자 키로"); try equal([], mac.took().filter { $0.hasPrefix("누름") }, "바쁜 앱에 글자 키로")
            // 글자 칸이 열려 있는지 알 수 없으면 연동에도 부탁하지 않는다.
            r.on { r.link.reply = { _ in Done("done") } }; mac.stir { $0.slow = 0 }; rest(320); r.link.ran = []; mac.turn { $0.slow = 200 }; try equal("cancelled app_busy", pad.press("blender.move"), "바쁜 앱의 연동"); try equal([], r.link.ran, "바쁜 앱의 연동")
            // 앱이 다시 답하면 곧바로 믿는다. 방금 늦었다고 거절하지 않는다.
            try awake(); rest(320); mac.turn { $0.slow = 90 }; _ = try pad.press("common.save"); rest(60); mac.stir { $0.slow = 0 }; rest(20); try equal("sent", pad.press("affinity.brush"), "다시 답하는 앱에 글자 키")
            // 한 번 늦은 것으로 잠그지 않는다. 1초 넘게 답이 없으면 잠그고, 답이 오면 곧바로 연다.
            try awake(); let n = pad.count; mac.stir { $0.slow = 250; $0.mute = true }; rest(500); try expect(!pad.all(from: n).contains { $0["input"]?["lock"]?.text != nil }, "한두 번 늦었다고 잠갔다")
            try until("오래 답하지 않으면 잠그기", 2500) { pad.lock_ == "app_busy" }; try equal("macos:affinity", pad.app, "잠근 동안의 앱"); mac.turn { $0.slow = 0; $0.mute = false }
            try until("답이 오면 열기", 700) { pad.lock_ == nil }
            // 판단하는 줄은 정한 만큼만 기다리고, 방금도 늦은 앱이면 또 기다리지 않는다.
            mac.turn { $0.slow = 400; $0.mute = true }; rest(1450); func time() -> Double { let a = DispatchTime.now(); r.judge(); return Double(DispatchTime.now().uptimeNanoseconds - a.uptimeNanoseconds) / 1e6 }
            let first = time(), again = (0..<5).map { _ in time() }.max()!; try expect(first < Double(80 * RuntimeTrials.crowd) && again < Double(25 * RuntimeTrials.crowd), "판단하는 데 \(first), 잇달아 \(again) ms"); try awake()
            return String(format: "늦은 앱에 단축키까지 %.0f ms", took)
        }
    }

    // ── 읽기 ──

    static func reads() throws -> String? {
        try Room.with { r -> String? in
            let mac = r.mac; func see(_ app: Scene.App, _ f: Scene.Field) -> Input { mac.turn { $0.app = app; $0.pane = FakeMac.pane(1); $0.field = f }; rest(8); return r.judge(exact: true).input }
            for app in [FakeMac.blender, FakeMac.affinity, FakeMac.memo] {
                try equal(Input(text: true, ime: false, lock: nil), see(app, .text), "\(app.name)의 글자 칸"); try equal(Input(text: false, ime: false, lock: nil), see(app, .none), "\(app.name)의 빈 곳"); try equal(Input(text: true, ime: false, lock: "secure_input"), see(app, .secret), "\(app.name)의 비밀번호 칸")
                // 어느 칸에 있는지 말하지 않는 앱은 쓰는 중으로 본다. 화면을 스스로 그리는 Blender는 그러면 쓸 수 없다.
                try equal(app.id != FakeMac.blender.id, see(app, .unknown).text, "\(app.name)이 말하지 않는다")
            }
            mac.turn { $0.ime = true }; try equal(Input(text: false, ime: true, lock: nil), see(FakeMac.affinity, .none), "한글 입력"); mac.turn { $0.ime = false }
            let f = r.judge().front; try expect(f?.ref == "macos:affinity" && f?.name == "Affinity" && f?.pack == "affinity" && f?.link == "none" && f?.mode == nil, "앞의 앱 \(String(describing: f))")
            _ = see(FakeMac.blender, .none); let b = r.judge().front; try expect(b?.link == "on" && b?.mode == "OBJECT", "연동이 말한 모드 \(String(describing: b))"); try equal(nil, see(FakeMac.finder, .none).lock, "Finder의 창"); mac.stir { $0.pane = nil }; try until("바탕 화면에는 앱이 없다", 200) { r.judge().front == nil }
            for (flags, want) in [(0, []), (0x20102, ["Shift"]), (0x140109, ["Ctrl", "Cmd"]), (0x10100, []), (0x810100, [])] as [(UInt64, [String])] { mac.turn { $0.flags = flags }; try equal(want, r.on { r.desk.held() }, "눌린 수정 키 \(String(flags, radix: 16))") }; mac.turn { $0.flags = 0 }

            // 화면이 잠기거나 꺼졌다. 잠긴 동안에는 앞 창을 묻지 않는다.
            try equal("ready", r.on { r.desk.screen() }, "켜진 화면"); let pad = try Pad(r); mac.turn { $0.dark = true }; mac.ears.changed(); try until("꺼진 화면") { pad.now("screen") == "asleep" }; mac.stir { $0.app = FakeMac.blender; $0.pane = FakeMac.pane(1) }; rest(20); mac.turn { $0.dark = false; $0.locked = true }; mac.ears.changed(); try until("잠긴 화면") { pad.now("screen") == "locked" }
            rest(20); let asked = mac.count("물음"); mac.ears.stirred(); rest(600); try expect(mac.count("물음") - asked <= 1, "잠긴 동안 \(mac.count("물음") - asked)번 물었다"); let shut = r.judge(exact: true); try expect(shut.front == nil && shut.input == Input(text: false, ime: false, lock: nil), "잠긴 동안 \(shut)"); try expect(try pad.press("common.lock").hasPrefix("cancelled"), "잠긴 화면에서 한 일")
            mac.turn { $0.locked = false; $0.app = FakeMac.blender; $0.pane = FakeMac.pane(1) }; mac.ears.changed(); try until("풀린 화면") { pad.now("screen") == "ready" && pad.app == "macos:blender" }
            // 허용이 풀리면 어느 앱인지는 보이되 잠근다. 알리지 않아도 박자가 안다.
            mac.turn { $0.grant = .none }; try until("허용이 풀린 것", 1200) { pad.lock_ == "permission_denied" && pad.app == "macos:blender" }; mac.turn { $0.grant = .all }; try until("다시 허용한 것", 1200) { pad.lock_ == nil }
            // 연동과 설치된 앱
            func link() -> String? { r.on { r.desk.apps().first { $0.pack == "blender" }?.link } }
            try equal("on", link(), "이어진 연동"); for (state, want) in [("not_installed", "setup"), ("not_found", nil), ("failed", "off"), ("off", "off"), ("installed", "wait"), ("outdated", "wait"), ("connected", "wait")] as [(String, String?)] { r.on { r.link.up = false; r.link.card = LinkCard("blender", "Blender", state) }; try equal(want, link(), state) }
            for (state, want) in [("installed", "off"), ("outdated", "off"), ("not_installed", "setup")] { r.on { r.link.card = LinkCard("blender", "Blender", state, steps: Text("할 일", "To do")) }; try equal(want, link(), "할 일이 남은 \(state)") }
            try equal(nil, r.on { r.desk.apps().first { $0.pack == "affinity" }?.link }, "연동이 없는 앱"); try expect(r.on { r.desk.metrics() } != nil, "부하"); r.setup.change { $0.metrics = false }; try expect(r.on { r.desk.metrics() } == nil, "보내지 않기로 한 부하")
            try equal("laptop", r.desk.card.form, "노트북"); try equal(["127.0.0.1:47611"], r.desk.addresses(), "주소"); return nil
        }
    }

    // ── 이 컴퓨터에서 답하기 ──

    private static let shift: UInt16 = 0xE1, k: UInt16 = 0x0E
    /// 공유 허브와 그 아래의 키보드. 자리는 USB 규격의 번호를 흉내 냈다.
    private static let hub = Ports.Fact(at: 0x0110_0000, vendor: 0x1111, product: 0x0001, kind: 9, name: "Hub", parts: [.init(9, 0, 0)]), board = Ports.Fact(at: 0x0112_0000, vendor: 0x2222, product: 0x0002, kind: 0, name: "Keyboard", parts: [.init(3, 1, 1)])
    private static let shared: Json = .object(["boundary": Boundary(cal: "cal-1", basis: "hub", keyboards: [.init(id: "1120000|2222:0002", product: "2222:0002", only: true)], speakers: [], hub: .init(id: "1100000|1111:0001", product: "1111:0001", only: true))])

    static func confirms() throws -> String? {
        try Room.with(host: shared, { $0.usb = [1: hub, 2: board] }) { r in
            let mac = r.mac, pad = try Pad(r); try until("공유 허브") { pad.now("usb")["hub"] == "present" && pad.now("usb")["keyboard"] == "on_path" }
            func tap(_ all: (UInt16, Bool)..., at: UInt32? = board.at) { for (key, up) in all { mac.ears.key(key, up, at) }; rest(20) }
            func open() throws { try pad.take(basis: "manual"); try until("듣기") { mac.took().last == "듣기" } }
            try open(); tap((shift, false), (k, false), (k, true), (shift, true)); try expect(!pad.holds, "대문자를 쓴 것은 확인이 아니다"); tap((shift, false), (shift, true), at: nil); try expect(!pad.holds, "내장 키보드로는 공유 키보드가 여기 있다는 증거가 되지 않는다")
            mac.turn { $0.flags = 0x100108 }; tap((shift, false), (shift, true)); try expect(!pad.holds, "묻기 전부터 Cmd를 누르고 있었다"); mac.turn { $0.flags = 0 }
            let from = DispatchTime.now(); mac.ears.key(shift, false, board.at); mac.ears.key(shift, true, board.at); try until("공유 키보드로 확인") { pad.holds }; let ms = Double(DispatchTime.now().uptimeNanoseconds - from.uptimeNanoseconds) / 1e6
            try equal("듣기 끝", mac.took().last, "답을 받으면 그만 듣는다"); tap((shift, false), (shift, true)); try expect(pad.holds, "묻지 않을 때의 Shift")
            // 누르고 있던 채로 물으면 그때 떼는 것은 세지 않는다.
            pad.say(["t": "lease.release", "epoch": 2]); rest(20); mac.turn { $0.flags = 0x20102 }; try open(); mac.turn { $0.flags = 0 }; tap((shift, true)); try expect(!pad.holds, "묻기 전부터 누르고 있던 Shift"); tap((shift, false), (shift, true)); try until("다시 눌러 확인") { pad.holds }
            // 누른 채로 물음이 끝났다. 떼는 것은 듣지 못했지만 다음에 물을 때 헷갈리지 않는다.
            pad.say(["t": "lease.release", "epoch": 3]); rest(20); try open(); mac.ears.key(k, false, board.at); mac.ears.key(shift, false, board.at); rest(20); pad.say(["t": "lease.release", "epoch": 4]); try until("그만 듣기") { mac.took().last == "듣기 끝" }; try open(); tap((shift, false), (shift, true)); try until("앞의 것을 잊고 확인", 500) { pad.holds }
            // 허브가 떠나면 곧바로 안다. 같은 자리에 다시 꽂힌 것도 안다.
            var n = pad.count; mac.turn { $0.usb = [:] }; mac.ears.plugged(); try pad.hear("떠난 허브", from: n, ms: 300) { $0["usb"]?["hub"] == "absent" }; n = pad.count; mac.turn { $0.usb = [3: hub, 4: board] }; mac.ears.plugged(); try pad.hear("돌아온 허브", from: n, ms: 300) { $0["usb"]?["hub"] == "present" }
            let gen = pad.now("usb")["gen"]!.int!; mac.turn { $0.usb = [5: hub, 6: board] }; mac.ears.plugged(); try until("다시 꽂힌 것") { pad.now("usb")["gen"]!.int! > gen }
            // 알림이 빠져도 1초 안에 안다.
            mac.turn { $0.usb = [:] }; try until("알리지 않고 떠난 허브", 1300) { pad.now("usb")["hub"] == "absent" }; return String(format: "Shift를 뗀 뒤 자격까지 %.1f ms", ms)
        }
    }

    static func records() throws -> String? {
        try Room.with({ $0.app = FakeMac.affinity }) { r -> String? in
            let mac = r.mac, pad = try Pad(r), cmd: UInt16 = 55, letter: UInt16 = 40, enter: UInt16 = 36, esc: UInt16 = 53; var req = 0
            func ask(_ ref: Json) throws { req += 1; let n = pad.count, q = req; pad.say(["t": "record", "req": .int(Int64(q)), "label": "내 단축키", "ref": ref]); try pad.hear("기다리는 중", from: n) { $0.str("t") == "record.state" && $0.str("state") == "waiting" }; try until("기록 시작") { mac.recorder != nil } }
            func type(_ all: Combination.Stroke...) throws { for s in all { try expect(mac.recorder?.feed(s) == true, "기록하는 동안의 키가 앱에 갔다: \(s)") } }
            func done() throws -> Json { let n = pad.all().lastIndex { $0.str("t") == "record.state" && $0.str("state") == "waiting" }!; let m = try pad.hear("기록의 끝", from: n + 1) { $0.str("t") == "record.state" }; try until("기록 끝") { mac.recorder == nil }; return m }
            try ask("macos:affinity"); try type(.flags(cmd, 0x100108), .down(letter), .up(letter), .flags(cmd, 0x100)); try type(.down(enter)); let m = try done(); try equal("saved Cmd+K", m.str("state") + " " + m.str("chord"), "기록"); let id = m.str("action")
            try until("새 표") { pad.all().last { $0.str("t") == "map" && $0["ref"]?.text == "macos:affinity" }?["items"]?[id] != nil }; rest(20); _ = mac.took(); try equal("sent", pad.press(id), "기록한 단축키"); try equal(["누름 Cmd+K → 102"], mac.took(), "기록한 단축키")
            try ask(.null); try type(.flags(cmd, 0x100108), .down(letter), .up(letter), .flags(cmd, 0x100)); try type(.down(esc)); try equal("denied", done().str("state"), "취소")
            // 키를 읽도록 허용되지 않았으면 기다리게 하지 않고 까닭을 말한다.
            mac.turn { $0.records = false }; req += 1; let n = pad.count; pad.say(["t": "record", "req": .int(Int64(req)), "label": "내 단축키", "ref": .null]); let no = try pad.hear("거절", from: n, ms: 1000) { $0.str("t") == "record.state" && $0.str("state") != "waiting" }
            try equal("failed permission_denied", no.str("state") + " " + no.str("code"), "허용되지 않은 기록"); mac.turn { $0.records = true }
            // 기록하다가 허용을 거두면 길목에서 곧바로 비키고 까닭을 말한다. 그대로 서 있으면 맥의 키보드가 모두 막힐 수 있다.
            for g in [Grant.none, .some] {
                try ask(.null); mac.turn { $0.grant = g }; let from = Date(), lost = try done(); try expect(Date().timeIntervalSince(from) < 1.2, "늦게 비켰다"); try equal("failed permission_denied", lost.str("state") + " " + lost.str("code"), "기록하다가 \(g)로 바꾼 허용")
                mac.turn { $0.grant = .all }; try until("다시 허용한 것", 1500) { pad.lock_ == nil }
            }
            // 태블릿이 그만두면 키가 곧바로 앱에 간다.
            try ask(.null); pad.say(["t": "record.cancel", "req": .int(Int64(req))]); try until("기록 끝") { mac.recorder == nil }; return nil
        }
    }

    // ── 박자 ──

    static func dozes() throws -> String? {
        try Room.with { r in
            let mac = r.mac, pad = try Pad(r); func screen() -> String { r.on { r.desk.screen() } }
            var n = pad.count; mac.ears.sleep(); try pad.hear("잠든다는 말", from: n, ms: 500) { $0.str("t") == "bye" && $0.str("code") == "asleep" }; try equal("asleep", screen(), "절전에 들어간다"); rest(600); try equal("asleep", screen(), "아직 잠들지 않았다")
            // 그사이에 다시 붙은 태블릿은 자격을 얻지 못한다.
            _ = mac.took(); pad.leave(); try pad.greet(lease: false); n = pad.count; pad.say(["t": "lease.request", "epoch": 9, "basis": "single"]); try equal("host_asleep", pad.hear("거절", from: n) { $0.str("t") == "lease.refused" }.str("code"), "잠드는 컴퓨터"); try expect(!mac.took().contains { $0.hasPrefix("누름") }, "잠드는 동안의 키")
            mac.ears.wake(); try until("깨어난 화면", 500) { screen() == "ready" }
        }
        // 잠들지 못했는데 깨어났다는 말도 오지 않으면 스스로 풀린다.
        return try Room.with(doze: 3) { r in
            let pad = try Pad(r), from = Date(); r.mac.ears.sleep(); try until("잠드는 화면", 500) { r.on { r.desk.screen() } == "asleep" }; pad.leave(); let n = pad.count; try pad.greet(lease: false); try pad.hear("그사이에 붙은 태블릿", from: n, ms: 500) { $0["screen"] == "asleep" }
            try until("스스로 풀리기", 3000) { r.on { r.desk.screen() } == "ready" }; let ms = Date().timeIntervalSince(from) * 1000; try expect(ms > 400, "\(ms) ms 만에 풀렸다"); try until("태블릿도 곧바로 안다", 100) { pad.now("screen") == "ready" }; return String(format: "잠들지 못하면 %.0f ms(박자 3번)", ms)
        }
    }

    static func beats() throws -> String? {
        try Room.with { r -> String? in
            /// 셋이 될 때까지 지켜본다. 붐벼서 늦는 것은 괜찮지만 정한 것보다 잦으면 안 된다.
            func paced(_ what: String, _ kinds: [String]) throws {
                let from = kinds.map(r.mac.count), t = Uptime.now(); try until(what, 3000) { zip(kinds, from).allSatisfy { r.mac.count($0) - $1 >= 3 } }
                let took = Int(Uptime.now() - t); for (k, n) in zip(kinds, from) { let c = r.mac.count(k) - n; try expect(c <= took / 250 + 2, "\(what): \(took) ms 동안 \(k) \(c)번") }
            }
            let mac = r.mac; rest(300); _ = mac.took(); var a = mac.count("살핌"), asked = mac.count("물음"); rest(1200); try expect(mac.count("살핌") - a <= 1 && mac.count("물음") == asked, "아무도 없는데 \(mac.count("살핌") - a)번 살피고 \(mac.count("물음") - asked)번 물었다")
            // 창이 열리면 살피되 앞 창은 묻지 않는다.
            r.desk.showing(true); try paced("창이 열린 동안", ["살핌"]); try equal(asked, mac.count("물음"), "창만 열렸다"); try expect(r.link.watching, "창이 열린 동안의 연동"); r.desk.showing(false)
            let pad = try Pad(r); try until("깨워 두기") { mac.took().contains("깨워 둠") }; try expect(r.link.watching, "태블릿이 붙은 동안의 연동"); try until("연동이 아는 앞 창") { r.on { r.link.ahead?.process == 101 && r.link.ahead?.frame() == Frame(Box(100, 80, 1200, 700), among: []) } }
            try paced("이어진 동안", ["살핌", "물음"])
            // 부하는 보는 동안에만 잰다.
            var n = pad.count; a = mac.count("부하"); rest(300); try equal(a, mac.count("부하"), "보지 않는데 쟀다"); pad.say(["t": "want", "metrics": true, "activity": true]); try pad.hear("부하", from: n) { $0["metrics"]?["cpu"]?.int == 12 }; try pad.hear("다음 부하", from: pad.count, ms: 1300) { $0["metrics"]?["cpu"]?.int == 12 }
            // 사람이 키보드를 만지면 알린다. 우리가 넣은 키와 거의 같은 때의 것은 세지 않는다.
            rest(300); n = pad.count; mac.turn { $0.touched = Uptime.now() }; try pad.hear("손댄 것", from: n, ms: 600) { $0.str("t") == "activity" }; rest(1100); n = pad.count; try equal("done", pad.press("blender.move"), "연동으로 옮기기"); try equal("sent", pad.press("common.save"), "저장"); mac.turn { $0.touched = Uptime.now() }; rest(700); try expect(!pad.all(from: n).contains { $0.str("t") == "activity" }, "우리가 넣은 키를 사람의 것으로 셌다")
            pad.leave(); try until("놓아주기", 500) { mac.took().contains("놓아줌") }; try expect(!r.link.watching, "태블릿이 떠난 뒤의 연동"); return nil
        }
    }

    // ── 판단하는 줄 ──

    static func runner() throws -> String? {
        let r = try Room(), pad = try Pad(r), mac = r.mac; nonisolated(unsafe) var shown: [Ordered<Json>] = []
        r.on { r.runner.show = { shown.append($0) } }; r.runner.showing(true); func whole() -> Ordered<Json> { let done = DispatchSemaphore(value: 0); nonisolated(unsafe) var w: Ordered<Json> = [:]; r.runner.whole { w = $0; done.signal() }; done.wait(); return w }
        try expect(whole().count > 5, "창의 구획 \(whole().keys)")
        // 알림이 쏟아져도 한 번만 새로 읽는다.
        rest(60); let before = mac.count("새로 읽음"); r.runner.loop.post { for _ in 0..<10_000 { r.runner.changed() } }; r.on {}; rest(20); try expect((1...6).contains(mac.count("새로 읽음") - before), "\(mac.count("새로 읽음") - before)번 읽었다")
        // 창에는 모아서 보낸다.
        r.on { shown = [] }; var n = 0; let end = Date().addingTimeInterval(0.4); while Date() < end { n += 1; let on = n % 2 == 1; r.runner.post { $0.pause(on) }; rest(1) }; r.runner.post { $0.pause(false) }; rest(80)
        let times = r.on { shown.count }; try expect((4...17).contains(times), "\(n)번 바꾸는 동안 \(times)번 보냈다"); try expect(whole()["status"]?["control"] != "paused", "마지막 상태")
        // 이름을 바꾸면 줄만 끊는다. 태블릿이 다시 인사하면 새 이름을 안다.
        r.setup.change { $0.name = "새 이름" }; _ = mac.took(); r.runner.regreet(); try until("줄 끊기", 200) { mac.took().contains("놓아줌") }; n = pad.count; try pad.greet(); try equal("새 이름", pad.all(from: n).first { $0.str("t") == "welcome" }?["host"]?.str("name"), "새 이름")
        // 끝낸다. 이어진 태블릿에 알리고, 그 뒤에 온 것은 받지 않는다. 등록한 것은 남는다.
        n = pad.count; r.runner.stop(); try equal("shutdown", pad.all(from: n).first { $0.str("t") == "bye" }?.str("code"), "작별"); try equal("끝", mac.took().last, "맥에서 손을 뗀다"); try equal(1, r.link.calls["끝"], "연동도 끝낸다"); try equal(0, whole().count, "끝난 뒤의 창")
        let asked = mac.count("물음"); mac.ears.stirred(); mac.ears.plugged(); mac.ears.changed(); mac.ears.wake(); mac.ears.key(shift, false, nil); r.runner.changed(); r.desk.showing(true); rest(400); try expect(mac.count("물음") - asked <= 1 && mac.took().isEmpty, "끝난 뒤에도 움직였다")
        r.runner.loop.stop(); try expect(r.vault.flush(2000), "저장"); let saved = r.vault.load("host", HostSaved.read); try equal(["tablet-1"], saved?.tablets.map(\.id), "등록한 태블릿"); try equal("active", saved?.apps["macos:blender"], "등록한 앱"); try FileManager.default.removeItem(at: r.folder); return "\(n)번 바꾸는 동안 창에 \(times)번"
    }

    /// 태블릿이 누른 때부터 맥에 키가 들어가고 결과가 돌아오기까지. 앱의 답은 1 ms로 친다.
    static func presses() throws -> String? {
        try Room.with({ $0.app = FakeMac.affinity; $0.slow = 1 }) { r in
            let mac = r.mac, pad = try Pad(r); try until("앞의 앱") { pad.app == "macos:affinity" && pad.lock_ == nil }; nonisolated(unsafe) var at = DispatchTime.now(); mac.pressing = { _, _, _ in at = .now() }; var to: [Double] = [], back: [Double] = []
            for i in 0..<75 { rest(26); let from = DispatchTime.now(); try equal("sent", pad.press(["common.save", "affinity.brush", "common.copy"][i % 3]), "\(i)번"); back.append(Double(pad.answered.uptimeNanoseconds - from.uptimeNanoseconds) / 1e6); to.append(Double(at.uptimeNanoseconds - from.uptimeNanoseconds) / 1e6) }
            try equal(75, mac.took().filter { $0.hasPrefix("누름") }.count, "넣은 키"); return "맥에 닿기까지 " + spread(to) + " / 결과까지 " + spread(back)
        }
    }

    // ── 떨어져서 조종하는 앱 ──

    /// OBS는 다른 앱을 쓰는 동안에 부린다. 앞에 무엇이 있든, 어디에 글자를 쓰고 있든 상관없고 맥에 키를 넣지도 않는다.
    static func far() throws -> String? {
        let live = FakeLive()
        // 연동이 없는 프로그램에서는 이어지지 않았다고 한다.
        try Room.with { r in let pad = try Pad(r); try equal("cancelled link_off", pad.press("obs.record", ["on": true]), "연동이 없다") }
        return try Room.with(live: live) { r in
            let mac = r.mac, pad = try Pad(r); func shown(_ all: [Json]) -> Json? { all.last { $0.str("t") == "live" } }; func asked() -> [String] { r.on { defer { live.asked = [] }; return live.asked } }
            try equal("on", shown(pad.all())?.str("link"), "인사 뒤의 모습"); try equal(["화면", "쉬는 시간"], shown(pad.all())?.objects("list").map { $0.str("name") }, "장면"); _ = mac.took(); var times: [Double] = []
            let worlds: [(String, (inout FakeMac.World) -> Void)] = [("Blender", { $0.app = FakeMac.blender; $0.pane = FakeMac.pane(1) }), ("글자 칸", { $0.app = FakeMac.affinity; $0.pane = FakeMac.pane(1); $0.field = .text }), ("대화상자", { $0.pane = FakeMac.pane(2, modal: true) }),
                ("열린 메뉴", { $0.menu = true }), ("모르는 앱", { $0.app = FakeMac.memo; $0.pane = FakeMac.pane(3); $0.menu = false; $0.field = .none }), ("아무 앱도 없음", { $0.app = nil; $0.pane = nil }), ("답이 없는 앱", { $0.app = FakeMac.blender; $0.pane = FakeMac.pane(1); $0.mute = true; $0.slow = 300 }),
                ("누르고 있는 Shift", { $0.mute = false; $0.slow = 0; $0.flags = 0x20102 }), ("허용이 없음", { $0.flags = 0; $0.grant = .none })]
            for (i, (what, world)) in worlds.enumerated() {
                mac.stir(world); mac.ears.changed(); rest(40); let on = i % 2 == 0
                var n = pad.count; let from = DispatchTime.now(); try equal("done", pad.press("obs.record", ["on": .bool(on)]), what); times.append(Double(pad.answered.uptimeNanoseconds - from.uptimeNanoseconds) / 1e6)
                // 달라진 모습이 결과보다 먼저 간다.
                let all = pad.all(from: n), look = all.firstIndex { $0.str("t") == "live" && $0["items"]?["record"]?["on"]?.bool == on }, end = all.firstIndex { $0.str("t") == "result" }
                try expect(look.map { l in end.map { l < $0 } ?? false } ?? false, "\(what): 결과가 먼저 갔다 \(all.map { $0.str("t") })"); n = pad.count
                try equal("done", pad.press("obs.scene", ["ref": .text(on ? "scene-2" : "scene-1"), "on": true]), what); try equal(on ? "scene-2" : "scene-1", shown(pad.all(from: n))?["now"]?.text, what); try equal(["record \(on)", "scene \(on ? "scene-2" : "scene-1") true"], asked(), "\(what): 부탁한 것")
            }
            try equal([], mac.took().filter { !$0.contains("깨워") }, "맥에 한 일")
            // 그림은 달라고 할 때만 찍는다.
            for (ref, want) in [("scene-1", "QUJD"), ("scene-2", nil)] as [(String, String?)] { let n = pad.count; pad.say(["t": "shot.get", "pack": "obs", "ref": .text(ref)]); let m = try pad.hear("그림", from: n) { $0.str("t") == "shot" }; try equal([ref, want], [m.str("ref"), m["jpg"]?.text], "그림"); try equal(["그림 " + ref], asked(), "찍은 것") }
            // 끊겨 있으면 부탁하지 않고 까닭을 말한다. 모르는 장면과 모르는 동작도 마찬가지다.
            r.on { live.turn("lost", "app_closed") }; try until("끊긴 모습") { shown(pad.all())?.str("link") == "lost" }; try equal("cancelled app_closed", pad.press("obs.record", ["on": true]), "꺼진 OBS")
            r.on { live.turn("on") }; try until("다시 이어진 모습") { shown(pad.all())?.str("link") == "on" }; for (name, args, want) in [("obs.scene", ["ref": "scene-9", "on": true], "cancelled choice_gone"), ("obs.record", nil, "cancelled update_host"), ("obs.none", nil, "cancelled update_host")] as [(String, Json?, String)] { try equal(want, pad.press(name, args), name) }
            try equal([], asked(), "부탁하지 않아야 할 것"); return "누르고 결과까지 " + spread(times)
        }
    }

    // ── 아무렇게나 ──

    /// 앞의 앱과 창, 메뉴, 글자 칸이 제멋대로 바뀌고 앱이 늦게 답하는 동안 쉬지 않고 누른다.
    /// 키를 넣을 때마다, 누른 뒤에 앱에 물은 답 가운데 넣어도 된다는 것이 있었는지 본다. 앱이 늦으면 앞의 앱이 그대로인 단축키만 간다.
    static func storm() throws -> String? {
        let t = Tally()
        struct Aim { var process: Int32 = 0, typing = false, name = "", at = DispatchTime.now() }
        try Trials.each(Dice.seeds(1...10), { "씨앗 \($0)" }) { seed in
            try Room.with({ $0.app = FakeMac.affinity }) { r in
                let mac = r.mac, pad = try Pad(r), apps = [FakeMac.affinity, FakeMac.memo, FakeMac.blender], dice = Dice(seed * 7919), hands = Dice(seed * 104729); nonisolated(unsafe) var wrong: [String] = [], aim = Aim(), going = true
                let lock = NSLock(); @Sendable func locked<T>(_ w: () -> T) -> T { lock.lock(); defer { lock.unlock() }; return w() }
                func fits(_ s: Scene, _ a: Aim) -> Bool { s.app?.process == a.process && !s.barred && !s.menu && s.pane?.modal != true && s.field != .secret && !(a.typing && [.text, .unknown].contains(s.field)) }
                mac.pressing = { chord, target, all in
                    let a = locked { aim }, now = DispatchTime.now(), mine = all.filter { $0.from >= a.at && !$0.scene.busy }; t.add("누름"); var bad: String?
                    if target != a.process { bad = "보낼 앱과 다른 대상" } else if !mine.contains(where: { fits($0.scene, a) }) {
                        // 방금 온 답은 아직 볼 수 없었다.
                        t.add("늦은 앱에"); if a.typing { bad = "모르는데 글자 키" } else if let m = mine.first(where: { now.uptimeNanoseconds - $0.to.uptimeNanoseconds > 1_000_000 }) { bad = "앞에 \(m.scene.app?.name ?? "없음")\(m.scene.menu ? " 메뉴" : "") \(m.scene.field)" }
                    }
                    if let bad { locked { wrong.append("\(a.name) → \(chord): \(bad)") } }
                }
                // 허용을 바꾼 바로 뒤에는 아직 모를 수 있다. 그 뒤로는 사라질 키를 보냈다고 하지 않는다.
                nonisolated(unsafe) var regranted = DispatchTime.now(); mac.losing = { what in t.add("사라짐"); if DispatchTime.now().uptimeNanoseconds - locked({ regranted }).uptimeNanoseconds > UInt64(400_000_000 * RuntimeTrials.crowd) { locked { wrong.append("\(what)이 사라졌다") } } }
                let done = DispatchSemaphore(value: 0)
                Thread.detachNewThread {
                    while locked({ going }) {
                        let told = dice.next(3) > 0, change: (inout FakeMac.World) -> Void = { w in
                            switch dice.next(10) {
                            case 0, 1, 2: w.app = dice.pick(apps); w.pane = FakeMac.pane(dice.next(3) + 1); w.menu = false; w.field = .none
                            case 3: w.menu.toggle(); case 4: w.field = dice.pick([.none, .text, .unknown, .secret]); case 5: w.app = dice.pick([FakeMac.spotlight, FakeMac.finder, FakeMac.own]); w.pane = nil
                            case 6: w.slow = dice.pick([0, 0, 2, 8, 30, 90, 200]); case 7: w.mute = dice.next(5) == 0
                            case 8: if seed % 2 == 0, dice.next(2) == 0 { w.grant = dice.pick([.all, .all, .some, .some, .none]); w.chosen = Set(apps.filter { _ in dice.next(3) > 0 }.map(\.id)); locked { regranted = .now() } }
                            default: w.pane = FakeMac.pane(dice.next(3) + 1, modal: dice.next(6) == 0)
                            }
                        }
                        if told { mac.stir(change) } else { mac.turn(change) }; Thread.sleep(forTimeInterval: Double(dice.next(60)) / 1000)
                    }
                    done.signal()
                }
                let end = Date().addingTimeInterval(4)
                while Date() < end {
                    if !pad.holds { rest(10); if !pad.holds { try? pad.take(basis: "single") }; continue }
                    let seen = pad.now("focus"); guard let app = seen["app"]?["ref"]?.text else { rest(5); continue }
                    let pid = (apps + [FakeMac.finder]).first { r.programs.of($0).ref == app }?.process ?? 0, action = app == "macos:affinity" ? hands.pick(["common.save", "affinity.brush", "affinity.move", "common.copy"]) : app == "macos:blender" ? hands.pick(["blender.move", "common.save"]) : "common.save"
                    locked { aim = Aim(process: pid, typing: ["affinity.brush", "affinity.move"].contains(action), name: action) }; let got = try pad.press(action, seeing: seen); t.add(got.hasPrefix("cancelled") || got.hasPrefix("failed") ? "거절" : "실행"); rest(24)
                }
                locked { going = false }; done.wait(); let w = locked { wrong }; if !w.isEmpty { throw Failed("\(w.count)번 잘못 눌렀다. " + w.prefix(3).joined(separator: " / ")) }
                // 세상이 가라앉으면 다시 쓸 수 있다.
                mac.stir { $0 = FakeMac.World(); $0.app = FakeMac.affinity }; try until("가라앉은 뒤", 3000) { pad.app == "macos:affinity" && pad.lock_ == nil && pad.now("input")["text"] != true }; if !pad.holds { try pad.take(basis: "single") }; rest(1000); try equal("sent", pad.press("common.save"), "가라앉은 뒤")
            }
        }
        try expect(t["실행"] > 100 && t["거절"] > 100, "실행 \(t["실행"]) · 거절 \(t["거절"])"); return "실행 \(t["실행"]) · 거절 \(t["거절"]) · 늦은 앱에 \(t["늦은 앱에"]) · 허용이 바뀐 바로 뒤에 사라진 것 \(t["사라짐"])"
    }
}
