import DeckCore
import DeckHost
import Foundation

/// 다른 프로그램 노릇. 이 시험 프로그램을 다른 이름으로 복사해 두고 부르면, 시험 대신 곁에 둔 글(이름.txt)대로 하고 끝난다.
enum Fake {
    static func act() {
        let me = URL(fileURLWithPath: CommandLine.arguments[0]), given = Array(CommandLine.arguments.dropFirst())
        guard me.deletingPathExtension().lastPathComponent != "Trial", let say = try? String(contentsOf: beside(me, "txt"), encoding: .utf8) else { return }
        let to = FileHandle.standardOutput
        // 받은 말을 남긴다. 무엇을 부탁받았는지 시험이 보고, 몇 번째로 켜졌는지도 이것으로 안다.
        guard let turn = (1...999).first(where: { (try? Data(given.joined(separator: " ").utf8).write(to: beside(me, "\($0).run"), options: .withoutOverwriting)) != nil }) else { exit(9) }
        switch say {
        case "멈춤": Thread.sleep(forTimeInterval: 60)
        case "듣고 말하기": repeating(me, turn, to)
        case "버티며 말하기": signal(SIGTERM, SIG_IGN); repeating(me, turn, to)                // Windows에서는 끝내면 곧바로 끝난다.
        case _ where say.hasPrefix("Blender\n"): exit(blender(me, given, say.components(separatedBy: "\n")))
        case "끝없음": let b = Data(repeating: 32, count: 65_536); while (try? to.write(contentsOf: b)) != nil {}
        default: try? to.write(contentsOf: Data(say.utf8))
        }
        exit(say == "실패" ? 3 : 0)
    }
    /// 도구 곁에 두는 파일. 이름은 도구와 같다.
    private static func beside(_ tool: URL, _ kind: String) -> URL { tool.deletingPathExtension().appendingPathExtension(kind) }

    /// 시험이 곁에 두는 줄을 차례로 말한다. 말한 것은 지운다. 조용히 하라고 할 때까지는 살아 있다는 신호도 보낸다.
    private static func repeating(_ me: URL, _ turn: Int, _ to: FileHandle) {
        let end = Date().addingTimeInterval(60); var next = 1, beat: Date? = Date()
        while Date() < end, FileManager.default.fileExists(atPath: beside(me, "txt").path) {
            if let b = beat, Date() >= b { beat = b.addingTimeInterval(0.1); guard (try? to.write(contentsOf: Data("beat\n".utf8))) != nil else { return } }
            let at = beside(me, "\(turn).\(next).say"); guard let line = try? String(contentsOf: at, encoding: .utf8) else { Thread.sleep(forTimeInterval: 0.003); continue }
            if line == "끝" { return }
            if line == "조용히" { beat = nil } else { guard (try? to.write(contentsOf: Data((line + "\n").utf8))) != nil else { return } }
            while (try? FileManager.default.removeItem(at: at)) == nil, FileManager.default.fileExists(atPath: at.path) { Thread.sleep(forTimeInterval: 0.001) }
            next += 1
        }
    }
    /// turn번째로 켠 도구가 말할 next번째 줄
    static func tell(_ line: String, _ tool: URL, _ turn: Int, _ next: Int) throws { try line.write(to: beside(tool, "\(turn).\(next).say"), atomically: true, encoding: .utf8) }
    /// 그 줄을 말했는가
    static func told(_ tool: URL, _ turn: Int, _ next: Int) -> Bool { !FileManager.default.fileExists(atPath: beside(tool, "\(turn).\(next).say").path) }

