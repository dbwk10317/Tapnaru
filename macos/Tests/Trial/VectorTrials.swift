import DeckCore
import Foundation

enum VectorTrials {
    static func chords() throws -> String? {
        let cases = vectors("chords").objects("cases")
        for c in cases {
            let os = Os(id: c.str("os")), at = "\(os.id) \(c.str("text"))", chord = Chord(c.str("text"), os)
            try equal(c.flag("ok"), chord != nil, at)
            try equal(c.flag("blocked"), chord?.blocked ?? true, at)
            guard let chord, !chord.blocked else { continue }
            try equal(c.flag("typing"), chord.typing, at); try equal(c.flag("ime"), chord.composing, at)
            try equal(c.names("legend"), chord.legend, at); try equal(c.str("text"), chord.text, at)
        }
        // 수정 키의 모든 묶음과 모든 키
        let table = vectors("chords")["table"]!, keys = table.names("keys"), rows = table.objects("rows")
        for r in rows {
            let os = Os(id: r.str("os")), mods = r.str("mods")
            let got = keys.map { k -> String in
                guard let c = Chord(mods.isEmpty ? k : "\(mods)+\(k)", os) else { return "-" }
                return c.blocked ? "x" : c.composing ? "i" : c.typing ? "t" : "c"
            }.joined()
            try equal(r.str("is"), got, "\(os.id) \(mods)")
        }
        return "\(cases.count)개, 표 \(rows.count * keys.count)칸"
    }

    /// contract/의 상수 묶음에서 이름과 값
    private static func constants(_ file: String, _ name: String) throws -> [String: Int64] {
        let source = try String(contentsOf: Contract.folder.appendingPathComponent(file), encoding: .utf8)
        let block = source.components(separatedBy: "export const \(name) = {")[1].components(separatedBy: "} as const")[0]
        var m: [String: Int64] = [:]
        for part in block.components(separatedBy: CharacterSet(charactersIn: ",\n")) {
            let kv = part.components(separatedBy: ":")
            if kv.count == 2, let n = Int64(kv[1].trimmingCharacters(in: .whitespaces).replacingOccurrences(of: "_", with: "")) { m[kv[0].trimmingCharacters(in: .whitespaces)] = n }
        }
        return m
    }
    static func limits() throws -> String? {
        var want = try constants("protocol.ts", "LIMITS")
        for only in ["marginMs", "resultMs"] { want[only] = nil }                  // 태블릿만 쓰는 값
        try equal(want, [
            "messageBytes": Int64(Limits.messageBytes), "leaseMs": Limits.lease, "epochs": Int64(Limits.epochs), "renewMs": Limits.renew, "beatMs": Limits.beat, "silentMs": Limits.silent, "pairMs": Limits.pair,
            "confirmMs": Limits.confirm, "recordMs": Limits.record, "actionsPerSecond": Int64(Limits.actionsPerSecond), "results": Int64(Limits.results), "shortcuts": Int64(Limits.shortcuts), "helloBytes": Int64(Limits.helloBytes),
            "helloMs": Limits.hello, "strangers": Int64(Limits.strangers), "speakerMs": Limits.speaker, "settleMs": Limits.settle, "calMs": Limits.cal, "windows": Int64(Limits.windows),
        ], "규약의 한계")
        try equal(try constants("host-ui.ts", "HOST_LIMITS"), ["name": Int64(HostLimits.name), "nodes": Int64(HostLimits.nodes), "url": Int64(HostLimits.url), "log": Int64(HostLimits.log)], "창의 한계")
        try equal(try constants("protocol.ts", "LIVE_LIMITS"), ["list": Int64(LiveLimits.list), "name": Int64(LiveLimits.name), "shot": Int64(LiveLimits.shot), "blank": Int64(LiveLimits.blank), "shotHeight": Int64(LiveLimits.shotHeight), "shotQuality": Int64(LiveLimits.shotQuality)], "떨어져서 조종하는 앱의 한계")
        return nil
    }

    static func agents() throws -> String? {
        let v = vectors("agents"), now = v.long("now"), cases = v.objects("cases")
        for c in cases {
            let got = Usage.read(c["text"]?.text ?? c["in"]!.line, now: now), want = c.value("want")
            try expect((got == nil) == (want == nil), c.str("name")); try same(want, got?.json, c.str("name"))
            for secret in ["example", "Some One"] { try expect(got?.json.line.contains(secret) != true, "계정이 새었다: " + c.str("name")) }
        }
        // 흐른 시간만큼 나이가 들고, 다시 찰 때가 지나면 쓰지 않은 것이 된다.
        let a = Agent(id: "claude", ageMs: 1000, limits: [.init(minutes: 300, model: nil, used: 40, leftMs: 5000), .init(minutes: 10080, model: nil, used: 7, leftMs: nil)])
        try equal(Agent(id: "claude", ageMs: 5999, limits: [.init(minutes: 300, model: nil, used: 40, leftMs: 1), a.limits[1]]), a.after(4999), "아직")
        try equal(Agent(id: "claude", ageMs: 6000, limits: [.init(minutes: 300, model: nil, used: 0, leftMs: nil), a.limits[1]]), a.after(5000), "다시 찼다")
        return "\(cases.count)개"
    }

