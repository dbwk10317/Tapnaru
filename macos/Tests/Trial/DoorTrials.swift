import DeckCore
import DeckHost
import Foundation

/// 태블릿이 들어오는 문(Door)과 이어 붙인 프로그램(Body). 포트가 막히거나 듣던 것이 멈춰도 이어진 태블릿을 끊지 않고 스스로 돌아오는지 본다.
enum DoorTrials {
    private static func until(_ what: @autoclosure () -> String, _ ms: Int = 2000, _ ok: () -> Bool) throws { try RuntimeTrials.until(what(), ms, ok) }
    private static func rest(_ ms: Int) { Thread.sleep(forTimeInterval: Double(ms) / 1000) }

    /// 문 하나. 기다리는 시간을 줄여 둔다.
    private final class Gate {
        let loop = Loop("시험 문"), way = FakeWay(), told = Tally(), folder: URL, vault: Vault, setup: Setup, lan: Lan, door: Door
        init(only: String? = "10.0.0.7", patience: Int = 60, _ answer: @escaping (Int) -> Bool?) throws {
            folder = FileManager.default.temporaryDirectory.appendingPathComponent("deck-trial-" + UUID().uuidString); vault = try Vault(folder); setup = Setup(vault, name: "시험 맥"); lan = Lan(only: only) {}
            way.answer = answer; var pace = Door.Pace(); pace.patience = patience; pace.full = 80; pace.fallen = 20
            door = Door(loop, way, lan, setup, pace, met: { [told] _ in told.add("들어옴") }) { [told] in told.add("바뀜") }
        }
        func on<T>(_ w: () -> T) -> T { loop.queue.sync(execute: w) }
        var tried: [Int] { on { way.tries.map(\.port) } }
        var sign: Sign? { on { way.signs.last ?? nil } }
        func end() { door.end(); loop.stop(); vault.flush(2000); try? FileManager.default.removeItem(at: folder) }
    }

    static func opens() throws -> String? {
        nonisolated(unsafe) var answer: (Int) -> Bool? = { $0 == 47611 ? false : $0 == 47612 ? nil : true }
        let g = try Gate { answer($0) }, from = Date(); defer { g.end() }
        // 쓰고 있는 포트는 곧바로, 답이 없는 포트는 기다려 보고 넘어간다.
        try until("문 열기") { g.lan.addresses == ["10.0.0.7:47613"] }; let spent = Date().timeIntervalSince(from) * 1000; try expect(spent > 55, "답을 \(spent) ms만 기다렸다")
        try equal([47611, 47612, 47613], g.tried, "열어 본 차례"); try equal([true, true, false], g.on { g.way.tries.map(\.shut) }, "열지 못한 것은 닫는다")
        try equal(Sign(id: g.setup.now.id, name: "시험 맥", port: 47613), g.sign, "알린 것"); try expect(!g.door.full && g.told["바뀜"] == 0, "막히지 않았는데 막혔다고 한다")
        // 넘어간 뒤에 온 늦은 답은 듣지 않는다.
        let signs = g.on { g.way.signs.count }; g.on { g.way.tries[1].told(.open); g.way.tries[0].told(.open); g.way.tries[1].told(.shut) }; rest(60); try equal(["10.0.0.7:47613"], g.lan.addresses, "늦은 답"); try equal([3, signs], g.on { [g.way.tries.count, g.way.signs.count] }, "늦은 답에 움직였다")
        // 이름을 바꾸면 같은 포트로 다시 알린다.
        g.setup.change { $0.name = "새 이름" }; g.door.tell(); try until("새 이름") { g.sign == Sign(id: g.setup.now.id, name: "새 이름", port: 47613) }
        // 듣던 것이 멈추면 알린 것을 거두고, 쓰던 포트부터 다시 연다.
        g.on { g.way.tries[2].told(.shut) }; try equal([], g.lan.addresses, "멈춘 동안의 주소"); try equal(nil, g.sign, "멈춘 동안 알린 것"); g.door.tell(); try equal(nil, g.sign, "닫힌 채로 알렸다")
        try until("다시 열기") { g.lan.addresses == ["10.0.0.7:47613"] && g.sign?.port == 47613 }; try equal([47611, 47612, 47613, 47613], g.tried, "쓰던 포트부터")
        // 그 포트를 그사이 다른 프로그램이 차지했으면 다른 것을 연다.
        answer = { $0 != 47613 && $0 != 47611 }; g.on { g.way.tries[3].told(.shut) }; try until("다른 포트") { g.lan.addresses == ["10.0.0.7:47612"] && g.sign?.port == 47612 }; try equal([47613, 47611, 47612], Array(g.tried.dropFirst(4)), "쓰던 것 다음에 정한 차례")
        g.on { g.way.tries.last!.met(RuntimeTrials.Rope(g.loop)) }; try equal(1, g.told["들어옴"], "새 연결")
        // 끝내면 거두고, 그 뒤의 알림에는 움직이지 않는다.
        g.door.end(); try expect(g.on { g.way.tries.allSatisfy(\.shut) } && g.sign == nil, "끝낸 뒤에 남은 문"); let tries = g.tried.count; g.on { g.way.tries.last!.told(.shut); g.way.tries.last!.told(.open) }; g.door.tell(); rest(60); try equal(tries, g.tried.count, "끝낸 뒤에 다시 열었다"); try equal(nil, g.sign, "끝낸 뒤에 알렸다")
        return String(format: "답이 없는 포트를 넘기고 열기까지 %.0f ms", spent)
    }

