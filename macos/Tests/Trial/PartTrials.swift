import DeckCore
import DeckHost
import Foundation

/// 맥에 넣고 맥에서 읽는 값을 다루는 작은 부품들. 맥이 하는 말을 흉내 내어 본다.
enum PartTrials {
    // ── 키를 넣는다 ──

    /// 넣은 키들을 진짜 키보드처럼 다시 읽는다. 모두 떼지 않았으면 그렇다고 적는다.
    static func read(_ s: [Stroke]) -> String {
        var c = Combination(), all: [String] = [], down = Set<UInt16>()
        for k in s {
            if k.down { down.insert(k.code) } else { down.remove(k.code) }
            if let chord = c.feed([59, 62, 58, 61, 56, 60, 55, 54].contains(k.code) ? .flags(k.code, k.flags) : k.down ? .down(k.code) : .up(k.code)).chord { all.append(chord) }
        }
        return all.joined(separator: " ") + (down.isEmpty && (s.last?.flags ?? 0) & 0x1E0000 == 0 ? "" : " (눌린 채)")
    }
    static func strokes() throws -> String? {
        func line(_ s: [Stroke]?) -> String { s.map { $0.map { "\($0.down ? "+" : "-")\($0.code):\(String($0.flags, radix: 16))" }.joined(separator: " ") } ?? "없음" }
        func of(_ chord: String) -> String { line(Strokes.of(Chord(chord, .macos)!)) }
        try equal("+59:40101 +58:c0121 +56:e0123 +55:1e012b +40:1e012b -40:1e012b -55:e0123 -56:c0121 -58:40101 -59:100", of("Ctrl+Opt+Shift+Cmd+K"), "넷과 K")
        // 진짜 키보드가 함께 싣는 비트. F 키에는 fn을 싣지 않는다.
        for (chord, want) in ["B": "+11:100 -11:100", "Left": "+123:a00100 -123:a00100", "Home": "+115:800100 -115:800100", "Delete": "+117:800100 -117:800100", "Num7": "+89:200100 -89:200100", "F11": "+103:100 -103:100", "F20": "+90:100 -90:100", "Shift+PageUp": "+56:20102 +116:820102 -116:820102 -56:100"] { try equal(want, of(chord), chord) }
        // 팩에 적힌 조합은 모두 보낼 수 있고, 보낸 것을 키보드처럼 다시 읽으면 그 조합이다.
        var count = 0
        for p in Packs.all.values { for text in p.actions.values.compactMap(\.mac) + p.common.values.compactMap(\.mac) { let c = Chord(text, .macos)!; count += 1; try equal(c.text, Strokes.of(c).map(read) ?? "없음", "\(p.id) \(text)") } }

        // 맥이 듣는 단축키. 손대지 않았으면 처음 값, 바꿨으면 바꾼 것, 끈 것은 누르지 않는다.
        let first: [SystemKey: String?] = [.overview: "Ctrl+Up", .desktop: "F11", .previous: "Ctrl+Left", .next: "Ctrl+Right", .search: "Cmd+Space", .region: "Shift+Cmd+4", .video: "Shift+Cmd+5", .dictation: nil]
        for k in SystemKey.allCases { for table in [nil, [:], ["\(k.rawValue)": ["enabled": true]], ["\(k.rawValue)": "?"]] as [[String: Any]?] { try equal(first[k]!, k.strokes(table).map(read), "\(k) 처음 값") } }
        try equal("+103:800100 -103:800100", line(SystemKey.desktop.strokes(nil)), "맥이 듣는 F11에는 fn이 실린다")
        func one(_ enabled: Any, _ type: String, _ p: [Any]) -> [String: Any] { ["32": ["enabled": enabled, "value": ["type": type, "parameters": p]] as [String: Any]] }
        try equal("F3", SystemKey.overview.strokes(one(true, "standard", [65535, 99, 0x800000])).map(read), "바꾼 것"); try equal("Ctrl+Opt+M", SystemKey.overview.strokes(one(1, "standard", [109, 46, 0xC0000])).map(read), "켜짐을 수로 적은 것"); try equal("Ctrl+Up", SystemKey.search.strokes(["64": ["enabled": true, "value": ["type": "standard", "parameters": [65535, 126, 0x840000]]]]).map(read), "다른 번호의 것")
        for (why, table) in [("끔", one(false, "standard", [65535, 126, 0x840000])), ("끔 0", one(0, "standard", [65535, 126, 0x840000])), ("수정 키 두 번", one(true, "modifier", [262144, 4294705151])), ("키가 없다", one(true, "standard", [65535, 65535, 0])), ("모자란 값", one(true, "standard", [65535, 126])), ("글자", one(true, "standard", ["a", "b", "c"])), ("음수", one(true, "standard", [65535, -1, 0]))] { try expect(SystemKey.overview.strokes(table) == nil, why) }
        try equal("Cmd+D", SystemKey.dictation.strokes(["164": ["enabled": true, "value": ["type": "standard", "parameters": [100, 2, 0x100000]]]]).map(read), "조합으로 바꾼 받아쓰기")
        return "팩의 조합 \(count)"
    }
    /// 글자 자리가 다른 자판. 글은 표에 적힌 차례(ANSI의 자리)로 그 자리에서 나오는 글자들이고, 마지막 글자는 유럽 키보드에만 있는 키(10)의 것이다.
    private static let ansi = "`1234567890-=qwertyuiop[]\\asdfghjkl;'zxcvbnm,./§"
    private static let boards = [
        "Dvorak": "`1234567890[]',.pyfgcrl/=\\aoeuidhtns-;qjkxbmwvz§", "AZERTY": "<&é\"'(§è!çà)-azertyuiop^$`qsdfghjklmùwxcvbn,;:=@", "QWERTZ": "<1234567890ß´qwertzuiopü+#asdfghjklöäyxcvbnm,.-^",
        "왼손 Dvorak": "`[]/pfmlj4321;qbyurso.65=\\-kcdtheaz87'xgvwni,09§",
    ]
    static func places() throws -> String? {
        let codes = Dictionary(uniqueKeysWithValues: zip(ansi.dropLast(), ansi.dropLast().map { c in Keys.characters.first { $0.text == String(c) }!.code })), order = ansi.dropLast().map { codes[$0]! } + [10]
        func board(_ s: String) throws -> [UInt16: String] { try equal(order.count, s.count, "자판의 글자 수 \(s)"); return Dictionary(uniqueKeysWithValues: zip(order, s.map(String.init))) }
        func press(_ chord: String, _ p: KeyPlaces) -> String { Strokes.of(Chord(chord, .macos)!, p).map { read($0) } ?? "없음" }
        try equal(47, Keys.characters.count, "글자 키"); let us = try board(ansi); try equal(KeyPlaces(), KeyPlaces { c, _ in us[c] }, "QWERTY에서는 그대로다"); try equal(KeyPlaces(), KeyPlaces { _, _ in nil }, "읽지 못한 자판"); try equal(KeyPlaces(), KeyPlaces { c, _ in c == 18 ? "1" : "я" }, "라틴 글자가 없는 자판")
        var refused: [String] = []
        for (name, text) in boards.sorted(by: { $0.key < $1.key }) {
            let b = try board(text), p = KeyPlaces { c, _ in b[c]?.uppercased() }
            for k in Keys.characters { for command in [true, false] {
                guard let at = p.at(k.code, command: command) else { refused.append("\(name) \(k.text)"); continue }
                // 누른 자리에서 나오는 글자는 바라던 것이거나, 숫자 줄이거나, 아무 단축키도 아닌 글자다.
                try expect(b[at] == k.text || at == k.code && (("0"..."9").contains(k.text) || b[at]!.utf8.count > 1), "\(name)에서 \(k.text) 대신 \(b[at]!)"); try equal(k.code, p.from(at, command: command), "\(name)에서 \(k.text)를 다시 읽으면")
            } }
        }
        try equal(["AZERTY .", "AZERTY /", "AZERTY [", "AZERTY \\", "AZERTY ]", "QWERTZ /", "QWERTZ \\", "QWERTZ ]", "QWERTZ `"], Set(refused).sorted(), "바로 누를 수 없는 글자")
        let azerty = try board(boards["AZERTY"]!), dvorak = try board(boards["Dvorak"]!), a = KeyPlaces { c, _ in azerty[c] }, d = KeyPlaces { c, _ in dvorak[c] }, half = KeyPlaces { c, command in (command ? us : dvorak)[c] }
        // 자리로 읽으면 다른 조합이지만 그 자판에서는 바라던 조합이다.
        try equal("Cmd+W", press("Cmd+Z", a), "AZERTY의 되돌리기"); try equal("Cmd+4", press("Cmd+4", a), "AZERTY의 숫자"); try equal("없음", press("Cmd+Slash", a), "누를 수 없는 것"); try equal("Shift+Cmd+Slash", press("Shift+Cmd+Z", d), "Dvorak의 다시 실행"); try equal("Cmd+Left", press("Cmd+Left", d), "글자가 아닌 키")
        try equal("Cmd+Z", press("Cmd+Z", half), "Cmd를 누르면 QWERTY인 자판"); try equal("Slash", press("Z", half), "그 자판에서 혼자 누른 글자")
        var got: [String] = []; let r = Recorder { got.append($0) }; r.listen(true, held: [], a)
        for s in [.flags(55, 0x100108), .down(13), .up(13), .flags(55, 0x100), .down(44), .up(44)] as [Combination.Stroke] { try expect(r.feed(s), "기록하는 동안의 키") }; try equal(["Cmd+Z", "Equal"], got, "AZERTY에서 기록한 조합")
        return "자판 \(boards.count)"
    }

