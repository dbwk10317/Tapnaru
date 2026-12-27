import AppKit
import ApplicationServices
import DeckCore
import DeckHost
import Foundation
import IOKit.hidsystem
import Network
import dnssd

/// Deck --check. 이 맥에서 되는 일과 안 되는 일을 적는다. 설정을 바꾸지 않고 키도 보내지 않는다.
/// 고칠 때 도움이 되는 것만 적는다. 앱과 장치의 이름, 주소, 일련번호, 창의 제목은 적지 않는다.
enum Check {
    /// 기다리는 시간(ms)
    private static let patience = 4000
    private static var bad = 0

    /// ok가 nil이면 좋고 나쁨이 없는 사실이다.
    private static func say(_ ok: Bool?, _ what: String, _ more: String = "") {
        if ok == false { bad += 1 }
        print((ok == nil ? "  " : ok! ? "✓ " : "✗ ") + what + (more.isEmpty ? "" : ": " + more)); fflush(stdout)
    }
    private static func timed<T>(_ work: () -> T) -> (T, Int64) { let from = Uptime.now(), got = work(); return (got, Uptime.now() - from) }
    /// 화면 스레드의 줄도 돌리면서 기다린다.
    private static func wait(for ms: Int = patience, _ ok: () -> Bool) -> Bool {
        let until = Uptime.now() + Int64(ms)
        while !ok() { if Uptime.now() >= until { return false }; RunLoop.main.run(until: Date(timeIntervalSinceNow: 0.02)) }
        return true
    }
    /// 여러 스레드가 적고 읽는 값
    private final class Box<T> { private let lock = NSLock(); private var v: T?; var now: T? { get { lock.lock(); defer { lock.unlock() }; return v } set { lock.lock(); v = newValue; lock.unlock() } } }

    /// 모두 되면 0. 허용하지 않은 것은 되고 안 되고로 세지 않는다.
    static func run(_ launch: Launch) -> Int32 {
        _ = NSApplication.shared
        files(launch)
        let temp = FileManager.default.temporaryDirectory.appendingPathComponent("deck-check-" + Chance.text(8))
        do { try FileManager.default.createDirectory(at: temp, withIntermediateDirectories: true, attributes: Disk.mine(0o700)); try network(temp) } catch { say(false, "신원과 네트워크", "\(error)") }
        try? FileManager.default.removeItem(at: temp)
        granted(); computer(); print(bad == 0 ? "모두 됩니다." : "안 되는 것이 \(bad)가지 있습니다."); return bad == 0 ? 0 : 1
    }

    // ── 묶음과 켜지는 방식 ──

    private static func files(_ launch: Launch) {
        let v = ProcessInfo.processInfo.operatingSystemVersion
#if arch(arm64)
        let chip = "Apple 칩"
#else
        let chip = "Intel"
#endif
        say(v.majorVersion >= 14, "macOS", "\(v.majorVersion).\(v.minorVersion).\(v.patchVersion), \(chip), \(App.name) \(App.version)")
        let packed = Bundle.main.bundlePath.hasSuffix(".app")
        say(packed ? Bundle.main.bundleIdentifier == App.id : nil, "앱 묶음", packed ? "" : "묶지 않은 실행 파일입니다. 로그인할 때 켜기와 메뉴 막대의 그림은 묶은 앱에서만 됩니다")
        say(FileManager.default.fileExists(atPath: Relay.files.appendingPathComponent("index.html").path), "창의 화면 파일")
        say(Packs.all.values.count > 0 && !App.module("blender").isEmpty && FileManager.default.fileExists(atPath: App.addons.appendingPathComponent("resolve/watch.lua").path), "계약과 연동 파일", "배열 \(Packs.all.values.count)개")
        if packed { say(["MenuIdle", "MenuControl", "MenuPaused"].allSatisfy { Bundle.main.image(forResource: $0) != nil }, "메뉴 막대의 그림") }
        say(nil, "로그인할 때 켜기", launch.autostart ? "켜짐" : "꺼짐")
    }