    static func full() throws -> String? {
        nonisolated(unsafe) var free = false
        let g = try Gate { _ in free }; defer { g.end() }
        try until("모두 막힘") { g.door.full }; try equal(1, g.told["바뀜"], "막혔다고 알린 횟수"); try equal(App.ports, Array(g.tried.prefix(4)), "열어 본 차례"); try expect(g.on { g.way.signs.allSatisfy { $0 == nil } } && g.lan.addresses.isEmpty, "열지 못했는데 알렸다")
        try until("다시 해 보기") { g.tried.count >= 12 }; try equal(1, g.told["바뀜"], "그대로인데 또 알렸다"); try expect(g.on { g.way.tries.dropLast().allSatisfy(\.shut) }, "열지 못한 것을 닫지 않았다")
        g.on { free = true }; try until("열린 뒤") { !g.door.full && g.sign?.port == 47611 }; try equal(2, g.told["바뀜"], "풀렸다고 알린 횟수"); let n = g.tried.count; rest(200); try equal(n, g.tried.count, "열린 뒤에 또 열었다")
        return nil
    }

    /// 네트워크가 없으면 맥은 문을 연 채로 기다리게 한다. 그동안 주소를 알려 주지 않고, 포트 탓이 아니므로 다른 포트로 옮기지도 않는다.
    static func away() throws -> String? {
        let g = try Gate(only: nil, patience: 1000) { _ in nil }, home = [Lan.Card(real: true, way: true, at: ["192.168.0.5"])]; defer { g.end() }
        func state() -> [String] { [g.lan.state] + g.lan.addresses + [g.sign.map { "알림 \($0.port)" } ?? "알리지 않음", g.door.full ? "막힘" : "막히지 않음"] }
        let gone = ["offline", "알리지 않음", "막히지 않음"], back = ["ready", "192.168.0.5:47611", "알림 47611", "막히지 않음"]
        try until("첫 포트") { g.tried.count == 1 }; g.on { g.way.tries[0].told(.away) }; try equal(gone, state(), "네트워크 없이 켰다"); rest(250); try equal([47611], g.tried, "네트워크를 기다리는 동안"); try expect(g.on { !g.way.tries[0].shut }, "기다리는 문을 닫았다")
        g.lan.set(home); g.on { g.way.tries[0].told(.open) }; try equal(back, state(), "이어졌다"); rest(200); try equal([47611], g.tried, "이어진 뒤에 또 열었다")
        // 끊기면 주소가 아직 남아 있어도 거둔다. 태블릿에 닿지 않는 주소다.
        g.on { g.way.tries[0].told(.away) }; try equal(gone, state(), "끊겼다"); g.lan.set([]); rest(200); try equal([47611], g.tried, "끊긴 동안")
        // 네트워크가 돌아왔는데도 문이 깨어나지 않으면 같은 포트를 새로 연다.
        g.lan.set(home); try until("새로 열기") { g.tried.count == 2 }; try equal([47611, 47611], g.tried, "새로 연 포트"); try expect(g.on { g.way.tries[0].shut }, "깨어나지 않은 문을 닫지 않았다"); try equal(gone, state(), "여는 동안")
        g.on { g.way.tries[1].told(.open) }; try equal(back, state(), "새로 연 문")
        // 기다리다 멈춘 것도 포트 탓이 아니다.
        g.on { g.way.tries[1].told(.away); g.way.tries[1].told(.shut) }; try equal(["ready", "알리지 않음", "막히지 않음"], state(), "기다리다 멈췄다"); try until("다시 열기") { g.tried.count == 3 }; try equal(47611, g.tried.last!, "멈춘 뒤에 연 포트"); g.on { g.way.tries[2].told(.open) }; try equal(back, state(), "다시 연 문")
        // 그 포트를 그사이 다른 프로그램이 차지했으면 그때 옮긴다.
        g.on { g.way.tries[2].told(.away); g.way.tries[2].told(.shut) }; try until("쓰던 포트부터") { g.tried.count == 4 }; g.on { g.way.tries[3].told(.shut) }; try until("다음 포트") { g.tried.count == 5 }; try equal([47611, 47612], Array(g.tried.suffix(2)), "차지한 포트")
        return nil
    }