    // ── 인증서 ──

    /// DER 한 조각
    private struct Der {
        let tag: UInt8, body: [UInt8], whole: [UInt8]
        /// 남는 글자가 있거나 길이를 짧게 적을 수 있었으면 오류
        static func all(_ b: [UInt8]) throws -> [Der] {
            var out: [Der] = [], i = 0
            while i < b.count {
                let from = i, tag = b[i]; guard i + 1 < b.count else { throw Failed("잘린 조각") }
                var n = Int(b[i + 1]); i += 2
                if n > 127 { let k = n & 127; guard k > 0, i + k <= b.count, b[i] != 0 else { throw Failed("길이") }; n = b[i..<(i + k)].reduce(0) { $0 << 8 | Int($1) }; i += k; guard n > 127, k == 1 || n > 255 else { throw Failed("길게 적은 길이") } }
                guard i + n <= b.count else { throw Failed("잘린 조각") }; out.append(Der(tag: tag, body: Array(b[i..<(i + n)]), whole: Array(b[from..<(i + n)]))); i += n
            }
            return out
        }
        func parts() throws -> [Der] { try Der.all(body) }
    }
    static func certificate() throws -> String? {
        func hex(_ b: [UInt8]) -> String { b.map { String(format: "%02x", $0) }.joined() }
        let key = Signer(), spki = Proof.decode(key.publicKey)!, now = Date(timeIntervalSince1970: 1_766_640_000); var size = 0
        for (serial, want) in [([0, 0, 0x7F, 1], "7f01"), ([0x80, 2], "008002"), ([0], "00"), ([UInt8](repeating: 0xFF, count: 16), "00" + String(repeating: "ff", count: 16))] as [([UInt8], String)] {
            let made = Certificate.make(spki, serial: serial, now: now) { key.sign($0) }, all = try Der.all(made); size = made.count; try equal([0x30], all.map(\.tag), "겉"); let top = try all[0].parts(); try equal([0x30, 0x30, 3], top.map(\.tag), "세 부분")
            try expect(top[2].body[0] == 0 && Proof.verify(point: Array(spki.suffix(65)), signature: Array(top[2].body.dropFirst()), message: top[0].whole), "서명"); try equal("06082a8648ce3d040302", hex(top[1].body), "서명하는 방법")
            let body = try top[0].parts(); try equal([0xA0, 2, 0x30, 0x30, 0x30, 0x30, 0x30, 0xA3], body.map(\.tag), "본문의 칸"); try equal("020102", hex(body[0].body), "판"); try equal(want, hex(body[1].body), "번호"); try equal(top[1].whole, body[2].whole, "방법은 두 곳에 같게 적는다")
            try equal(body[3].whole, body[5].whole, "스스로 서명했다"); try equal("310d300b06035504030c046465636b", hex(body[3].body), "이름"); try equal(["251223052000Z", "351223052000Z"], body[4].parts().map { String(decoding: $0.body, as: UTF8.self) }, "기한"); try equal([0x17, 0x17], body[4].parts().map(\.tag), "해를 두 자리로"); try equal(spki, body[6].whole, "공개키")
            try equal(["300c0603551d130101ff04023000", "300e0603551d0f0101ff040403020780", "30130603551d25040c300a06082b06010505070301"], body[7].parts()[0].parts().map { hex($0.whole) }, "쓰임새")
        }
        let late = Certificate.make(spki, serial: [1], now: Date(timeIntervalSince1970: 2_300_000_000)) { key.sign($0) }, span = try Der.all(late)[0].parts()[0].parts()[4].parts(); try equal(["421117085320Z", "20521116085320Z"], span.map { String(decoding: $0.body, as: UTF8.self) }, "2050년이 지난 기한"); try equal([0x17, 0x18], span.map(\.tag), "해를 네 자리로")
        do { _ = try Certificate.make(spki, serial: [1], now: now) { _ in throw Failed("서명하지 못했다") }; throw Failed("서명 없이 만들었다") } catch let e as Failed { try equal("서명하지 못했다", e.description, "오류") }
        return "\(size)바이트"
    }
    static func recorder() throws -> String? {
        var got: [String] = []; let r = Recorder { got.append($0) }
        try expect(!r.feed(.down(40)) && got.isEmpty, "듣기 전"); r.listen(true, held: ["Ctrl"]); try expect(r.feed(.down(40)) && r.feed(.up(40)), "K"); try expect(!r.feed(.flags(59, 0x100)), "듣기 전부터 눌려 있던 Ctrl을 뗀다"); try expect(r.feed(.flags(55, 0x100108)), "Cmd")
        r.listen(true, held: []); try expect(r.feed(.down(40)), "이미 듣고 있으면 처음부터 다시 하지 않는다"); r.listen(false, held: []); try expect(!r.feed(.down(41)), "그만 듣는다"); try equal(["K", "Cmd+K"], got, "조합")
        return nil
    }

