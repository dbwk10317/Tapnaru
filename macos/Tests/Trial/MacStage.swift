import DeckCore
import DeckHost
import Foundation

/// 흉내 낸 맥. 세상(World)을 바꾸면 묻는 대로 답하고, 부탁받은 일은 적어 둔다. 부탁에 대한 답은 진짜 맥처럼 다른 스레드에서 온다.
final class FakeMac: Mac {
    struct World {
        var app: Scene.App? = FakeMac.blender, pane: Scene.Pane? = FakeMac.pane(1), field = Scene.Field.none, menu = false, boxes: [Box] = []
        /// 앞의 앱 위에 작은 창으로 떠서 키를 대신 받는 앱. 맥은 앞의 앱이 그대로라고 말한다.
        var above: Scene.App?
        /// 키를 받는 앱
        var taker: Scene.App? { above ?? app }
        /// 앱이 답하기까지 걸리는 시간(ms). mute면 답하지 못하고 그 시간 뒤에 바쁘다고만 한다.
        var slow = 0, mute = false
        var locked = false, dark = false, ime = false, flags: UInt64 = 0, touched: Int64 = 0
        /// 허용한 것. 일부만 허용했으면 chosen이 고른 앱의 번들 ID다.
        var grant = Grant.all, chosen = Set<String>()
        func may(_ a: Scene.App?) -> Bool { grant == .all || grant == .some && a.map { chosen.contains($0.id) } ?? false }
        var usb: [UInt64: Ports.Fact] = [:], table: [String: Any]?, closed = Set<String>()
        var screens = [Panes.Screen(whole: Box(0, 0, 1728, 1117), visible: Box(0, 38, 1728, 1010))]
        /// 부탁을 들어주는가. lands는 창이 정말로 놓이는 자리
        var takes = true, lands: (Box) -> Box? = { $0 }, opens: Bool? = true, raises = true, dictates = true, sounds = true, records = true
        /// 부탁을 듣고 답하기까지 걸리는 시간(ms)
        var delay = 0
        /// 창 전환 응답. nil은 목록을 읽은 뒤 앱이 종료된 경우다.
        var focusResult: Bool? = true
        /// 닫았는데도 화면의 목록에 남아 있는 창
        var stuck = Set<String>(), places = KeyPlaces()
    }
    static let blender = Scene.App(process: 101, id: "org.blenderfoundation.blender", name: "Blender", path: "/A/Blender.app")
    static let affinity = Scene.App(process: 102, id: "com.canva.affinity", name: "Affinity", path: "/A/Affinity.app")
    static let memo = Scene.App(process: 103, id: "com.example.memo", name: "메모", path: "/A/메모.app")
    static let finder = Scene.App(process: 104, id: "com.apple.finder", name: "Finder", path: "/F/Finder.app")
    static let spotlight = Scene.App(process: 105, id: "com.apple.Spotlight", name: "Spotlight", path: "/F/Spotlight.app")
    static let own = Scene.App(process: 1, id: "app.deck.host", name: "Deck", path: "/A/Deck.app")
    private static let all = [blender, affinity, memo, finder, spotlight, own]
    static func pane(_ n: Int, modal: Bool = false, _ box: Box? = Box(100, 80, 1200, 700)) -> Scene.Pane { Scene.Pane(key: "창 \(n)", modal: modal, box: box) }

    /// 앱에 물어서 받은 답 하나. from은 묻기 시작한 때이고 모습도 그때의 것이다.
    struct Answer { let from: DispatchTime, to: DispatchTime, scene: Scene }

