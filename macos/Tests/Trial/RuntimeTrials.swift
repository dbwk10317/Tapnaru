import DeckCore
import DeckHost
import Foundation

/// 운영체제와 무관한 실행부. 줄(Loop), 태블릿이 붙는 문, 저장, QR을 본다.
enum RuntimeTrials {
    /// 조건이 될 때까지 기다린다. 정한 시간이 지나면 실패다. 여러 벌을 한꺼번에 돌려 볼 때는 CROWD=배수로 늘린다.
    static let crowd = ProcessInfo.processInfo.environment["CROWD"].flatMap(Int.init) ?? 1
    static func until(_ what: @autoclosure () -> String, _ ms: Int = 5000, _ ok: () -> Bool) throws {
        let ms = ms * crowd
        let end = Date().addingTimeInterval(Double(ms) / 1000)
        while !ok() { if Date() > end { throw Failed("\(ms) ms 안에 되지 않았다: \(what())") }; Thread.sleep(forTimeInterval: 0.002) }
    }

    // ── 줄 ──

    static func loop() throws -> String? {
        let l = Loop("시험"), t = Tally(); nonisolated(unsafe) var order: [Int] = [], woke: [Date] = []; let done = DispatchSemaphore(value: 0)
        DispatchQueue.concurrentPerform(iterations: 8) { _ in for _ in 0..<500 { l.post { t.add("일") } } }
        for i in 0..<100 { l.post { order.append(i) } }; l.post { done.signal() }; done.wait()
        try equal(4000, t["일"], "맡긴 일"); try equal(Array(0..<100), order, "맡긴 차례")
        try expect(!l.here, "밖에서 부른 것을 안이라고 한다"); l.queue.sync { t.add(l.here ? "안" : "밖") }; try equal(1, t["안"], "줄 안")
        // 끝없이 밀려와도 중간에 쉬는 차례가 온다. 돌려준 시간에 다시 부른다.
        l.queue.sync { l.idle = { t.add("쉼"); return nil } }; for _ in 0..<640 { l.post {} }; try until("쉬는 차례") { t["쉼"] >= 1 }
        l.queue.sync { woke = [Date()]; l.idle = { woke.append(Date()); return woke.count < 6 ? 20 : nil } }; l.post {}
        try until("다시 깨우기") { l.queue.sync { woke.count >= 6 } }
        let gaps = l.queue.sync { zip(woke.dropFirst(), woke.dropFirst(2)).map { $1.timeIntervalSince($0) * 1000 } }; try expect(gaps.allSatisfy { $0 >= 19 && $0 < 60 }, "20 ms마다여야 하는데 \(gaps)")
        l.queue.sync { l.idle = nil }
        let late = l.after(30) { t.add("늦게") }; l.after(10) { t.add("먼저") }; late.cancel(); Thread.sleep(forTimeInterval: 0.08); try equal([1, 0], [t["먼저"], t["늦게"]], "미룬 일")
        l.post { l.stop() }; l.post { t.add("끝난 뒤") }; Thread.sleep(forTimeInterval: 0.02); l.stop(); try equal(0, t["끝난 뒤"], "끝낸 뒤에 맡긴 일")
        return String(format: "20 ms 뒤에 깨기 최대 %.1f ms", gaps.max()!)
    }

    // ── 태블릿이 붙는 문 ──

