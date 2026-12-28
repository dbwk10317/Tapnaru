import DeckCore
import Foundation

/// 기준 구현의 기록을 되풀이하고, 엉망인 상대와 망가진 설정을 견디는지 본다.
enum TraceTrials {
    private static let traces = vectors("host")
    private static let runs = traces.objects("runs")

    static func replay() throws -> String? {
        let maps = traces["maps"]!, t = Tally()
        try Trials.each(runs, { $0.str("name") }) { run in
            let stand = try Stand(run); try same(run["ui"], stand.whole, "처음 화면")
            for (i, s) in run.objects("steps").enumerated() {
                let at = "\(i)번째 \(s.str("do")) \(s["text"]?.text?.prefix(100) ?? "")"
                try stand.step(s.long("at"), s)
                // 같은 단축키 표는 한 번만 적고 이름으로 가리켰다.
                let want = s.objects("out").map { o in
                    guard let m = o["m"], m["t"]?.text == "map" else { return o }
                    return o.with("m", m.with("items", maps[m.str("items")]!))
                }
                try same(.list(want), .list(stand.stage.out), at + " 출력")
                try same(s["ui"], stand.ui(), at + " 화면")
                try equal(s["wake"]?.int, stand.host.wakeAt, at + " wake")
                try equal(s["typing"]?.bool == true, stand.host.typing, at + " typing")
                try equal(s["watching"]?.bool == true, stand.host.watching, at + " watching")
                try equal(s["measuring"]?.bool == true, stand.host.measuring, at + " measuring")
                t.add("걸음"); t.add("출력", want.count)
            }
        }
        try expect(t["걸음"] > 9000, "걸음이 \(t["걸음"])개뿐이다")
        return "걸음 \(t["걸음"]) · 출력 \(t["출력"])"
    }

    static func messages() throws -> String? {
        let file = vectors("messages")
        // 컴퓨터가 보내는 말은 쓰기만 한다. 위의 되풀이가 종류마다 한 번은 지나가는지만 본다.
        let written = Set(runs.flatMap { $0.objects("steps") }.flatMap { $0.objects("out") }.compactMap { $0["m"]?["t"]?.text })
        try equal([], file.objects("host").map { $0.str("t") }.filter { !written.contains($0) }, "기록에 없는 종류")
        var read = Set<String>()
        for m in file.objects("tablet") {
            guard let got = try HostWire.read(m.line, limit: Limits.messageBytes) else { throw Failed("모르는 종류 " + m.line) }
            try same(m, got.json, m.line); read.insert(m.str("t"))
        }
        try expect(read.count == 21, "읽어 본 종류가 \(read.count)개다")
        return "\(file.objects("tablet").count)개"
    }

    private static func refused(_ text: String, _ limit: Int = Limits.messageBytes) -> Bool { do { _ = try HostWire.read(text, limit: limit); return false } catch { return true } }

