import DeckCore
import Foundation

/// 맥에 넣을 키 하나. flags는 그 순간 눌려 있는 수정 키의 비트다.
package struct Stroke: Equatable { package let code: UInt16, down: Bool, flags: UInt64 }

/// 자판의 글자 자리. 맥의 앱은 단축키를 글자로 찾으므로, 글자가 다른 자리에 있는 자판(Dvorak, AZERTY)에서는 그 글자가 있는 키를 눌러야 같은 명령이 된다.
/// 자리로만 누르면 AZERTY에서 되돌리기(Cmd+Z)가 창 닫기(Cmd+W)가 된다.
package struct KeyPlaces: Equatable {
    /// 표에 적힌 자리(ANSI) → 이 자판의 자리. 그대로인 것은 적지 않는다. nil이면 바로 누를 수 없는 글자다.
    private var plain: [UInt16: UInt16?] = [:], command: [UInt16: UInt16?] = [:]
    package init() {}
    /// read는 그 자리의 키를 눌렀을 때 나오는 글자. command면 Cmd를 누른 채다. 그때만 QWERTY가 되는 자판이 있다.
    package init(_ read: (_ code: UInt16, _ command: Bool) -> String?) { plain = KeyPlaces.map { read($0, false) }; command = KeyPlaces.map { read($0, true) } }

    /// 그 글자를 누를 자리. 이 자판에서 바로 누를 수 없으면 nil
    package func at(_ code: UInt16, command c: Bool) -> UInt16? { if let p = (c ? command : plain)[code] { return p }; return code }
    /// 눌린 자리에 있는 글자의 키. 표에 없는 글자면 nil
    package func from(_ place: UInt16, command c: Bool) -> UInt16? { let t = c ? command : plain; return t.first { $0.value == place }?.key ?? (t.keys.contains(place) ? nil : place) }

    /// 유럽과 일본의 키보드에만 있는 글자 키
    private static let more: [UInt16] = [10, 93, 94]
    private static func map(_ read: (UInt16) -> String?) -> [UInt16: UInt16?] {
        let all = Keys.characters, spots = all.map(\.code) + more, there = Dictionary(uniqueKeysWithValues: spots.map { ($0, read($0)?.lowercased() ?? "") })
        func spot(_ text: String) -> UInt16? { spots.first { there[$0] == text } }
        func digit(_ text: String) -> Bool { ("0"..."9").contains(text) }
        // 라틴 글자가 없거나 읽지 못한 자판이면 손대지 않는다.
        guard all.contains(where: { !digit($0.text) && $0.text >= "a" && spot($0.text) != nil }) else { return [:] }
        var out: [UInt16: UInt16?] = [:], held = Set<UInt16>()
        // 숫자를 Shift와 함께 쓰는 자판에서도 앱은 그 자리를 숫자로 받는다.
        for k in all where digit(k.text) && there[k.code] != k.text { if let p = spot(k.text) { out[k.code] = p } else { held.insert(k.code) } }
        for k in all where !digit(k.text) && there[k.code] != k.text {
            if let p = spot(k.text), !held.contains(p) { out[k.code] = p }
            // 그 자리에 다른 뜻이 있는 글자가 있으면 누르지 않는다. 엉뚱한 명령이 되는 것보다 낫다.
            else if let c = there[k.code], c.utf8.count == 1 { out[k.code] = .some(nil) }
        }
        return out
    }
}