    // ── 창의 자리 ──

    static func frames() throws -> String? {
        func f(_ b: Box, _ all: [Box]) -> [Int?] { let f = Frame(b, among: all); return [f.x, f.width, f.height, f.nth, f.same] }
        let a = Box(10.4, 20, 300, 200), b = Box(10, 260.2, 300.3, 199.8), other = Box(10, 100, 301, 200), beside = Box(500, 20, 300, 200)
        try equal([10, 300, 200, 0, 1], f(a, [a]), "하나"); try equal([10, 300, 200, 0, 2], f(a, [b, other, a, beside]), "위"); try equal([10, 300, 200, 1, 2], f(b, [b, other, a, beside]), "아래")
        try equal([10, 300, 200, nil, 2], f(a, [a, a]), "똑같은 자리에 겹쳤다"); try equal([10, 300, 200, 1, 3], f(Box(10, 90, 300, 200), [a, b]), "옮기는 도중"); try equal([10, 300, 200, 0, 1], f(a, []), "목록에 없다"); try expect(Frame(a, among: [a]).child == nil, "딸린 창인지는 모른다")
        return nil
    }
    static func panes() throws -> String? {
        typealias S = Panes.Screen; typealias K = Foreground.Key
        let home = S(whole: Box(0, 0, 1513, 982), visible: Box(0, 38, 1513, 880)), wide = S(whole: Box(1513, -200, 2560, 1440), visible: Box(1513, -175, 2560, 1415)), both = [home, wide]
        var p = Panes(); let k = K(process: 1, window: 1), was = Box(100, 100, 800, 600)
        try equal(Box(0, 38, 756, 880), p.target(k, was, .left, both), "왼쪽"); try equal(Box(756, 38, 757, 880), p.target(k, was, .right, both), "오른쪽"); try equal(home.visible, p.target(k, was, .full, both), "전체"); try equal(nil, p.target(k, was, .left, []), "화면을 모른다")
        // 많이 걸친 화면에 맞춘다. 어느 화면에도 없으면 아무 화면에나 맞춘다.
        try equal(Box(2793, -175, 1280, 1415), p.target(k, Box(1400, 0, 900, 600), .right, both), "두 화면에 걸친 창"); try equal(home.visible, p.target(k, Box(1000, 0, 900, 600), .full, both), "첫 화면에 많이 걸친 창"); try expect(p.target(k, Box(-9000, 0, 10, 10), .full, both) != nil, "화면 밖의 창")
        // 전체로 맞춘 것을 다시 맞추면 돌아간다. 놓인 자리가 조금 달라도 알아본다. 사용자가 옮겼으면 다시 맞춘다.
        let after = Box(0, 38, 1510, 875); p.placed(k, was, after, .full); try equal(was, p.target(k, Box(1, 37, 1511, 874), .full, both), "다시 누르면 돌아간다"); try equal(Box(0, 38, 756, 880), p.target(k, after, .left, both), "반쪽은 돌아가지 않는다"); try equal(home.visible, p.target(k, Box(50, 38, 1510, 875), .full, both), "사용자가 옮겼다"); try equal(home.visible, p.target(K(process: 1, window: 2), after, .full, both), "다른 창")
        p.placed(k, after, Box(0, 38, 756, 880), .left); try equal(home.visible, p.target(k, after, .full, both), "반쪽으로 옮긴 뒤에는 잊는다"); p.placed(k, home.visible, home.visible, .full); try equal(home.visible, p.target(k, home.visible, .full, both), "처음부터 꽉 찬 창")
        for n in 0..<17 { p.placed(K(process: 2, window: n), was, home.visible, .full) }; try equal(home.visible, p.target(K(process: 2, window: 0), home.visible, .full, both), "오래된 것은 잊는다"); try equal(was, p.target(K(process: 2, window: 1), home.visible, .full, both), "열여섯 개까지")
        return nil
    }

