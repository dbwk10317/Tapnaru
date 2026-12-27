import DeckCore
import Dispatch
import Foundation

/// 앱 하나. 태블릿에는 ref와 이름만 간다. 앱의 자리와 번들 ID는 이 컴퓨터 밖으로 나가지 않는다.
package struct Program: Equatable { package let ref: String, name: String, pack: String?, path: String, id: String }

/// 깔렸거나 켜져 있는 앱. 찾은 그대로다. id는 번들 ID(없으면 빈 글)
package struct Found: Equatable {
    package let id: String, name: String, path: String, version: String
    package init(id: String, name: String, path: String, version: String = "") { self.id = id; self.name = name; self.path = path; self.version = version }
}

/// 설치된 앱과 켜져 있는 앱. 디스크를 읽는 일은 느릴 수 있어 전용 줄이 하고, 밖에는 마지막으로 만든 표를 내놓는다.
/// 앞에 있는 앱을 알아보는 일은 이 표만으로 끝난다.
package final class Programs {
    package struct Source {
        /// 앱 폴더에 있는 것, 지금 켜져 있는 것. 전용 줄에서 부른다.
        package let shelf: () -> [Found], open: () -> [Found]
        /// 앱의 그림. base64 PNG 96×96
        package let picture: (_ path: String) -> String?
        package init(shelf: @escaping () -> [Found], open: @escaping () -> [Found], picture: @escaping (String) -> String?) { self.shelf = shelf; self.open = open; self.picture = picture }
    }
    private struct Table: Equatable {
        /// 정체 → 앱
        var known: [String: Program] = [:]
        /// 이름의 차례대로
        var all = Ordered<Program>()
        var running: Set<String> = [], icons: [String: String] = [:]
        /// 팩이 있는 앱이 있는 자리들. 여러 판이 깔려 있거나 앱 폴더가 아닌 자리에서 돌고 있을 수 있다.
        var places: [String: Set<String>] = [:]
    }
    /// 규약이 받는 그림의 최대 길이
    private static let picture = 45_000

    private let salt: String, source: Source, changed: () -> Void
    private let worker = DispatchQueue(label: "앱 목록", qos: .utility), lock = NSLock(), waiting = Flag()
    private var shown = Table()
    // 전용 줄만 만진다.
    private var shelf: [Found] = [], icons: [String: String] = [:], plain: Set<String> = [], met: [String: Set<String>] = [:]

    /// salt는 앱의 별칭을 만들 때 섞는다. 설치마다 달라서 별칭으로 무엇이 깔려 있는지 맞춰 볼 수 없다. changed는 표가 바뀌면 전용 줄에서 부른다.
    package init(salt: String, _ source: Source, _ changed: @escaping () -> Void) { self.salt = salt; self.source = source; self.changed = changed }

    private var table: Table { lock.lock(); defer { lock.unlock() }; return shown }
    package func list() -> [Seen] { let t = table; return t.all.values.map { Seen(ref: $0.ref, name: $0.name, pack: $0.pack, running: t.running.contains($0.ref), icon: t.icons[$0.ref] != nil) } }
    package func icon(_ ref: String) -> String? { table.icons[ref] }
    package func program(_ ref: String) -> Program? { table.all[ref] }
    /// 팩이 있는 앱이 있는 자리들
    package func places(_ pack: String) -> [String] { (table.places[pack] ?? []).sorted() }

    /// 앞에 있는 앱. 표에 없으면 지금 아는 것으로 만들고, 표는 전용 줄이 다시 만든다.
    package func of(_ a: Scene.App) -> Program {
        let f = Found(id: a.id, name: a.name, path: a.path)
        if let p = table.known[Programs.identity(f)] { return p }
        look(catalog: false)
        return make(f)
    }

    /// 다시 살핀다. 여러 번 불러도 밀린 것은 한 번에 한다. catalog면 앱 폴더까지 새로 읽고, 아니면 켜진 앱만 본다.
    package func look(catalog: Bool) {
        if catalog { worker.async { [weak self] in self?.build(true) } } else if waiting.raise() { worker.async { [weak self] in _ = self?.waiting.take(); self?.build(false) } }
    }

    // ── 알아보기 ──

    package static func identity(_ f: Found) -> String { f.id.isEmpty ? "path:" + f.path : "app:" + f.id.lowercased() }
    /// 팩이 있는 앱은 이름이 별칭이다. 다시 설치하거나 다른 판을 깔아도 배열이 이어진다. 그 밖의 앱은 뜻을 알 수 없는 값을 쓴다.
    private func make(_ f: Found) -> Program {
        let pack = Packs.ofProgram(f.id)?.id, name = HostWire.tidy(f.name, 40)
        let alias = pack != nil ? f.id.split(separator: ".").last!.lowercased() : String(Proof.hash(Array((salt + "\n" + Programs.identity(f)).utf8)).prefix(12))
        return Program(ref: "macos:" + alias, name: name.isEmpty ? "-" : name, pack: pack, path: f.path, id: f.id)
    }
    private static let useless = ["uninstall", "제거", "도움말"]

    private func build(_ catalog: Bool) {
        if catalog {
            // 여러 판이 깔려 있으면 가장 새것을 켠다.
            shelf = source.shelf().filter { f in !Programs.useless.contains { f.name.lowercased().contains($0) } }
                .enumerated().sorted { a, b in let x = Version(a.element.version), y = Version(b.element.version); return x != y ? (x.map { x in y.map { x > $0 } ?? true } ?? false) : a.offset < b.offset }.map(\.element)
        }
        var next = Table(); next.icons = icons
        for f in shelf where next.known[Programs.identity(f)] == nil { next.known[Programs.identity(f)] = make(f) }
        for f in source.open() {
            let id = Programs.identity(f), p = next.known[id] ?? make(f)
            next.known[id] = p; next.running.insert(p.ref); if let pack = p.pack { met[pack, default: []].insert(f.path) }
        }
        next.places = met
        for f in shelf { if let pack = Packs.ofProgram(f.id)?.id { next.places[pack, default: []].insert(f.path) } }
        for p in next.known.values.sorted(by: Programs.earlier) where next.all[p.ref] == nil { next.all[p.ref] = p }
        offer(next)
        // 그림은 표를 내놓은 뒤에 모은다. 가진 것만 있다고 말한다.
        for p in next.all.values where icons[p.ref] == nil && plain.insert(p.ref).inserted {
            if let png = source.picture(p.path), png.utf8.count <= Programs.picture { icons[p.ref] = png }
        }
        if icons.count != next.icons.count { next.icons = icons; offer(next) }
    }
    private static func earlier(_ a: Program, _ b: Program) -> Bool {
        let o = a.name.compare(b.name, options: [.caseInsensitive, .numeric], locale: .current)
        return o == .orderedSame ? a.ref < b.ref : o == .orderedAscending
    }
    private func offer(_ next: Table) {
        lock.lock(); let same = next == shown; if !same { shown = next }; lock.unlock()
        if !same { changed() }
    }
}