/// 조합 하나를 진짜 키보드가 보내는 모습으로 푼다. 수정 키도 하나씩 누르고 거꾸로 뗀다. 수정 키의 비트만 실어 보내면 눌린 키를 스스로 세는 앱(Blender, 게임)이 알아보지 못한다.
package enum Strokes {
    /// 진짜 키보드의 사건에는 언제나 켜져 있다(NX_NONCOALSESCEDMASK).
    private static let plain: UInt64 = 0x100
    private static let pad: UInt64 = 0x200000, function: UInt64 = 0x800000
    private static let arrows: Set<UInt16> = [123, 124, 125, 126]
    /// Home, End, Page Up, Page Down, 앞으로 지우기
    private static let paging: Set<UInt16> = [115, 119, 116, 121, 117]
    private static let numbers: Set<UInt16> = [65, 82, 83, 84, 85, 86, 87, 88, 89, 91, 92]
    /// F1~F20
    private static let functions: Set<UInt16> = [122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111, 105, 107, 113, 106, 64, 79, 80, 90]

    /// 앱에 보내는 조합. 이 맥의 자판에 없는 키면 nil
    package static func of(_ c: Chord, _ places: KeyPlaces = KeyPlaces()) -> [Stroke]? {
        guard let code = Keys.code(c.key).flatMap({ places.at($0, command: c.mods.contains("Cmd")) }) else { return nil }
        // F 키에 fn의 비트를 싣지 않는다. 실으면 F11 같은 것을 맥이 가로채 바탕 화면을 보인다.
        return of(code, Modifier.all.filter { c.mods.contains($0.name) }, functions.contains(code) ? 0 : extra(code))
    }
    /// 맥이 듣는 단축키. 글자가 아니라 자리로 저장된다. flags는 시스템 설정에 저장된 모습(이름의 비트와 fn)이다.
    package static func of(_ code: UInt16, _ flags: UInt64) -> [Stroke] { of(code, Modifier.all.filter { flags & $0.both != 0 }, extra(code) | flags & function) }

    private static func extra(_ code: UInt16) -> UInt64 { arrows.contains(code) ? pad | function : paging.contains(code) || functions.contains(code) ? function : numbers.contains(code) ? pad : 0 }
    private static func of(_ code: UInt16, _ mods: [Modifier], _ extra: UInt64) -> [Stroke] {
        var flags = plain, all: [Stroke] = []
        for m in mods { flags |= m.both | m.one[0]; all.append(Stroke(code: m.codes[0], down: true, flags: flags)) }
        all += [Stroke(code: code, down: true, flags: flags | extra), Stroke(code: code, down: false, flags: flags | extra)]
        for m in mods.reversed() { flags &= ~(m.both | m.one[0]); all.append(Stroke(code: m.codes[0], down: false, flags: flags)) }
        return all
    }
}

/// 맥이 스스로 듣는 단축키. 번호는 시스템 설정이 저장하는 이름이고(com.apple.symbolichotkeys의 AppleSymbolicHotKeys), 사용자가 바꾼 조합과 끈 것을 따른다.
package enum SystemKey: Int, CaseIterable {
    /// Mission Control, 데스크탑 보기, 왼쪽·오른쪽 데스크탑으로, Spotlight, 골라서 화면 저장, 화면 기록의 고르는 창, 받아쓰기
    case overview = 32, desktop = 36, previous = 79, next = 81, search = 64, region = 30, video = 184, dictation = 164

    /// 사용자가 손대지 않았으면 목록에 없을 수 있다. 그때 쓰는 맥의 처음 값. 받아쓰기는 두 번 누르는 키라 조합이 아니다.
    private var first: (code: UInt16, flags: UInt64)? {
        switch self {
        case .overview: (126, 0x840000)
        case .desktop: (103, 0x800000)
        case .previous: (123, 0x840000)
        case .next: (124, 0x840000)
        case .search: (49, 0x100000)
        case .region: (21, 0x120000)
        case .video: (23, 0x120000)
        case .dictation: nil
        }
    }
    /// table은 저장된 목록 그대로. 껐거나 조합 하나로 누를 수 없는 것이면 nil
    package func strokes(_ table: [String: Any]?) -> [Stroke]? {
        guard let mine = table?["\(rawValue)"] as? [String: Any] else { return first.map { Strokes.of($0.code, $0.flags) } }
        guard (mine["enabled"] as? NSNumber)?.boolValue ?? true else { return nil }
        guard let value = mine["value"] as? [String: Any] else { return first.map { Strokes.of($0.code, $0.flags) } }
        guard value["type"] as? String == "standard", let p = (value["parameters"] as? [Any])?.compactMap({ ($0 as? NSNumber)?.int64Value }), p.count == 3, (0...127).contains(p[1]) else { return nil }
        return Strokes.of(UInt16(p[1]), UInt64(truncatingIfNeeded: p[2]) & 0xFF0000)
    }
}
