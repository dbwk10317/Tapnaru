import Foundation

/// contract/의 자료. 묶은 앱에서는 Resources/contract에 있고, 시험에서는 실행 파일에서 위로 올라가며 찾는다.
package enum Contract {
    package static let folder: URL = {
        if let r = Bundle.main.resourceURL?.appendingPathComponent("contract"), FileManager.default.fileExists(atPath: r.appendingPathComponent("keys.json").path) { return r }
        var d = URL(fileURLWithPath: CommandLine.arguments[0]).standardizedFileURL
        while d.path.count > 3 {
            d.deleteLastPathComponent()
            let c = d.appendingPathComponent("contract")
            if FileManager.default.fileExists(atPath: c.appendingPathComponent("keys.json").path) { return c }
        }
        fatalError("contract 폴더가 없다")
    }()
    /// 프로그램과 함께 온 자료이므로 읽지 못하면 더 할 수 있는 일이 없다.
    package static func read(_ name: String) -> Json {
        do { return try Json.parse(String(contentsOf: folder.appendingPathComponent(name), encoding: .utf8)) } catch { fatalError("\(name): \(error)") }
    }
    package static func make<T: Parsable>(_ name: String) -> T { do { return try T(json: read(name)) } catch { fatalError("\(name): \(error)") } }
}

package enum Presentation {
    private static let config = Contract.read("presentation.json")
    package static let languages = config["languages"]!.map!.keys
    package static let skins = config["skins"]!.map!
    package static func language(_ tag: String) -> String {
        languages.first { $0.lowercased() == tag.lowercased() }
            ?? languages.first { $0 == String(tag.prefix { $0 != "-" }).lowercased() } ?? "en"
    }
}

/// ko와 en은 구버전에서도 읽을 수 있다. 번역이 없으면 영어를 쓴다.
package struct Text: Equatable, Sendable, Jsonable, Parsable {
    package let ko: String, en: String
    private let extra: Ordered<String>?
    package init(_ ko: String, _ en: String, extra: Ordered<String>? = nil) { self.ko = ko; self.en = en; self.extra = extra }
    package init(json j: Json) throws { ko = try j.need("ko"); en = try j.need("en"); extra = try j.may("extra") }
    package var json: Json { .object(["ko": ko, "en": en, "extra": extra]) }
    package func of(_ lang: String) -> String {
        if lang == "ko" { return ko }
        if lang != "en", let v = extra?[lang], !v.isEmpty { return v }
        return en
    }
    package func applying(_ change: (String) -> String) -> Text {
        var local = extra
        if let extra { for (key, value) in extra { local?[key] = change(value) } }
        return Text(change(ko), change(en), extra: local)
    }
}

/// 컴퓨터 쪽에서 만드는 문구. contract/host-text.json
enum Texts {
    private struct Table: Parsable {
        let anywhere: Text, unknown: Text, actions: Ordered<Text>, log: Ordered<Text>
        init(json j: Json) throws { anywhere = try j.need("anywhere"); unknown = try j.need("unknown"); actions = try j.need("actions"); log = try j.need("log") }
    }
    private static let table: Table = Contract.make("host-text.json")

    static var anywhere: Text { table.anywhere }
    static func action(_ id: String) -> Text { table.actions[id] ?? table.unknown }
    static func log(_ what: String, _ name: String?) -> Text {
        guard let t = table.log[what] else { return table.unknown }
        return t.applying { $0.replacingOccurrences(of: "{name}", with: name ?? "") }
    }
}
