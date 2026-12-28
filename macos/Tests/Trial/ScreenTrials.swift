import DeckCore
import Foundation

/// 컴퓨터 창이 열려 있어도 판단하는 큐가 밀리지 않는지 본다. 창에 보낼 것을 만드는 일은 키를 판단하는 큐가 한다.
enum ScreenTrials {
    /// 앱과 단축키를 가득 채운 컴퓨터
    private final class Crowd: Machine {
        let count: Int; var at: Int64 = 0, language = "ko", away = -1, title = "작업실 Mac", edition = "", pictures: [String: String] = [:]
        init(_ count: Int, _ icon: Int) { self.count = count; for i in 0..<count { pictures[Crowd.ref(i)] = String(repeating: Character(UnicodeScalar(UInt8(65 + i % 26))), count: icon) } }
        static func ref(_ i: Int) -> String { "macos:app\(String(1000 + i).dropFirst())" }
        var card: HostCard { HostCard(id: "h-1", name: title, os: "macos", form: "laptop", version: "1.0.0") }
        func now() -> Int64 { at }; func wall() -> Int64 { 1_766_600_000_000 + at }; func lang() -> String { language }; func network() -> String { "ready" }; func random() -> String { UUID().uuidString }
        func addresses() -> [String] { ["127.0.0.1:47611"] }; func features() -> [String] { [] }; func devices() -> [UsbNode] { [] }; func screen() -> String { "ready" }; func front() -> Front? { nil }
        func input(exact: Bool) -> Input { Input(text: false, ime: false, lock: nil) }; func held() -> [String] { [] }
        func audio() -> Heard { Heard(report: AudioReport(output: nil, speaker: "none", choices: [], switchable: false, mic: nil), node: nil, nodes: []) }
        func apps() -> [Seen] { (0..<count).filter { $0 != away }.map { Seen(ref: Crowd.ref($0), name: "프로그램 \($0)\(edition)", pack: $0 == 0 ? "blender" : nil, running: $0 % 3 == 0, icon: pictures[Crowd.ref($0)] != nil, link: nil) } }
        func icon(_ app: String) -> String? { pictures[app] }; func metrics() -> Metrics? { nil }; func shot(_ pack: String, _ item: String, _ done: @escaping (String?) -> Void) { done(nil) }
        func execute(_ how: Way, _ a: ToHost.Action, _ done: @escaping (Done) -> Void) { done(Done("sent")) }
        func ask(_ what: Ask?) {}
    }
    private static func full(_ apps: Int, _ icon: Int) -> (Crowd, DeckCore.Host, HostScreen) {
        let mac = Crowd(apps, icon); var saved = HostSaved(); saved.tablets = [PairedTablet(id: "tablet-1", name: "갤럭시 탭", key: "k", role: "control", paired: 5, seen: 6)]
        for i in 0..<apps { saved.apps[Crowd.ref(i)] = i % 9 == 8 ? "excluded" : "active"; saved.names[Crowd.ref(i)] = "프로그램 \(i)" }
        func letter(_ i: Int) -> String { String(UnicodeScalar(UInt8(65 + i % 26))) }
        for i in 0..<120 { saved.user["user.\(String(100_000_000 + i).dropFirst())"] = UserKey(chord: "Cmd+Opt+" + letter(i), label: "단축키 \(i)", ref: i % 4 == 0 ? nil : Crowd.ref(i % apps)) }
        for i in 0..<80 { saved.proposals["user.p\(String(10_000_000 + i).dropFirst())"] = UserKey(chord: "Shift+Cmd+" + letter(i), label: "가져온 \(i)", ref: i % 5 == 0 ? nil : Crowd.ref(i % apps)) }
        let host = DeckCore.Host(mac, spki: "spki", saved: saved) { _ in }; for i in 0..<80 { mac.at += 5000; host.pause(i % 2 == 0) }
        return (mac, host, HostScreen(host, mac))
    }

    static func quick() throws -> String {
        try [(12, 12_000), (200, 45_000)].map { apps, icon in
            let (mac, host, screen) = full(apps, icon); defer { withExtendedLifetime((mac, host)) {} }
            try expect(screen.patch() != nil, "처음에는 모두 보낸다"); mac.pictures[Crowd.ref(3)] = "새 그림"; host.setApp(Crowd.ref(1), "blocked"); host.forget("user.00000001"); try expect(screen.patch()?["apps"] != nil, "바뀐 것을 보낸다"); try expect(screen.patch() == nil, "바뀐 것이 없다")
            let took = try (0..<200).map { _ in let from = DispatchTime.now(); try expect(screen.patch() == nil, "바뀐 것이 없다"); return Double(DispatchTime.now().uptimeNanoseconds - from.uptimeNanoseconds) / 1e6 }.sorted()
            try expect(took[100] < 0.5, "바뀐 것이 없는데 목록을 다시 만들었다 \(took[100]) ms")
            return String(format: "앱 %d개 p50 %.3f p95 %.3f 최대 %.3f ms", apps, took[100], took[190], took[199])
        }.joined(separator: ", ")
    }

