import DeckCore
import Foundation

/// Blender에 애드온을 넣고 지운다. Blender의 명령줄이 하므로 사용자의 다른 설정은 그대로다.
/// 켜져 있는 Blender는 끝날 때 자기가 아는 설정을 덮어써서 방금 켠 애드온을 다시 끌 수 있다. 모두 닫힐 때까지 기다렸다가 한다.
package final class Addon {
    package struct Pace {
        /// 명령 하나를 기다리는 시간
        package var patience: Int64 = 60_000
        /// 켜진 지 이만큼 지나도 애드온이 이어 오지 않으면 꺼 둔 것으로 본다.
        package var settling: Int64 = 15_000
        /// Blender가 닫혔는지 다시 보는 간격
        package var again: Int64 = 1500
        package init() {}
    }
    /// 깔린 Blender 하나. home은 이 Blender가 사용자의 설정을 두는 곳
    package struct Spot { package let exe: URL, version: Version, home: URL; package init(exe: URL, version: Version, home: URL) { self.exe = exe; self.version = version; self.home = home } }

    private static let id = "deck_link", manifest = "blender_manifest.toml", oldest = Version("4.2")!
    /// 이 프로그램에 든 애드온
    private static let files: [(name: String, data: [UInt8])] = App.module("blender")
    package static let newest = version(in: String(decoding: files.first { $0.name == manifest }!.data, as: UTF8.self))!

    /// has는 들어 있는 애드온의 판, used는 한 번이라도 켰는가(설정 폴더가 있다)
    private struct Place: Equatable { let exe: URL, version: Version, home: URL, has: String?, used: Bool }
    private struct State { var found: [Place] = [], old = false, open = false, note: String?, wish: Bool?, looking = false, stopped = false }

    private let folder: URL, places: () -> [Spot], running: (Int64) -> Bool, pace: Pace
    private let worker = DispatchQueue(label: "Blender 애드온", qos: .utility), lock = NSLock()
    private var state = State()
    /// Blender가 닫히기를 기다리고 있다. 일하는 줄에서만 쓴다.
    private var waiting = false
    /// 상태가 달라졌다. 다른 스레드에서 부른다.
    package var changed: () -> Void = {}

    /// places는 깔린 Blender를, running은 이 사용자가 켜 둔 Blender가 있는지 묻는다. 뒤의 값은 켜진 지 이만큼(ms) 지난 것만 센다는 뜻이다.
    package init(_ folder: URL, _ pace: Pace = Pace(), places: @escaping () -> [Spot], running: @escaping (Int64) -> Bool) { self.folder = folder; self.pace = pace; self.places = places; self.running = running }
    package func end() { with { $0.stopped = true } }
    @discardableResult private func with<T>(_ work: (inout State) -> T) -> T { lock.lock(); defer { lock.unlock() }; return work(&state) }

    /// addon은 이어져 있는 애드온의 판, app은 이어져 있는 Blender의 판. waited는 켜져 있는 Blender가 이어 올 만큼 기다렸는가
    package func card(_ addon: String?, _ app: String?, waited: Bool) -> LinkCard {
        let s = with { $0 }, newest = s.found.max { $0.version < $1.version }
        // 한 번도 켜지 않은 Blender에는 넣지 않는다(put). 되지 않을 단추를 보이지 않고, 먼저 할 일을 말한다.
        if addon == nil, newest != nil, !s.found.contains(where: \.used) { return LinkCard("", "", "not_installed", appVersion: app ?? newest?.version.description, steps: App.say("blenderFirst")) }
        let has = addon ?? s.found.compactMap(\.has).min { (Version($0) ?? Version("0")!) < (Version($1) ?? Version("0")!) }
        // Blender는 판마다 설정이 따로다. 새 판을 깔면 애드온도 다시 넣어야 한다. 이어져 있는 동안에는 말하지 않는다.
        let lacking = addon == nil && s.found.contains { $0.used && $0.has == nil }
        let now = s.note == "blenderFailed" ? "failed"
            : addon != nil ? Addon.older(addon!) ? "outdated" : "connected"
            : newest == nil ? "not_found" : has == nil ? "not_installed" : Addon.older(has!) || lacking ? "outdated" : "installed"
        let steps = s.note ?? (newest == nil && addon == nil ? s.old ? "blenderOld" : nil : now == "outdated" && lacking ? "blenderMore" : now == "installed" && s.open && waited ? "blenderOff" : nil)
        let act: String? = switch s.note {
        case "blenderClose", "blenderCloseRemove": "cancel"
        case "blenderInstalling", "blenderRemoving": nil
        default: switch now { case "not_installed", "failed": "install"; case "outdated": "update"; case "installed", "connected": "remove"; default: nil }
        }
        return LinkCard("", "", now, version: has, appVersion: app ?? newest?.version.description, steps: steps.map(App.say), action: act)
    }
    private static func older(_ has: String) -> Bool { Version(has).map { $0 < Version(newest)! } ?? false }

    // ── 살피기 ──

    package func look() {
        if with({ s in defer { s.looking = true }; return !s.looking }) { worker.async { [self] in with { $0.looking = false }; see() } }
    }
    private func see() {
        var next: [String: Place] = [:], old = false
        for s in places() {
            if s.version < Addon.oldest { old = true; continue }
            // 설정 폴더가 같은 Blender끼리는 애드온도 함께 쓴다.
            if let p = next[s.home.path], !(p.version < s.version) { continue }
            next[s.home.path] = Place(exe: s.exe, version: s.version, home: s.home, has: Addon.has(s.home), used: FileManager.default.fileExists(atPath: s.home.path))
        }
        let list = next.values.sorted { $0.home.path < $1.home.path }, open = running(pace.settling)
        if !open, running(0) { after(pace.settling) { [weak self] in self?.look() } }
        let same = with { s in defer { s.found = list; s.old = old; s.open = open }; return s.found == list && s.old == old && s.open == open }
        if !same { changed() }
    }
    private static func has(_ home: URL) -> String? {
        (try? String(contentsOf: home.appendingPathComponent("extensions/user_default/\(id)/\(manifest)"), encoding: .utf8)).flatMap(version(in:))
    }
    /// 목록 파일에서 version = "…" 줄을 읽는다.
    private static func version(in manifest: String) -> String? {
        for line in manifest.split(whereSeparator: \.isNewline) where line.hasPrefix("version") {
            let rest = line.dropFirst(7).drop { $0 == " " || $0 == "\t" }
            guard rest.first == "=" else { continue }
            let value = rest.dropFirst().drop { $0 == " " || $0 == "\t" }.split(separator: "\"", omittingEmptySubsequences: false)
            if value.count >= 3, value[0].isEmpty, !value[1].isEmpty, value[1].allSatisfy({ $0.isASCII && ($0.isNumber || $0 == ".") }) { return String(value[1]) }
        }
        return nil
    }
    private func after(_ ms: Int64, _ work: @escaping () -> Void) { worker.asyncAfter(deadline: .now() + .milliseconds(Int(ms))) { [weak self] in if let self, !with({ $0.stopped }) { work() } } }

    // ── 넣고 지우기 ──

    /// 넣거나(install, update) 지운다(remove). Blender가 닫히기를 기다리던 것은 그만둘 수 있다(cancel).
    package func act(_ action: String) {
        with { $0.wish = ["install", "update"].contains(action) ? true : action == "remove" ? false : nil }
        worker.async { [self] in work() }
    }
    /// 프로그램을 지우기 전에 애드온을 거둔다. 끝날 때까지 기다린다. 켜져 있는 Blender가 있으면 건드리지 않는다. 남은 것이 없으면 참
    package func clear() -> Bool { worker.sync { see(); let has = with { $0.found }.filter { $0.has != nil }; return has.isEmpty || !running(0) && remove(has) } }
    private func work() {
        while !with({ $0.stopped }) {
            guard let on = with({ $0.wish }) else { if ["blenderClose", "blenderCloseRemove"].contains(with { $0.note }) { say(nil) }; return }
            if running(0) {
                say(on ? "blenderClose" : "blenderCloseRemove")
                if !waiting { waiting = true; after(pace.again) { [weak self] in self?.waiting = false; self?.work() } }
                return
            }
            say(on ? "blenderInstalling" : "blenderRemoving"); see()
            // 넣을 Blender가 그사이 없어졌거나 켜진 적이 없으면 실패가 아니다. 카드가 지금의 모습을 말한다.
            let found = with { $0.found }, good = on ? !found.contains(where: \.used) || put(found) : !found.isEmpty && remove(found)
            see()
            // 하는 동안 마음을 바꿨으면 그 일을 이어서 한다.
            if with({ s in if let next = s.wish, next != on { return false }; s.wish = nil; return true }) { return say(good ? nil : on ? "blenderFailed" : "blenderFailedRemove") }
        }
    }
    private func say(_ id: String?) { if with({ s in defer { s.note = id }; return s.note != id }) { changed() } }

    private func put(_ found: [Place]) -> Bool {
        let zip = folder.appendingPathComponent(Addon.id + ".zip"); defer { try? FileManager.default.removeItem(at: zip) }
        // 한 번도 켜지 않은 Blender는 처음 켤 때 앞 판의 설정을 가져오겠느냐고 묻는다. 우리가 먼저 설정을 만들면 그 물음이 사라진다.
        let used = found.filter(\.used)
        guard !used.isEmpty, (try? Disk.write(Data(Zip.pack(Addon.files)), zip)) != nil else { return false }
        return used.allSatisfy { command($0, "install-file", "-r", "user_default", "-e", zip.path) && Addon.has($0.home) == Addon.newest }
    }
    private func remove(_ found: [Place]) -> Bool { found.filter { $0.has != nil }.allSatisfy { command($0, "remove", Addon.id) && Addon.has($0.home) == nil } }
    private func command(_ at: Place, _ what: String...) -> Bool {
        Tool.run(at.exe, ["--command", "extension"] + what, in: folder, patience: pace.patience) { [weak self] in self.map { s in s.with { $0.stopped } } ?? true } == 0
    }
}