    private let lock = NSLock()
    private var world = World(), notes: [String] = [], turns: [(before: (inout World) -> Void, after: ((inout World) -> Void)?)] = [], counts: [String: Int] = [:], answers: [Answer] = []
    /// 키를 넣은 순간의 조합과 지정한 프로세스, 앱의 최근 응답들. 나중에 앞에 나온 앱으로 수신자를 추측하지 않는다.
    var pressing: ((String, Int32?, [Answer]) -> Void)?
    /// 맥이 말없이 버린 키마다 부른다.
    var losing: ((String) -> Void)?
    /// 소리를 바꾸라는 부탁마다 부른다.
    var sounding: ((String, ToHost.Args) -> Void)?
    private(set) var ears: MacEars!, recorder: Recorder?

    private func locked<T>(_ w: () -> T) -> T { lock.lock(); defer { lock.unlock() }; return w() }
    private func note(_ s: String) { locked { notes.append(s) } }
    private func reply<T>(_ value: T, _ done: @escaping (T) -> Void) { DispatchQueue.global().asyncAfter(deadline: .now() + .milliseconds(now.delay)) { done(value) } }

    /// 세상을 바꾼다. 맥의 알림은 오지 않는다.
    func turn(_ w: (inout World) -> Void) { locked { w(&world) } }
    /// 세상을 바꾸고 알린다.
    func stir(_ w: (inout World) -> Void) { turn(w); ears.stirred() }
    /// 다음에 앱에 물을 때 바로 앞에서, 그리고 답한 바로 뒤에 세상을 바꾼다. 부를 때마다 하나씩 쓴다.
    func next(_ w: @escaping (inout World) -> Void, then after: ((inout World) -> Void)? = nil) { locked { turns.append((w, after)) } }
    var now: World { locked { world } }
    /// 지금까지 한 일. 꺼내면 비운다.
    func took() -> [String] { locked { defer { notes = [] }; return notes } }
    func count(_ what: String) -> Int { locked { counts[what] ?? 0 } }
    private func tick(_ what: String) { locked { counts[what, default: 0] += 1 } }

    func begin(_ ears: MacEars) { self.ears = ears }
    func end() { note("끝") }

    var laptop: Bool { true }
    func session() -> (locked: Bool, dark: Bool) { tick("살핌"); return locked { (world.locked, world.dark) } }
    func touched() -> Int64 { locked { world.touched } }
    func load() -> Metrics { tick("부하"); return Metrics(cpu: 12, gpu: nil, ram: [8, 24], vram: nil, temp: nil, disk: 100) }
    func engaged(_ on: Bool) { note(on ? "깨워 둠" : "놓아줌") }
    func usb() -> [UInt64] { tick("새로 읽음"); return locked { world.usb.keys.sorted() } }
    func usb(_ entry: UInt64) -> Ports.Fact? { locked { world.usb[entry] } }

    func granted() -> Grant { locked { world.grant } }
    func ahead() -> Scene.App? { now.app }
    func scene() -> Scene {
        tick("물음"); let from = DispatchTime.now()
        let (w, after) = locked { () -> (World, ((inout World) -> Void)?) in let t = turns.isEmpty ? nil : turns.removeFirst(); t?.before(&world); return (world, t?.after) }
        defer { if let after { locked { after(&world) } } }
        // 이 PC의 잠은 15 ms씩 간다. 짧은 것은 돌면서 기다린다.
        if w.slow > 20 { Thread.sleep(forTimeInterval: Double(w.slow) / 1000) } else if w.slow > 0 { let end = DispatchTime.now() + .milliseconds(w.slow); while DispatchTime.now() < end {} }
        let app = w.taker, hidden = app.map { $0 != FakeMac.own && !w.may($0) } ?? false
        let s = hidden ? Scene(app: app, field: .unknown, boxes: w.pane?.box.map { [$0] } ?? [], barred: true) : w.mute ? Scene(app: app, busy: true) : Scene(app: app, pane: w.pane, field: w.field, menu: w.menu, boxes: w.boxes)
        locked { answers.append(Answer(from: from, to: .now(), scene: s)); if answers.count > 32 { answers.removeFirst() } }
        return s
    }
    func stays(_ key: Foreground.Key) -> Bool { locked { key.window.map { !world.closed.contains($0 as? String ?? "") } ?? true } }
    func ime() -> Bool { locked { world.ime } }
    func flags() -> UInt64 { locked { world.flags } }