    // ── USB ──

    static func ports() throws -> String? {
        typealias F = Ports.Fact; typealias P = F.Part; typealias V = Ports.Voice
        var world: [UInt64: F] = [
            1: F(at: 0x0110_0000, vendor: 0x1111, product: 1, kind: 9, parts: [P(9, 0, 1)]), 2: F(at: 0x0112_0000, vendor: 0x1111, product: 1, kind: 9, parts: []),
            3: F(at: 0x0112_1000, vendor: 0x2222, product: 0xABC, kind: 0, name: "받는 것", parts: [P(3, 1, 1), P(3, 1, 2), P(3, 0, 0)]), 4: F(at: 0x0112_2000, vendor: 0x3333, product: 3, kind: 0, serial: "SER 9", name: "소리 막대", parts: [P(1, 1, 0), P(1, 2, 0), P(3, 0, 0)]),
            5: F(at: 0x0112_3000, vendor: 0x4444, product: 4, kind: 0, parts: [P(255, 255, 0, "Samsung mtp")]), 6: F(at: 0x0210_0000, vendor: 0x5555, product: 5, kind: 239, name: "카메라", parts: [P(14, 1, 0), P(1, 1, 0), P(1, 2, 0)]), 8: F(at: 0x1430_0000, vendor: 0x1_7777, product: 7, kind: 0, parts: [P(8, 6, 80)]),
        ]
        var asked: [UInt64] = []; let p = Ports { asked.append($0); return world[$0] }
        func look(_ voices: [V] = []) -> [UsbNode] { p.read(world.keys.sorted(by: >), voices) }
        func node(_ at: String) throws -> UsbNode { try look().first { $0.id.hasPrefix(at + "|") } ?? { throw Failed("\(at)가 없다") }() }
        let all = look(); try equal(["1100000|1111:0001", "1120000|1111:0001", "1121000|2222:0ABC", "1122000|3333:0003", "1123000|4444:0004", "14300000|7777:0007", "2100000|5555:0005"], all.map(\.id), "이름"); try equal([nil, "1100000|1111:0001", "1120000|1111:0001", "1120000|1111:0001", "1120000|1111:0001", nil, nil], all.map(\.parent), "위쪽 허브")
        try equal([["hub"], ["hub"], ["keyboard", "mouse"], ["speaker"], ["tablet"], [], []], all.map { $0.kinds.sorted() }, "종류"); try equal("2222:0ABC", try node("1121000").product, "제품")
        // 그대로면 다시 묻지 않고, 달라졌다고 하면 모두 다시 묻는다. 하나가 떨어지면 나머지는 묻지 않는다.
        asked = []; _ = look(); try equal([], asked, "그대로다"); p.stir(); _ = look(); try equal(7, asked.count, "달라졌다는 알림"); asked = []; world[8] = nil; try equal(6, look().count, "떨어졌다"); try equal([], asked, "남은 것은 안다")
        // 막 꽂힌 장치는 기능이 늦게 보인다. 알림이 없어도 보일 때까지 다시 묻는다.
        world[9] = F(at: 0x0112_4000, vendor: 0x6666, product: 6, kind: 0, parts: []); try equal([], try node("1124000").kinds, "아직 모른다"); asked = []; _ = look(); try equal([9], asked, "그 장치만 다시 묻는다"); world[9] = F(at: 0x0112_4000, vendor: 0x6666, product: 6, kind: 0, parts: [P(3, 1, 1)]); try equal(["keyboard"], try node("1124000").kinds, "보인다"); asked = []; _ = look(); try equal([], asked, "이제는 묻지 않는다")
        // 떨어졌다 같은 자리에 붙으면 번호가 다르다. 두 번 묻는 사이에 일어나도 안다.
        try equal([], p.replugged(), "다시 붙은 것이 없다"); let k = world.removeValue(forKey: 3)!; world[13] = k; _ = look(); try expect(p.waiting, "다시 붙은 것이 있다"); try equal(["1121000|2222:0ABC"], p.replugged(), "다시 붙은 것"); try expect(!p.waiting && p.replugged().isEmpty, "한 번만 말한다")
        world[13] = nil; world[14] = k; _ = look(); world[14] = nil; _ = look(); try equal([], p.replugged(), "다시 떨어졌다"); world[15] = k; _ = look(); try equal([], p.replugged(), "떨어진 것을 본 뒤에 붙었다")
        // 목록에는 있는데 물어보니 없다. 같은 자리에 둘이 잠깐 겹쳐 보인다.
        try equal(7, p.read(world.keys.sorted() + [77], []).count, "막 떨어졌다"); world[20] = k; try equal(2, Set(look().filter { $0.id.hasPrefix("1121000|") }.map(\.id)).count, "겹친 이름"); world[20] = nil
        // 소리 장치가 어디에 달렸는가. 자리, 일련번호, 하나뿐인 이름의 차례다.
        for (why, v) in [("자리", V(id: "AppleUSBAudioEngine:회사:무엇:1122000:2,1", name: "", plays: true)), ("일련번호", V(id: "AppleUSBAudioEngine:회사:무엇:SER 9:1", name: "", plays: true)), ("이름", V(id: "AppleUSBAudioEngine:회사:소리 막대:없음:1", name: "", plays: true)), ("보이는 이름", V(id: "다른 것", name: "소리 막대", plays: true))] { try equal("1122000|3333:0003", p.place(of: v), why) }
        try equal(nil, p.place(of: V(id: "AppleHDAEngineOutput:1B,0,1,1:0", name: "내장", plays: true)), "USB가 아니다"); try equal(nil, p.place(of: V(id: "x:1121000:1", name: "받는 것", plays: true)), "소리 장치가 아닌 것의 자리")
        world[21] = F(at: 0x0112_1100, vendor: 0x3333, product: 3, kind: 0, serial: "SER 8", name: "소리 막대", parts: [P(1, 1, 0)]); _ = look(); try equal(nil, p.place(of: V(id: "x", name: "소리 막대", plays: true)), "같은 이름이 둘이면 모른다"); world[21] = nil
        // 버스의 번호가 작으면 자리의 맨 앞에 0을 적는 것도 있고 빼는 것도 있다. 장치가 말하는 글에는 빈칸이 붙어 있기도 하다.
        world[22] = F(at: 0x0212_0000, vendor: 0x8888, product: 8, kind: 0, serial: " SER 22", name: "빈칸이 붙은 이름  ", parts: [P(1, 1, 0)]); _ = look()
        for id in ["a:b:02120000:1", "a:b:2120000:1", "a:b: 2120000 :1", "a:b:SER 22:1", "a:빈칸이 붙은 이름:-:1"] { try equal("2120000|8888:0008", p.place(of: V(id: id, name: "", plays: true)), id) }; try equal("2120000|8888:0008", p.place(of: V(id: "-", name: " 빈칸이 붙은 이름", plays: true)), "보이는 이름의 빈칸")
        for id in ["a:b:002120000:1", "a:b:FFFFFFFFFFFFFFFFFFFF:1", "a: : :1", "", ":::"] { try equal(nil, p.place(of: V(id: id, name: " ", plays: true)), "찾을 수 없는 것 \(id)") }; world[22] = nil
        // 녹음만 하는 것은 스피커가 아니다. 카메라의 마이크도 아니다.
        func kinds(_ v: V...) -> [String] { look(v).first { $0.id.hasPrefix("1122000|") }!.kinds.sorted() }; let mic = V(id: "a:1122000:1", name: "", plays: false), out = V(id: "a:1122000:2", name: "", plays: true); try equal([], kinds(mic), "마이크"); try equal(["speaker"], kinds(mic, out), "헤드셋"); try equal(["speaker"], kinds(out), "스피커")
        try equal("1122000|3333:0003", p.place(at: 0x0112_2000), "꽂힌 자리"); try equal(nil, p.place(at: 0x0112_9000), "빈 자리")
        world = [:]; try equal([], look(), "모두 떨어졌다")
        return nil
    }