    // ── 신원과 네트워크 ──

    private static func network(_ temp: URL) throws {
        let (made, spent) = timed { Result { try Identity(temp) } }, me = try made.get()
        say(me.spki == (try Identity(temp)).spki, "신원", "새로 만들기 \(spent) ms, 다시 읽어도 같은 신원")
        // 이 컴퓨터 안에서 태블릿과 같은 방법으로 문을 열고 이어 본다.
        let loop = Loop("점검"), way = Way(me.tls), p = way.secret, port = Box<Int>(), echo = Box<[UInt8]>(), from = Box<String>(), server = Box<Cable>()
        p.requiredLocalEndpoint = .hostPort(host: .ipv4(.loopback), port: .any)
        let shut = loop.queue.sync { Way.open(loop, p, nil, { c in server.now = c; c.read { from.now = c.here; c.write($0 ?? []) { _ in } } }) { port.now = $0 ?? -1 } }
        guard wait({ port.now != nil }), let at = port.now, at > 0 else { return say(false, "TLS로 듣기") }
        let begun = Uptime.now(), word = Array("deck".utf8), wire = loop.queue.sync { () -> Cable in let w = Wire.dial(loop, "127.0.0.1", at, true); w.write(word) { _ in }; w.read { echo.now = $0 ?? [] }; return w }
        _ = wait { echo.now != nil }; say(echo.now == word && from.now == "127.0.0.1", "TLS로 듣고 잇기", "\(Uptime.now() - begun) ms")
        loop.queue.sync { wire.cut(); server.now?.cut(); shut() }
        // 진짜와 다른 종류의 이름을 잠깐 알렸다가 거둔다. 태블릿은 이것을 보지 않는다.
        let heard = Box<Int>(), herald = loop.queue.sync { Herald("deck-check-" + Chance.text(6), "_deckcheck._tcp", at, [], loop.queue) { heard.now = Int($0) } }
        _ = wait { heard.now != nil }; loop.queue.sync { herald.end() }
        let policy = -65570                                                                      // kDNSServiceErr_PolicyDenied
        say(heard.now == 0, "같은 네트워크에 이름 알리기", heard.now == policy ? "로컬 네트워크가 허용되지 않았습니다" : heard.now.map { $0 == 0 ? "" : "오류 \($0)" } ?? "답이 없습니다")
        let lan = Box<[Lan.Card]>(), cards = Cards(); cards.begin { lan.now = $0 }; _ = wait { lan.now != nil }
        let all = lan.now ?? []; say(all.contains { $0.real && !$0.at.isEmpty }, "네트워크 장치", "주소가 있는 것 \(all.filter { !$0.at.isEmpty }.count), 그 가운데 진짜 장치 \(all.filter { $0.real && !$0.at.isEmpty }.count), 밖으로 나가는 길 \(all.filter(\.way).count)")
        cards.end(); loop.stop()
    }

    // ── 허용 ──

    private static func granted() {
        func word(_ on: Bool) -> String { on ? "허용됨" : "허용되지 않음" }
        let all = switch Trust.now { case .all: word(true); case .some: "고른 앱만 허용됨"; case .none: word(false) }
        say(nil, "다른 앱에 키 넣기", all + (Trust.picks ? ", 앱을 골라 허용할 수 있는 맥" : "")); say(nil, "입력 모니터링", word(IOHIDCheckAccess(kIOHIDRequestTypeListenEvent) == kIOHIDAccessTypeGranted))
    }

    // ── 이 컴퓨터 ──