    /// 다른 글을 같다고 하면 열쇠를 모르는 상대가 들어온다. 드물게 틀리는 것도 잡도록 많이 견준다.
    static func secrets() throws -> String? {
        let d = Dice(7), letters = Array("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_".utf8); var n = 0
        func text(_ bytes: [UInt8]) -> String { String(decoding: bytes, as: UTF8.self) }
        for _ in 0..<20_000 {
            let a = (0..<43).map { _ in d.pick(letters) }, b = (0..<43).map { _ in d.pick(letters) }
            try expect(Proof.same(text(a), text(a)), "같은 글을 다르다고 했다"); try expect(a == b || !Proof.same(text(a), text(b)), "다른 글을 같다고 했다: \(text(a)) \(text(b))"); n += 2
        }
        // 한 자리만 달라도, 길이만 달라도 다르다.
        let a = (0..<43).map { _ in d.pick(letters) }
        for i in a.indices { for c in letters where c != a[i] { var b = a; b[i] = c; try expect(!Proof.same(text(a), text(b)) && !Proof.same(text(b), text(a)), "\(i)번째 글자"); n += 2 } }
        for k in 0..<43 { try expect(!Proof.same(text(a), text(Array(a.prefix(k)))) && !Proof.same(text(Array(a.prefix(k))), text(a)), "앞의 \(k)글자"); n += 2 }
        try expect(Proof.same("", "") && !Proof.same("", "a") && !Proof.same("가", "각"), "빈 글과 한글")
        return "\(n)쌍"
    }

    static func pairing() throws -> String? {
        let v = vectors("pairing"), spki = v.str("spki"), keyHash = v.str("keyHash"), key = v.str("tabletKeyDer")
        try equal(spki, Proof.hash(Proof.decode(v.str("hostSpkiDer"))!), "지문"); try equal(keyHash, Proof.hash(Proof.decode(key)!), "열쇠")
        for c in v.objects("compare") {
            try equal(c.str("commit"), Proof.commit(spki: spki, keyHash: keyHash, hostNonce: c.str("hostNonce")), "약속")
            try equal(c.str("code"), Proof.code(spki: spki, keyHash: keyHash, tabletNonce: c.str("tabletNonce"), hostNonce: c.str("hostNonce")), "여섯 자리")
        }
        for s in ["hello", "pair", "pairOpen"].map({ v[$0]! }) {
            let lines = s.names("lines"), proof = s.str("proof")
            try expect(Proof.verify(key: key, proof: proof, lines: lines), s.line)
            for i in lines.indices { var other = lines; other[i] += "x"; try expect(!Proof.verify(key: key, proof: proof, lines: other), "고친 줄 \(i)") }
            for (k, p) in [(key, "AAAA"), (key, "가"), ("AAAA", proof), (key + "A", proof)] { try expect(!Proof.verify(key: k, proof: p, lines: lines), "틀린 증명을 받았다") }
        }
        return nil
    }

    static func lease() throws -> String? {
        let file = vectors("lease"); var steps = 0
        for scenario in file.objects("scenarios") {
            var env = file["defaults"]!, sent: [Json] = [], n = 0
            let lease = HostLease(nonce: { n += 1; return "n\(n)" }, key: { "J" }) { m in
                switch m {
                case let .leaseChallenge(e, x): sent.append(["challenge", .int(Int64(e)), .text(x)])
                case let .leaseRefused(e, x): sent.append(["refused", .int(Int64(e)), .text(x)])
                case let .leaseEnded(e, x): sent.append(["ended", .int(Int64(e)), .text(x)])
                case let .leaseConfirm(e, x, _): sent.append(["confirm", .int(Int64(e)), .text(x)])
                default: fatalError("\(m)")
                }
            }
            func update() { lease.update(HostEnv(paused: env.flag("paused"), screen: env.str("screen"), cal: env["cal"]?.text, basis: env.str("basis"), hub: env.str("hub"), keyboard: env.str("keyboard"), gen: env.long("gen"))) }
            update()
            for step in scenario.objects("steps") {
                let at = step.long("at"), name = "\(scenario.str("name")) @\(at)"
                sent = []; steps += 1
                if let next = step.value("env")?.map { for (k, v) in next { env = env.with(k, v) }; update() }
                if let r = step.value("request")?.list { lease.request(Int(r[0].int!), r[1].text!, at) }
                if let r = step.value("answer")?.list { lease.answer(Int(r[0].int!), r[1].text!, at) }
                if let r = step.value("release")?.int { lease.release(Int(r)) }
                if let r = step.value("confirm")?.bool { lease.confirm(r, at) }
                if step.value("tick") != nil { lease.tick(at) }
                if let c = step.value("check")?.list { try equal(step.str("is"), lease.check(Int(c[0].int!), c[1].text!, at) ?? "ok", name) }
                try same(step["out"] ?? [], .list(sent), name)
            }
        }
        return "걸음 \(steps)"
    }