    /// 허용되지 않은 곳에 넣은 키는 진짜 맥처럼 말없이 사라진다.
    func press(_ strokes: [Stroke], to: Int32?) -> Bool {
        let (w, a) = locked { (world, answers) }, c = PartTrials.read(strokes) + (to.map { " → \($0)" } ?? "")
        guard w.takes else { return false }
        if to == nil ? w.grant == .all : w.may(FakeMac.all.first { $0.process == to }) { note("누름 " + c); pressing?(c, to, a) } else { note("사라짐 " + c); losing?(c) }
        return true
    }
    func places() -> KeyPlaces { now.places }
    func media(_ key: Int32) -> Bool { let w = now; if w.takes { note((w.grant == .all ? "" : "사라짐 ") + "재생 키 \(key)"); if w.grant != .all { losing?("재생 키") } }; return w.takes }
    func shortcuts() -> [String: Any]? { now.table }
    func screens() -> [Panes.Screen] { now.screens }
    func arrange(_ key: Foreground.Key, _ to: Box, _ done: @escaping (Box?) -> Void) {
        let after = locked { () -> Box? in
            let b = world.lands(to); if let b, world.pane?.key == key.window { world.pane = Scene.Pane(key: key.window!, box: b) }
            return b
        }
        note("옮김 \(key.window.map { "\($0)" } ?? "없음") \(Int(to.x)) \(Int(to.y)) \(Int(to.width)) \(Int(to.height))"); reply(after, done)
    }
    func minimize(_ key: Foreground.Key, _ done: @escaping (Bool) -> Void) { note("내림 \(key.window.map { "\($0)" } ?? "없음")"); reply(key.window != nil, done) }
    func raise(_ key: Foreground.Key, _ done: @escaping (Bool) -> Void) { note("앞으로 \(key.process) \(key.window.map { "\($0)" } ?? "없음")"); reply(now.raises && !now.stuck.contains(key.window as? String ?? ""), done) }
    func focus(_ program: Program, _ done: @escaping (Bool?) -> Void) { note("전환 " + program.ref); reply(now.focusResult, done) }
    func open(_ what: String, _ done: @escaping (Bool?) -> Void) { note("엶 " + what); reply(now.opens, done) }
    func dictate(_ done: @escaping (Bool) -> Void) { let w = now, ok = w.may(w.app); if ok { note("받아쓰기") }; reply(ok && w.dictates, done) }
    func sound(_ name: String, _ device: String, _ a: ToHost.Args, _ done: @escaping (Bool) -> Void) { note("소리 \(name) \(device) \(a.value.map { "\($0)" } ?? a.on.map { "\($0)" } ?? "-")"); if now.sounds { sounding?(name, a) }; reply(now.sounds, done) }

    func listen(_ on: Bool) { note(on ? "듣기" : "듣기 끝") }
    func record(_ recorder: Recorder?) -> Bool { let ok = now.records; self.recorder = ok && now.grant == .all ? recorder : nil; note(recorder == nil ? "기록 끝" : "기록"); return ok }
}

/// 흉내 낸 Blender 연동
final class FakeLink: Link {
    let pack = "blender"
    var card = LinkCard("blender", "Blender", "connected", version: "1.0.0"), up = true, jobs: [Job] = [], keys: [String: String?] = [:]
    var state: (String, String?) = ("on", "OBJECT"), ears: Ears!, calls = Tally(), ran: [String] = [], ahead: Ahead?, watching = false
    /// nil이면 답하지 않고 갖고 있는다.
    var reply: (String) -> Done? = { _ in Done("done") }, waiting: [(Done) -> Void] = []
    func begin(_ ears: Ears) { self.ears = ears; calls.add("시작") }
    func end() { calls.add("끝") }
    func of(_ process: Int32) -> (state: String, mode: String?) { process == FakeMac.blender.process ? state : ("none", nil) }
    func run(_ process: Int32, _ action: String, _ done: @escaping (Done) -> Void) { ran.append("\(process) \(action)"); if let r = reply(action) { done(r) } else { waiting.append(done) } }
    func watch(_ connected: Bool, _ ahead: Ahead?) { calls.add("차례"); watching = connected; self.ahead = ahead }
    func look() { calls.add("살핌") }
    func act(_ action: String) { calls.add(action) }
}