    static let good = ["GET /v1 HTTP/1.1", "Host: deck", "Upgrade: websocket", "Connection: Upgrade", "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==", "Sec-WebSocket-Version: 13", "Sec-WebSocket-Protocol: deck.1"]
    private static func with(_ from: String, _ to: String?, _ all: [String] = good) -> [UInt8] {
        let l = all.flatMap { line -> [String] in guard line.contains(from) else { return [line] }; return to.map { line.replacingOccurrences(of: from, with: $0).components(separatedBy: "\n") } ?? [] }
        return Array(l.joined(separator: "\r\n").utf8)
    }
    static func greeting() throws -> String? {
        let cases: [([UInt8], Int)] = [
            (with("Host", "Host"), 101), (with("deck.1", "chat, deck.1"), 101), (with("Sec-WebSocket-Protocol: deck.1", "Sec-WebSocket-Protocol: chat\nSec-WebSocket-Protocol: deck.1"), 101), (with("Upgrade: websocket", "upgrade:WebSocket"), 101), (with("Connection: Upgrade", "Connection: keep-alive, Upgrade"), 101),
            (with("Host: deck", "Host: deck\nOrigin: https://example.com"), 403), (with("Host: deck", "Host: deck\norigin: null"), 403), (with("/v1", "/"), 404), (with("/v1", "/v1/"), 404), (with("/v1", "/v1?x"), 404),
            (with("deck.1", "deck.2"), 404), (with("Sec-WebSocket-Protocol", nil), 404), (with("GET", "POST"), 400), (with("HTTP/1.1", "HTTP/1.0"), 400), (with("Upgrade: websocket", nil), 400), (with("Connection", nil), 400), (with("Version: 13", "Version: 8"), 400),
            (with("dGhlIHNhbXBsZSBub25jZQ==", "dGhlIHNhbXBsZQ=="), 400), (with("dGhlIHNhbXBsZSBub25jZQ==", "!!!!IHNhbXBsZSBub25jZQ=="), 400), (with("Host: deck", "Host : deck"), 400), (with("Host: deck", "Host: deck\n folded"), 400), (with("Host: deck", ": deck"), 400),
            (with("Host: deck", "Host: deck\nHost: deck"), 400), ([], 400), (Array("GET  /v1 HTTP/1.1".utf8), 400), ([0xFF, 0xFE, 13, 10, 0], 400),
        ]
        for (head, code) in cases { try equal(code, Greeting.judge(head).code, String(decoding: head, as: UTF8.self)) }
        let key = Greeting.judge(with("Host", "Host")).key
        try expect(String(decoding: Greeting.answer(101, key), as: UTF8.self).contains("\r\nSec-WebSocket-Accept: s3pPLMBiTxaQ9kYGzzhZRbK+xOo=\r\n"), "표준의 예와 다르다")
        try equal(nil, Greeting.end(Array("a\r\n\r".utf8)), "덜 온 머리글"); try equal(1, Greeting.end(Array("a\r\n\r\n".utf8), from: 4), "나뉘어 온 끝")
        return "\(cases.count)개"
    }

