import Foundation

// contract/pack.ts의 형식. 컴퓨터는 단축키와 범위를 쓰고, 이름은 기록 화면에 보인다.

package struct Pack: Parsable, Sendable {
    package struct Action: Parsable, Sendable {
        package let label: Text, scope: String, win: String?, mac: String?, command: Bool, link: Bool, host: String?, os: String?, modes: [String]?
        /// 켜져 있을 때의 이름. 켜고 끄는 동작에만 있다. list는 앱에 있는 것(장면) 가운데 하나를 고르는 동작이다.
        package let lit: Text?, list: Bool
        /// 떨어져서 조종하는 동작. 그 앱이 앞에 없어도 연동으로 실행한다. 지금 모습은 live가 알려 준다.
        package var far: Bool { scope == "host" && link }
        package init(json j: Json) throws {
            label = try j.need("label"); scope = try j.may("scope") ?? "app"; win = try j.may("win"); mac = try j.may("mac"); command = try j.may("command") ?? false
            link = try j.may("link") ?? false; host = try j.may("host"); os = try j.may("os"); modes = try j.may("modes")
            lit = try j["lit"]?.need("label"); list = try j.may("list") ?? false
        }
    }
    package struct Mode: Parsable, Sendable {
        package let id: String, link: [String]?
        package init(json j: Json) throws { id = try j.need("id"); link = try j.may("link") }
    }
    /// 앱마다 조합이 다른 공통 동작. 적지 않은 운영체제에서는 공통 조합 그대로다. here가 거짓이면 이 앱에 없는 동작이다.
    package struct Own: Parsable, Sendable {
        package let win: String?, mac: String?, here: Bool
        package init(json j: Json) throws { here = j != .null; win = here ? try j.may("win") : nil; mac = here ? try j.may("mac") : nil }
    }
    package let id: String, name: Text, windows: [String], macos: [String], support: String, actions: Ordered<Action>, modes: [Mode], common: Ordered<Own>
    /// 등록하지 않아도 전용 배열을 쓴다. 운영체제에 딸린 앱에만 있다.
    package let always: Bool
    /// 연동 중인데 모드를 말하지 않으면 열린 프로젝트가 없는 것이다.
    package let blank: Bool
    package init(json j: Json) throws {
        common = try j.may("common") ?? [:]
        id = try j.need("id"); name = try j.need("name"); support = try j.need("support"); actions = try j.need("actions"); modes = try j.need("modes")
        always = try j.may("always") ?? false; blank = try j.may("blank") ?? false
        let match: Json = j["match"] ?? .null
        windows = try match.need("windows"); macos = try match.need("macos")
    }
}

package enum Packs {
    private static let ids = [
        "common", "blender", "resolve", "affinity", "chrome", "vscode", "obs", "finalcut", "safari", "files",
        "hwp", "outlook", "olk", "outlookmac", "word", "excel", "powerpoint", "krita", "hancell", "terminal", "console", "chromium",
    ]
    package static let all: Ordered<Pack> = { var m = Ordered<Pack>(); for id in ids { m[id] = Contract.make("packs/\(id).json") }; return m }()
    package static func of(_ id: String?) -> Pack? { id.flatMap { all[$0] } }
    /// 떨어져서 조종하는 동작이 있는 앱
    package static let far = all.values.filter { $0.actions.values.contains(where: \.far) }

    /// 번들 식별자로 팩을 찾는다. 모르는 프로그램이면 nil
    package static func ofProgram(_ bundle: String) -> Pack? { all.values.first { $0.macos.contains { $0.caseInsensitiveCompare(bundle) == .orderedSame } } }

    /// 'obs.scene:이름표'처럼 뒤에 붙은 것은 사용자가 앱에서 만든 것(장면)을 가리킨다.
    package static func action(_ id: String) -> Pack.Action? {
        let (pack, name) = split(id)
        guard let colon = name.firstIndex(of: ":") else { return of(pack)?.actions[name] }
        return of(pack)?.actions[String(name[..<colon])].flatMap { $0.list ? $0 : nil }
    }
    /// 떨어져서 조종하는 동작이면 그 앱의 팩
    package static func owner(_ id: String) -> Pack? { action(id)?.far == true ? of(split(id).pack) : nil }
    /// pack의 앱에서 이 동작을 하는 단축키. 공통 동작은 앱마다 조합이 다를 수 있다. here가 거짓이면 이 앱에 없는 동작이다.
    package static func chord(_ id: String, _ pack: String?, _ os: Os) -> (text: String?, here: Bool) {
        guard let a = action(id) else { return (nil, true) }
        let own = id.hasPrefix("common.") ? of(pack)?.common[split(id).action] : nil
        if own?.here == false { return (nil, false) }
        return (os == .windows ? own?.win ?? a.win : own?.mac ?? a.mac, true)
    }

    /// 팩과 동작 이름으로 나눈다. 점이 없으면 팩만 있는 것으로 본다.
    package static func split(_ id: String) -> (pack: String, action: String) {
        guard let dot = id.firstIndex(of: ".") else { return (id, "") }
        return (String(id[..<dot]), String(id[id.index(after: dot)...]))
    }
}