/// 흉내 낸 OBS 연동. 부탁받은 것은 그대로 되었다고 하고, 달라진 모습을 먼저 알린다.
final class FakeLive: LiveLink {
    let pack = "obs", keys: [String: String?] = [:]
    var card = LinkCard("obs", "OBS Studio", "connected", action: "disable"), up = true, jobs: [Job] = [], ears: Ears!, asked: [String] = []
    private(set) var now = Live(pack: "obs", link: "on", code: nil, items: ["record": .init(false), "pause": .init(nil, "not_recording")], list: [.init(ref: "scene-1", name: "화면"), .init(ref: "scene-2", name: "쉬는 시간")], now: "scene-1")
    /// 적지 않은 것은 그대로 둔다.
    func turn(_ link: String, _ code: String? = nil, record: Bool? = nil, scene: String? = nil) { now = Live(pack: "obs", link: link, code: code, items: ["record": .init(record ?? now.items["record"]?.on)], list: now.list, now: scene ?? now.now); ears.live(now) }
    func begin(_ ears: Ears) { self.ears = ears }
    func end() {}
    func of(_ process: Int32) -> (state: String, mode: String?) { ("none", nil) }
    func run(_ process: Int32, _ action: String, _ done: @escaping (Done) -> Void) { asked.append("앱 안에서 " + action); done(Done("failed", code: "update_host")) }
    func press(_ name: String, _ args: ToHost.Args, _ done: @escaping (Done) -> Void) {
        asked.append([name, args.ref, args.on.map { "\($0)" }].compactMap { $0 }.joined(separator: " "))
        if name == "scene" { turn("on", scene: args.ref!) } else if name == "record" { turn("on", record: args.on!) }; done(Done("done"))
    }
    func shot(_ item: String, _ done: @escaping (String?) -> Void) { asked.append("그림 " + item); done(item == "scene-1" ? "QUJD" : nil) }
    func watch(_ connected: Bool, _ ahead: Ahead?) {}
    func look() {}
    func act(_ action: String) {}
}

/// 흉내 낸 문. 무엇을 열려 했고 무엇을 알렸는지 적어 둔다. 판단하는 줄에서만 만진다.
final class FakeWay: Doorway {
    final class Try { let port: Int, met: (Cable) -> Void, told: (Listening) -> Void; fileprivate(set) var shut = false; init(_ port: Int, _ met: @escaping (Cable) -> Void, _ told: @escaping (Listening) -> Void) { self.port = port; self.met = met; self.told = told } }
    /// 포트를 열려고 할 때의 답. nil이면 답하지 않는다.
    var answer: (Int) -> Bool? = { _ in true }
    private(set) var tries: [Try] = [], signs: [Sign?] = []
    func listen(_ loop: Loop, _ port: Int, _ met: @escaping (Cable) -> Void, _ told: @escaping (Listening) -> Void) -> () -> Void {
        let t = Try(port, met, told); tries.append(t)
        if let ok = answer(port) { loop.post { if !t.shut { told(ok ? .open : .shut) } } }
        return { t.shut = true }
    }
    func announce(_ sign: Sign?) { signs.append(sign) }
}

