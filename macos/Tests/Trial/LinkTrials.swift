import DeckCore
import DeckHost
import Foundation

/// 앱 안의 모듈과 이어지는 줄. 이 컴퓨터의 다른 프로그램이 아무 말이나 걸어 와도 견디는지 본다.
enum LinkTrials {
    typealias Rope = RuntimeTrials.Rope
    static func until(_ what: @autoclosure () -> String, _ ms: Int = 5000, _ ok: () -> Bool) throws { try RuntimeTrials.until(what(), ms, ok) }

    /// 시험마다 쓰는 폴더. 끝나면 지운다.
    static func folder<T>(_ work: (URL) throws -> T) throws -> T {
        let f = FileManager.default.temporaryDirectory.appendingPathComponent("deck-trial-" + Chance.text(8)); try FileManager.default.createDirectory(at: f, withIntermediateDirectories: true)
        // 방금 끝낸 도구의 파일은 잠깐 뒤에야 지워진다.
        defer { let end = Date().addingTimeInterval(2); while (try? FileManager.default.removeItem(at: f)) == nil, FileManager.default.fileExists(atPath: f.path), Date() < end { Thread.sleep(forTimeInterval: 0.01) } }
        return try work(f)
    }
    /// 통로에 붙는 모듈 노릇
    final class Caller {
        let rope: Rope, loop: Loop, mine = "abcdefghijklmnop"; private var read = 0
        init(_ inlet: Inlet, _ loop: Loop) { rope = Rope(loop); self.loop = loop; loop.queue.sync { loop.now { inlet.accept(rope) } } }
        func say(_ line: String) { push(Array((line + "\n").utf8)) }
        func push(_ b: [UInt8]?) { loop.queue.sync { rope.push(b) } }
        var over: Bool { loop.queue.sync { rope.over } }
        /// 다음 줄. 끊겼으면 nil
        func next(_ ms: Int = 3000) throws -> Json? {
            var line: Json?; var ended = false
            try until("다음 줄", ms) { loop.queue.sync {
                if let end = rope.out[read...].firstIndex(of: 10) { line = try? Json.parse(String(decoding: rope.out[read..<end], as: UTF8.self)); read = end + 1 } else { ended = rope.over || rope.finished }
            }; return line != nil || ended }
            return line
        }
        /// 제대로 된 인사. 열쇠가 다르면 거절당한다.
        func greet(_ key: String, pid: Int = 77, proof: String? = nil) throws -> Bool {
            let theirs = try next()!.str("n")
            say(Json.object(["t": "hello", "v": 1, "n": mine, "pid": pid, "app": "5.3.1", "addon": Addon.newest, "proof": proof ?? Inlet.prove(key, "addon", theirs, mine)]).line)
            let ready = try next(); return ready?["t"]?.text == "ready" && ready?["proof"]?.text == Inlet.prove(key, "host", mine, theirs)
        }
    }
    private final class Hearer: InlaidEar {
        let line: Inlaid, hello: Json; var heard: [Json] = [], closes = 0
        init(_ line: Inlaid, _ hello: Json) { self.line = line; self.hello = hello }
        func hear(_ m: Json) { heard.append(m); if m["t"]?.text == "메아리" { line.send(.object(["t": "답", "n": m["n"]])) } }
        func closed() { closes += 1 }
    }
    private final class Room {
        let loop = Loop("시험"), file: URL; private(set) var inlet: Inlet!; var ears: [Hearer] = [], refuse = false
        init(_ folder: URL) throws {
            file = folder.appendingPathComponent("link.json")
            inlet = Inlet(file, loop) { [unowned self] line, hello in if refuse { return nil }; let e = Hearer(line, hello); ears.append(e); return e }
            try inlet.open(47999)
        }
        var key: String { try! Json.parse(String(contentsOf: file, encoding: .utf8)).str("key") }
        func on<T>(_ work: () -> T) -> T { loop.queue.sync(execute: work) }
        func call() -> Caller { Caller(inlet, loop) }
    }

