import Foundation

package enum Os: String, Sendable {
    case windows, macos
    package init(id: String) { self = Os(rawValue: id) ?? .windows }
    package var id: String { rawValue }
    package var modifiers: [String] { self == .macos ? ["Ctrl", "Opt", "Shift", "Cmd"] : ["Ctrl", "Alt", "Shift"] }
}

/// 단축키 하나. 표기 규칙은 contract/pack.ts와 같고 contract/vectors/chords.json으로 확인한다.
package struct Chord: Equatable, Sendable {
    package let mods: [String], key: String, os: Os

    package init?(_ text: String, _ os: Os) {
        var parts = text.split(separator: "+", omittingEmptySubsequences: false).map(String.init)
        guard let key = parts.popLast(), Keys.exists(key, os) else { return nil }
        var last = -1
        for m in parts {
            guard let at = os.modifiers.firstIndex(of: m), at > last else { return nil }
            last = at
        }
        self.mods = parts; self.key = key; self.os = os
    }

    /// Ctrl과 함께 눌렀을 때 맥의 글자 칸이 줄 편집에 쓰는 키
    private static let moving = ["Enter", "Backspace", "Delete", "Up", "Down", "Left", "Right", "Home", "End", "PageUp", "PageDown"]
    private static let editing = Set("ABDEFHIJKLMNOPTUVWY".map(String.init) + moving)
    /// Opt까지 누르면 낱말을 건너는 B와 F만 남는다.
    private static let words = Set(["B", "F"] + moving)
    /// 글자를 입력하는 칸에서 문서를 바꾸거나 커서를 옮길 수 있다.
    package var typing: Bool {
        let command = os == .windows ? mods.contains("Ctrl") || mods.contains("Alt") || key == "Insert" && mods.contains("Shift") : mods.contains("Cmd") || mods.contains("Ctrl") && !(mods.contains("Opt") ? Chord.words : Chord.editing).contains(key)
        let function = key.utf8.count > 1 && key.first == "F" && key.dropFirst().allSatisfy { $0.isASCII && $0.isNumber }
        return !command && key != "Esc" && !function
    }
    /// 한글 입력 상태에서 입력기가 가로챈다.
    package var composing: Bool { typing && key.utf8.count == 1 && ("A"..."Z").contains(key) }
    /// 운영체제가 쓰거나 되돌릴 수 없어 보내지 않는 조합
    package var blocked: Bool { Keys.blocked(self) }
    package var legend: [String] { (mods + [key]).map { Keys.label($0, os) } }
    package var text: String { (mods + [key]).joined(separator: "+") }
}

/// contract/keys.json
package enum Keys {
    private struct Key { let mac: UInt16?, windows: String, macos: String }
    private struct Table {
        var keys: [String: Key] = [:]
        var order: [String] = []
        var modLabels: [Os: [String: String]] = [:]
        var modCodes: [String: UInt16] = [:]
        var blockedKeys: Set<String> = []
        var blockedChords: [Os: Set<String>] = [:]
        var names: [UInt16: String] = [:]
    }
    private static let table: Table = {
        let j = Contract.read("keys.json"); var t = Table()
        guard j["format"]?.int == 1, let keys = j["keys"]?.map else { fatalError("keys.json") }
        for (name, row) in keys {
            guard let v = row.list, v.count == 6, let w = v[4].text, let m = v[5].text else { fatalError("keys.json \(name)") }
            let code = v[3].int.map(UInt16.init)
            t.keys[name] = Key(mac: code, windows: w, macos: m)
            if let code, t.names[code] == nil { t.names[code] = name }
        }
        for os in [Os.windows, .macos] {
            for (name, row) in j["modifiers"]?[os.id]?.map ?? [:] {
                t.modLabels[os, default: [:]][name] = row.list?.last?.text
                if os == .macos { t.modCodes[name] = row.list?.first?.int.map(UInt16.init) }
            }
            t.blockedChords[os] = Set((j["blocked"]?[os.id]?.list ?? []).compactMap(\.text))
        }
        t.blockedKeys = Set((j["blocked"]?["keys"]?.list ?? []).compactMap(\.text))
        return t
    }()

    static func blocked(_ c: Chord) -> Bool { table.blockedKeys.contains(c.key) || table.blockedChords[c.os]!.contains(c.text) }
    package static func exists(_ key: String, _ os: Os) -> Bool { table.keys[key].map { os == .windows || $0.mac != nil } ?? false }
    /// 모르는 이름이면 그대로
    package static func label(_ key: String, _ os: Os) -> String {
        if let m = table.modLabels[os]?[key] { return m }
        guard let k = table.keys[key] else { return key }
        return os == .windows || k.mac == nil ? k.windows : k.macos
    }
    /// macOS의 가상 키. 수정 키도 있다.
    package static func code(_ key: String) -> UInt16? { table.modCodes[key] ?? table.keys[key]?.mac }
    /// 글자 하나를 쓰는 키와 그 글자. 번호가 작은 것부터
    package static let characters: [(code: UInt16, text: String)] = table.keys.values.compactMap { k in k.mac.flatMap { k.macos.utf8.count == 1 ? ($0, k.macos.lowercased()) : nil } }.sorted { $0.0 < $1.0 }
    /// 실제 키보드에서 온 가상 키 → 이름. 모르는 키면 nil
    package static func name(_ code: UInt16) -> String? { table.names[code] }
}