    /// 이쪽에서 앱의 문(OBS)을 찾아갈 때. 표준과 다르게 답하면 이어졌다고 하지 않고, 보내는 것은 모두 가린다.
    static func calling() throws -> String? {
        let key = "dGhlIHNhbXBsZSBub25jZQ==", name = "obswebsocket.json", said = String(decoding: Greeting.ask("127.0.0.1", 4455, name, key), as: UTF8.self)
        try equal(good.filter { !$0.hasPrefix("GET") && !$0.hasPrefix("Host") }.map { $0.replacingOccurrences(of: "deck.1", with: name) }, Array(said.components(separatedBy: "\r\n").dropFirst(2).dropLast(2)), "요청"); try expect(said.hasSuffix("\r\n\r\n"), "요청의 끝")
        let right = ["HTTP/1.1 101 Switching Protocols", "Connection: Upgrade", "Sec-WebSocket-Accept: s3pPLMBiTxaQ9kYGzzhZRbK+xOo=", "Sec-WebSocket-Protocol: obswebsocket.json", "Server: WebSocket++/0.8.2", "Upgrade: websocket"]
        let cases: [(String, String, String?, Bool)] = [
            ("그대로", "HTTP", "HTTP", true), ("규약을 말하지 않음", "Protocol: ", nil, false), ("까닭이 없는 첫 줄", " Switching Protocols", "", true), ("소문자", "Upgrade: websocket", "upgrade: WebSocket", true),
            ("거절", "101", "200", false), ("옛 HTTP", "HTTP/1.1", "HTTP/1.0", false), ("다른 열쇠의 답", "s3pP", "s3pQ", false), ("답이 없음", "Accept", nil, false), ("다른 규약", "obswebsocket.json", "deck.1", false), ("Upgrade가 없음", "Upgrade: websocket", nil, false),
            ("Connection이 없음", "Connection", nil, false), ("부탁하지 않은 확장", "Server", "Sec-WebSocket-Extensions: permessage-deflate\nServer", false), ("같은 머리글 둘", "Server", "Server: a\nServer", false), ("HTTP가 아님", "HTTP/1.1 101 Switching Protocols", "안녕", false),
        ]
        for (what, from, to, ok) in cases { try equal(ok, Greeting.accepted(with(from, to, right), name, key), what) }; try expect(!Greeting.accepted([], name, key), "빈 답")
        // 가린 것은 문 쪽만, 가리지 않은 것은 찾아간 쪽만 읽는다. 가리는 값은 프레임마다 다르다.
        for n in [0, 1, 125, 126, 65_535, 65_536, 200_000] {
            let s = String(repeating: "x", count: n), hidden = Frames.text(s, masked: true), open = Frames.text(s); func read(_ b: [UInt8], _ masked: Bool) -> [Frames.Piece]? { var f = Frames(longest: 1 << 20, masked: masked); return try? f.feed(b) }
            try equal([.text(s)], read(hidden, true), "\(n)바이트 가린 것"); try equal([.text(s)], read(open, false), "\(n)바이트"); try expect(read(hidden, false) == nil && read(open, true) == nil, "\(n)바이트: 엉뚱한 쪽이 읽었다")
            try equal(open.count + 4, hidden.count, "\(n)바이트의 길이"); if n > 8 { try expect(Set((0..<8).map { _ in Frames.text(s, masked: true) }).count > 6, "가리는 값이 그대로다") }
            try equal([.ping([1, 2]), .close(1000)], read([0x89, 2, 1, 2] + Frames.close(), false), "문이 보낸 것")
        }
        return "\(cases.count)가지"
    }