    static func inlet() throws -> String? {
        try folder { f in
            let room = try Room(f), key = room.key; defer { room.on { room.inlet.end() } }; try equal(43, key.utf8.count, "열쇠의 길이"); try equal(47999, try Json.parse(String(contentsOf: room.file, encoding: .utf8)).num("port"), "포트")
            // 제대로 된 모듈
            let a = room.call(); try expect(try a.greet(key), "열쇠를 아는 모듈을 막았다"); a.push(Array("{\"t\":\"메아리\",\"n\":1}\n{\"t\":\"메아리\",\"n\":2}\n".utf8))
            try equal(1, try a.next()?.num("n"), "첫 답"); try equal(2, try a.next()?.num("n"), "둘째 답"); try equal(77, room.on { room.ears[0].hello.num("pid") }, "인사말")
            for b in Array("{\"t\":\"메아리\",\"n\":3}\n".utf8) { a.push([b]) }; try equal(3, try a.next()?.num("n"), "한 글자씩 온 말")
            a.push(nil); try until("끝") { room.on { room.ears[0].closes == 1 } }; a.push(nil)
            // 이쪽에서 끊는다. 상대가 끊지 않아도 곧 끝난다.
            let d = room.call(); try expect(try d.greet(key), "인사"); room.on { room.ears[1].line.close(); room.ears[1].line.close() }; try expect(room.on { d.rope.finished }, "보낸 말이 나간 뒤에 닫지 않았다"); try until("이쪽에서 끊기", 1500) { room.on { room.ears[1].closes == 1 } }
            room.on { room.refuse = true }; let e = room.call(); try expect(try e.greet(key), "인사"); try until("받지 않은 모듈") { e.over }; room.on { room.refuse = false }

            // 열쇠를 모르거나 엉뚱한 말을 한다.
            try expect(!(try room.call().greet(String(repeating: "x", count: 43))), "열쇠를 모르는 모듈을 들였다")
            for bad in ["GET / HTTP/1.1", "[]", "{\"t\":\"hello\",\"n\":7,\"proof\":{}}", "{\"t\":\"hello\"}", "null", "\u{0}"] { let c = room.call(); _ = try c.next(); c.say(bad); try expect(c.over, "\(bad)를 받았다") }
            let long = room.call(); _ = try long.next(); long.push([UInt8](repeating: 97, count: 70_000)); try expect(long.over, "너무 긴 줄을 받았다")
            // 앞서 들은 증거를 다시 쓸 수 없다. 우리가 보낸 증거를 되돌려 줄 수도 없다.
            let c1 = room.call(), old = Inlet.prove(key, "addon", try c1.next()!.str("n"), "abcdefghijklmnop"); try expect(!(try room.call().greet(key, proof: old)), "묵은 증거를 받았다")
            let c2 = room.call(), theirs = try c2.next()!.str("n"); c2.say(Json.object(["t": "hello", "n": theirs, "proof": Inlet.prove(key, "host", theirs, theirs)]).line); try expect(c2.over, "되돌린 증거를 받았다")
            try equal(2, room.on { room.ears.count }, "앱에 알린 모듈")
            // 통과한 뒤에 엉뚱한 말을 해도 끊고 한 번 알린다.
            for bad in ["[1,2]", "{", "null", "\"글\"", "{\"x\":\"" + String(repeating: "x", count: 70_000) + "\"}"] {
                let n = room.on { room.ears.count }, c = room.call(); try expect(try c.greet(key), "인사"); c.say(bad); try expect(c.over, "\(bad.prefix(20))를 받았다"); try until("끝") { room.on { room.ears[n].closes == 1 } }; try equal(0, room.on { room.ears[n].heard.count }, "들은 말")
            }
            // 받지 않는 상대에게 끝없이 쌓지 않는다.
            let deaf = room.call(); try expect(try deaf.greet(key), "인사"); let n = room.on { deaf.rope.out.count }
            room.on { deaf.rope.deaf = true; for i in 0..<1000 { room.ears.last!.line.send(.object(["n": i])) }; deaf.rope.hear() }
            let sent = room.on { deaf.rope.out[n...].filter { $0 == 10 }.count }; try expect((200...300).contains(sent), "쌓인 말 \(sent)개")
            // 말없이 서 있는 줄이 문을 막지 못하고, 3초 뒤에는 내보낸다.
            let at = Date(), mute = (0..<12).map { _ in room.call() }; try expect(mute[0].over && mute[3].over && !mute[4].over, "문 앞에는 여덟까지만 선다")
            let good = room.call(); try expect(try good.greet(key), "막아선 줄이 있어도 이어진다"); try until("말없는 줄", 4500) { mute.allSatisfy(\.over) }; try expect(Date().timeIntervalSince(at) > 2.5, "너무 일찍 끊었다"); try expect(!good.over, "이어진 줄까지 끊었다")
            // 열쇠 파일은 끝낼 때 지우고, 뒤에 켜진 프로그램의 것은 남긴다.
            let other = Inlet(room.file, room.loop) { _, _ in nil }; try other.open(1); let theirsNow = try String(contentsOf: room.file, encoding: .utf8)
            room.on { room.inlet.end() }; try equal(theirsNow, try String(contentsOf: room.file, encoding: .utf8), "남의 열쇠 파일"); try expect(good.over, "끝내도 줄이 남는다"); other.end(); try expect(!FileManager.default.fileExists(atPath: room.file.path), "열쇠 파일이 남았다"); other.end()
            return nil
        }
    }

