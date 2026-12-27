import DeckCore
import Foundation

/// 시험이 바란 것과 다르다.
struct Failed: Error, CustomStringConvertible { let description: String; init(_ s: String) { description = s } }

/// 시험을 차례로 돌리고 끝에 몇 건이 실패했는지 알린다. Xcode 없이 명령 줄 도구만으로 돌게 XCTest를 쓰지 않는다.
enum Trials {
    nonisolated(unsafe) private static var failed = 0, seen = 0
    /// 이름의 일부. 여럿이면 하나라도 맞는 것을 돌린다. 2/4처럼 적으면 넷으로 나눈 것의 둘째를, 0/4처럼 적으면 시간을 재는 것만, 5/4처럼 넘겨 적으면 무거운 것만 돌린다.
    private static let filter = Array(CommandLine.arguments.dropFirst())
    private static func wanted(_ name: String, _ alone: Bool, _ heavy: Bool) -> Bool {
        if filter.isEmpty { return true }; if !alone && !heavy { seen += 1 }
        return filter.contains { f in
            let w = f.split(separator: "/").compactMap { Int($0) }; if w.count != 2 { return name.contains(f) }
            return alone ? w[0] == 0 : heavy ? w[0] > w[1] : (1...w[1]).contains(w[0]) && seen % w[1] == w[0] % w[1]
        }
    }

    /// alone은 시간을 재므로 다른 시험과 나란히 돌리지 않는 것, heavy는 프로세서를 모두 쓰는 것
    static func run(_ name: String, alone: Bool = false, heavy: Bool = false, _ body: () throws -> String?) {
        if !wanted(name, alone, heavy) { return }
        let at = Date()
        do { let note = try body(); print("통과 \(name) (\(Int(Date().timeIntervalSince(at) * 1000)) ms)\(note.map { " · " + $0 } ?? "")") } catch { failed += 1; print("실패 \(name): \(error)") }
        fflush(stdout)
    }
    static func finish() -> Never { print(failed == 0 ? "모두 통과" : "실패 \(failed)건"); exit(failed == 0 ? 0 : 1) }

    /// 여럿을 나란히 돌린다. 실패는 앞의 몇 개만 보인다.
    static func each<T>(_ all: [T], _ name: (T) -> String, _ one: @escaping (T) throws -> Void) throws {
        nonisolated(unsafe) var failures: [String] = []; let lock = NSLock()
        nonisolated(unsafe) let work = all, one = one, name = name
        DispatchQueue.concurrentPerform(iterations: work.count) { i in
            do { try one(work[i]) } catch { let s = "\(name(work[i])): \(error)"; lock.lock(); failures.append(s); lock.unlock() }
        }
        if !failures.isEmpty { throw Failed("\(work.count)건 가운데 \(failures.count)건 실패\n" + failures.sorted().prefix(8).joined(separator: "\n")) }
    }
}
/// 나란히 도는 시험이 함께 세는 수
final class Tally: @unchecked Sendable {
    private let lock = NSLock(); private var counts: [String: Int] = [:]
    func add(_ what: String, _ n: Int = 1) { lock.lock(); counts[what, default: 0] += n; lock.unlock() }
    subscript(what: String) -> Int { lock.lock(); defer { lock.unlock() }; return counts[what] ?? 0 }
}

func expect(_ ok: Bool, _ what: @autoclosure () -> String) throws { if !ok { throw Failed(what()) } }
func equal<T: Equatable>(_ want: T, _ got: T, _ at: @autoclosure () -> String) throws { if want != got { throw Failed("\(at()): \(want)이어야 하는데 \(got)") } }

/// 처음으로 다른 자리. 같으면 nil. 객체의 순서와 수의 표기는 보지 않는다.
func differs(_ want: Json, _ got: Json, _ at: String = "") -> String? {
    switch (want, got) {
    case let (.map(a), .map(b)):
        for (k, v) in a { guard let w = b[k] else { return "\(at).\(k) 없음" }; if let d = differs(v, w, "\(at).\(k)") { return d } }
        return b.keys.first { a[$0] == nil }.map { "\(at).\($0) 더 있음" }
    case let (.list(a), .list(b)):
        for i in 0..<min(a.count, b.count) { if let d = differs(a[i], b[i], "\(at)[\(i)]") { return d } }
        return a.count == b.count ? nil : "\(at) 개수 \(a.count)개여야 하는데 \(b.count)개. 남는 것 \((a.count > b.count ? a[b.count] : b[a.count]).line.prefix(400))"
    case let (.text(a), .text(b)): return a.utf8.elementsEqual(b.utf8) ? nil : "\(at) \(want.line.prefix(400)) ≠ \(got.line.prefix(400))"
    case let (.int(a), .real(b)): return Double(a) == b ? nil : "\(at) \(a) ≠ \(b)"
    case let (.real(a), .int(b)): return a == Double(b) ? nil : "\(at) \(a) ≠ \(b)"
    default: return want == got ? nil : "\(at) \(want.line.prefix(400)) ≠ \(got.line.prefix(400))"
    }
}
func same(_ want: Json?, _ got: Json?, _ at: @autoclosure () -> String) throws { if let d = differs(want ?? .null, got ?? .null) { throw Failed("\(at()): \(d)") } }

// ── 벡터에서 읽을 때만 필요한 것 ──