    /// Blender의 명령줄 노릇. 확장을 설정 폴더(셋째 줄)에 넣고 지운다. 둘째 줄은 어떻게 할지다.
    private static func blender(_ me: URL, _ given: [String], _ how: [String]) -> Int32 {
        let home = URL(fileURLWithPath: how[2]), at = home.appendingPathComponent("extensions/user_default/deck_link")
        switch how[1] {
        case "못 한다": return 1
        case "하는 척": return 0
        case "멈춤": Thread.sleep(forTimeInterval: 60)
        case "기다린다": let end = Date().addingTimeInterval(60); while Date() < end, !FileManager.default.fileExists(atPath: beside(me, "go").path) { Thread.sleep(forTimeInterval: 0.003) }
        default: break
        }
        if given.count == 7, given[..<6] == ["--command", "extension", "install-file", "-r", "user_default", "-e"], let b = try? Data(contentsOf: URL(fileURLWithPath: given[6])) { return (try? unpack(Array(b), at)) != nil ? 0 : 1 }
        return given == ["--command", "extension", "remove", "deck_link"] && (try? FileManager.default.removeItem(at: at)) != nil ? 0 : 2
    }
    /// 압축하지 않은 ZIP을 푼다. 전에 있던 것은 지운다.
    private static func unpack(_ b: [UInt8], _ to: URL) throws {
        func n(_ at: Int, _ size: Int) -> Int { (0..<size).reduce(0) { $0 | Int(b[at + $1]) << (8 * $1) } }
        try? FileManager.default.removeItem(at: to); try FileManager.default.createDirectory(at: to, withIntermediateDirectories: true); var i = 0
        while n(i, 4) == 0x0403_4B50 {
            let size = n(i + 18, 4), name = n(i + 26, 2), from = i + 30 + name + n(i + 28, 2)
            try Data(b[from..<(from + size)]).write(to: to.appendingPathComponent(String(decoding: b[(i + 30)..<(i + 30 + name)], as: UTF8.self))); i = from + size
        }
    }

    /// folder에 그 이름의 도구를 만든다.
    static func make(_ name: String, in folder: URL) throws -> URL {
        // 확장자가 없는 맥에서도 버전 번호의 끝을 확장자로 떼어 보조 파일의 이름이 겹치지 않게 한다.
        let mine = URL(fileURLWithPath: CommandLine.arguments[0]), tool = folder.appendingPathComponent(name).appendingPathExtension(mine.pathExtension.isEmpty ? "bin" : mine.pathExtension)
        try FileManager.default.copyItem(at: mine, to: tool); return tool
    }
    static func say(_ what: String, _ tool: URL) throws { try what.write(to: beside(tool, "txt"), atomically: true, encoding: .utf8) }
    /// 켤 때마다 받은 말
    static func runs(_ tool: URL) -> [String] { var all: [String] = []; while let s = try? String(contentsOf: beside(tool, "\(all.count + 1).run"), encoding: .utf8) { all.append(s) }; return all }
}

/// 다른 프로그램을 켜서 묻는 일
enum ToolTrials {
    static func until(_ what: @autoclosure () -> String, _ ms: Int = 5000, _ ok: () -> Bool) throws { try RuntimeTrials.until(what(), ms, ok) }

    static func reading() throws -> String? {
        try LinkTrials.folder { f in
            let tool = try Fake.make("orca", in: f); func read(_ what: String, _ patience: Int64 = 10_000, _ most: Int = 1 << 20) throws -> String? { try Fake.say(what, tool); return Tool.read(tool, ["가 나", "\"둘\""], in: f, patience: patience, most: most).map { String(decoding: $0, as: UTF8.self) } }
            try equal("가나다\n", try read("가나다\n"), "적은 글"); try equal(["가 나 \"둘\""], Fake.runs(tool), "넘긴 말"); try equal("", try read(""), "적지 않았다"); try equal(nil, try read("실패"), "오류로 끝났다")
            let long = String(repeating: "x", count: 300_000); try equal(long, try read(long), "긴 글"); try equal(nil, try read(long, 10_000, 299_999), "넘치는 글")
            // 큰 짐을 진 PC에서도 가려야 하므로 60초를 자는 도구가 그보다 훨씬 먼저 끝나는지만 본다.
            for stuck in ["멈춤", "끝없음"] { let at = Date(); try equal(nil, try read(stuck, 700, 1 << 30), stuck); try expect(Date().timeIntervalSince(at) < 20, stuck + "에 \(Date().timeIntervalSince(at))초") }
            try equal(nil, Tool.read(f.appendingPathComponent("없는 것"), [], in: f, patience: 1000, most: 10), "없는 도구")
            return nil
        }
    }

    private final class Told { private let lock = NSLock(); private var all: [[Agent]] = []; var list: [[Agent]] { lock.lock(); defer { lock.unlock() }; return all }; func add(_ a: [Agent]) { lock.lock(); all.append(a); lock.unlock() } }
    private static func wait(_ q: Quota) -> Int { Int((Double(q.dueAt - Uptime.now()) / 1000).rounded()) }

