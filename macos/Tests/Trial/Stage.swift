import DeckCore

/// 기록 속의 운영체제. 상태는 JSON 하나이고 set으로만 바뀐다. android/host의 HostTrace.kt와 한 줄씩 같다.
final class Stage: Machine {
    let card: HostCard
    var at: Int64
    var state: Json
    var out: [Json] = []
    /// 실행하기 직전에 부른다. 무엇을 믿고 실행하는지 시험이 들여다본다.
    var spied: ((Way, ToHost.Action) -> Void)?
    var waiting: [(Done) -> Void] = [], pictures: [(String?) -> Void] = []
    private var count = 0
    init(_ card: HostCard, _ state: Json, _ at: Int64) { self.card = card; self.state = state; self.at = at }

    func now() -> Int64 { at }
    func wall() -> Int64 { 1_750_000_000_000 + at }
    func lang() -> String { state.str("lang") }
    func network() -> String { state.str("network") }
    func random() -> String { count += 1; return "r\(count)-xxxxxxxxxxxx" }
    func addresses() -> [String] { state.names("addresses") }
    func features() -> [String] { state.names("features") }
    func devices() -> [UsbNode] { try! state.need("devices") }
    func screen() -> String { state.str("screen") }
    func front() -> Front? { state.value("front").map { f in Front(window: f.str("window"), ref: f.str("ref"), name: f.str("name"), pack: f["pack"]?.text, link: f["link"]?.text ?? "none", mode: f["mode"]?.text, root: f["root"]?.text) } }
    func input(exact: Bool) -> Input { if exact { out.append(["exact": true]) }; return try! state.need("input") }
    func held() -> [String] { state.names("held") }
    func audio() -> Heard { let a = state["audio"]!; return Heard(report: try! a.need("report"), node: a["node"]?.text, nodes: Set(a.names("nodes"))) }
    func apps() -> [Seen] { state.objects("apps").map { Seen(ref: $0.str("ref"), name: $0.str("name"), pack: $0["pack"]?.text, running: $0["running"]?.bool == true, icon: $0["icon"]?.bool == true, link: $0["link"]?.text) } }
    func icon(_ app: String) -> String? { apps().contains { $0.ref == app && $0.icon } ? "aWNvbg==" : nil }
    func metrics() -> Metrics? { try! state.may("metrics") }
    func shot(_ pack: String, _ item: String, _ done: @escaping (String?) -> Void) { out.append(["shot": .object(["pack": pack, "ref": item])]); pictures.append(done) }
    func execute(_ how: Way, _ a: ToHost.Action, _ done: @escaping (Done) -> Void) {
        spied?(how, a)
        out.append(["run": .object(["via": how.via, "chord": how.chord?.text, "action": a.name, "args": a.args])])
        let fault = state["fault"]?.text
        if fault == nil, how == .link, state.flag("slow") { waiting.append(done) } else { done(fault.map { Done("failed", code: $0) } ?? Done(how.chord != nil ? "sent" : "done")) }
    }
    func ask(_ what: Ask?) {
        let v: Json = switch what {
        case let .confirm(tablet, key): .object(["kind": "confirm", "tablet": tablet, "key": key])
        case let .record(app, label): .whole(["kind": "record", "app": app, "label": label])
        case let .compare(tablet, code): .object(["kind": "compare", "tablet": tablet, "code": code])
        case nil: .null
        }
        out.append(["ask": v])
    }
}

/// 기록 하나를 되풀이한다. 한 걸음은 입력 하나와 그 출력이다.
final class Stand {
    let stage: Stage, host: Host, screen: HostScreen, whole: Json
    var sessions: [Int: Host.Session] = [:]
    var saved: HostSaved { host.saved }
    private var logged: [String: Json] = [:]

    private final class Line: Socket {
        let stage: Stage, id: Int
        init(_ stage: Stage, _ id: Int) { self.stage = stage; self.id = id }
        func send(_ text: String) { stage.out.append(["to": .int(Int64(id)), "m": try! Json.parse(text)]) }
        func close() { stage.out.append(["close": .int(Int64(id))]) }
    }

    init(_ head: Json, saved: HostSaved? = nil) throws {
        let stage = Stage(try head.need("card"), head["state"]!, head.long("at")); self.stage = stage
        host = Host(stage, spki: head.str("spki"), saved: try saved ?? head.need("saved")) { stage.out.append(["save": $0.json]) }
        screen = HostScreen(host, stage); whole = .map(screen.whole()); _ = screen.patch()
    }

    /// 기록 구획은 길다. 새로 생기거나 고친 줄만 적는다.
    func ui() -> Json {
        guard var p = screen.patch() else { return .null }
        if let rows = p["log"]?.list { p["log"] = .list(rows.filter { row in let id = row.str("id"); defer { logged[id] = row }; return logged[id] != row }) }
        return .map(p)
    }

    func step(_ at: Int64, _ s: Json) throws {
        stage.at = at; stage.out = []
        switch s.str("do") {
        case "set": for (k, v) in s["state"]!.map! { stage.state = stage.state.with(k, v) }
        case "changed": host.changed(replugged: Set(s.names("replugged")))
        case "apps": host.appsChanged()
        case "observed": host.observed(try s.need("jobs"), try s.need("nodes"))
        case "live": host.live(try s.need("m"))
        // 너무 큰 그림은 크기만 적는다.
        case "picture": if !stage.pictures.isEmpty { stage.pictures.removeFirst()(s["size"]?.int.map { String(repeating: "x", count: Int($0)) } ?? s["jpg"]?.text) }
        case "usage": host.usage(try s.need("agents"))
        case "connect": sessions[s.num("id")] = host.connect(Line(stage, s.num("id")))
        case "text": sessions[s.num("id")]!.text(s.str("text"))
        case "closed": sessions[s.num("id")]!.closed()
        case "intent": try expect(screen.intent(s["m"]!), s["m"]!.line)
        case "tapped": host.tapped(s["place"]?.text)
        case "activity": host.activity()
        case "captured": host.captured(s.str("chord"))
        case "done": stage.waiting.removeFirst()(Done(s.str("state"), code: s["code"]?.text))
        case "keys": host.learnKeys(Dictionary(uniqueKeysWithValues: s["changed"]!.map!.map { ($0.key, $0.value.text) }))
        case "tick": host.tick()
        case "shutdown": host.shutdown(s.str("code"))
        case let other: throw Failed("모르는 걸음 \(other)")
        }
    }
}