    static func gate() throws -> String? {
        let file = vectors("gate"), cases = file.objects("cases")
        func put(_ j: Json, _ path: ArraySlice<Substring>, _ v: Json) -> Json { let k = String(path.first!); return j.with(k, path.count == 1 ? v : put(j[k]!, path.dropFirst(), v)) }
        for c in cases {
            var o = file["base"]!; let name = c.str("name")
            for (path, v) in c.value("set")?.map ?? [:] { o = put(o, path.split(separator: ".")[...], v) }
            let map = Keymap(Os(id: o.str("os")))
            _ = map.set(Dictionary(uniqueKeysWithValues: o["changed"]!.map!.map { ($0.key, $0.value.text) }))
            for (id, k) in o["user"]!.map! { map.user[id] = UserKey(chord: k.str("chord"), label: id, ref: k["ref"]?.text) }
            var a = c["action"]!; for (k, v) in ["t": "action", "id": 1, "epoch": 1, "nonce": "n1"] as Ordered<Json> { a = a.with(k, v) }
            guard case .action(let action)? = try HostWire.read(a.line, limit: 65536) else { throw Failed(name) }
            let audio = AudioReport(output: try o.may("output"), speaker: "none", choices: [], switchable: false, mic: try o.may("mic"))
            let now = Now(focus: try o.need("focus"), input: try o.need("input"), held: o["input"]!.names("held"), apps: try o.need("apps"), audio: audio, recent: o.num("recent"), lives: try o.need("lives"))
            let got = Gate(map).judge(action, lease: o.str("lease") == "ok" ? nil : o.str("lease"), now)
            if c.str("is") == "ok" {
                guard case .run(let way) = got else { throw Failed("\(name): \(got)") }
                try equal(c.str("via"), way.via, name); try equal(c["chord"]?.text, way.chord?.text, name)
            } else { try equal(Verdict.no(c.str("is"), key: c["key"]?.text), got, name) }
        }
        return "\(cases.count)개"
    }