func vectors(_ name: String) -> Json { Contract.read("vectors/\(name).json") }
extension Json {
    /// 시험 자료에서 꺼낸다. 없으면 자료가 잘못된 것이므로 멈춘다.
    func str(_ k: String) -> String { self[k]!.text! }
    func long(_ k: String) -> Int64 { self[k]!.int! }
    func num(_ k: String) -> Int { Int(long(k)) }
    func flag(_ k: String) -> Bool { self[k]!.bool! }
    func names(_ k: String) -> [String] { (self[k]?.list ?? []).map { $0.text! } }
    func objects(_ k: String) -> [Json] { self[k]?.list ?? [] }
    func has(_ k: String) -> Bool { self[k] != nil }
    /// null이면 nil
    func value(_ k: String) -> Json? { self[k].flatMap { $0 == .null ? nil : $0 } }
    func with(_ k: String, _ v: Json) -> Json { .map(map!.with(k, v)) }
}
extension HostCard: Parsable { package init(json j: Json) throws { self.init(id: try j.need("id"), name: try j.need("name"), os: try j.need("os"), form: try j.need("form"), version: try j.need("version")) } }
extension Input: Parsable { package init(json j: Json) throws { self.init(text: try j.need("text"), ime: try j.need("ime"), lock: try j.may("lock")) } }
extension Focus.App: Parsable { package init(json j: Json) throws { self.init(ref: try j.need("ref"), name: try j.need("name", or: "앱"), pack: try j.may("pack"), state: try j.need("state")) } }
extension Focus: Parsable { package init(json j: Json) throws { self.init(epoch: try j.need("epoch"), window: try j.need("window"), app: try j.may("app"), link: try j.need("link"), mode: try j.may("mode"), modeEpoch: try j.need("modeEpoch"), map: try j.need("map")) } }
extension AudioReport.Endpoint: Parsable {
    package init(json j: Json) throws { self.init(ref: try j.need("ref"), gen: try j.need("gen"), name: try j.need("name", or: "스피커"), kind: try j.need("kind", or: "speaker"), shared: try j.need("shared", or: true), volume: try j.may("volume"), muted: try j.may("muted"), canVolume: try j.need("canVolume"), canMute: try j.need("canMute")) }
}
extension AudioReport.Choice: Parsable { package init(json j: Json) throws { self.init(ref: try j.need("ref"), name: try j.need("name"), kind: try j.need("kind")) } }
extension AudioReport.Microphone: Parsable { package init(json j: Json) throws { self.init(ref: try j.need("ref"), gen: try j.need("gen"), name: try j.need("name", or: "마이크"), live: try j.may("live"), canMute: try j.need("canMute")) } }
extension AudioReport: Parsable { package init(json j: Json) throws { self.init(output: try j.may("output"), speaker: try j.need("speaker"), choices: try j.need("choices"), switchable: try j.need("switchable"), mic: try j.may("mic")) } }
extension Metrics: Parsable { package init(json j: Json) throws { self.init(cpu: try j.may("cpu"), gpu: try j.may("gpu"), ram: try j.may("ram"), vram: try j.may("vram"), temp: try j.may("temp"), disk: try j.may("disk")) } }
extension Job: Parsable { package init(json j: Json) throws { self.init(id: try j.need("id"), app: try j.need("app"), kind: try j.need("kind"), state: try j.need("state"), done: try j.may("done"), total: try j.may("total"), unit: try j.need("unit"), elapsedMs: try j.may("elapsedMs"), ageMs: try j.need("ageMs")) } }
extension Node: Parsable { package init(json j: Json) throws { self.init(id: try j.need("id"), name: try j.need("name"), state: try j.need("state"), storage: try j.may("storage"), detail: try j.may("detail"), ageMs: try j.may("ageMs")) } }
extension Live.Item: Parsable { package init(json j: Json) throws { self.init(try j.may("on"), try j.may("code")) } }
extension Live.Choice: Parsable { package init(json j: Json) throws { self.init(ref: try j.need("ref"), name: try j.need("name")) } }
extension Live: Parsable { package init(json j: Json) throws { self.init(pack: try j.need("pack", or: "obs"), link: try j.need("link"), code: try j.may("code"), items: try j.need("items"), list: try j.need("list"), now: try j.may("now"), next: try j.may("next")) } }
extension Agent.Limit: Parsable { package init(json j: Json) throws { self.init(minutes: try j.need("minutes"), model: try j.may("model"), used: try j.need("used"), leftMs: try j.may("leftMs")) } }
extension Agent: Parsable { package init(json j: Json) throws { self.init(id: try j.need("id"), ageMs: try j.may("ageMs"), limits: try j.need("limits")) } }
extension Usb { var whole: Json { .whole(["cal": cal, "gen": gen, "hub": hub, "keyboard": keyboard]) } }
extension Way {
    var via: String { switch self { case .keys: "keys"; case .link: "link"; case .host: "host"; case .audio: "audio" } }
    var chord: Chord? { if case .keys(let c) = self { c } else { nil } }
}

/// 같은 씨앗이면 같은 수가 나온다.
final class Dice {
    private var s: UInt64
    init(_ seed: Int) { s = UInt64(bitPattern: Int64(seed)) &* 0x9E37_79B9_7F4A_7C15 }
    func next(_ n: Int) -> Int {
        s &+= 0x9E37_79B9_7F4A_7C15; var z = s
        z = (z ^ z >> 30) &* 0xBF58_476D_1CE4_E5B9; z = (z ^ z >> 27) &* 0x94D0_49BB_1331_11EB
        return Int((z ^ z >> 31) % UInt64(n))
    }
    func pick<T>(_ of: [T]) -> T { of[next(of.count)] }
    /// 돌릴 씨앗. SEED=7이나 SEED=1..400으로 고른다.
    static func seeds(_ usual: ClosedRange<Int>) -> [Int] {
        guard let asked = ProcessInfo.processInfo.environment["SEED"] else { return Array(usual) }
        let ends = asked.components(separatedBy: "..").compactMap(Int.init); return ends.isEmpty ? Array(usual) : Array(ends[0]...max(ends[0], ends.last!))
    }
}