    static func when() throws -> String? {
        let told = Told(), asked = Tally(); nonisolated(unsafe) var spot: Quota.Spot?
        let q = Quota(place: { asked.add("물음"); return spot }) { told.add($0) }
        func ask(_ what: String) throws { let n = asked["물음"]; q.dueAt = .min / 2; q.look(true, true); try until(what) { asked["물음"] == n + 1 && !q.asking } }
        for _ in 0..<3 { q.look(false, true) }; Thread.sleep(forTimeInterval: 0.03); try equal(0, asked["물음"], "보는 태블릿이 없다"); try expect(told.list.isEmpty, "말할 것이 없다")
        // 깔려 있지 않으면 없다고 한 번 말하고 한참 뒤에 다시 본다.
        try ask("없다"); try equal([[]], told.list, "없다는 말"); try equal(300, wait(q), "다시 볼 때"); q.look(true, true); Thread.sleep(forTimeInterval: 0.03); try equal(1, asked["물음"], "때가 되지 않았다")
        try ask("다시"); try equal(1, told.list.count, "없다는 말은 되풀이하지 않는다")
        q.look(true, false); q.look(true, false); Thread.sleep(forTimeInterval: 0.03); try equal(1, told.list.count, "이미 없다고 했다"); try equal(2, asked["물음"], "허락이 없으면 묻지 않는다")
        q.look(true, true); try until("다시 허락하면 곧바로 묻는다") { asked["물음"] == 3 && !q.asking }
        // 깔렸지만 꺼져 있으면 아무 말도 하지 않고 점점 드물게 본다.
        spot = Quota.Spot(tool: URL(fileURLWithPath: "없는 파일"), open: false); var waits: [Int] = []; for _ in 0..<7 { try ask("꺼져 있다"); waits.append(wait(q)) }
        try equal([15, 30, 60, 120, 240, 300, 300], waits, "다시 볼 간격"); spot = Quota.Spot(tool: URL(fileURLWithPath: "/없는 자리/orca"), open: true); try ask("실행할 수 없다"); try equal(1, told.list.count, "모르면 말하지 않는다")
        q.end(); q.dueAt = .min / 2; q.look(true, true); q.look(true, false); Thread.sleep(forTimeInterval: 0.03); try equal(11, asked["물음"], "끝낸 뒤"); try equal(1, told.list.count, "끝낸 뒤")
        return nil
    }

    private static func answer(_ used: Int, _ left: Int64 = 9_000_000) -> String {
        let now = Int64(Date().timeIntervalSince1970 * 1000)
        return Json.object(["result": Json.object(["accounts": [Json.object(["email": "someone@example.com"])], "rateLimits": Json.object(["claude": Json.object(["status": "ok", "updatedAt": now - 1000, "session": Json.object(["usedPercent": used, "windowMinutes": 300, "resetsAt": now + left])])])])]).line
    }
    static func orca() throws -> String? {
        try LinkTrials.folder { f in
            let tool = try Fake.make("orca", in: f), told = Told(), q = Quota(patience: 1500, place: { Quota.Spot(tool: tool, open: true) }) { told.add($0) }; defer { q.end() }
            func ask(_ what: String) throws { try Fake.say(what, tool); q.dueAt = .min / 2; q.look(true, true); try until(String(what.prefix(30)), 20_000) { !q.asking } }
            try ask(answer(41)); try equal(["account list --json"], Fake.runs(tool), "묻는 말"); try expect(!told.list.json.line.contains("example"), "계정이 새었다")
            let a = told.list.first?.first; try equal("claude", a?.id, "에이전트"); try equal(41, a?.limits.first?.used, "쓴 비율"); try equal(300, a?.limits.first?.minutes, "한도의 길이"); try equal(90, wait(q), "다음에 물을 때")
            try ask(answer(97, 30_000)); try expect((25...35).contains(wait(q)), "다시 찰 때를 놓치지 않는다: \(wait(q))초")
            for bad in ["실패", "", "orca: runtime_unavailable", "{\"result\":{}}", "멈춤", "끝없음"] { try ask(bad); try equal(2, told.list.count, bad) }
            // 답을 기다리는 동안 허락을 거두면 그 답은 전하지 않는다.
            try Fake.say(answer(55), tool); q.dueAt = .min / 2; q.look(true, true); q.look(true, false); try until("거둔 뒤", 20_000) { !q.asking }; try equal(3, told.list.count, "거둔 뒤"); try equal([], told.list.last, "보낸 것도 거둔다")
            try ask(answer(56)); try equal(56, told.list.last?.first?.limits.first?.used, "다시 허락했다")
            return nil
        }
    }
}
