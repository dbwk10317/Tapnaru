import DeckCore
import Foundation

/// 프로그램의 설정. 태블릿, 앱, 단축키는 HostSaved에 있다.
package struct Settings: Equatable {
    /// 태블릿이 이 컴퓨터를 알아보는 이름표. 처음 켤 때 한 번 정한다.
    package var id: String
    /// 앱의 이름표를 만들 때 섞는다. 앱의 자리가 밖으로 나가지 않는다.
    package var salt: String
    /// 태블릿에 보이는 이름
    package var name: String
    package var lang = "system", tray = true, metrics = true
    package var skin = "tablet", appearance = "system"
    package var folder: String?
    package var nodes: [Watched] = []
    /// 쓰지 않기로 한 연동
    package var unlinked: [String] = []
    /// 쓰기로 한 연동. 켜기 전에는 꺼져 있는 것(OBS)만 여기에 적는다.
    package var linked: [String] = []
    /// 창의 자리
    package var place: [Int]?

    /// kind는 folder 또는 web. at은 폴더나 주소이고 화면과 태블릿에 보내지 않는다.
    package struct Watched: Equatable, Parsable, Jsonable {
        package let id: String; package var name: String; package let kind: String, at: String
        package init(id: String, name: String, kind: String, at: String) { self.id = id; self.name = name; self.kind = kind; self.at = at }
        package init(json j: Json) throws { id = try j.need("id"); name = try j.need("name"); kind = try j.need("kind"); at = try j.need("where") }
        package var json: Json { .object(["id": id, "name": name, "kind": kind, "where": at]) }
    }

    package init(id: String, salt: String, name: String) { self.id = id; self.salt = salt; self.name = name }
    /// 저장한 글을 읽는다. 빠졌거나 null인 칸은 처음 값이다. 형식이 다르거나 이름표가 망가졌으면 nil
    package static func read(_ text: String) -> Settings? {
        guard let j = try? Json.parse(text), let id: String = try? j.may("id"), let salt: String = try? j.may("salt"), Proof.plain(id), Proof.plain(salt) else { return nil }
        var s = Settings(id: id, salt: salt, name: "")
        do {
            s.name = HostWire.tidy(try j.may("name") ?? "", HostLimits.name); s.tray = try j.may("tray") ?? true; s.metrics = try j.may("metrics") ?? true
            if let l: String = try j.may("lang"), Presentation.languages.contains(l) { s.lang = l }
            if let skin: String = try j.may("skin"), Presentation.skins[skin] != nil { s.skin = skin }
            if let mode: String = try j.may("appearance"), ["light", "dark", "preset"].contains(mode) { s.appearance = mode }
            s.folder = try j.may("folder"); s.nodes = try j.may("nodes") ?? []; s.unlinked = try j.may("unlinked") ?? []; s.linked = try j.may("linked") ?? []; s.place = try j.may("place")
        } catch { return nil }
        return s
    }
    package var line: String {
        Json.object(["id": id, "salt": salt, "name": name, "lang": lang, "skin": skin, "appearance": appearance, "tray": tray, "metrics": metrics, "folder": folder, "nodes": nodes, "unlinked": unlinked, "linked": linked, "place": place]).line
    }
}

/// 지금의 설정. 어느 스레드에서나 읽고 바꾼다. 바꾸면 저장하고 알린다.
package final class Setup {
    private let vault: Vault, lock = NSLock(), changing = NSLock()
    private var value: Settings, ears: [() -> Void] = []
    package var now: Settings { lock.lock(); defer { lock.unlock() }; return value }

    package init(_ vault: Vault, name: String) {
        self.vault = vault
        if let s = vault.load("settings", Settings.read) { value = s; if s.name.isEmpty { value.name = name }; return }
        value = Settings(id: "h-" + Chance.text(16), salt: Chance.text(24), name: name)
        vault.save("settings", value.line)
    }
    /// 바뀌었을 때 부른다. 바꾼 스레드에서 온다.
    package func listen(_ ear: @escaping () -> Void) { lock.lock(); ears.append(ear); lock.unlock() }
    package func change(_ how: (inout Settings) -> Void) {
        changing.lock()
        var next = now; how(&next)
        guard next != now else { changing.unlock(); return }
        lock.lock(); value = next; let ears = ears; lock.unlock()
        vault.save("settings", next.line); changing.unlock()
        for e in ears { e() }
    }
}

/// 짐작할 수 없는 글자열. Swift의 기본 난수는 운영체제의 암호용 난수다.
package enum Chance {
    private static let letters = Array("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
    package static func text(_ length: Int) -> String { String((0..<length).map { _ in letters.randomElement()! }) }
}

/// 제품의 이름과 판(contract/product.json), 네이티브 문구(contract/native-text.json)
package enum App {
    private static let product = Contract.read("product.json")
    package static let name = product["name"]!.text!, version = product["version"]!.text!, id = product["id"]!["macos"]!.text!
    package static let ports: [Int] = try! product.need("ports")
    private static let words: Ordered<Text> = try! Contract.read("native-text.json").need("text")
    /// 다른 앱에 넣거나 다른 앱의 도구로 돌리는 것(addons/). 묶은 앱에서나 시험에서나 contract의 옆에 있다.
    package static let addons = Contract.folder.deletingLastPathComponent().appendingPathComponent("addons")
    /// addons의 폴더 하나에 든 파일. 숨긴 것과 폴더는 뺀다.
    package static func module(_ name: String) -> [(name: String, data: [UInt8])] {
        let folder = addons.appendingPathComponent(name)
        do {
            return try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: [.isRegularFileKey], options: .skipsHiddenFiles)
                .filter { try $0.resourceValues(forKeys: [.isRegularFileKey]).isRegularFile == true }
                .sorted { $0.lastPathComponent < $1.lastPathComponent }.map { ($0.lastPathComponent, Array(try Data(contentsOf: $0))) }
        } catch { fatalError("addons/\(name): \(error)") }
    }
    /// 창과 메뉴에 쓰는 말. 정하지 않았으면(system) 이 컴퓨터의 말을 따른다.
    package static func lang(_ chosen: String) -> String { Presentation.languages.contains(chosen) ? chosen : Presentation.language(Locale.preferredLanguages.first ?? "en") }
    package static func say(_ id: String) -> Text {
        guard let t = words[id] else { fatalError("없는 문구: \(id)") }
        return t.applying { $0.replacingOccurrences(of: "{product}", with: name) }
    }
}