    /// 태블릿이 보내는 프레임. 가림 값은 아무것이나 된다.
    static func frame(_ kind: UInt8, _ body: [UInt8], last: Bool = true, mask: [UInt8] = [0x37, 0xFA, 0x21, 0x3D], long: Bool = false) -> [UInt8] {
        var out: [UInt8] = [(last ? 0x80 : 0) | kind]
        switch body.count {
        case ...125 where !long: out.append(0x80 | UInt8(body.count))
        case ...0xFFFF where !long: out += [0x80 | 126, UInt8(body.count >> 8), UInt8(body.count & 255)] as [UInt8]
        default: out.append(0x80 | 127); for s in stride(from: 56, through: 0, by: -8) { out.append(UInt8(body.count >> s & 255)) }
        }
        out += mask; for (i, b) in body.enumerated() { out.append(b ^ mask[i & 3]) }
        return out
    }
    static func frames() throws -> String? {
        func feed(_ b: [UInt8]) -> [Frames.Piece]? { var f = Frames(); return try? f.feed(b) }
        let text = Array("가나다 🎛 é".utf8), most = [UInt8](repeating: 120, count: Limits.messageBytes)
        try equal([.text("가나다 🎛 é")], feed(frame(1, text)), "글자"); try equal([.text(String(decoding: most, as: UTF8.self))], feed(frame(1, most, long: true)), "가장 긴 말"); try equal([.text("")], feed(frame(1, [])), "빈 말")
        // 글자 하나가 두 프레임으로 나뉘어도, 그 사이에 ping이 끼어도 하나다.
        try equal([.ping([1, 2]), .text("가나다 🎛 é")], feed(frame(1, Array(text[..<4]), last: false) + frame(9, [1, 2]) + frame(0, Array(text[4..<9]), last: false) + frame(10, []) + frame(0, Array(text[9...]))), "나뉜 말")
        try equal([.close(1000)], feed(frame(8, [3, 232])), "닫기"); try equal([.close(nil)], feed(frame(8, [])), "까닭 없는 닫기"); try equal([.close(4009)], feed(frame(8, [15, 169, 65])), "까닭과 글이 있는 닫기")
        var plain = frame(1, text); plain[1] &= 0x7F
        let bad: [(String, [UInt8])] = [
            ("가리지 않은 것", plain), ("이진", frame(2, [1])), ("예약 비트", [0xC1] + frame(1, text).dropFirst()), ("모르는 종류", frame(3, [])), ("이어지는 것부터", frame(0, text)), ("끝내지 않고 새 말", frame(1, text, last: false) + frame(1, text)),
            ("나뉜 ping", frame(9, [], last: false)), ("긴 ping", frame(9, [UInt8](repeating: 0, count: 126))), ("너무 긴 말", frame(1, most + [120])), ("나뉘어 너무 긴 말", frame(1, most, last: false) + frame(0, [120])), ("잘못된 UTF-8", frame(1, [0xC3, 0x28])), ("반쪽 글자", frame(1, [0xED, 0xA0, 0x80])),
            ("길이만 큰 것", [0x81, 0xFF, 0, 0, 0, 0, 0xFF, 0xFF, 0xFF, 0xFF]), ("음수로 읽힐 길이", [0x81, 0xFF, 0x80, 0, 0, 0, 0, 0, 0, 0]),
        ]
        for (name, b) in bad { try expect(feed(b) == nil, "\(name)를 받았다") }
        // 어떻게 나뉘어 와도 결과가 같고, 어디가 망가져도 멈추지 않는다.
        let t = Tally()
        try Trials.each(Array(1...400), { "씨앗 \($0)" }) { seed in
            let d = Dice(seed); var raw: [UInt8] = [], want: [Frames.Piece] = []
            for _ in 0..<(1 + d.next(12)) {
                switch d.next(5) {
                case 0: let b = (0..<d.next(126)).map { _ in UInt8(d.next(256)) }; raw += frame(9, b, mask: (0..<4).map { _ in UInt8(d.next(256)) }); want.append(.ping(b))
                case 1: raw += frame(10, [7])
                default:
                    let s = String((0..<d.next(400)).map { _ in d.pick(["a", "가", "🎛", "\n", "é", "0"]) }.joined()); var rest = Array(s.utf8), first = true
                    while d.next(3) == 0 { let n = d.next(rest.count + 1); raw += frame(first ? 1 : 0, Array(rest[..<n]), last: false); rest.removeFirst(n); first = false }
                    raw += frame(first ? 1 : 0, rest, long: d.next(9) == 0); want.append(.text(s))
                }
            }
            func cut(_ b: [UInt8]) throws -> [Frames.Piece] {
                var f = Frames(), got: [Frames.Piece] = [], at = 0
                while at < b.count { let n = min(b.count - at, 1 + d.next(d.pick([1, 7, 90, 5000]))); got += try f.feed(b[at..<(at + n)]); at += n }
                return got
            }
            try equal(want, try cut(raw), "나누어 받기")
            for _ in 0..<20 where !raw.isEmpty { var b = raw; for _ in 0...d.next(3) { b[d.next(b.count)] ^= 1 << UInt8(d.next(8)) }; if (try? cut(b)) == nil { t.add("끊음") } else { t.add("받음") } }
        }
        return "망가뜨린 것 \(t["끊음"] + t["받음"]) · 끊음 \(t["끊음"])"
    }