/// 흉내 낸 맥에 이어진 프로그램 하나
final class Room {
    private static let nowhere = Loop("없는 장비")
    let folder: URL, mac = FakeMac(), way = FakeWay(), link = FakeLink(), body: Body
    var vault: Vault { body.vault }; var setup: Setup { body.setup }; var lan: Lan { body.lan }
    var programs: Programs { body.programs }; var desk: MacDesk { body.desk }; var runner: Runner { body.runner }
    /// 메모 앱의 이름표. 팩이 없어서 설치마다 다르다.
    var memo: String { programs.of(FakeMac.memo).ref }
    private var over = false

    /// host는 앞서 저장해 둔 것, at은 앞서 쓰던 폴더, boot은 컴퓨터를 켠 때, live는 떨어져서 조종하는 앱
    init(doze: Int = 40, host: Json? = nil, at: URL? = nil, boot: String = "처음", live: FakeLive? = nil, ports: @escaping (Int) -> Bool? = { _ in true }, _ world: (inout FakeMac.World) -> Void = { _ in }) throws {
        folder = at ?? FileManager.default.temporaryDirectory.appendingPathComponent("deck-trial-" + UUID().uuidString)
        if let host { let v = try Vault(folder); v.save("host", host.line); _ = v.flush(2000) }
        mac.turn(world); way.answer = ports; let link = link
        let all = [FakeMac.blender, FakeMac.affinity, FakeMac.memo].map { Found(id: $0.id, name: $0.name, path: $0.path, version: "1.0") }
        var p = Body.Parts(mac: mac, way: way, apps: .init(shelf: { all }, open: { all }, picture: { _ in nil }), dial: { _, _, _, _ in RuntimeTrials.Rope(Room.nowhere) })
        p.links = { _, _ in [link] + (live.map { [$0] } ?? []) }; p.only = "127.0.0.1"; p.own = FakeMac.own.process; p.doze = doze; p.door.patience = 60; p.door.full = 80; p.door.fallen = 20
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true); body = try Body(folder, name: "시험 맥", spki: "spki", mark: Mark(folder, boot: boot), p)
        try RuntimeTrials.until("앱 목록") { programs.list().count == 3 && mac.ears != nil }
        for ref in ["macos:blender", "macos:affinity"] { try RuntimeTrials.until("\(ref) 등록") { self.host { $0.setApp(ref, "active"); return $0.saved.apps[ref] == "active" } } }
    }
    /// 끝낸다. keep이면 폴더를 남긴다.
    func end(keep: Bool = false) { if !over { over = true; body.end() }; if !keep { try? FileManager.default.removeItem(at: folder) } }
    /// 오류로 끝난 것처럼 아무 일도 마치지 않고 멈춘다.
    func crash() { over = true; runner.stop(); runner.loop.stop(); _ = vault.flush(2000) }
    /// 다른 곳에서 끝냈다.
    func ended() { over = true }
    static func with<T>(doze: Int = 40, host: Json? = nil, live: FakeLive? = nil, _ world: (inout FakeMac.World) -> Void = { _ in }, _ work: (Room) throws -> T) throws -> T { let r = try Room(doze: doze, host: host, live: live, world); defer { r.end() }; return try work(r) }

    /// 판단하는 줄에서 한다.
    func on<T>(_ work: () -> T) -> T { runner.loop.queue.sync(execute: work) }
    func host<T>(_ work: @escaping (DeckCore.Host) -> T) -> T { let done = DispatchSemaphore(value: 0); nonisolated(unsafe) var r: T?; runner.post { r = work($0); done.signal() }; done.wait(); return r! }
    /// 명령 하나를 판단할 때 묻는 것
    @discardableResult func judge(exact: Bool = false) -> (front: Front?, input: Input) { on { (desk.front(), desk.input(exact: exact)) } }

    static func action(_ name: String, _ args: Json? = nil) throws -> ToHost.Action {
        guard case .action(let a)? = try HostWire.read(Json.object(["t": "action", "id": 1, "epoch": 1, "nonce": "nonce", "action": name, "args": args]).line, limit: Limits.messageBytes) else { throw Failed("동작이 아니다: \(name)") }
        return a
    }
    /// 판단하고 곧바로 부탁한다. 답은 판단하는 줄에서 꼭 한 번 와야 한다. 돌려주는 시간은 부탁한 때부터 답이 온 때까지(ms)
    func ask(_ way: Way, _ name: String, _ args: Json? = nil, judge: Bool = true) throws -> (done: Done, ms: Double) {
        let ready = DispatchSemaphore(value: 0), t = Tally(), a = try Room.action(name, args); nonisolated(unsafe) var got = Done(""), from = DispatchTime.now(), to = from
        runner.loop.post { [self] in
            if judge { _ = desk.front(); _ = desk.input(exact: false) }
            from = .now(); desk.execute(way, a) { [self] d in to = .now(); t.add("답"); if !runner.loop.here { t.add("다른 줄") }; got = d; ready.signal() }
        }
        guard ready.wait(timeout: .now() + 5) == .success else { throw Failed("답이 없다: \(name)") }
        try equal([1, 0], [t["답"], t["다른 줄"]], "\(name)의 답"); return (got, Double(to.uptimeNanoseconds - from.uptimeNanoseconds) / 1e6)
    }
}