    // ── 소리 ──

    static func sounds() throws -> String? {
        typealias D = Sounds.Device; typealias L = Sounds.Level; typealias A = ToHost.Args
        let own = D(id: "내장", name: "MacBook Pro 스피커", kind: "speaker", usb: false), bar = D(id: "a:1:2", name: "소리 막대", full: "소리 막대 (USB)", kind: "speaker", usb: true), mic = D(id: "a:1:1", name: "소리 막대", kind: "mic", usb: true)
        var s = Sounds()
        try equal(Sounds.Now.none, s.read(.init()), "아무것도 없다")
        var n = s.read(.init(outputs: [own, bar], output: "a:1:2", sound: L(volume: 0.456, muted: false, canVolume: true, canMute: true), mic: mic, voice: L(muted: true, canMute: true)))
        try equal(AudioReport(output: .init(ref: "o2", gen: 1, name: "소리 막대", kind: "speaker", shared: false, volume: 46, muted: false, canVolume: true, canMute: true), speaker: "none", choices: [.init(ref: "o1", name: "MacBook Pro 스피커", kind: "speaker"), .init(ref: "o2", name: "소리 막대", kind: "speaker")], switchable: false, mic: .init(ref: "i3", gen: 1, name: "소리 막대", live: false, canMute: true)), n.report, "보이는 모습")
        try equal(["a:1:2", "a:1:1"], n.voices.map(\.id), "USB의 것만"); try equal([true, false], n.voices.map(\.plays), "내는 것과 듣는 것"); try equal("a:1:2", n.output?.id, "지금 나오는 곳")
        func can(_ name: String, _ ref: String, _ gen: Int64) -> String? { s.device(name, A(ref: ref, gen: gen)) }
        try equal(["a:1:2", "a:1:2", "a:1:1"], [can("host.volume", "o2", 1), can("host.mute", "o2", 1), can("host.mic", "i3", 1)], "지금의 손잡이"); try equal([nil, nil, nil, nil], [can("host.volume", "o1", 1), can("host.volume", "o2", 2), can("host.mic", "o2", 1), can("host.volume", "i3", 1)], "다른 손잡이")
        // 붙었다 떨어지거나 기본이 바뀌면 옛 손잡이로는 아무것도 하지 못한다. 별칭은 그대로다.
        n = s.read(.init(outputs: [own, bar], output: "a:1:2", mic: mic, moved: ["a:1:2"])); try equal([2, 1], [n.report.output!.gen, n.report.mic!.gen], "다시 붙었다"); try equal([nil, "a:1:2"], [can("host.volume", "o2", 1), can("host.volume", "o2", 2)], "새 손잡이")
        n = s.read(.init(outputs: [own, bar], output: "내장")); try equal(["o1", "2"], [n.report.output!.ref, "\(n.report.output!.gen)"], "알림 없이 바뀌었다"); try expect(n.report.mic == nil && n.voices.map(\.id) == ["a:1:2"] && n.output == nil, "마이크가 없다"); n = s.read(.init(outputs: [own, bar], output: "a:1:2", moved: ["a:1:2"])); try equal(3, n.report.output!.gen, "알림이 왔으면 한 번만 센다")
        n = s.read(.init(outputs: [own], output: "a:1:2")); try expect(n.report.output == nil && s.device("host.volume", A(ref: "o2", gen: 3)) == nil, "막 떨어진 장치"); n = s.read(.init(outputs: [own, bar], output: "a:1:2")); try equal("o2", n.report.output?.ref, "다시 붙어도 같은 별칭")
        // 읽을 수 없는 값과 벗어난 값
        for (v, want) in [(nil, nil), (-0.2, 0), (0.004, 0), (0.005, 1), (0.994, 99), (1.7, 100)] as [(Double?, Int?)] { try equal(want, s.read(.init(outputs: [own], output: "내장", sound: L(volume: v))).report.output!.volume, "\(String(describing: v))") }
        try expect(s.read(.init(mic: mic)).report.mic!.live == nil, "켜져 있는지 모르는 마이크")
        // 짧은 이름이 같으면 긴 이름으로 가른다.
        let two = [D(id: "x", name: "모니터", full: "모니터 (HDMI)", kind: "display", usb: false), D(id: "y", name: "모니터", full: "모니터 (USB-C)", kind: "display", usb: false), D(id: "z", name: "모니터 셋", full: "긴 이름", kind: "display", usb: false)]; try equal(["모니터 (HDMI)", "모니터 (USB-C)", "모니터 셋"], s.read(.init(outputs: two)).report.choices.map(\.name), "겹치는 이름")
        return nil
    }