    private static func computer() {
        let sound = Box<Sounds.Fact>(), station = Station(Cards())
        station.begin(MacEars(stirred: {}, plugged: {}, heard: { sound.now = $0 }, changed: {}, sleep: {}, wake: {}, key: { _, _, _ in })); _ = station.load()
        defer { station.end() }
        let places = station.places(), all = Keys.characters.map(\.code), can = all.filter { places.at($0, command: true) != nil }
        say([0, 8, 9, 6].allSatisfy(can.contains), "자판", "Cmd와 함께 누를 수 있는 글자 \(can.count)/\(all.count), 자리가 다른 글자 \(can.filter { places.at($0, command: true) != $0 }.count), 지금 \(station.ime() ? "조합하는 입력기" : "조합하지 않는 자판")")   // A, C, V, Z
        if station.granted() != .none {
            // 여러 번 물어 앱이 답하는 데 걸리는 시간을 본다.
            let looks = (0..<10).map { _ in timed { station.scene() } }, s = looks.last!.0, spent = looks.map(\.1).sorted()
            if s.barred { say(nil, "앞에 있는 창", "허용하지 않은 앱이라 묻지 않음") } else { say(!s.busy, "앞에 있는 창", (s.pane.map { "\($0.role)/\($0.subrole)\($0.modal ? ", 대화상자" : ""), 자리를 \($0.box == nil ? "모름" : "앎")" } ?? "창이 없음") + ", 글자 칸 \(s.field), 답 \(spent[5]) ms(가장 늦은 것 \(spent[9]) ms)") }
        }
        let (ids, spent) = timed { station.usb() }, ports = ids.compactMap(station.usb)
        say(!ports.isEmpty, "USB 장치", "\(ports.count)개, 허브 \(ports.filter { $0.kind == 9 }.count), 기능을 읽은 것 \(ports.filter { !$0.parts.isEmpty }.count), 목록 \(spent) ms")
        _ = wait { sound.now != nil }
        func level(_ l: Sounds.Level) -> String { "음량 \(l.volume == nil ? "모름" : l.canVolume ? "바꿀 수 있음" : "읽기만"), 음소거 \(l.canMute ? "바꿀 수 있음" : "안 됨")" }
        say(sound.now != nil, "소리", sound.now.map { f in "출력 \(f.outputs.count)개, 지금 출력 \(level(f.sound)), 마이크 \(f.mic == nil ? "없음" : level(f.voice))" } ?? "")
        _ = wait(for: 1600) { station.load().cpu != nil }; let m = station.load()
        say(m.cpu != nil && m.ram != nil && m.disk != nil, "부하", "CPU \(m.cpu.map { "\($0)%" } ?? "모름"), 그래픽 \(m.gpu.map { "\($0)%" } ?? "모름"), 메모리 \(m.ram.map { "\($0[0])/\($0[1]) GB" } ?? "모름"), 디스크 \(m.disk.map { "\($0)%" } ?? "모름")")
        let screens = station.screens(), now = station.session()
        say(!screens.isEmpty, "화면", "\(screens.count)개, \(now.locked ? "잠김" : "열림"), \(station.laptop ? "배터리 있음" : "배터리 없음")")
        keys(station.shortcuts()); apps()
    }
    /// 시스템 단축키의 번호와 상태. 번호가 맞는지 확인할 때 쓴다.
    private static func keys(_ table: [String: Any]?) {
        func state(_ k: SystemKey) -> String { "\(k) \(k.rawValue)" + (table?["\(k.rawValue)"] == nil ? "(목록에 없음)" : "") + (k.strokes(table) == nil ? " 꺼짐" : "") }
        say(table != nil, "시스템 단축키", SystemKey.allCases.map(state).joined(separator: ", "))
    }
    private static func apps() {
        let (found, spent) = timed { Places.source.shelf() }, known = Set(found.compactMap { Packs.ofProgram($0.id)?.id })
        say(!found.isEmpty, "앱 목록", "\(found.count)개, \(spent) ms, 배열이 있는 앱 \(known.isEmpty ? "없음" : known.sorted().joined(separator: " "))")
        let quota = Places.orca(); say(nil, "에이전트 사용량(Orca)", quota == nil ? "없음" : quota!.open ? "켜짐" : "꺼짐")
    }
}