    static func malformed() throws -> String? {
        for bad in ["", "{", "[1]", "null", "1", "\"beat\"", "{}", #"{"x":1}"#, #"{"t":{}}"#, #"{"t":"probe"}"#, #"{"t":"probe","id":null}"#, #"{"t":"lease.request","epoch":"가","basis":"auto"}"#, #"{"t":"lease.request","epoch":99999999999,"basis":"auto"}"#,
                    #"{"t":"lease.request","epoch":1.5,"basis":"auto"}"#, #"{"t":"shortcut.propose","items":[null]}"#, #"{"t":"shortcut.propose","items":null}"#, #"{"t":"action","id":1}"#, #"{"t":"\ud800"}"#, String(repeating: "[", count: 5000),
                    #"{"t":"beat"}"# + String(repeating: " ", count: 65536), #"{"t":"beat"} x"#] {
            try expect(refused(bad), "받아들였다: \(bad.prefix(60))")
        }
        for other in [#"{"t":"later","x":{"y":[1,2]}}"#, #"{"t":1}"#, #"{"t":null}"#] { try expect(try HostWire.read(other, limit: 100) == nil, other) }
        try equal(.beat, try HostWire.read(#"{"t":"beat","new":[1]}"#, limit: 100), "모르는 칸")
        // 크기는 글자 수가 아니라 바이트로 잰다.
        func wide(_ n: Int) -> String { #"{"t":"probe","id":""# + String(repeating: "가", count: n) + #""}"# }
        try expect(!refused(wide(21000)) && refused(wide(22000)), "크기")
        try equal("이름", HostWire.tidy(" \u{7}이\u{202E}름\n ", 24), "tidy"); try equal("aaa", HostWire.tidy("aaa😀", 4), "tidy")
        return nil
    }

    static func settings() throws -> String? {
        try equal(HostSaved(), HostSaved.read("{}"), "빈 설정")
        let later = HostSaved.read(#"{"tablets":[{"id":"a","name":"A","key":"k","role":"control","new":1}],"apps":{"windows:x":"active"},"user":{"user.a":{"chord":"F5","label":"가"}},"boundary":{"cal":"c","basis":"keyboard","keyboards":[],"speakers":[]},"more":{"a":[]}}"#)!
        try equal([PairedTablet(id: "a", name: "A", key: "k", role: "control")], later.tablets, "태블릿"); try equal("active", later.apps["windows:x"], "앱")
        try equal(UserKey(chord: "F5", label: "가"), later.user["user.a"], "단축키"); try expect(later.boundary != nil && later.boundary!.hub == nil, "경계")
        for bad in ["", "null", "[]", "{", #"{"tablets":null}"#, #"{"tablets":[null]}"#, #"{"tablets":[{"id":"a"}]}"#, #"{"apps":{"a":null}}"#, #"{"user":{"a":null}}"#, #"{"boundary":{"cal":"c","basis":"hub","keyboards":[null],"speakers":[]}}"#, #"{"boundary":{}}"#] {
            try expect(HostSaved.read(bad) == nil, "읽혔다: " + bad)
        }
        // 기준 구현이 저장한 것을 읽어 다시 쓰면 순서까지 그대로다.
        var n = 0
        for save in runs.flatMap({ $0.objects("steps") }).flatMap({ $0.objects("out") }).compactMap({ $0["save"] }) {
            let again = try Json.parse(HostSaved.read(save.line)!.json.line); try same(save, again, "저장"); n += 1
            for part in ["apps", "names", "user", "proposals"] { try equal(save[part]!.map!.keys, again[part]!.map!.keys, part) }
        }
        try expect(n > 500, "저장이 \(n)개뿐이다")
        return "저장 \(n)개"
    }

    // ── 엉망인 상대 ──

    /// 글자 하나를 바꾸는 것이 아니라 값의 뜻을 바꾼다. 형식 검사만 지나고 뒤에서 터지는 값을 찾는다.
    private struct Bender {
        private static let words = ("auto single manual hub keyboard none present absent unknown on_path off_path ready locked asleep keys link host on off lost active excluded blocked available control observe "
            + "waiting saved denied failed sent done cancelled lease_expired hub_left released replaced unpaired pending here speaker headphones blender.move blender.render common.save host.volume user.abc user. open:x * "
            + "Ctrl+Z Alt+F4 Shift Ctrl+ Cmd+Q OBJECT EDIT_MESH object mesh object/0/1 windows:blender windows:notes repeat hold tap double ko deck.1 0 -1 full t cal rev items").split(separator: " ").map(String.init) + ["|", "/", ".", "\0", "a b"]
        let r: Dice
        func text(_ text: String) -> String { var e = try! Json.parse(text); for _ in 0..<(1 + r.next(3)) { e = bend(e) }; return e.line }
        private func bend(_ e: Json) -> Json {
            switch e {
            case .map(var m) where !m.isEmpty && r.next(12) != 0:
                let k = r.pick(m.keys), v = m[k]!
                switch r.next(12) { case 0: m[k] = nil; case 1: m[k] = nil; m[r.pick(Self.words)] = v; default: m[k] = bend(v) }
                return .map(m)
            case .list(var a) where !a.isEmpty && r.next(8) != 0:
                let i = r.next(a.count)
                switch r.next(5) { case 0: a.remove(at: i); case 1: a.append(a[i]); default: a[i] = bend(a[i]) }
                return .list(a)
            case .text(let s) where r.next(5) != 0:
                switch r.next(6) { case 0: return ""; case 1: return .text(String(repeating: "가", count: 1 + r.next(2999))); case 2: return .text(String(s.reversed())); case 3: return .text(s + "\u{202E}\n"); default: return .text(r.pick(Self.words)) }
            case .bool(let b) where r.next(5) != 0: return .bool(!b)
            case .int(let n) where r.next(5) != 0:
                return .int([0, -1, Int64(Int32.max), Int64(Int32.min), .max, .min].dropFirst(r.next(8)).first ?? n &+ Int64(r.next(7) - 3))
            default: break
            }
            return [.null, 0, "", true, [:], [], .real(1e300), "x"][r.next(8)]
        }
    }

    /// 실행하는 순간마다 자격과 조합을 따로 확인한다.
    private static func guardian(_ stand: Stand, _ wrong: Wrong) {
        stand.stage.spied = { [unowned stand] how, a in
            guard let tablet = stand.host.controller else { return wrong.note("제어 태블릿 없이 실행했다: \(a)") }
            guard let holding = stand.host.lease(of: tablet.id)?.holding else { return wrong.note("자격 없이 실행했다: \(a)") }
            if holding == "auto", stand.host.usb.boundary?.basis == "hub", stand.host.usb.usb.hub != "present" { wrong.note("허브가 없는데 실행했다: \(a)") }
            if stand.stage.state.str("screen") != "ready" || stand.host.paused { wrong.note("잠겼거나 멈춘 컴퓨터에서 실행했다: \(a)") }
            if let c = how.chord, Chord(c.text, Os(id: stand.stage.card.os))?.blocked != false { wrong.note("막아야 할 조합 \(c.text)") }
        }
    }
    /// 실행하는 도중에 찾은 잘못. 던질 수 없는 자리라 모아 두었다가 밖에서 본다.
    private final class Wrong { var all: [String] = []; func note(_ s: String) { all.append(s) }; func check() throws { if let first = all.first { throw Failed(first) } } }

    /// 규약대로 등록하고 자격을 이어 가며 명령을 보내는 태블릿. 말하기 직전에 가끔 값을 비튼다.
    private final class Rival {
        private let stand: Stand, r: Dice, key: Signer, bender: Bender, card: String, spki: String, os: String
        private var line = 5000, epoch = 0, last = 0, step = 0, token: String?, nonce: String?, open = false, up = false, held = false, run = ""
        private var asked: (epoch: Int, nonce: String)?, grant: (epoch: Int, nonce: String)?, focus: Json?, audio: Json?, maps: [Int: Ordered<Json>] = [:]
        private(set) var bent = 0, ran = 0
        init(_ stand: Stand, _ head: Json, _ r: Dice, _ key: Signer) { self.stand = stand; self.r = r; self.key = key; bender = Bender(r: r); card = head["card"]!.str("id"); spki = head.str("spki"); os = head["card"]!.str("os") }

        /// 방금 나온 출력에서 내게 온 것을 읽는다.
        func hear() {
            for o in stand.stage.out {
                if o.has("run") { ran += 1 }
                if o["close"]?.int == Int64(line) { open = false; up = false; held = false }
                guard o["to"]?.int == Int64(line), let m = o["m"] else { continue }
                switch m.str("t") {
                case "challenge": nonce = m.str("nonce")
                case "paired": token = nil
                case "welcome": up = true; epoch = max(epoch, m.num("epoch")); maps = [:]
                case "context": focus = m.value("focus") ?? focus; audio = m.value("audio") ?? audio
                case "map": maps[m.num("rev")] = m["items"]!.map!
                case "lease.challenge": asked = (m.num("epoch"), m.str("nonce")); held = true
                case "lease.confirm": held = true
                case "lease.refused", "lease.ended": held = false; asked = nil; grant = nil
                default: break
                }
            }
        }
        private func say(_ m: Json, _ odds: Int = 5) throws {
            var text = m.line
            if r.next(odds) == 0 { text = bender.text(text); bent += 1 }
            try stand.step(stand.stage.at, ["do": "text", "id": .int(Int64(line)), "text": .text(text)]); hear()
        }

        func turn() throws {
            let host = stand.host, name = "맞수", app = "1.0.0"
            if !open {
                if token == nil, !host.saved.tablets.contains(where: { $0.id == "rival" && $0.role == "control" }) {
                    for t in host.saved.tablets { host.remove(t.id) }
                    token = host.openPairing().components(separatedBy: "&t=")[1]
                }
                line += 1; open = true; up = false; held = false; asked = nil; grant = nil; last = 0
                try stand.step(stand.stage.at, ["do": "connect", "id": .int(Int64(line))]); hear()
                if let t = token {
                    if !host.pairingOpen { token = nil; return }
                    try say(.object(["t": "pair", "v": [1, 0], "tablet": "rival", "name": name, "app": app, "key": key.publicKey, "token": t, "proof": key.sign("deck.1 pair", card, "rival", nonce!, spki, t)]), 25)
                } else { try say(.object(["t": "hello", "v": [1, 0], "tablet": "rival", "name": name, "app": app, "proof": key.sign("deck.1 hello", card, "rival", nonce!, spki)]), 25) }
                return
            }
            if !up { try stand.step(stand.stage.at, ["do": "closed", "id": .int(Int64(line))]); open = false; return }
            if let a = asked { grant = a; asked = nil; return try say(.object(["t": "lease.answer", "epoch": a.epoch, "nonce": a.nonce])) }
            if !held { epoch += 1; return try say(.object(["t": "lease.request", "epoch": epoch, "basis": r.pick(["auto", "single", "single", "manual"])])) }
            switch r.next(20) {
            case 0: try say(["t": "resync"])
            case 1: try say(["t": "probe", "id": "p"])
            case 2: try say(.object(["t": "app.set", "ref": r.pick(["\(os):blender", "\(os):notes"]), "state": r.pick(["active", "active", "excluded", "blocked", "available"])]))
            case 3: try say(.object(["t": "record", "req": 3, "label": "새 키"]))
            case 4: try say(.object(["t": "want", "metrics": r.next(2) == 0, "activity": true]))
            case 5: step += 1; run = "run-\(step)"; try say(.object(["t": "cal.begin", "run": run]))
            case 6: try say(.object(["t": "cal.mark", "run": run, "leg": r.next(4)]))
            case 7: try say(.object(["t": "cal.end", "run": run, "accept": r.next(3) > 0, "basis": r.pick(["hub", "keyboard"])]))
            case 8: try say(["t": "shortcut.propose", "items": [["action": "user.imported", "ref": .null, "chord": "Shift+F5", "label": "가"]]])
            case 9: try say(["t": "beat"])
            case 10: try say(.object(["t": "icon.get", "ref": "\(os):blender"]))
            default:
                let rev = focus?.num("map") ?? 0, items = maps[rev], o = audio?["output"]
                let name = r.next(3) > 0 && items?.isEmpty == false ? r.pick(items!.keys) : r.pick(["host.volume", "host.mute", "host.output.open", "host.open", "user.imported"])
                let args: Json? = switch name {
                case "host.volume": .object(["ref": o?["ref"], "gen": o?["gen"], "value": 30])
                case "host.mute": .object(["ref": o?["ref"], "gen": o?["gen"], "on": true])
                case "host.open": .object(["ref": "\(os):blender"])
                default: nil
                }
                last += 1
                try say(.object(["t": "action", "id": last, "epoch": grant?.epoch ?? 0, "nonce": grant?.nonce ?? "none", "action": name, "focus": focus?["epoch"], "mode": focus?["modeEpoch"], "map": rev, "args": args]))
            }
        }
    }

    static func hostile() throws -> String? {
        let t = Tally()
        try Trials.each(runs.flatMap { run in (1...6).map { (run, $0) } }, { "\($0.0.str("name")) 씨앗 \($0.1)" }) { run, seed in
            let r = Dice(seed * 7919 + run.str("name").utf8.reduce(0) { ($0 * 31 + Int($1)) % 1000 }), stand = try Stand(run), wrong = Wrong(), rival = Rival(stand, run, r, Signer())
            guardian(stand, wrong)
            // 운영체제와 사용자의 일은 기록 그대로, 태블릿의 말만 새로 지어낸다.
            for s in run.objects("steps") {
                switch s.str("do") {
                case "shutdown": continue
                case "done" where stand.stage.waiting.isEmpty: continue
                case "connect", "text", "closed": stand.stage.at = s.long("at"); stand.stage.out = []; stand.host.tick(); rival.hear(); try rival.turn(); if r.next(2) == 0 { try rival.turn() }
                default: try stand.step(s.long("at"), s); rival.hear()
                }
                _ = stand.ui(); try wrong.check(); try expect(stand.host.wakeAt ?? 1 > 0, "깰 때가 \(stand.host.wakeAt!)")
            }
            try heal(stand, run); try wrong.check(); t.add("비튼 말", rival.bent); t.add("실행", rival.ran)
        }
        try expect(t["비튼 말"] > 5000 && t["실행"] > 1000, "비튼 말 \(t["비튼 말"]) · 실행 \(t["실행"])")
        return "비튼 말 \(t["비튼 말"]) · 실행 \(t["실행"])"
    }

    /// 무슨 일을 겪었든 사용자가 태블릿을 새로 등록하면 다시 쓸 수 있다. 돌려주는 것은 자격을 얻은 태블릿으로 말하고 답을 듣는 함수다. 말하기 전에 자격을 이어 간다.
    @discardableResult
    private static func heal(_ stand: Stand, _ run: Json) throws -> ((Json) -> [Json])? {
        let key = Signer(), host = stand.host, stage = stand.stage, id = run["card"]!.str("id"), spki = run.str("spki"); var last = 1000
        host.shutdown("shutdown")
        for (k, v) in ["screen": "ready", "held": [], "fault": .null, "slow": false, "input": ["text": false, "ime": false, "lock": .null]] as [String: Json] { stage.state = stage.state.with(k, v) }
        host.pause(false); host.changed()
        for t in host.saved.tablets { host.remove(t.id) }
        func say(_ n: Int, _ m: Json) -> [Json] { stage.out = []; stand.sessions[n]!.text(m.line); return stage.out.filter { $0["to"]?.int == Int64(n) }.map { $0["m"]! } }
        func open() throws -> (Int, String) { last += 1; try stand.step(stage.at + 1, ["do": "connect", "id": .int(Int64(last))]); return (last, stage.out.last!["m"]!.str("nonce")) }
        let token = host.openPairing().components(separatedBy: "&t=")[1]
        var (n, nonce) = try open()
        let paired = say(n, .object(["t": "pair", "v": [1, 0], "tablet": "tablet-new", "name": "새 태블릿", "app": "1.0.0", "key": key.publicKey, "token": token, "proof": key.sign("deck.1 pair", id, "tablet-new", nonce, spki, token)]))
        try equal(["paired"], paired.map { $0.str("t") }, "등록")
        (n, nonce) = try open()
        let hello = say(n, .object(["t": "hello", "v": [1, 0], "tablet": "tablet-new", "name": "새 태블릿", "app": "1.0.0", "proof": key.sign("deck.1 hello", id, "tablet-new", nonce, spki)]))
        try equal("welcome", hello.first?.str("t"), "인사"); try equal("control", hello[0].str("role"), "역할")
        guard var asked = say(n, ["t": "lease.request", "epoch": 7, "basis": "single"]).first(where: { $0.str("t").hasPrefix("lease") }) else { throw Failed("자격을 부탁했는데 답이 없다") }
        if asked.str("t") == "lease.refused" { try equal("hub_left", asked.str("code"), "자격"); return nil }
        func answer() { _ = say(n, ["t": "lease.answer", "epoch": 7, "nonce": asked["nonce"]!]) }
        answer()
        let result = say(n, ["t": "action", "id": 1, "epoch": 7, "nonce": asked["nonce"]!, "action": "host.output.open"])
        try equal("done", result.last { $0.str("t") == "result" }?.str("state"), "실행")
        return { m in
            stage.out = []; host.tick()
            if let next = stage.out.compactMap({ $0["m"] }).last(where: { $0.str("t") == "lease.challenge" }) { asked = next; answer() }
            return say(n, m.str("t") == "action" ? m.with("epoch", 7).with("nonce", asked["nonce"]!) : m)
        }
    }

    /// 명령 하나를 읽고 판단해 결과를 적기까지. 운영체제가 쓰는 시간은 들어 있지 않다.
    static func speed() throws -> String? {
        let run = runs.first { $0["card"]!.str("os") == "macos" }!, stand = try Stand(run, saved: HostSaved()), clock = ContinuousClock()
        for (k, v) in ["front": ["window": "w", "ref": "macos:blender", "name": "Blender", "pack": "blender", "link": "on", "mode": "OBJECT"], "devices": []] as [String: Json] { stand.stage.state = stand.stage.state.with(k, v) }
        let say = try heal(stand, run)!, focus = say(["t": "app.set", "ref": "macos:blender", "state": "active"]).compactMap { $0["focus"] }.last!
        var id = 1, times: [Double] = []
        for i in 0..<3000 {
            id += 1; stand.stage.at += 26
            let text: Json = .object(["t": "action", "id": id, "action": ["blender.move", "common.save", "blender.front"][i % 3], "focus": focus["epoch"], "mode": focus["modeEpoch"], "map": focus["map"]])
            var out: [Json] = []; let spent = clock.measure { out = say(text) }
            times.append(Double(spent.components.attoseconds) / 1e15); try expect(out.last?["state"]?.text == "sent" || out.last?["state"]?.text == "done", out.map(\.line).joined(separator: " "))
        }
        times.sort(); return String(format: "p50 %.3f · p95 %.3f · 최대 %.3f ms", times[1500], times[2850], times[2999])
    }

    static func edited() throws -> String? {
        let saves = runs.map { run in (run, run.objects("steps").flatMap { $0.objects("out") }.compactMap { $0["save"] }.last!.line) }, t = Tally()
        try Trials.each(saves.flatMap { s in (1...40).map { (s.0, s.1, $0) } }, { "\($0.0.str("name")) 씨앗 \($0.2)" }) { run, text, seed in
            let bender = Bender(r: Dice(seed * 104729)), wrong = Wrong(); var saved: HostSaved?
            while saved == nil { saved = HostSaved.read(bender.text(text)) }
            let stand = try Stand(run, saved: saved); guardian(stand, wrong)
            for ms: Int64 in [10, 800, 5000] { try stand.step(stand.stage.at + ms, ["do": "tick"]) }
            stand.host.changed(); try heal(stand, run); try wrong.check(); t.add("켬")
        }
        return "고친 설정으로 켠 횟수 \(t["켬"])"
    }
}

/// 읽은 말을 다시 적는다. 제품은 태블릿의 말을 읽기만 하므로 시험에만 있다.
extension ToHost {
    var json: Json {
        switch self {
        case let .hello(h): .object(["t": "hello", "v": h.v, "tablet": h.tablet, "name": h.name, "app": h.app, "proof": h.proof])
        case let .pair(p): .object(["t": "pair", "v": p.v, "tablet": p.tablet, "name": p.name, "app": p.app, "key": p.key, "proof": p.proof, "token": p.token])
        case let .pairNonce(nonce): .object(["t": "pair.nonce", "nonce": nonce])
        case .pairAccept: ["t": "pair.accept"]
        case .resync: ["t": "resync"]
        case let .probe(id): .object(["t": "probe", "id": id])
        case let .want(metrics, activity, skin, dark): .object(["t": "want", "metrics": metrics, "activity": activity, "skin": skin, "dark": dark])
        case .beat: ["t": "beat"]
        case let .leaseRequest(epoch, basis): .object(["t": "lease.request", "epoch": epoch, "basis": basis])
        case let .leaseAnswer(epoch, nonce): .object(["t": "lease.answer", "epoch": epoch, "nonce": nonce])
        case let .leaseRelease(epoch): .object(["t": "lease.release", "epoch": epoch])
        case let .action(a): .object(["t": "action", "id": a.id, "epoch": a.epoch, "nonce": a.nonce, "action": a.name, "focus": a.focus, "mode": a.mode, "map": a.map, "args": a.args])
        case let .appSet(ref, state): .object(["t": "app.set", "ref": ref, "state": state])
        case let .iconGet(ref): .object(["t": "icon.get", "ref": ref])
        case let .shotGet(pack, ref): .object(["t": "shot.get", "pack": pack, "ref": ref])
        case let .record(req, label, ref): .object(["t": "record", "req": req, "label": label, "ref": ref])
        case let .recordCancel(req): .object(["t": "record.cancel", "req": req])
        case let .shortcutPropose(items): .object(["t": "shortcut.propose", "items": items.map { Json.object(["action": $0.name, "chord": $0.chord, "label": $0.label, "pack": $0.pack, "ref": $0.ref]) }])
        case let .calBegin(run): .object(["t": "cal.begin", "run": run])
        case let .calMark(run, leg): .object(["t": "cal.mark", "run": run, "leg": leg])
        case let .calEnd(run, accept, basis): .object(["t": "cal.end", "run": run, "accept": accept, "basis": basis])
        }
    }
}