    // ── 주소 ──

    static func lan() throws -> String? {
        for a in ["10.0.0.1", "10.255.1.2", "172.16.0.1", "172.31.255.254", "192.168.0.1", "192.168.255.1"] { try expect(Lan.home(a), a) }
        for a in ["9.255.255.255", "11.0.0.1", "172.15.0.1", "172.32.0.1", "192.167.1.1", "192.169.1.1", "169.254.1.1", "127.0.0.1", "100.64.0.1", "0.0.0.0", "8.8.8.8", "255.255.255.255", "::1", "fe80::1", "fd00::1", "", "10.0.0", "10.0.0.1.2", "10.0.0.256", "10.0.0.+1", "10.0.0.1 ", "10..0.1", "١٠.0.0.1"] { try expect(!Lan.home(a), a) }
        typealias C = Lan.Card
        let wire = C(real: true, way: true, at: ["fe80::1", "192.168.50.7", "192.168.50.7"]), air = C(real: true, way: true, at: ["192.168.50.8"]), box = C(real: true, way: false, at: ["192.168.64.1"]), tunnel = C(real: false, way: true, at: ["10.8.0.2"])
        try equal(["192.168.50.7", "192.168.50.8"], Lan.pick([tunnel, box, wire, air]), "길이 있는 것"); try equal(["192.168.64.1"], Lan.pick([tunnel, box]), "길이 없으면 있는 대로"); try equal([], Lan.pick([tunnel, C(real: true, way: true, at: ["8.8.8.8", "169.254.3.4"])]), "집 안 주소가 없다"); try equal(["192.168.64.1"], Lan.pick([C(real: true, way: true, at: ["100.64.3.2"]), box]), "집 안 주소가 없는 길은 세지 않는다"); try equal(4, Lan.pick([C(real: true, way: true, at: (1...9).map { "10.0.0.\($0)" })]).count, "넷까지")
        var told = 0; let l = Lan { told += 1 }; try equal("offline", l.state, "처음"); l.set([wire]); try equal([], l.addresses, "문을 열기 전"); try equal("ready", l.state, "이어졌다"); l.opened(47611); try equal(["192.168.50.7:47611"], l.addresses, "주소"); try expect(l.ours("192.168.50.7") && !l.ours("192.168.50.8"), "내 주소"); try equal(2, told, "달라질 때마다"); l.set([wire, tunnel]); l.opened(47611); try equal(2, told, "그대로다"); l.set([]); try equal("offline", l.state, "끊겼다"); try equal(3, told, "끊긴 것도 알린다")
        let only = Lan(only: "127.0.0.1") {}; only.set([wire]); only.opened(1); try equal(["127.0.0.1:1"], only.addresses, "시험할 때"); return nil
    }

