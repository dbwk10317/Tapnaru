import DeckCore
import DeckHost
import Foundation

/// 한 번에 하나만 돈다. 자료 폴더의 파일을 잡고 있는 것이 돌고 있는 것이고, 그 파일에 자기 프로세스를 적어 둔다. 끝나면 맥이 저절로 놓는다.
final class Alone {
    private let at: URL
    private var file: Int32 = -1
    init(_ folder: URL) { at = folder.appendingPathComponent("lock") }

    /// 잡았으면 참. 다른 것이 잡고 있으면 ms까지 기다린다.
    func take(_ ms: Int64 = 0) -> Bool {
        if file >= 0 { return true }
        let f = Darwin.open(at.path, O_CREAT | O_RDWR | O_CLOEXEC, 0o600); guard f >= 0 else { return false }
        let until = Uptime.now() + ms
        while flock(f, LOCK_EX | LOCK_NB) != 0 { if Uptime.now() >= until { close(f); return false }; usleep(20_000) }
        file = f; put("\(getpid())"); return true
    }
    func release() { if file >= 0 { put(""); close(file); file = -1 } }
    /// 돌고 있는 것의 프로세스
    var holder: Int32? { (try? String(contentsOf: at, encoding: .utf8)).flatMap { Int32($0) } }
    private func put(_ text: String) { let b = Array(text.utf8); ftruncate(file, 0); _ = pwrite(file, b, b.count, 0) }
}

/// 맥(launchd)에 맡기는 일: 로그인할 때 켜기, 오류로 끝났을 때 다시 켜기.
/// 로그인할 때 켤 것은 ~/Library/LaunchAgents에 있어야 한다. 지금 도는 것은 자료 폴더에 둔 같은 내용으로 맡긴다. 그래서 로그인할 때 켜지 않기로 했어도 오류가 나면 다시 켜진다.
final class Launch {
    private static let mark = "DECK_JOB", again: Int64 = 200, patience: Int64 = 3000, farewell: Int64 = 10_000
    /// launchd가 켠 것이다.
    static let kept = ProcessInfo.processInfo.environment[mark] != nil

    private let folder: URL, exe: URL
    private var domain: String { "gui/\(getuid())" }
    private var login: URL { FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/LaunchAgents/\(App.id).plist") }
    private var now: URL { folder.appendingPathComponent("job.plist") }
    private var wish: URL { folder.appendingPathComponent("open") }
    /// 내려받은 폴더에서 바로 켠 앱은 맥이 잠깐 쓰는 자리로 옮겨서 켠다. 그 자리는 다음에 없다.
    private var settled: Bool { !exe.path.contains("/AppTranslocation/") && exe.path.contains(".app/Contents/MacOS/") }

    /// folder는 프로그램의 자료 폴더
    init(_ folder: URL, _ exe: URL) { self.folder = folder; self.exe = exe }
    /// 앱을 다른 자리로 옮겼으면 로그인할 때 켤 것도 그 자리로 고친다.
    func moved() { if settled, let old = try? Data(contentsOf: login), old != plist { try? plist.write(to: login, options: .atomic) } }
    private var plist: Data {
        let job: [String: Any] = ["Label": App.id, "ProgramArguments": [exe.path, "--background"], "EnvironmentVariables": [Launch.mark: "1"], "RunAtLoad": true, "KeepAlive": ["SuccessfulExit": false],
                                  "ProcessType": "Interactive", "LimitLoadToSessionType": "Aqua", "AssociatedBundleIdentifiers": [App.id]]
        return (try? PropertyListSerialization.data(fromPropertyList: job, format: .xml, options: 0)) ?? Data()
    }
    @discardableResult private func control(_ args: String...) -> Bool { Tool.run(URL(fileURLWithPath: "/bin/launchctl"), args, in: folder, patience: 5000) { false } == 0 }

    /// 로그인할 때 켜는가
    var autostart: Bool {
        get { FileManager.default.fileExists(atPath: login.path) }
        set {
            if !newValue { try? FileManager.default.removeItem(at: login) }
            else if settled { try? FileManager.default.createDirectory(at: login.deletingLastPathComponent(), withIntermediateDirectories: true); try? plist.write(to: login, options: .atomic) }
        }
    }

    /// 사용자가 켠 것을 launchd에 넘긴다. 참이면 launchd가 켠 것이 이어받았으니 이것은 끝내면 된다. 거짓이면 이것이 그대로 돈다.
    func hand(_ alone: Alone) -> Bool {
        guard settled, (try? plist.write(to: now, options: .atomic)) != nil, (try? Data().write(to: wish)) != nil else { return false }
        alone.release(); control("bootout", domain + "/" + App.id)                               // 앞서 끝난 것이 남아 있으면 같은 이름으로 켤 수 없다.
        let until = Uptime.now() + Launch.patience; var given = false
        while Uptime.now() < until {
            if !given { given = control("bootstrap", domain, now.path) } else if let p = alone.holder, p != getpid() { return true }
            Thread.sleep(forTimeInterval: Double(Launch.again) / 1000)
        }
        // 넘기지 못했다. 늦게 켜진 것이 있으면 그것이 돈다.
        if !alone.take() { return true }
        try? FileManager.default.removeItem(at: wish); return false
    }
    /// 넘겨준 쪽이 창도 열어 달라고 했는가. 한 번만 참이다.
    func asked() -> Bool { (try? FileManager.default.removeItem(at: wish)) != nil }
    /// 돌고 있는 것을 끝낸다. 그것이 태블릿에 알리고 저장을 마칠 때까지 기다린다. 끝났으면 참
    func stop(_ alone: Alone) -> Bool {
        control("bootout", domain + "/" + App.id)
        if alone.take(Launch.patience) { return true }
        // launchd가 모르게 도는 것이다.
        if let p = alone.holder, p != getpid() { kill(p, SIGTERM) }
        return alone.take(Launch.farewell)
    }
    /// 돌고 있는 것을 끝내고 launchd에 맡긴 것을 모두 거둔다.
    func leave(_ alone: Alone) -> Bool { autostart = false; try? FileManager.default.removeItem(at: now); return stop(alone) }
}