/// 등록하고 인사한 태블릿. 자격을 이어 가며 누른다. 서버를 거치지 않고 판단하는 줄에 바로 붙는다.
final class Pad {
    private final class Line: Socket {
        let hear: (Json) -> Void; private(set) var closed = false
        init(_ hear: @escaping (Json) -> Void) { self.hear = hear }
        func send(_ text: String) { hear(try! Json.parse(text)) }
        func close() { closed = true }
    }
    private let room: Room, key: Signer, name: String, lock = NSLock()
    private var ear: Ear?, said: [Json] = [], state: [String: Json] = [:], epoch = 0, id = 0, nonce: String?
    /// 마지막 결과가 온 때
    private(set) var answered = DispatchTime.now()

    /// 처음이면 등록부터 한다.
    init(_ room: Room, _ name: String = "tablet-1") throws { self.room = room; self.name = name; key = Signer(); try enroll(); try greet() }

    // ── 말하고 듣기 ──

    private func open() throws -> String {
        let n = room.on { () -> Int in let n = count; ear = room.runner.connect(Line { [weak self] m in self?.take(m) }); return n }
        return try hear("첫인사", from: n) { $0.str("t") == "challenge" }.str("nonce")
    }
    private func take(_ m: Json) {
        lock.lock(); said.append(m)
        if m.str("t") == "context" { for k in ["usb", "screen", "paused", "focus", "input", "audio"] { if let v = m[k] { state[k] = v } } }
        if m.str("t") == "lease.ended" || m.str("t") == "lease.refused" { nonce = nil }
        if m.str("t") == "result" { answered = .now() }
        let answer = m.str("t") == "lease.challenge" ? m : nil; lock.unlock()
        // 답은 진짜 태블릿처럼 다음 차례에 간다.
        if let answer { room.runner.loop.post { [weak self] in self?.reply(answer) } }
    }
    private func reply(_ m: Json) { ear?.text(Json.object(["t": "lease.answer", "epoch": m["epoch"]!, "nonce": m["nonce"]!]).line); lock.lock(); nonce = m.str("nonce"); lock.unlock() }
    var count: Int { lock.lock(); defer { lock.unlock() }; return said.count }
    func all(from: Int = 0) -> [Json] { lock.lock(); defer { lock.unlock() }; return Array(said[from...]) }
    /// 지금까지 들은 것을 모은 컴퓨터의 모습
    func now(_ k: String) -> Json { lock.lock(); defer { lock.unlock() }; return state[k] ?? .null }
    var lock_: String? { now("input")["lock"]?.text }
    var app: String? { now("focus")["app"]?["ref"]?.text }
    /// from번째 말부터 맞는 것이 올 때까지 기다린다.
    @discardableResult func hear(_ what: String, from: Int, ms: Int = 5000, _ ok: (Json) -> Bool) throws -> Json {
        nonisolated(unsafe) var got: Json?; try RuntimeTrials.until("\(what). 들은 말: \(all(from: from).map { $0.line.prefix(160) }.suffix(6))", ms) { got = all(from: from).first(where: ok); return got != nil }; return got!
    }
    func say(_ m: Json) { room.runner.loop.post { [self] in ear?.text(m.line) } }
    func leave() { room.runner.loop.post { [self] in ear?.closed(); ear = nil } }