    // ── 앞 창에 묻기 ──

    /// 맥의 설정에서 부르는 이름은 판마다 다르다. 사용자가 설정에서 찾을 이름을 그대로 말해야 한다.
    static func lacks() throws -> String? {
        func all(_ g: Grant, _ macOS: Int, _ picks: Bool, reads: Bool = true, asked: Bool = false) -> [String] { Lack.all(g, macOS: macOS, picks: picks, reads: reads, asked: asked).map { "\($0.id) \($0.title) \($0.why) \($0.needed ? "꼭" : "선택")\($0.again ? " 다시" : "")" } }
        for (macOS, picks, title, why) in [(14, false, "accessibilityTitle", "accessibilityWhy"), (26, false, "accessibilityTitle", "accessibilityWhy"), (27, false, "controlTitle", "accessibilityWhy"), (27, true, "overrideTitle", "overrideWhy"), (28, true, "overrideTitle", "overrideWhy")] {
            try equal(["accessibility \(title) \(why) 꼭"], all(.none, macOS, picks), "macOS \(macOS) \(picks)"); try equal([], all(.all, macOS, picks), "모두 허용한 macOS \(macOS)")
        }
        let input = "input inputTitle inputWhy 선택", some = "accessibility overrideTitle overrideSome 선택"
        try equal([some], all(.some, 27, true), "일부만 허용"); try equal([input, some], all(.some, 27, true, reads: false), "일부만 허용하고 입력 모니터링은 없다"); try equal([input + " 다시"], all(.all, 26, false, reads: false, asked: true), "물어본 뒤")
        try equal(["accessibility overrideTitle overrideWhy 꼭", input], all(.none, 27, true, reads: false), "아무것도 없다")
        // 고른 말이 모두 있고, 까닭은 어디를 눌러야 하는지까지 말한다. 없는 말을 찾으면 여기서 멈춘다.
        for g in [Grant.none, .some] { for (macOS, picks) in [(26, false), (27, false), (27, true)] { for l in Lack.all(g, macOS: macOS, picks: picks, reads: false, asked: false) { for id in [l.title, l.why] { let t = App.say(id); try expect(!t.ko.isEmpty && !t.en.isEmpty && !t.ko.contains("{") && !t.en.contains("{"), id) } } } }
        return nil
    }