    static func usb() throws -> String? {
        let file = vectors("usb"), cases = file.objects("cases"); var steps = 0
        let nodes = try file["nodes"]!.map!.reduce(into: [String: UsbNode]()) { $0[$1.key] = try UsbNode(json: $1.value) }, groups = file["groups"]!.map!
        func tree(_ names: [String]) -> [UsbNode] { names.flatMap { n in groups[n].map { $0.list!.map { $0.text! } } ?? [n] }.map { nodes[$0]! } }
        func stored(_ o: Json) -> Boundary {
            let only = o.names("only")
            func device(_ n: String) -> Boundary.Device { .init(id: nodes[n]!.id, product: nodes[n]!.product, only: only.contains(n)) }
            return Boundary(cal: o.str("cal"), basis: o.str("basis"), keyboards: o.names("keyboards").map(device), speakers: o.names("speakers").map(device), hub: o["hub"]?.text.map(device))
        }
        func ids(_ v: [String]) -> [String] { v.map { nodes[$0]!.id } }
        for c in cases {
            var reported: CalReport?, kept: Boundary?, run = "", n = 0
            let watch = UsbWatch(c["saved"]?.text.map { stored(file["boundaries"]![$0]!) }, report: { reported = $0 }, save: { kept = $0 })
            for s in c.objects("steps") {
                let at = s.long("at"); n += 1; steps += 1; let name = "\(c.str("name")) · \(n)번째(\(at)ms)"
                reported = nil; kept = nil
                let target = s["run"]?.text ?? run, before = watch.usb; var told = false
                if s.has("seen") { told = watch.seen(tree(s.names("seen")), at, replugged: Set(ids(s.names("again")))) }
                else if let b = s["begin"]?.text { run = b; watch.begin(b, at) }
                else if let leg = s["mark"]?.int { watch.mark(target, Int(leg), at) }
                else if let end = s["end"] { told = watch.end(target, accept: end != .null, basis: end.text ?? "hub") }
                else { watch.tick(at) }
                try equal(before != watch.usb, told, name + " 돌려준 값")
                if let changed = s["changed"]?.bool { try equal(changed, told, name) }
                if let want = s.value("usb")?.map { for (k, v) in want { try same(v, watch.usb.whole[k], "\(name) usb.\(k)") } }
                if s.has("speaker") { try equal(s["speaker"]!.bool, watch.speaker, name) }
                if s.has("wake") { try equal(s["wake"]!.int, watch.wakeAt, name + " wake") }
                if let report = s["report"] {
                    if report.map == nil { try expect(reported == nil, name + " 보내지 않아야 한다") } else {
                        guard let r = reported else { throw Failed(name + " 보고가 없다") }
                        func list(_ x: CalCount) -> Json { [x.hub, x.keyboard, x.mouse, x.speaker, x.other].json }
                        let moves: Json = r.hub == nil ? .null : [("hub", r.hub), ("keyboard", r.keyboard), ("speaker", r.speaker), ("tablet", r.tablet)].filter { $0.1 == true }.map(\.0).json
                        let got: Json = .object(["leg": r.leg, "settled": r.settled, "gained": list(r.gained), "lost": list(r.lost), "moves": moves])
                        for (k, v) in report.map! { try same(v, got[k], "\(name) \(k)") }
                    }
                }
                guard let boundary = s["boundary"] else { continue }
                if boundary.map == nil { try expect(kept == nil, name + " boundary"); continue }
                guard let got = kept else { throw Failed(name + " 저장하지 않았다") }
                for (k, v) in boundary.map! {
                    let list = (v.list ?? []).map { $0.text! }
                    switch k {
                    case "cal": try equal(v.text, got.cal, name)
                    case "basis": try equal(v.text, got.basis, name)
                    case "hub": try equal(v.text.map { nodes[$0]!.id }, got.hub?.id, name)
                    case "keyboards": try equal(ids(list), got.keyboards.map(\.id), name)
                    case "speakers": try equal(ids(list), got.speakers.map(\.id), name)
                    case "only": try equal(ids(list).sorted(), ([got.hub].compactMap { $0 } + got.keyboards + got.speakers).filter(\.only).map(\.id).sorted(), name)
                    default: throw Failed(k)
                    }
                }
            }
        }
        return "\(cases.count)편 · 걸음 \(steps)"
    }

    static func json() throws -> String? {
        for (text, want) in [
            ("{\"a\":[1,-2,3.5,1e2,true,false,null],\"가\":\"\\u0041\\ud83d\\ude00\\n\\/\"}", ["a": [1, -2, .real(3.5), .real(100), true, false, .null], "가": "A😀\n/"]),
            (" [ ] ", []), ("-0", 0), ("9223372036854775807", .int(.max)), ("9223372036854775808", .real(9223372036854775808)), ("{\"a\":1,\"a\":2}", ["a": 2]),
        ] as [(String, Json)] { try equal(want, try Json.parse(text), text); try equal(want, try Json.parse(want.line), "다시 " + text) }
        for bad in ["", "01", "1.", ".5", "+1", "1e", "-", "\"", "\"\\x\"", "\"\\ud800\"", "\"\\ud800\\u0041\"", "\"\\udc00\"", "\"\n\"", "[1,]", "[1 2]", "{\"a\"}", "{\"a\":}", "{,}", "{a:1}", "tru", "nul", "[", "{\"a\":1", "1 2", "NaN", "1e999", String(repeating: "[", count: 65) + String(repeating: "]", count: 65)] {
            try expect((try? Json.parse(bad)) == nil, "받지 않아야 한다: \(bad.prefix(40))")
        }
        for s in ["", "가나다", "\u{0}\u{1F}\"\\\u{7F}", "👨‍👩‍👧", "\u{2028}"] { try equal(.text(s), try Json.parse(Json.text(s).line), "글자") }
        // 다른 언어와 똑같이 받거나 버린다.
        let cases = vectors("json").objects("cases")
        for c in cases {
            let text: String
            if let n = c["nest"]?.int.map({ Int($0) }) {
                let open = String(repeating: "[", count: n - 1), shut = String(repeating: "]", count: n - 1), inside = c.flag("empty") ? "" : "1"
                text = "{\"t\":\"beat\",\"x\":\(open)\(inside)\(shut)}"
            } else { text = c.str("text") }
            try equal(c.flag("ok") ? ToHost.beat : nil, (try? HostWire.read(text, limit: Limits.messageBytes)) ?? nil, c.str("name"))
        }
        return "\(cases.count)개"
    }
}
