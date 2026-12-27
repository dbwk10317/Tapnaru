import DeckCore
import DeckHost
import Foundation

/// OBS와 이어진 줄. 판단(Obs)은 기준 구현의 기록을 되풀이해서 보고, 파일과 줄을 다루는 부분(ObsLink)은 OBS 노릇을 하는 줄로 본다.
enum ObsTrials {
    // ── 판단 ──

    /// 기계가 한 말을 기록과 같은 모양으로 적는다.
    private final class Echo: ObsOut {
        var out: [Json] = [], at: Int64 = 0; weak var machine: Obs?
        private func say(_ o: Json) { out.append(o) }
        func read() { say(["do": "read"]) }
        func dial(_ port: Int) { say(.object(["do": "dial", "port": port])) }
        func send(_ text: String) { say(.object(["do": "send", "text": try! Json.parse(text)])) }
        func hang() { say(["do": "hang"]) }
        func look() { say(["do": "look"]) }
        func live(_ live: Live) { var m = live.json.map!; m["t"] = nil; say(.object(["do": "live", "live": Json.map(m)])) }
        func jobs() { say(.object(["do": "jobs", "jobs": machine!.jobs(at)])) }
        func card() { let c = machine!.card; say(.object(["do": "card", "state": c.state, "steps": c.steps, "version": c.version])) }
        func done(_ nth: Int, _ d: Done) { say(.object(["do": "done", "nth": nth, "state": d.state, "code": d.code])) }
        func shot(_ nth: Int, _ jpg: String?) { say(.object(["do": "shot", "nth": nth, "size": jpg?.utf8.count])) }
    }

    static func replay() throws -> String? {
        let file = vectors("obs"), texts = file["texts"]!.map!, runs = file.objects("runs"), t = Tally()
        /// 부탁의 번호는 걸음마다 다르다. 글에는 #로 적혀 있다.
        func whole(_ o: Json) -> String { let s = texts[o.str("text")]!.text!; return o["id"]?.text.map { s.replacingOccurrences(of: "\"requestId\":\"#\"", with: "\"requestId\":\"\($0)\"") } ?? s }
        try Trials.each(runs, { $0.str("name") }) { run in
            let echo = Echo(), obs = Obs(echo); echo.machine = obs
            for (i, s) in run.objects("steps").enumerated() {
                let at = s.long("at"), what = s.str("do"), here = "\(i)번째 \(what) (\(at)ms)"; echo.at = at; echo.out = []
                switch what {
                case "config": obs.config(s.value("server").map { ObsServer(enabled: $0.flag("enabled"), port: $0.num("port"), password: $0["password"]?.text) }, at)
                case "opened": obs.opened(at)
                case "closed": obs.closed(s["code"]?.int.map(Int.init), at)
                case "heard": obs.heard(whole(s), at)
                case "app": obs.app(s.flag("installed"), s["version"]?.text, s["run"]?.text, asking: s.flag("asking"), at)
                case "enable": obs.enable(s.flag("on"), at)
                case "want": obs.want(s.flag("on"), at)
                case "press": let n = s.num("nth"); obs.press(s.str("name"), .init(ref: s["ref"]?.text, on: s["on"]?.bool), at) { echo.done(n, $0) }
                case "shot": let n = s.num("nth"); obs.shot(s.str("ref"), at) { echo.shot(n, $0) }
                case "tick": obs.tick(at)
                default: throw Failed("모르는 걸음 \(what)")
                }
                let want = try s.objects("out").map { o -> Json in
                    if o.has("live") { return o.with("live", try Json.parse(texts[o.str("live")]!.text!)) }
                    guard o.has("text") else { return o }
                    var m = o.map!; m["text"] = try Json.parse(whole(o)); m["id"] = nil; return .map(m)
                }
                try same(.list(want), .list(echo.out), here); try equal(s["wake"]?.int, obs.wakeAt, here + " wake"); t.add("걸음"); t.add("말", want.count)
            }
        }
        try expect(t["걸음"] > 4000, "걸음이 \(t["걸음"])개뿐이다")
        return "\(runs.count)판 · 걸음 \(t["걸음"]) · 말 \(t["말"])"
    }