    static func sign() throws -> String? {
        func text(_ name: String) -> String { let t = Sign(id: "h-1234", name: name, port: 1).text; var out: [String] = [], i = 0; while i < t.count { let n = Int(t[i]); out.append(String(decoding: t[(i + 1)..<(i + 1 + n)], as: UTF8.self)); i += n + 1 }; return out.joined(separator: " | ") }
        try equal("v=1 | h=h-1234 | n=맥북 & 1 (집) | o=macos", text("맥북 & 1 (집)"), "TXT"); try equal("v=1 | h=h-1234 | n=맥 북 | o=macos", text(" 맥\u{202E} 북\n"), "지저분한 이름"); try equal("v=1 | h=h-1234 | n= | o=macos", text(""), "빈 이름")
        let long = Sign(id: "h-1234", name: String(repeating: "🎛가", count: 200), port: 1).text; try expect(long.count < 200, "긴 이름의 TXT가 \(long.count)바이트"); try equal("_deckhost._tcp", Sign.service, "서비스")
        return nil
    }

    /// 문을 다시 열어도 이어진 태블릿은 그대로다. 태블릿에 알려 준 주소로 들어온 연결만 받는다.
    static func stays() throws -> String? {
        try Room.with { r in
            func knock(_ here: String?) throws -> RuntimeTrials.Rope { let p = r.on { () -> RuntimeTrials.Rope in let p = RuntimeTrials.Rope(r.runner.loop); p.here = here; r.way.tries.last { !$0.shut }!.met(p); return p }; r.on { p.push(Array((RuntimeTrials.good.joined(separator: "\r\n") + "\r\n\r\n").utf8)) }; return p }
            let home = try knock("127.0.0.1"); try until("집 안에서 온 연결") { r.on { home.said.count == 1 } }; try expect(r.on { home.said[0]! }.contains("challenge"), "첫말")
            for odd in ["10.8.0.2", "192.168.0.9", ""] { let p = try knock(odd); try until("다른 길로 온 연결") { r.on { p.over } }; try expect(r.on { p.out.isEmpty }, "\(odd)에 답했다") }
            let pad = try Pad(r); r.on { r.way.tries.last!.told(.shut) }; try equal([], r.lan.addresses, "멈춘 문"); try equal("sent", pad.press("common.save"), "문이 멈춘 동안의 키"); try until("다시 연 문") { r.lan.addresses == ["127.0.0.1:47611"] }; try expect(pad.holds && r.on { !home.over }, "문을 다시 열면서 끊었다")
            return nil
        }
    }