    /// 창이 닫힌 사이에 바뀌었다가 다시 연 뒤에 처음으로 돌아온 것도 보낸다.
    static func agentReadings() throws -> String? {
        let (mac, host, screen) = full(4, 12)
        try expect(screen.whole()["agents"]?.list?.isEmpty == true, "공유 전")
        host.usage([Agent(id: "claude", ageMs: 200, limits: [.init(minutes: 300, model: nil, used: 36, leftMs: 5000)])])
        try expect(screen.patch(all: false) == nil, "트레이로 가지 않는다")
        mac.at += 1250
        let agent = screen.patch()?["agents"]?.list?.first
        try expect(agent?["ageMs"]?.int == 1450 && agent?["limits"]?.list?.first?["leftMs"]?.int == 3750, "처음 수신할 때까지 걸린 시간")
        mac.at += 4000
        try expect(screen.patch() == nil, "시간이 흐른 것만으로 다시 보내지 않는다")
        let after = screen.whole()["agents"]?.list?.first
        try expect(after?["limits"]?.list?.first?["used"]?.int == 0, "다시 연 창의 한도 초기화")
        host.usage([])
        try expect(screen.patch()?["agents"]?.list?.isEmpty == true, "공유 해제")
        return nil
    }

    static func since() throws -> String? {
        let (mac, host, screen) = full(24, 40); defer { withExtendedLifetime((mac, host)) {} }; let first = screen.whole(), app = Crowd.ref(1); try expect(screen.patch() == nil, "방금 다 보냈다")
        host.setApp(app, "blocked"); host.role("tablet-1", "observe"); let second = screen.whole(); try expect(first["apps"] != second["apps"], "바뀐 것이 담긴다"); try expect(screen.patch() == nil, "다시 다 보냈다")
        host.setApp(app, "active"); host.role("tablet-1", "control"); guard let back = screen.patch() else { throw Failed("처음으로 돌아온 것을 보내지 않는다") }
        try expect(back["apps"] == first["apps"] && back["tablets"] == first["tablets"], "돌아온 것과 처음이 같다"); try expect(screen.patch() == nil, "한 번만 보낸다"); return nil
    }

    /// 다시 만들지 않는 만큼, 달라진 것을 놓치지 않아야 한다. 무엇을 어떤 차례로 바꾸든 조금씩 받은 창과 새로 연 창이 같아야 한다.
    static func exact() throws -> String? {
        try Trials.each(Array(1...16), { "씨앗 \($0)" }) { seed in
            let r = Dice(seed), (mac, host, screen) = full(24, 40); var view = screen.whole(), quiet = 0; try expect(screen.patch() == nil, "방금 다 보냈다")
            func some(_ ids: [String]) -> String? { ids.isEmpty ? nil : ids[r.next(ids.count)] }
            for i in 0..<120 {
                mac.at += Int64(r.next(400)); let app = Crowd.ref(mac.away >= 0 && r.next(3) == 0 ? mac.away : r.next(26)), what = r.next(15)
                switch what {
                case 0: mac.pictures[app] = String(repeating: Character(UnicodeScalar(UInt8(97 + r.next(26)))), count: 40)                  // 그림만 새것이다. 앱 목록은 그대로다.
                case 1: mac.pictures[app] = nil; host.appsChanged()
                case 2: mac.away = r.next(25) - 1; host.appsChanged()
                case 3: host.setApp(app, ["active", "excluded", "blocked"][r.next(3)])
                case 4: if let id = some(host.saved.user.keys) { host.forget(id) }
                case 5: if let id = some(host.saved.proposals.keys) { host.approve(id, r.next(2) == 0) }
                case 6: mac.language = mac.language == "ko" ? "en" : "ko"
                case 7: host.pause(r.next(2) == 0)
                case 8: if r.next(2) == 0 { _ = host.openPairing() } else { host.closePairing() }
                case 9: host.role("tablet-1", r.next(2) == 0 ? "observe" : "control")
                case 10: mac.title = r.next(2) == 0 ? "작업실 Mac" : "거실 Mac"
                case 11: host.changed(replugged: []); host.tick()
                case 12: mac.edition = r.next(2) == 0 ? "" : " 2027"; host.appsChanged()
                case 13: _ = host.openPairing(); mac.at += Limits.pair + 1; host.tick()                                                     // 까닭이 있는 기록이 남는다.
                default: break
                }
                // 창을 새로 열면 전체를 받는다. 닫힌 사이에 바뀐 것도 그때 함께 온다.
                if r.next(6) == 0 { view = screen.whole() }
                let all = r.next(4) != 0; if let patch = screen.patch(all: all) { for (k, v) in patch { view[k] = v } } else { quiet += 1 }
                if !all { continue }
                func still(_ k: String, _ v: Json?) -> Json { guard k == "pairing", var m = v?.map else { return v ?? .null }; m["expiresInMs"] = nil; return .map(m) }
                for (k, v) in HostScreen(host, mac).whole() { if let d = differs(still(k, v), still(k, view[k]), k) { throw Failed("\(i)번째(\(what)) \(d)") } }
            }
            try expect(quiet > 5, "바뀐 것이 없을 때는 보내지 않는다")
        }
        return nil
    }
}
