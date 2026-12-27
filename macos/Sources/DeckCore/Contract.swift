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

/// 두 언어를 항상 함께 싣는다. 사용자가 쓴 이름은 양쪽에 같은 값이 들어간다.
package struct Text: Equatable, Sendable, Jsonable, Parsable {
    package let ko: String, en: String
    package init(_ ko: String, _ en: String) { self.ko = ko; self.en = en }
    package init(json j: Json) throws { ko = try j.need("ko"); en = try j.need("en") }
    package var json: Json { .object(["ko": ko, "en": en]) }
    package func of(_ lang: String) -> String { lang == "ko" ? ko : en }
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
        return Text(t.ko.replacingOccurrences(of: "{name}", with: name ?? ""), t.en.replacingOccurrences(of: "{name}", with: name ?? ""))
    }
}