    /// 시험이 상대 노릇을 하는 줄. 모두 문이 쓰는 줄(Loop)에서 만진다.
    final class Rope: Cable {
        let loop: Loop; private(set) var out: [UInt8] = [], finished = false, over = false
        /// 상대가 받지 않는다. 적은 것이 나가지 않고 쌓인다. here는 상대가 찾아온 이쪽의 주소
        var deaf = false, here: String?
        private var stuck: [([UInt8], (Bool) -> Void)] = [], got: (([UInt8]?) -> Void)?, inbox: [[UInt8]?] = []
        init(_ loop: Loop) { self.loop = loop }
        func read(_ g: @escaping ([UInt8]?) -> Void) { if inbox.isEmpty { got = g } else { let b = inbox.removeFirst(); loop.queue.async { g(b) } } }
        func write(_ bytes: [UInt8], _ sent: @escaping (Bool) -> Void) { if deaf { stuck.append((bytes, sent)) } else { out += bytes; loop.queue.async { sent(true) } } }
        func finish() { finished = true }
        func cut() { over = true }
        func hear() { deaf = false; for (b, s) in stuck { out += b; s(true) }; stuck = [] }
        /// 상대가 보냈다. nil이면 끊었다.
        func push(_ b: [UInt8]?) { if let g = got { got = nil; g(b) } else { inbox.append(b) } }
        /// 받은 프레임. 인사말은 뺀다.
        var said: [String?] {
            guard let end = Greeting.end(out) else { return [] }
            var r: [String?] = [], i = end + 4
            while i + 2 <= out.count {
                var n = Int(out[i + 1] & 0x7F), at = i + 2
                if n == 126 { n = Int(out[at]) << 8 | Int(out[at + 1]); at += 2 } else if n == 127 { n = out[at..<(at + 8)].reduce(0) { $0 << 8 | Int($1) }; at += 8 }
                switch out[i] & 0x0F { case 1: r.append(String(decoding: out[at..<(at + n)], as: UTF8.self)); case 8: r.append(nil); default: r.append("pong \(n)") }
                i = at + n
            }
            return r
        }
    }
    /// 시험용 문 하나
    final class Gateway {
        let loop = Loop("시험 문"); private(set) var server: Server!
        var opened = 0, gone = 0, heard: [String] = [], sockets: [Socket] = []; var answer: (Socket, String) -> Void = { $0.send($1) }
        private final class Hearer: Ear { unowned let d: Gateway; let s: Socket; init(_ d: Gateway, _ s: Socket) { self.d = d; self.s = s }; func text(_ t: String) { d.heard.append(t); d.answer(s, t) }; func closed() { d.gone += 1 } }
        init() { server = Server(loop) { [unowned self] s in opened += 1; sockets.append(s); s.send("안녕"); return Hearer(self, s) } }
        func on<T>(_ w: () throws -> T) rethrows -> T { try loop.queue.sync(execute: w) }
        func pipe() -> Rope { on { let p = Rope(loop); server.accept(p); return p } }
        func join() throws -> Rope { let p = pipe(); on { p.push(Array((RuntimeTrials.good.joined(separator: "\r\n") + "\r\n\r\n").utf8)) }; try RuntimeTrials.until("이어지기") { on { p.said.count == 1 } }; return p }
        func say(_ p: Rope, _ s: String) { on { p.push(RuntimeTrials.frame(1, Array(s.utf8))) } }
    }
    static func door() throws -> String? {
        let d = Gateway(), a = try d.join(); try equal(["안녕"], d.on { a.said }, "첫말")
        for i in 0..<300 { d.say(a, "\(i) 글자 🎛") }; try until("되돌아온 말") { d.on { a.said.count == 301 } }; try equal((0..<300).map { "\($0) 글자 🎛" }, d.on { a.said.dropFirst().map { $0 ?? "" } }, "차례")
        d.on { a.push(frame(9, [1, 2, 3])) }; try until("pong") { d.on { a.said.last! == "pong 3" } }
        // 보낸 말이 나간 뒤에 닫는다. 닫기로 한 뒤에 한 말은 가지 않고, 뒤에 온 말도 듣지 않는다.
        d.on { d.answer = { s, _ in for i in 0..<50 { s.send("\(i)") }; s.close(); s.send("닫은 뒤") } }; let before = d.on { a.said.count }
        d.on { a.push(frame(1, [65]) + frame(1, [66])) }; try until("닫자는 말") { d.on { a.said.last! == nil } }; try equal((0..<50).map { "\($0)" }, d.on { a.said.dropFirst(before).compactMap { $0 } }, "마지막 말"); try expect(d.on { !a.finished && !a.over }, "상대가 받기도 전에 마쳤다")
        d.on { a.push(frame(8, [3, 232])) }; try until("상대가 받고 답하면 치운다") { d.on { a.finished && d.gone == 1 } }; try expect(d.on { !a.over }, "남은 바이트가 나갈 틈이 없다"); try until("치운 뒤에 끊는다", 1500) { d.on { a.over } }; try equal(1, d.on { d.heard.filter { $0 == "A" || $0 == "B" }.count }, "닫기로 한 뒤의 말")
        // 답이 없으면 이쪽에서 끊는다.
        let b = try d.join(); d.on { d.sockets.last!.close() }; try until("기다리다 끊기", 1500) { d.on { b.over && !b.finished && d.gone == 2 } }
        // 답 대신 끊거나 알 수 없는 것을 보내도 곧바로 치운다. 상대가 먼저 닫자고 하면 답하고 마친다.
        for last in [nil, frame(2, [1])] as [[UInt8]?] { let p = try d.join(), n = d.on { d.gone }; d.on { d.sockets.last!.close(); p.push(last) }; try until("답 대신 끊음", 300) { d.on { p.over && d.gone == n + 1 } } }
        let i = try d.join(); d.on { i.push(frame(8, [3, 232])) }; try until("상대가 먼저 닫음") { d.on { i.finished && i.said.last! == nil && d.gone == 5 } }; try until("답한 뒤에 끊는다", 1500) { d.on { i.over } }
        // 상대가 먼저 끊거나, 규약과 다르게 말하거나, 너무 많이 쌓이면 끊는다.
        let c = try d.join(); d.on { c.push(nil) }; try until("상대가 끊음") { d.on { d.gone == 6 } }
        let e = try d.join(); d.on { e.push(frame(2, [1])) }; try until("이진 프레임") { d.on { e.over && d.gone == 7 } }
        let f = try d.join(); d.on { f.deaf = true; for i in 0..<600 { d.sockets.last!.send("\(i)") } }; try until("받지 않는 상대") { d.on { f.over && d.gone == 8 } }
        // 규약과 다른 요청에는 까닭만 답하고 줄로 치지 않는다. 먼저 보낸 것이 있어도 받지 않는다.
        for (head, code) in [("GET / HTTP/1.1\r\n\r\n", 404), ("GET /v1 HTTP/1.1\r\n\r\n", 400), (good.joined(separator: "\r\n") + "\r\n\r\nX", 400), (good.joined(separator: "\r\n").replacingOccurrences(of: "/v1", with: "/v2") + "\r\n\r\n", 404)] {
            let p = d.pipe(); d.on { p.push(Array(head.utf8)) }; try until("거절") { d.on { String(decoding: p.out, as: UTF8.self).hasPrefix("HTTP/1.1 \(code) ") && p.finished } }
        }
        let g = d.pipe(); d.on { for _ in 0..<9 { g.push([UInt8](repeating: 88, count: 1000)) } }; try until("끝없는 머리글") { d.on { g.over && g.out.isEmpty } }
        // 한 바이트씩 와도 이어진다.
        let h = d.pipe(); d.on { for x in Array((good.joined(separator: "\r\n") + "\r\n\r\n").utf8) { h.push([x]) } }; try until("한 바이트씩") { d.on { h.said.count == 1 } }
        // 인사하지 않는 연결이 많으면 오래된 것부터 끊고, 이어진 줄은 그대로다.
        let idle = (0..<40).map { _ in d.pipe() }; try equal(24, d.on { idle.filter(\.over).count }, "밀려난 연결"); try expect(d.on { idle[0].over && !idle[39].over && !h.over }, "엉뚱한 것을 끊었다")
        // 프로그램을 끝내면 마지막 말이 나갈 때까지만 기다린다.
        d.on { d.sockets.last!.send("잘 있어"); d.sockets.last!.close() }; let at = Date(); d.server.end(); let spent = Date().timeIntervalSince(at)
        try expect(spent < 0.45, "끝내는 데 \(spent)초"); try equal(["잘 있어", nil], d.on { Array(h.said.suffix(2)) }, "마지막 말"); try expect(d.on { idle.allSatisfy(\.over) && h.over }, "남은 줄이 있다"); try until("끝난 것을 알린다") { d.on { d.gone == d.opened } }
        return "이은 줄 \(d.opened)"
    }
    static func late() throws -> String? {
        let d = Gateway(), silent = d.pipe(), half = d.pipe(); d.on { half.push(Array("GET /v1 HT".utf8)) }
        let at = Date(); try until("늦은 인사", 7000) { d.on { silent.over && half.over } }; let spent = Date().timeIntervalSince(at); try expect(spent > 4.8 && spent < 5.6, "\(spent)초")
        return nil
    }