/// 앱 폴더에 있는 앱. 이름과 판은 앱 안의 Info.plist에서 읽는다.
package enum Shelf {
    /// 폴더 바로 아래와 그 아래 한 층까지 본다(앱마다 폴더를 따로 만드는 회사가 있다). 창 없이 도는 것은 뺀다.
    package static func apps(in folders: [URL]) -> [Found] {
        var seen = Set<String>(), all: [Found] = []
        func look(_ folder: URL, _ deeper: Bool) {
            let inside = (try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: [.isDirectoryKey], options: .skipsHiddenFiles)) ?? []
            for u in inside.sorted(by: { $0.lastPathComponent < $1.lastPathComponent }) where !u.lastPathComponent.hasPrefix(".") {
                if u.pathExtension.lowercased() == "app" { if seen.insert(u.path).inserted, let f = read(u) { all.append(f) } }
                else if deeper, (try? u.resourceValues(forKeys: [.isDirectoryKey]))?.isDirectory == true { look(u, false) }
            }
        }
        for f in folders { look(f, true) }
        return all
    }
    /// 앱 하나. 앱이 아니거나 사용자가 여는 앱이 아니면 nil
    package static func read(_ app: URL) -> Found? {
        guard let data = try? Data(contentsOf: app.appendingPathComponent("Contents/Info.plist")), let info = try? PropertyListSerialization.propertyList(from: data, format: nil) as? [String: Any], let id = info["CFBundleIdentifier"] as? String, !id.isEmpty else { return nil }
        func on(_ key: String) -> Bool { (info[key] as? NSNumber)?.boolValue ?? ["1", "yes", "true"].contains((info[key] as? String)?.lowercased() ?? "") }
        if on("LSBackgroundOnly") || on("LSUIElement") { return nil }
        return Found(id: id, name: name(app), path: app.path, version: info["CFBundleShortVersionString"] as? String ?? "")
    }
    /// Finder에 보이는 이름. 맥의 말로 옮긴 이름이 있으면 그것이다.
    package static func name(_ app: URL) -> String {
        let shown = FileManager.default.displayName(atPath: app.path)
        return shown.lowercased().hasSuffix(".app") ? String(shown.dropLast(4)) : shown
    }
}