    // ── 등록과 자격 ──

    private func enroll() throws {
        let token = room.host { $0.openPairing() }.components(separatedBy: "&t=")[1], nonce = try open(), n = count, id = room.setup.now.id
        say(.object(["t": "pair", "v": [1, 0], "tablet": name, "name": "시험 태블릿", "app": "1.0.0", "key": key.publicKey, "token": token, "proof": key.sign("deck.1 pair", id, name, nonce, "spki", token)]))
        try hear("등록", from: n) { $0.str("t") == "paired" }
    }
    /// 다시 이어질 때도 부른다.
    func greet(lease: Bool = true) throws {
        let nonce = try open(), n = count
        say(.object(["t": "hello", "v": [1, 0], "tablet": name, "name": "시험 태블릿", "app": "1.0.0", "proof": key.sign("deck.1 hello", room.setup.now.id, name, nonce, "spki")]))
        try hear("인사", from: n) { $0.str("t") == "welcome" }
        if lease { try take(basis: "single") }
    }
    /// 자격을 달라고만 한다.
    @discardableResult func request(basis: String) -> Int {
        lock.lock(); epoch += 1; let e = epoch, n = said.count; nonce = nil; lock.unlock()
        say(["t": "lease.request", "epoch": .int(Int64(e)), "basis": .text(basis)]); return n
    }
    /// 자격을 얻는다. 직접 고르기면 컴퓨터가 확인을 부탁할 때까지만 기다린다.
    func take(basis: String) throws {
        let n = request(basis: basis)
        if basis == "manual" { try hear("확인을 부탁하는 말", from: n) { $0.str("t") == "lease.confirm" } } else { try RuntimeTrials.until("자격. 들은 말: \(all(from: n).map(\.line))") { holds } }
    }
    var holds: Bool { lock.lock(); defer { lock.unlock() }; return nonce != nil }

    /// 보이는 모습에 맞춰 누른다. 자격과 앞 창이 화면에서 보던 것과 다르면 컴퓨터가 거절한다. seeing을 주지 않으면 지금 보이는 모습이다.
    @discardableResult func send(_ action: String, _ args: Json? = nil, seeing: Json? = nil) -> Int {
        lock.lock(); id += 1; let i = id, f = seeing ?? state["focus"], m = Json.object(["t": "action", "id": id, "epoch": epoch, "nonce": nonce ?? "none", "action": action, "focus": f?["epoch"], "mode": f?["modeEpoch"], "map": f?["map"], "args": args]); lock.unlock()
        say(m); return i
    }
    /// 결과는 "sent", "cancelled focus_changed"처럼 읽는다.
    @discardableResult func press(_ action: String, _ args: Json? = nil, seeing: Json? = nil) throws -> String { let n = count, i = send(action, args, seeing: seeing); return try result(i, from: n) }
    func result(_ i: Int, from: Int, ms: Int = 5000) throws -> String {
        let r = try hear("\(i)번의 결과", from: from, ms: ms) { $0.str("t") == "result" && $0["id"]?.int == Int64(i) }
        return [r["state"]?.text, r["code"]?.text, r["key"]?.text].compactMap { $0 }.joined(separator: " ")
    }
}