    // ── 저장 ──

    private static func folder<T>(_ body: (URL) throws -> T) throws -> T {
        let at = FileManager.default.temporaryDirectory.appendingPathComponent("deck-lab-" + Chance.text(12)); defer { try? FileManager.default.removeItem(at: at) }
        return try body(at)
    }
    static func vault() throws -> String? {
        try folder { at in
            let v = try Vault(at), read = { (s: String) -> String? in s.hasPrefix("ok") ? s : nil }, file = { at.appendingPathComponent($0) }
            func put(_ name: String, _ s: String) { try! Data(s.utf8).write(to: file(name)) }
            try equal(nil, v.load("a", read), "처음"); v.save("a", "ok 1"); try equal("ok 1", v.load("a", read), "저장"); try expect(v.flush(20_000), "처음 것")
            for i in 2...300 { v.save("a", "ok \(i)") }; try expect(v.flush(20_000), "밀린 것"); try equal("ok 300", v.load("a", read), "마지막 것")
            // 쓰는 동안 같은 내용을 또 맡긴다.
            for i in 0..<300 { v.save("s", "ok 같은 것"); if i % 20 == 0 { Thread.sleep(forTimeInterval: 0.001) } }; try expect(v.flush(20_000), "같은 것"); try equal("ok 같은 것", try Vault(at).load("s", read), "같은 것"); try expect(FileManager.default.fileExists(atPath: file("a.json.bak").path), "앞의 정상 파일")
            // 망가지면 앞의 것으로 돌아가고, 망가진 것은 지우지 않는다.
            v.save("b", "ok 앞"); v.flush(5000); v.save("b", "ok 뒤"); v.flush(5000); put("b.json", "깨짐"); try equal("ok 앞", v.load("b", read), "앞의 정상 파일로")
            try equal(1, try FileManager.default.contentsOfDirectory(atPath: at.path).filter { $0.hasPrefix("b.json.") && $0.hasSuffix(".unread") }.count, "읽지 못한 파일")
            try Data([0x6F, 0x6B, 0xFF]).write(to: file("b.json")); try equal("ok 앞", v.load("b", read), "UTF-8이 아닌 파일")
            // 이름을 바꾸는 사이에 전원이 꺼졌다.
            put("c.json.new", "ok 새것"); put("c.json.bak", "ok 옛것"); try equal("ok 새것", v.load("c", read), "바꾸던 도중"); put("c.json", "ok 지금"); try equal("ok 지금", v.load("c", read), "다 바꾼 뒤")
            put("d.json", "깨짐"); put("d.json.new", "ok 확인하기 전"); try equal(nil, v.load("d", read), "확인하지 않은 새것은 쓰지 않는다")
            // 쓰지 못하면 알린다. 디스크에는 앞의 것이 남고, 마지막 내용은 켜져 있는 동안 잃지 않는다.
            let t = Tally(); v.failed.listen { t.add("실패") }; try FileManager.default.createDirectory(at: file("a.json.new"), withIntermediateDirectories: true); v.save("a", "ok 못 씀"); v.flush(5000); try equal(1, t["실패"], "쓰지 못한 것을 알린다"); try equal(["ok 못 씀", "ok 300"], [v.load("a", read), try Vault(at).load("a", read)], "마지막 내용과 디스크의 내용")
            try FileManager.default.removeItem(at: file("a.json.new")); v.save("a", "ok 다시"); try equal(["ok 다시", "ok 다시"], [v.load("a", read), try Vault(at).load("a", read)], "다시 쓴 것"); try equal(1, t["실패"], "쓴 것을 못 썼다고 했다")
            return nil
        }
    }
    static func setup() throws -> String? {
        try folder { at in
            let v = try Vault(at), s = Setup(v, name: "맥북 & 1"), t = Tally(); s.listen { t.add("바뀜") }
            try expect(Proof.plain(s.now.id) && s.now.id.count == 18 && s.now.salt.count == 24, s.now.id)
            s.change { _ in }; try equal(0, t["바뀜"], "그대로면 알리지 않는다"); s.change { $0.lang = "en"; $0.folder = "/Users/a/일 😀"; $0.nodes = [.init(id: "n1", name: "NAS", kind: "web", at: "http://10.0.0.3/")]; $0.place = [1, -2, 3, 4]; $0.unlinked = ["blender"]; $0.linked = ["obs"] }
            DispatchQueue.concurrentPerform(iterations: 8) { i in for _ in 0..<20 { s.change { $0.unlinked.append("x\(i)") } } }
            try equal(161, t["바뀜"], "바뀐 횟수"); v.flush(5000); let again = Setup(v, name: "다른 이름"); try equal(s.now, again.now, "다시 켜기"); try equal(161, again.now.unlinked.count, "나란히 바꾼 것"); try equal(["obs"], again.now.linked, "켠 연동")
            let one = Settings.read(#"{"id":"h-12345678","salt":"abcdefgh"}"#); try equal([true, true], [one?.tray, one?.metrics], "빠진 칸"); try equal([], one?.linked, "켜지 않은 연동"); try equal("system", Settings.read(#"{"id":"h-12345678","salt":"abcdefgh","lang":"fr","name":null,"nodes":null,"나중":1}"#)?.lang, "모르는 값")
            // 태블릿과 창에 그대로 보이는 이름이다. 보이지 않는 글자를 걷어 내고 길이를 맞춘다.
            for (given, want) in [(#" \u0007작업\u202E실\n "#, "작업실"), (String(repeating: "x", count: 40), String(repeating: "x", count: 32)), (#"\t \n"#, "")] { try equal(want, Settings.read(#"{"id":"h-12345678","salt":"abcdefgh","name":"\#(given)"}"#)?.name, "다듬은 이름") }
            for bad in ["", "{", "[]", #"{"id":"h 12345678","salt":"abcdefgh"}"#, #"{"salt":"abcdefgh"}"#, #"{"id":"h-12345678","salt":"abcdefgh","name":3}"#, #"{"id":"h-12345678","salt":"abcdefgh","nodes":[{}]}"#, #"{"id":"h-12345678","salt":"abcdefgh","linked":[null]}"#] { try equal(nil, Settings.read(bad), bad) }
            return nil
        }
    }

    // ── QR ──

    static func qr() throws -> String? {
        let cases = vectors("qr").objects("cases")
        for c in cases {
            let text = c.str("text"), q = Qr.encode(text); try equal(c.num("size"), q?.size, text)
            if let rows = c["cells"]?.list { try equal(rows.map { $0.text! }.joined(), q!.cells, text) }
            if let hash = c["sha256"]?.text { try equal(hash, Proof.sha256(Array(q!.cells.utf8)).map { String(format: "%02x", $0) }.joined(), text) }
        }
        try expect(Qr.encode(String(repeating: "x", count: 5000)) == nil, "너무 긴 글")
        return "\(cases.count)개"
    }
}