    static func board() throws -> String? {
        let loop = Loop("시험"); nonisolated(unsafe) var told = 0, dead: Set<Int32> = []; var pace = Board.Pace(); pace.step = 60; pace.back = 80; pace.keep = 400
        let ears = Ears(loop: loop, jobs: { told += 1 }); let b = Board(pace, alive: { !dead.contains($0) }) { ears }
        func on<T>(_ work: () -> T) -> T { loop.queue.sync(execute: work) }
        func job(_ id: String, _ state: String, _ done: Int) -> Job { Job(id: id, app: "앱", kind: "render", state: state, done: done, total: 100, unit: "frame", elapsedMs: Int64(done), ageMs: 0) }
        on { b.put(1, job("가", "running", 0)) }; try equal(1, on { told }, "시작은 곧바로 알린다")
        on { for i in 1...50 { b.put(1, job("가", "running", i)) } }; try expect(on { told } == 1, "진행을 모으지 않았다"); try until("모은 진행", 500) { on { told } == 2 }; try equal(50, on { b.list[0].done }, "마지막 진행")
        on { b.put(1, job("가", "done", 100)) }; try equal(3, on { told }, "끝은 곧바로 알린다")
        // 같은 1 ms에 들어온 둘은 어느 쪽이 나중인지 가리지 않는다.
        Thread.sleep(forTimeInterval: 0.005); on { b.put(2, job("나", "running", 5)) }; try equal(["나", "가"], on { b.list.map(\.id) }, "최근 것부터"); try until("끝난 것을 치우기", 1500) { on { b.list.map(\.id) == ["나"] } }
        // 오래전에 끝난 것은 받지 않고, 다시 알려 온 것은 끝난 때부터 센다.
        on { b.put(3, job("다", "done", 1), age: 500) }; try equal(["나"], on { b.list.map(\.id) }, "묵은 작업"); on { b.put(3, job("다", "done", 1), age: 200) }; try expect(on { b.list.first { $0.id == "다" }!.ageMs } >= 200, "끝난 뒤로 지난 시간")
        // 줄이 끊긴다. 다시 이어지면 그대로 두고, 앱이 사라졌으면 실패이고, 앱이 남아 있으면 모르는 일이다.
        on { b.put(4, job("라", "running", 1)); b.put(5, job("마", "running", 1)); dead = [4]; b.lost(2) { true }; b.lost(4) { false }; b.lost(5) { false }; b.lost(9) { false } }
        try until("끊긴 작업", 1500) { on { !b.list.contains { $0.id == "마" } } }; let left = on { b.list }; try equal("running", left.first { $0.id == "나" }?.state, "다시 이어진 앱"); try equal("failed", left.first { $0.id == "라" }?.state, "사라진 앱")
        return nil
    }