    static func server() throws -> String? {
        func read(_ s: String) -> ObsServer? { ObsServer.read(s) }
        try equal(ObsServer(enabled: true, port: 4455, password: "비밀"), read(#"{"alerts_enabled":false,"auth_required":true,"first_load":false,"server_enabled":true,"server_password":"비밀","server_port":4455}"#), "OBS가 적은 것")
        try equal(ObsServer(enabled: true, port: 4460, password: nil), read(#"{"auth_required":false,"server_enabled":true,"server_password":"x","server_port":4460}"#), "비밀번호를 묻지 않는 서버")
        let usual = ObsServer(enabled: false, port: 4455, password: ""); try equal(usual, read("{}"), "빈 것"); try equal(usual, read(#"{"server_enabled":"yes","server_port":-1,"server_password":7}"#), "형식이 다른 칸")
        for bad in ["", "[]", "{", #"{"server_port":01}"#, "null"] { try expect(read(bad) == nil, "읽혔다: \(bad)") }
        let s = ObsServer(enabled: true, port: 1, password: "비밀"); var dumped = ""; dump(s, to: &dumped); dump([Optional(s)], to: &dumped)
        for text in ["\(s)", String(describing: s), String(reflecting: s), "\([Optional(s)])", dumped] { try expect(!text.contains("비밀"), "비밀번호가 새었다: \(text)") }
        // 모양이 같아도 바이트가 다르면 OBS에게는 다른 비밀번호다.
        try expect(ObsServer(enabled: true, port: 1, password: "\u{AC00}") != ObsServer(enabled: true, port: 1, password: "\u{1100}\u{1161}"), "다른 비밀번호를 같다고 했다")
        return nil
    }

    // ── 줄 ──

    private static let password = "시험-비밀번호 \"따옴표\""
    private static func rest(_ ms: Int) { Thread.sleep(forTimeInterval: Double(ms) / 1000) }
    private static func until(_ what: @autoclosure () -> String, _ ms: Int = 5000, _ ok: () -> Bool) throws { try RuntimeTrials.until(what(), ms, ok) }

    /// OBS 노릇을 하는 줄. 인사와 비밀번호를 보고, 물으면 정해 둔 대로 답한다. 판단하는 줄에서만 움직인다.
    private final class Fake: Cable {
        private static let challenge = "+IxH4CnCiqpX1rM9scsNynZzbOe4KhDeYcTNS3PDaeY=", salt = "lM1GncleQOaCu9lT1yeUZhFYnqhsLLP1G5lAGo3ixaI="
        /// 바깥에서 이 줄에 하는 일
        enum Manner { case obs, nobody, web, junk, mute }
        private weak var room: Room?; private let loop: Loop, manner: Manner
        private var got: (([UInt8]?) -> Void)?, inbox: [[UInt8]?] = [], raw: [UInt8] = [], frames = Frames(longest: 1 << 20), greeted = false
        private(set) var head = "", over = false, bye: Int?? = .none
        init(_ room: Room, _ manner: Manner) { self.room = room; loop = room.loop; self.manner = manner; if manner == .nobody { push(nil) } }

        func read(_ g: @escaping ([UInt8]?) -> Void) { got = g; give() }
        /// 읽는 동안에 곧바로 알리지 않는다. 진짜 소켓처럼 뒤에 온다.
        private func give() { loop.queue.async { [self] in if !over, !inbox.isEmpty, let g = got { got = nil; g(inbox.removeFirst()) } } }
        func push(_ b: [UInt8]?) { if !over { inbox.append(b); give() } }
        func write(_ bytes: [UInt8], _ sent: @escaping (Bool) -> Void) { let ok = !over && manner != .nobody; loop.queue.async { sent(ok) }; if ok { loop.queue.async { [self] in take(bytes) } } }
        func finish() {}
        func cut() { over = true; got = nil; inbox = [] }

        private func take(_ bytes: [UInt8]) {
            guard !over, let room else { return }
            guard greeted else {
                raw += bytes; guard let end = Greeting.end(raw) else { return }
                head = String(decoding: raw[..<end], as: UTF8.self); let rest = Array(raw[(end + 4)...]); raw = []; greeted = true
                switch manner {
                case .web: push(Array("HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n".utf8)); push(nil)
                case .junk: push([0, 1, 2, 255]); push([UInt8](repeating: 88, count: 9000))
                case .mute, .nobody: break
                case .obs:
                    let key = head.components(separatedBy: "\r\n").first { $0.hasPrefix("Sec-WebSocket-Key: ") }!.dropFirst(19)
                    let accept = Data(Proof.sha1(Array((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").utf8))).base64EncodedString()
                    // 받아들인다는 답과 첫말을 한꺼번에 보낸다.
                    room.comes += 1; push(Array("HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: \(accept)\r\nSec-WebSocket-Protocol: obswebsocket.json\r\nServer: WebSocket++/0.8.2\r\nUpgrade: websocket\r\n\r\n".utf8)
                        + Frames.text(Json.object(["op": 0, "d": Json.object(["obsWebSocketVersion": "5.7.6", "obsStudioVersion": "33.0.3", "rpcVersion": 1, "authentication": Json.object(["challenge": Fake.challenge, "salt": Fake.salt])])]).line))
                }
                if !rest.isEmpty { take(rest) }; return
            }
            // 가리지 않은 것을 보내면 여기서 던진다.
            guard let pieces = try? frames.feed(bytes) else { room.wrong.append("알아들을 수 없는 프레임"); return push(nil) }
            for p in pieces {
                switch p {
                case .ping: room.wrong.append("ping")
                case .close(let code): bye = .some(code); push(Frames.close()); push(nil)
                case .text(let s): if !room.mute { hear(try! Json.parse(s)) }
                }
            }
        }
        func say(_ m: Json) { push(Frames.text(m.line)) }
        private func hear(_ m: Json) {
            guard let room else { return }
            func hash(_ s: String) -> String { Data(Proof.sha256(Array(s.utf8))).base64EncodedString() }
            let d = m["d"]!
            if m.num("op") == 1 {
                if d["authentication"]?.text != hash(hash(room.secret + Fake.salt) + Fake.challenge) { return push([0x88, 24, 0x0F, 0xA9] + Array("Authentication failed.".utf8)) }
                return say(["op": 2, "d": ["negotiatedRpcVersion": 1]])
            }
            say(.object(["op": 9, "d": Json.object(["requestId": d.str("requestId"), "results": d.objects("requests").map { answer(room, $0.str("requestType")) }])]))
        }
        private func answer(_ room: Room, _ type: String) -> Json {
            if !type.hasPrefix("Get") { room.asked.append(type) }; if type == "StartRecord" || type == "StopRecord" { room.recording = type == "StartRecord" }
            let give: Json? = switch type {
            case "GetSceneList": ["currentProgramSceneUuid": "scene-1", "currentPreviewSceneUuid": .null, "scenes": [["sceneUuid": "scene-2", "sceneName": "쉬는 시간"], ["sceneUuid": "scene-1", "sceneName": "화면"]]]
            case "GetStudioModeEnabled": ["studioModeEnabled": false]
            case "GetRecordStatus": .object(["outputActive": room.recording, "outputPaused": false, "outputDuration": 0])
            case "GetStreamStatus": ["outputActive": false, "outputDuration": 0]
            case "GetSpecialInputs": ["desktop1": "소리", "desktop2": .null, "mic1": .null]
            case "GetInputMute": ["inputMuted": false]
            case "GetSceneItemList": ["sceneItems": []]
            case "GetProfileParameter": ["parameterValue": .null]
            case "GetSourceScreenshot": .object(["imageData": "data:image/jpg;base64," + String(repeating: "A", count: 9000)])
            case "StartRecord", "StopRecord": [:]
            default: nil
            }
            return .object(["requestType": type, "requestStatus": Json.object(["result": give != nil, "code": give != nil ? 100 : 604]), "responseData": give])
        }
    }

    /// 연동과 그 연동이 보는 파일과 프로세스와 문
    private final class Room {
        let loop = Loop("시험 OBS"), folder: URL, vault: Vault, setup: Setup, link: ObsLink, file: URL
        var secret = ObsTrials.password, recording = false, mute = false, manner = Fake.Manner.obs, comes = 0, dials: [String] = [], asked: [String] = [], wrong: [String] = [], lines: [Fake] = [], seen = "", cards = 0, lives = 0, looks = 0
        private let lock = NSLock(); private var place: ObsLink.Spot? = .init(version: "33.0.3", run: "1/1"), slow = false
        var spot: ObsLink.Spot? { get { lock.lock(); defer { lock.unlock() }; return place } set { lock.lock(); place = newValue; lock.unlock() } }
        /// 살피는 데 가끔 시간이 걸린다.
        func drag() { lock.lock(); slow = true; lock.unlock() }
        private func find() -> ObsLink.Spot? { lock.lock(); let s = place; looks += 1; let nap = slow && looks % 3 == 0; lock.unlock(); if nap { rest(3) }; return s }

        init(_ folder: URL, on: Bool = true, every: Int64 = 5000) throws {
            self.folder = folder; file = folder.appendingPathComponent("obs/config.json"); vault = try Vault(folder.appendingPathComponent("ours")); setup = Setup(vault, name: "시험"); if on { setup.change { $0.linked = ["obs"] } }
            weak var me: Room?
            link = ObsLink(file, setup, every: every, dial: { _, host, port, secret in
                let r = me!; r.dials.append("\(host):\(port) \(secret)"); let l = Fake(r, port == 4455 ? r.manner : .nobody); r.lines.append(l); return l
            }, find: { me?.find() })
            me = self
        }
        func on<T>(_ work: () throws -> T) rethrows -> T { try loop.queue.sync(execute: work) }
        func begin(watched: Bool = true) {
            on {
                link.begin(Ears(loop: loop, card: { [unowned self] in cards += 1; seen += "\(link.card)" }, live: { [unowned self] m in lives += 1; seen += m.json.line }))
                if watched { link.watch(true, nil) }
            }
        }
        func write(port: Int = 4455, enabled: Bool = true, password: String = ObsTrials.password, mark: Bool = false) throws {
            try FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
            try Data((mark ? [0xEF, 0xBB, 0xBF] : []) + Array(Json.object(["server_enabled": enabled, "server_port": port, "auth_required": true, "server_password": password]).line.utf8)).write(to: file, options: .atomic)
        }
        var state: String { on { link.now.link } }; var card: LinkCard { on { link.card } }; var up: Bool { on { link.up } }
        /// 누르고 답을 듣는다. 답은 한 번만 온다.
        func press(_ name: String, _ want: Bool?) throws -> Done {
            let ready = DispatchSemaphore(value: 0), t = Tally(); nonisolated(unsafe) var r = Done("")
            on { link.press(name, .init(on: want)) { r = $0; t.add("답"); ready.signal() } }
            guard ready.wait(timeout: .now() + 5) == .success else { throw Failed("답이 없다: \(name)") }; try equal(1, on { t["답"] }, "답의 수"); return r
        }
        func shot(_ scene: String) throws -> String? {
            let ready = DispatchSemaphore(value: 0); nonisolated(unsafe) var r: String?
            on { link.shot(scene) { r = $0; ready.signal() } }; guard ready.wait(timeout: .now() + 5) == .success else { throw Failed("그림에 답이 없다") }; return r
        }
        /// OBS가 끝났다.
        func fall() { on { lines.last?.push(nil) } }
        static func with<T>(on: Bool = true, every: Int64 = 5000, _ work: (Room) throws -> T) throws -> T {
            try LinkTrials.folder { f in
                let r = try Room(f, on: on, every: every); defer { r.on { r.link.end() }; _ = r.vault.flush(2000) }
                let out = try work(r); try equal([], r.on { r.wrong }, "OBS가 받은 잘못된 말"); return out
            }
        }
    }

    static func consent() throws -> String? {
        try Room.with(on: false) { r in
            try r.write(); r.begin(); try until("꺼진 연동") { r.card.state == "off" }; rest(300)
            try equal([], r.on { r.dials }, "켜지 않았는데 붙었다"); try equal(LinkCard("obs", "OBS Studio", "off", appVersion: "33.0.3", steps: App.say("obsWhat"), action: "enable"), r.card, "카드"); try expect(!r.up, "이어졌다고 했다"); try equal("none", r.state, "모습")
            try equal(Done("cancelled", code: "link_lost"), r.press("record", true), "이어지기 전의 단추"); try equal(nil, r.shot("scene-1"), "이어지기 전의 그림")

            let from = Date(); r.on { r.link.act("enable") }; try until("이어지기") { r.up }; let took = Int(Date().timeIntervalSince(from) * 1000)
            try equal(["obs"], r.setup.now.linked, "설정"); try equal(LinkCard("obs", "OBS Studio", "connected", appVersion: "33.0.3", action: "disable"), r.card, "이어진 카드"); try equal(["127.0.0.1:4455 false"], r.on { r.dials }, "붙은 곳")
            let live = r.on { r.link.now }; try equal("on", live.link, "모습"); try equal(["화면", "쉬는 시간"], live.list.map(\.name), "장면"); try equal("scene-1", live.now, "지금 장면"); try equal(false, live.items["record"]?.on, "녹화")
            // 결과보다 달라진 모습이 먼저 온다.
            nonisolated(unsafe) var then: Bool?; let ready = DispatchSemaphore(value: 0); r.on { r.link.press("record", .init(on: true)) { [link = r.link] d in then = d == Done("done") && link.now.items["record"]?.on == true; ready.signal() } }
            try expect(ready.wait(timeout: .now() + 5) == .success && then == true, "결과보다 모습이 늦었다"); try expect(r.on { r.recording }, "녹화가 시작되지 않았다"); try equal(1, r.on { r.link.jobs.count }, "하고 있는 일")
            try equal(9000, r.shot("scene-1")?.utf8.count, "그림"); try expect(r.on { r.link.of(1) } == ("none", nil), "앞에 있는 창과는 상관없다"); try equal(Done("failed", code: "update_host"), { var d = Done(""); r.on { r.link.run(1, "obs.record") { d = $0 } }; return d }(), "앱 안의 연동")
            // 무엇이 찾아왔는지는 밝히지 않는다. 웹 브라우저로 보일 말도 하지 않는다.
            let head = r.on { r.lines[0].head }; try equal(["GET / HTTP/1.1", "Host: 127.0.0.1:4455", "Upgrade: websocket", "Connection: Upgrade"], Array(head.components(separatedBy: "\r\n").prefix(4)), "요청"); try expect(!head.lowercased().contains("origin") && head.contains("Sec-WebSocket-Protocol: obswebsocket.json"), head)

            r.on { r.link.act("disable") }; try until("인사하고 끊기") { r.on { r.lines[0].bye != nil && r.lines[0].over } }; try equal(1000, r.on { r.lines[0].bye! }, "끊는 까닭"); try until("모습을 거두기") { r.state == "none" }
            try equal("off", r.card.state, "끈 카드"); try equal([], r.setup.now.linked, "설정"); try equal(0, r.on { r.link.jobs.count }, "하고 있는 일"); try expect(r.on { r.recording }, "연동을 끈다고 녹화를 멈추지 않는다"); try equal(1, r.on { r.comes }, "다시 붙었다")
            // 비밀번호와 포트는 어디에도 남지 않는다.
            _ = r.vault.flush(2000); let ours = r.folder.appendingPathComponent("ours")
            for f in try FileManager.default.contentsOfDirectory(at: ours, includingPropertiesForKeys: nil) { try expect(!(try String(contentsOf: f, encoding: .utf8)).contains("시험-비밀번호"), "저장했다: \(f.lastPathComponent)") }
            try expect(r.on { !r.seen.isEmpty && !r.seen.contains("시험-비밀번호") && !r.seen.contains("4455") }, "보였다"); return "켜고 이어지기까지 \(took) ms"
        }
    }

    static func settings() throws -> String? {
        nonisolated(unsafe) var took = 0
        let parts: [(Room) throws -> Void] = [{ r in
            try r.write(password: "옛 비밀번호"); r.begin(); try until("틀린 비밀번호") { r.card.steps == App.say("obsPassword") }; try equal("failed", r.card.state, "카드"); try equal("lost", r.state, "모습"); try equal("disable", r.card.action, "단추")
            rest(400); try equal(1, r.on { r.comes }, "틀린 비밀번호를 다시 보냈다")
            try r.write(enabled: false); try until("꺼진 서버") { r.card == LinkCard("obs", "OBS Studio", "installed", appVersion: "33.0.3", steps: App.say("obsServer"), action: "disable") }; try equal(1, r.on { r.comes }, "꺼진 서버에 붙었다")
            try r.write(mark: true); try until("고친 설정") { r.up }; try equal(2, r.on { r.comes }, "붙은 횟수")
        }, { r in
            // OBS가 끝났다. 꺼져 있으면 붙지 않고, 다시 켜면 곧바로 붙는다.
            try r.write(); r.begin(); try until("이어지기") { r.up }
            r.spot = .init(version: "33.0.3", run: nil); r.fall(); try until("끝난 OBS") { r.on { r.link.now.link == "lost" && r.link.now.code == "app_closed" } }; let before = r.on { r.dials.count }; rest(3300); try equal(before, r.on { r.dials.count }, "꺼진 OBS에 붙으려 했다"); try equal("installed", r.card.state, "카드")
            r.spot = .init(version: "33.0.4", run: "2/2"); let from = Date(); r.on { r.link.look() }; try until("다시 켠 OBS") { r.up }; took = Int(Date().timeIntervalSince(from) * 1000); try equal(2, r.on { r.comes }, "붙은 횟수"); try expect(took < 1000, "\(took) ms나 걸렸다")
            // 지워졌다.
            r.spot = nil; r.fall(); try until("없는 OBS") { r.card.state == "not_found" }; try equal(nil, r.card.action, "단추")
        }]
        try Trials.each(Array(parts.indices), { "\($0 + 1)째 부분" }) { i in try Room.with(parts[i]) }
        return "다시 켜고 이어지기까지 \(took) ms"
    }

    static func odd() throws -> String? {
        /// OBS가 보내는 프레임. 가리지 않는다.
        func raw(_ kind: UInt8, _ body: [UInt8], last: Bool = true) -> [UInt8] { var b = RuntimeTrials.frame(kind, body, last: last, mask: [0, 0, 0, 0]); let long = b[1] & 0x7F, at = long < 126 ? 2 : long == 126 ? 4 : 10; b[1] &= 0x7F; b.removeSubrange(at..<(at + 4)); return b }
        func push(_ r: Room, _ b: [UInt8]) { r.on { r.lines.last!.push(b) } }
        // 뜻을 모르는 말은 흘려듣는다.
        try Room.with { r in
            try r.write(); r.begin(); try until("이어지기") { r.up }
            for bad in ["", "x", "[]", "{}", #"{"op":7}"#, #"{"op":"9","d":{}}"#, #"{"op":9,"d":{"requestId":"999","results":7}}"#, #"{"op":5,"d":{"eventType":7}}"#, #"{"op":0,"d":{}}"#, String(repeating: "[", count: 5000)] { push(r, Frames.text(bad)) }
            push(r, raw(9, [1, 2])); push(r, raw(10, [])); push(r, raw(1, Array(#"{"op":5,"#.utf8), last: false)); push(r, raw(0, Array(#""d":{"eventType":"SceneNameChanged"}}"#.utf8)))
            rest(200); try expect(r.up && r.on { r.comes } == 1, "엉뚱한 말에 끊었다"); try equal(Done("done"), r.press("record", true), "그 뒤의 단추")
            // 답하지 않는 OBS. 보냈다고만 답하고, 놓으라고 하면 곧 놓는다. 닫자는 말에도 답이 없으면 이쪽에서 끊는다.
            r.on { r.mute = true }; try equal("sent", r.press("record", false).state, "답이 없는 OBS"); let l = r.on { r.lines.last! }; r.on { r.link.act("disable") }; try until("놓기", 1500) { r.on { l.over } }; try equal("none", r.state, "모습")
        }
        // 가린 프레임, 글자가 아닌 것, 이진, 음수로 읽힐 길이, 끝없이 긴 말은 듣지 않고 줄을 바꾼다. 4 MB까지는 듣는다.
        let much = [UInt8](repeating: 120, count: 1 << 20), bad: [(String, [[UInt8]], [UInt8])] = [
            ("가린 것", [], RuntimeTrials.frame(1, [123, 125])), ("잘못된 UTF-8", [], raw(1, [0xFF, 0xFE])), ("이진", [], raw(2, [1, 2, 3])), ("큰 길이", [], [0x81, 127, 0, 0, 0, 0, 0, 0x50, 0, 0]), ("음수로 읽힐 길이", [], [0x81, 127, 0x80, 0, 0, 0, 0, 0, 0, 0]),
            ("끝없는 말", [raw(1, much, last: false)] + (0..<3).map { _ in raw(0, much, last: false) }, raw(0, [120], last: false)),
        ]
        try Trials.each(bad, \.0) { _, before, last in
            try Room.with { r in
                try r.write(); r.begin(); try until("이어지기") { r.up }; for b in before { push(r, b) }; rest(100); try equal(1, r.on { r.comes }, "너무 일찍 끊었다")
                push(r, last); try until("줄 바꾸기") { r.on { r.comes == 2 && r.link.up } }; try equal(Done("done"), r.press("record", true), "줄을 바꾼 뒤의 단추")
            }
        }
        return "줄을 바꾼 것 \(bad.count)가지"
    }

    static func stranger() throws -> String? {
        // 문을 두드려도 아무도 없거나, 다른 프로그램이 답하거나, 받기만 하고 말이 없다. 이어졌다고 하지 않고 가끔 다시 해 본다.
        var parts: [(String, (Room) throws -> Void)] = [Fake.Manner.nobody, .web, .junk, .mute].map { manner in ("\(manner)", { r in
            r.on { r.manner = manner }; try r.write(); r.begin(); try until("다시 해 보기", 9000) { r.on { r.dials.count >= 2 } }
            try equal("lost", r.state, "모습"); try equal("installed", r.card.state, "카드"); try equal(true, r.on { r.lines[0].over }, "앞의 줄을 놓지 않았다"); try equal(0, r.on { r.comes }, "이어진 횟수")
        }) }
        // 설정 파일이 없거나 너무 크거나 글이 아니면 붙지 않는다. 고치면 붙는다.
        parts += ([nil, [UInt8](repeating: 57, count: 1 << 17), [0x7B, 0xFF, 0x7D]] as [[UInt8]?]).map { bytes in ("\(bytes?.count ?? 0)바이트", { r in
            if let bytes { try FileManager.default.createDirectory(at: r.file.deletingLastPathComponent(), withIntermediateDirectories: true); try Data(bytes).write(to: r.file) }
            r.begin(); rest(300); try equal("lost", r.state, "모습"); try equal([], r.on { r.dials }, "읽지 못한 설정으로 붙었다"); try r.write(); try until("고친 설정", 5000) { r.up }
        }) }
        // 태블릿이 없으면 붙지 않는다. 창이 열리거나 태블릿이 붙으면 붙고, 앞에 나온 OBS는 앱 목록보다 먼저 안다.
        parts.append(("볼 사람", { r in
            r.spot = nil; try r.write(); r.begin(watched: false); try until("없는 OBS") { r.card.state == "not_found" }; r.spot = .init(version: "33.0.3", run: "1/1")
            r.on { r.link.watch(false, Ahead(process: 7, app: "com.obsproject.obs-studio", key: 1) { nil }) }; try until("앞에 나온 OBS") { r.card.state == "installed" }; rest(300); try equal([], r.on { r.dials }, "볼 사람이 없는데 붙었다")
            r.on { r.link.watch(true, nil) }; try until("붙기") { r.up }; let n = r.on { r.looks }; r.on { for _ in 0..<50 { r.link.watch(true, Ahead(process: 7, app: "com.obsproject.obs-studio", key: 1) { nil }) } }; rest(50); try equal(n, r.on { r.looks }, "같은 창을 보고 또 살폈다")
        }))
        try Trials.each(parts, \.0) { try Room.with($0.1) }
        return "\(parts.count)가지"
    }

    /// 앱 목록은 두 번 살피는 사이에 꺼졌다 켜진 것을 모른다. 볼 사람이 있는 동안에는 스스로 다시 살핀다.
    static func returns() throws -> String? {
        try Room.with(every: 150) { r in
            func more() -> Int { rest(250); let n = r.on { r.looks }; rest(700); return r.on { r.looks } - n }
            func watch(_ on: Bool) { r.on { r.link.watch(on, nil) } }
            r.spot = .init(version: "33.0.3", run: nil); try r.write(); r.begin(); try until("꺼진 OBS") { r.on { r.link.now.code } == "app_closed" }; try expect(more() > 1, "꺼진 OBS를 다시 살피지 않는다")
            watch(false); try equal(0, more(), "볼 사람이 없는데 살폈다"); watch(true); try expect(more() > 1, "돌아왔는데 살피지 않는다")
            r.link.act("disable"); try equal(0, more(), "꺼진 연동이 살폈다"); r.link.act("enable"); try expect(more() > 1, "켰는데 살피지 않는다")
            for _ in 0..<20 { watch(false); watch(true) }; let n = more(); try expect(n < 7, "겹쳐서 살폈다: \(n)")
            r.spot = .init(version: "33.0.3", run: "2/2"); try until("다시 켜진 OBS") { r.up }; try equal(0, more(), "이어져 있는데 살폈다")
            // 진짜 OBS는 끝난다고 하고 줄을 닫은 뒤에도 몇 초 동안 켜져 있다. 그사이에 본 것이 마지막이 아니다.
            r.on { r.lines.last!.say(.object(["op": 5, "d": Json.object(["eventType": "ExitStarted", "eventIntent": 1])])) }; rest(50); r.fall()
            try until("끝나는 OBS") { r.on { r.link.now.code } == "app_closed" }; let come = r.on { r.comes }; try expect(more() > 1, "끝나는 OBS를 다시 살피지 않는다"); try equal(come, r.on { r.comes }, "끝나는 OBS에 다시 붙었다")
            r.spot = .init(version: "33.0.3", run: "3/3"); try until("또 켜진 OBS") { r.up }; return "0.7초에 \(n)번"
        }
    }

    static func order() throws -> String? {
        try Room.with { r in
            r.drag(); r.begin(); let d = Dice(7), rounds = 40
            for round in 0..<rounds {
                DispatchQueue.concurrentPerform(iterations: 8) { i in r.spot = (i + round) % 2 == 0 ? .init(version: "33.0.3", run: nil) : .init(version: "33.0.3", run: "1/1"); r.link.look() }
                // 마지막에 본 것은 판의 이름으로 알아본다. 그것이 전해진 뒤에 앞의 것이 뒤늦게 오지 않는다.
                let on = d.next(2) == 0, want = on ? "observing" : "app_closed", last = "33.1.\(round)"; r.spot = .init(version: last, run: on ? "1/1" : nil); r.link.look()
                try until("\(round)번째에 마지막으로 본 것", 3000) { r.card.appVersion == last }; for ms in [0, 12] { rest(ms); try equal([want, last], r.on { [r.link.now.code, r.link.card.appVersion] }, "\(round)번째") }
            }
            let looks = r.on { r.looks }; try expect(looks < rounds * 9 + 2, "밀린 것은 한 번에 한다: \(looks)"); return "살핀 횟수 \(looks)"
        }
    }

    /// 끝낸 뒤에는 붙지 않는다.
    static func ends() throws -> String? {
        try Room.with { r in
            try r.write(); r.begin(); try until("이어지기") { r.up }; let l = r.on { r.lines.last! }; r.on { r.link.end() }; try until("끊기", 1500) { r.on { l.over } }; try equal(.some(1000), r.on { l.bye }, "인사")
            let n = r.on { r.dials.count }; r.on { r.link.look(); r.link.watch(false, nil); r.link.watch(true, nil); r.link.act("disable"); r.link.act("enable") }; rest(300); try equal(n, r.on { r.dials.count }, "끝낸 뒤에 붙었다"); return nil
        }
    }
}