    static func eyes() throws -> String? {
        let t = Tally(), lock = NSLock(); nonisolated(unsafe) var slow = 0, told: [Look] = [], who: Int32? = 5
        func on<T>(_ w: () -> T) -> T { lock.lock(); defer { lock.unlock() }; return w() }
        let e = Eyes(ahead: { on { who } }, ask: { t.add("물음"); let ms = on { slow }; if ms > 0 { Thread.sleep(forTimeInterval: Double(ms) / 1000) }; return Scene(app: .init(process: 7, id: "a", name: "가", path: "/"), busy: ms > 100) }, told: { l in on { told.append(l) } })
        func took(_ w: () throws -> Void) rethrows -> Double { let c = ContinuousClock(), d = try c.measure(w); return Double(d.components.attoseconds) / 1e15 + Double(d.components.seconds) * 1000 }
        let at = Uptime.now(); let l = e.look(within: 500); try expect(l?.hint == 5 && l?.scene.app?.process == 7 && l!.began >= at && l!.began <= Uptime.now() && on { told.count } == 1, "바로 답한다")
        // 늦으면 기다리지 않는다. 늦게 온 답은 따로 온다. 기다리다 떠난 물음은 앱에 묻지 않는다.
        on { slow = 150 }; let ms = try took { try expect(e.look(within: 30) == nil, "늦은 답을 기다렸다") }; try expect(ms >= 29 && ms < 90, "기다린 시간 \(ms)"); for _ in 0..<3 { try expect(e.look(within: 5) == nil, "앞의 물음이 끝나지 않았다") }
        try RuntimeTrials.until("늦게 온 답") { on { told.count == 2 } }; try expect(on { told[1].scene.busy }, "늦게 온 답"); on { slow = 0; who = nil }; let next = e.look(within: 1000); try expect(next != nil && next!.hint == nil, "다음 물음"); try equal(3, t["물음"], "앱에 물은 횟수")
        // 여러 번 살피라고 해도 밀린 것은 한 번에 한다.
        on { slow = 40 }; for _ in 0..<100 { e.peek() }; Thread.sleep(forTimeInterval: 0.02); for _ in 0..<100 { e.peek() }; on { slow = 0 }; try expect(e.look(within: 1000) != nil, "차례"); try expect((5...6).contains(t["물음"]), "물은 횟수 \(t["물음"])")
        return nil
    }
}