    static func zip() throws -> String? {
        try equal(0xCBF4_3926, Zip.crc(Array("123456789".utf8)), "CRC-32의 표준 값"); try equal(0, Zip.crc([]), "빈 것")
        let files: [(name: String, data: [UInt8])] = [("a.txt", Array("가나다".utf8)), ("b/c.bin", (0..<1000).map { UInt8($0 & 255) }), ("빈 것", [])], z = Zip.pack(files)
        func num(_ at: Int, _ n: Int) -> Int { (0..<n).reduce(0) { $0 | Int(z[at + $1]) << (8 * $1) } }
        let tail = z.count - 22; try equal(0x0605_4B50, num(tail, 4), "끝 표시"); try equal(files.count, num(tail + 10, 2), "파일 수"); var at = num(tail + 16, 4); try equal(tail, at + num(tail + 12, 4), "목록의 자리")
        for f in files {
            let name = Array(f.name.utf8), head = num(at + 42, 4); try equal(0x0201_4B50, num(at, 4), "목록"); try equal(name, Array(z[(at + 46)..<(at + 46 + name.count)]), "이름")
            try equal(0x0403_4B50, num(head, 4), "머리"); try equal(Int(Zip.crc(f.data)), num(head + 14, 4), "CRC"); try equal(f.data, Array(z[(head + 30 + name.count)..<(head + 30 + name.count + f.data.count)]), "내용"); at += 46 + name.count
        }
        return "\(z.count)바이트"
    }

    // ── Blender ──