    /// 오류로 끝난 뒤에 다시 켜진 것을 안다. 컴퓨터를 껐다 켠 것과 제대로 끝낸 것은 세지 않는다. 저장한 것은 그대로다.
    static func returns() throws -> String? {
        let a = try Room(); try expect(!a.body.fell, "처음 켰다"); a.setup.change { $0.name = "작업실" }; let id = a.setup.now.id; a.vault.flush(5000); a.crash()
        let b = try Room(at: a.folder); try expect(b.body.fell, "오류로 끝난 것을 모른다"); try equal([id, "작업실"], [b.setup.now.id, b.setup.now.name], "저장한 설정"); b.crash()
        let c = try Room(at: a.folder, boot: "다시 켠 컴퓨터"); try expect(!c.body.fell, "컴퓨터가 꺼졌던 것을 오류로 셌다"); c.end(keep: true)
        let d = try Room(at: a.folder, boot: "다시 켠 컴퓨터"); try expect(!d.body.fell, "제대로 끝냈는데 오류로 셌다"); d.end()
        return nil
    }

    /// 되풀이해서 넘어지면 그만 켠다. launchd는 오류로 끝난 것을 10초마다 다시 켠다. 가끔 넘어지는 것은 몇 번이든 다시 켠다.
    static func gives() throws -> String? {
        try LinkTrials.folder { f in
            func starts(_ at: [Int64], _ boot: String = "켠 때") -> [String] { at.map { let m = Mark(f, boot: boot, $0 * 1000); return m.stuck ? "그만" : m.fell ? "다시" : "처음" } }
            try equal(["처음", "다시", "다시", "다시", "그만"], starts([0, 10, 20, 30, 40]), "10초마다"); Mark(f, boot: "켠 때", 41_000).clear(); try equal(["처음", "다시"], starts([42, 52]), "까닭을 말하고 끝낸 뒤")
            try equal(["다시", "다시", "다시", "다시", "다시", "다시"], starts([200, 220, 240, 260, 280, 300]), "20초마다"); try equal(["다시", "그만"], starts([321, 322]), "그러다 잦아졌다")
            try equal(["처음", "다시", "다시", "다시", "그만"], starts([3, 13, 23, 33, 43], "다시 켠 컴퓨터"), "다시 켠 컴퓨터"); try equal(["처음", "처음"], starts([5, 6], ""), "컴퓨터를 켠 때를 모른다")
            let at = f.appendingPathComponent("running"); for (odd, want) in [("켠 때\n\n없는 수\n-5\n99999999999999999999\n900000", "다시"), ("", "처음"), ("\n\n", "처음"), ("켠 때", "다시")] { try Data(odd.utf8).write(to: at); try equal([want], starts([500]), "망가진 표시 \(odd.debugDescription)") }
            return nil
        }
    }

    /// 카드의 단추는 지금 보이는 것만 듣는다.
    static func links() throws -> String? {
        try Room.with { r in
            func card(_ action: String?) { r.on { r.link.card = LinkCard("blender", "Blender", "installed", action: action) } }
            card("install"); r.body.link("blender", "remove"); r.body.link("resolve", "install"); r.on {}; try equal([0, 0], [r.link.calls["remove"], r.link.calls["install"]], "다른 단추")
            r.body.link("blender", "install"); r.on {}; try equal(1, r.link.calls["install"], "보이는 단추"); card(nil); r.body.link("blender", "install"); r.on {}; try equal(1, r.link.calls["install"], "없어진 단추")
            let looked = r.link.calls["살핌"]; r.body.shown(true); try until("창이 열리면 깔린 앱을 다시 살핀다") { r.link.calls["살핌"] > looked }; r.body.shown(false); return nil
        }
    }
}