    /// 애드온 노릇. 이어진 뒤에 듣고 답한다.
    private final class Studio {
        let loop = Loop("시험"), folder: URL, link: BlenderLink, spots: [Addon.Spot]
        nonisolated(unsafe) var linked = 0, jobs = 0, keys = 0, cards = 0, dead: Set<Int32> = [], place = Frame(x: 10, width: 800, height: 600, child: nil, nth: 0, same: 1)
        init(_ folder: URL, _ spots: [Addon.Spot] = []) {
            self.folder = folder; self.spots = spots; var pace = BlenderLink.Pace(); pace.late = 80; pace.transit = 20; pace.long = 250; pace.grace = 300; pace.board.back = 50
            nonisolated(unsafe) var gone: () -> Set<Int32> = { [] }
            link = BlenderLink(folder, Addon(folder, places: { spots }, running: { _ in false }), pace) { !gone().contains($0) }; gone = { [unowned self] in dead }
            on { link.begin(Ears(loop: loop, linked: { [unowned self] in linked += 1 }, jobs: { [unowned self] in jobs += 1 }, keys: { [unowned self] in keys += 1 }, card: { [unowned self] in cards += 1 })); try! link.inlet!.open(1) }
        }
        func on<T>(_ work: () -> T) -> T { loop.queue.sync(execute: work) }
        var key: String { try! Json.parse(String(contentsOf: folder.appendingPathComponent("link.json"), encoding: .utf8)).str("key") }
        func open(_ pid: Int, mode: String? = "OBJECT") throws -> Caller {
            let c = Caller(link.inlet!, loop); try expect(try c.greet(key, pid: pid), "인사")
            if let mode { c.say("{\"t\":\"state\",\"mode\":\"\(mode)\"}"); try until("이어짐") { on { link.of(Int32(pid)).state == "on" } } }
            return c
        }
        func ahead(_ pid: Int32, _ window: String = "창") -> Ahead { Ahead(process: pid, app: "org.blenderfoundation.blender", key: AnyHashable("\(pid) \(window)")) { [unowned self] in place } }
        func run(_ pid: Int32, _ action: String) -> () -> [Done] { nonisolated(unsafe) var got: [Done] = []; on { link.run(pid, action) { got.append($0) } }; return { self.on { got } } }
    }
    static func blender() throws -> String? {
        try folder { f in
            let s = Studio(f); try equal("none", s.on { s.link.of(77).state }, "처음")
            // 모드를 알려야 이어진 것이다.
            let a = try s.open(77, mode: nil); try equal("none", s.on { s.link.of(77).state }, "모드를 모른다"); a.say("{\"t\":\"state\",\"mode\":\"OBJECT\"}"); try equal("on", s.on { s.link.of(77).state }, "이어짐"); try equal("OBJECT", s.on { s.link.of(77).mode }, "모드"); try equal(1, s.on { s.linked }, "알림")
            a.say("{\"t\":\"state\",\"mode\":\"OBJECT\"}"); try equal(1, s.on { s.linked }, "같은 모드"); a.say("{\"t\":\"state\",\"mode\":null}"); try expect(s.on { s.link.of(77).state == "on" && s.link.of(77).mode == nil && s.linked == 2 }, "모드를 모르게 되었다")
            try equal(LinkCard("blender", "Blender", "connected", version: Addon.newest, appVersion: "5.3.1", action: "remove"), s.on { s.link.card }, "카드")
            // 창이 달라졌을 때만 알린다.
            func watch(_ on: Bool, _ a: Ahead?) { s.on { s.link.watch(on, a); s.link.watch(on, a) } }
            watch(true, nil); try equal("{\"t\":\"watch\",\"on\":true,\"ahead\":false,\"frame\":null,\"child\":null,\"nth\":null}", try a.next()?.line, "앞에 없다")
            watch(true, s.ahead(77)); try equal("{\"t\":\"watch\",\"on\":true,\"ahead\":true,\"frame\":[10,800,600],\"child\":null,\"nth\":[0,1]}", try a.next()?.line, "앞에 있다")
            s.on { s.place = Frame(x: 10, width: 800, height: 600, child: true, nth: nil, same: 2) }; watch(true, s.ahead(77)); try equal("{\"t\":\"watch\",\"on\":true,\"ahead\":true,\"frame\":[10,800,600],\"child\":true,\"nth\":null}", try a.next()?.line, "겹친 창")
            watch(true, s.ahead(5)); try equal(false, try a.next()?.flag("ahead"), "다른 앱이 앞에 있다")
            // 부탁과 답
            func ask(_ why: String?, start: Bool = true, wait: Bool = true) throws -> Done? {
                let got = s.run(77, "blender.save"), m = try a.next()!; try equal("run", m.str("t"), "부탁"); try equal("save", m.str("action"), "동작"); try expect(abs(m.long("by") - 80 - Int64(Date().timeIntervalSince1970 * 1000)) < 60, "끝낼 때")
                if start { a.say("{\"t\":\"start\",\"id\":\(m.long("id"))}") }
                if let why { a.say("{\"t\":\"result\",\"id\":\(m.long("id")),\"why\":\(why)}"); a.say("{\"t\":\"result\",\"id\":\(m.long("id")),\"why\":\"wrong_mode\"}") }
                if wait { try until("결과", 1000) { !got().isEmpty } }; let r = got(); try expect(r.count <= 1, "결과를 두 번 알렸다"); return r.first
            }
            try equal(Done("done"), try ask("null"), "했다"); try equal(Done("key"), try ask("\"key\""), "키로 보내라"); try equal(Done("cancelled", code: "app_busy"), try ask("\"expired\"", start: false), "늦었다"); try equal(Done("cancelled", code: "wrong_area"), try ask("\"wrong_area\""), "하지 않았다"); try equal(Done("failed", code: "app_refused"), try ask("\"이상한 말\""), "거절")
            try equal(Done("cancelled", code: "app_busy"), try ask(nil, start: false), "시작하지 못했다"); try equal(Done("sent"), try ask(nil), "오래 걸린다"); try equal(Done("failed", code: "link_lost"), s.run(5, "blender.save")().first, "이어지지 않은 앱")
            // 키 설정. 팩에 없는 이름은 버리고, 지운 키는 없다고 안다.
            a.say("{\"t\":\"keys\",\"keys\":{\"save\":\"Ctrl+S\",\"move\":null,\"모르는 것\":\"X\"}}"); try equal(["blender.save": "Ctrl+S", "blender.move": nil], s.on { s.link.keys }, "키 설정"); try equal(1, s.on { s.keys }, "키 알림"); a.say("{\"t\":\"keys\",\"keys\":{\"save\":\"Ctrl+S\",\"move\":null}}"); try equal(1, s.on { s.keys }, "같은 키 설정")
            // 렌더링
            a.say("{\"t\":\"job\",\"id\":3,\"state\":\"running\",\"done\":2,\"total\":10,\"elapsed\":500,\"age\":0}"); try expect(s.on { let j = s.link.jobs.first; return j?.id == "blender:77:3" && j?.done == 2 && j?.total == 10 && j?.unit == "frame" && j?.elapsedMs == 500 }, "렌더링")
            for bad in ["{\"t\":\"job\"}", "{\"t\":\"job\",\"id\":4,\"state\":\"이상함\"}", "{\"t\":7}", "{}", "{\"t\":\"keys\",\"keys\":[1]}", "{\"t\":\"result\",\"id\":\"글\"}", "{\"t\":\"start\"}", "{\"t\":\"job\",\"id\":3,\"state\":\"running\",\"done\":-5,\"total\":99999999999,\"elapsed\":-1,\"age\":-9}"] { a.say(bad) }; try expect(!a.over && s.on { s.link.jobs.count == 1 && s.link.jobs[0].done == nil && s.link.jobs[0].total == nil && s.link.jobs[0].elapsedMs == nil }, "엉뚱한 말")
            // 판이 다른 Blender가 함께 켜져 있으면 앞에 있는 것의 키를 따른다.
            let b = try s.open(88, mode: "EDIT_MESH"); b.say("{\"t\":\"keys\",\"keys\":{\"save\":\"F2\"}}"); try equal("F2", s.on { s.link.keys["blender.save"]! }, "나중에 켠 것"); watch(true, s.ahead(77)); try equal("Ctrl+S", s.on { s.link.keys["blender.save"]! }, "앞에 있는 것"); b.say("{\"t\":\"keys\",\"keys\":{\"save\":\"F3\"}}"); try equal("Ctrl+S", s.on { s.link.keys["blender.save"]! }, "뒤에 있는 것이 바뀌었다"); watch(true, s.ahead(88)); try equal("F3", s.on { s.link.keys["blender.save"]! }, "앞으로 나온 것")
            // 끊긴다. 하던 부탁은 실패로 끝나고, 잠깐은 다시 이어지기를 기다린다.
            _ = try a.next(); let got = s.run(77, "blender.save"); a.push(nil); try until("끊김") { got() == [Done("failed", code: "link_lost")] }; try equal("lost", s.on { s.link.of(77).state }, "방금 끊겼다"); try expect(s.on { s.link.up }, "다른 Blender는 이어져 있다"); try until("기다리기를 그만두기", 1500) { s.on { s.link.of(77).state == "none" } }
            try until("앱이 남아 있으면 모르는 일이다", 1000) { s.on { s.link.jobs.isEmpty } }
            // 같은 Blender가 다시 이어 오면 앞의 줄은 버린다. 사라진 Blender의 렌더링은 실패다.
            let c = try s.open(88, mode: "SCULPT"); try until("앞의 줄", 2000) { b.over }; try equal("SCULPT", s.on { s.link.of(88).mode }, "새 줄"); c.say("{\"t\":\"job\",\"id\":1,\"state\":\"running\",\"done\":1,\"total\":2,\"elapsed\":5,\"age\":0}"); s.on { s.dead = [88] }; c.push(nil)
            try until("사라진 Blender", 1500) { s.on { s.link.jobs.first?.state == "failed" } }; try expect(s.on { !s.link.up && s.link.card.state == "not_found" }, "카드가 그대로다")
            for bad in ["{\"v\":2}", "{\"pid\":0}", "{\"pid\":-1}", "{\"pid\":99999999999}"] { let j = try Json.parse(bad), x = Caller(s.link.inlet!, s.loop), theirs = try x.next()!.str("n"); var hello = Json.object(["t": "hello", "v": 1, "n": "abcdefgh", "pid": 9, "proof": Inlet.prove(s.key, "addon", theirs, "abcdefgh")]); for (k, v) in j.map! { hello = hello.with(k, v) }; x.say(hello.line); try until("받지 않는 인사 \(bad)", 1500) { x.over } }
            s.on { s.link.end() }
            return nil
        }
    }
}
