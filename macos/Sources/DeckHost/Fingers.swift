import DeckCore
import Foundation

/// 키 하나를 혼자 눌렀다 뗐는지. 다른 키와 함께 누르거나 오래 누르면 아니다.
/// 직접 고르기를 확인하는 Shift는 이렇게 받아야 글자를 쓰거나 단축키를 누르다가 잘못 승인하지 않는다.
package struct Tap {
    private static let longest: Int64 = 1000
    private let keys: Set<UInt16>
    /// 지금 눌려 있는 다른 키
    private var others = Set<UInt16>(), at: Int64?, down = false

    /// keys는 같은 키로 치는 것들(왼쪽과 오른쪽 Shift)
    package init(_ keys: Set<UInt16>) { self.keys = keys }
    /// 새로 듣기 시작한다. held면 그 키가 이미 눌려 있다. 이번에 떼는 것은 세지 않는다.
    package mutating func reset(held: Bool) { others = []; at = nil; down = held }
    /// 참이면 지금 막 혼자 눌렀다 뗐다.
    package mutating func feed(_ key: UInt16, up: Bool, _ now: Int64) -> Bool {
        guard keys.contains(key) else { if up { others.remove(key) } else { others.insert(key) }; at = nil; return false }
        if !up { if !down { down = true; at = others.isEmpty ? now : nil }; return false }
        down = false; defer { at = nil }
        return at.map { now - $0 <= Tap.longest } ?? false
    }
}

/// 맥의 수정 키 하나. 순서는 단축키 표기와 같다. one은 그 키 하나가 눌려 있음을 나타내는 비트(IOLLEvent.h의 NX_DEVICE…KEYMASK)이고, both는 왼쪽과 오른쪽이 함께 쓴다.
struct Modifier {
    let name: String, codes: [UInt16], one: [UInt64], both: UInt64
    static let all = [
        Modifier(name: "Ctrl", codes: [59, 62], one: [0x1, 0x2000], both: 0x40000), Modifier(name: "Opt", codes: [58, 61], one: [0x20, 0x40], both: 0x80000),
        Modifier(name: "Shift", codes: [56, 60], one: [0x2, 0x4], both: 0x20000), Modifier(name: "Cmd", codes: [55, 54], one: [0x8, 0x10], both: 0x100000),
    ]
}

/// 눌린 키들을 조합 하나로 읽는다. 키의 번호는 맥의 가상 키다.
package struct Combination {
    /// 키 하나의 일. 떼거나 누른 것이 수정 키면 flags의 비트로 안다.
    package enum Stroke { case down(UInt16), up(UInt16), flags(UInt16, UInt64) }

    private static let order = Modifier.all.map(\.name)
    private static let modifiers = Dictionary(uniqueKeysWithValues: Modifier.all.flatMap { m in m.codes.indices.map { (m.codes[$0], (name: m.name, bit: m.one[$0], both: m.both)) } })
    private static let sides = modifiers.values.reduce(0) { $0 | $1.bit }

    private var held = Set<String>(), down = Set<UInt16>(), alone = false
    /// 기록하기 전부터 눌려 있던 수정 키
    private var before = Set<String>()
    private var places = KeyPlaces()
    package init() {}

    /// 눌려 있는 수정 키의 이름. 순서는 단축키 표기와 같다.
    package static func held(_ flags: UInt64) -> [String] { Modifier.all.filter { flags & $0.both != 0 }.map(\.name) }

    package mutating func reset(_ already: [String], _ places: KeyPlaces = KeyPlaces()) { held = []; down = []; alone = false; before = Set(already); self.places = places }

    /// swallow면 앱에 보내지 않는다. chord는 막 완성된 조합. 수정 키만 눌렀다 떼면 그 이름들이다.
    package mutating func feed(_ s: Stroke) -> (swallow: Bool, chord: String?) {
        switch s {
        case let .flags(code, flags):
            // Caps Lock과 fn은 조합에 쓰지 않는다. 그대로 보낸다.
            guard let (name, bit, both) = Combination.modifiers[code] else { return (false, nil) }
            // 다른 프로그램이 넣은 키에는 왼쪽과 오른쪽을 가르는 비트가 없다. 그때는 이름의 비트로 안다.
            let on = flags & Combination.sides != 0 ? flags & bit != 0 : flags & both != 0
            if on { if before.contains(name) { return (true, nil) }; held.insert(name); alone = true; return (true, nil) }
            // 기록하기 전부터 눌려 있던 키를 떼는 것은 앱도 알아야 한다. 막으면 앱에는 눌린 채로 남는다.
            if before.remove(name) != nil { return (false, nil) }
            let only = alone && held.contains(name) ? Combination.order.filter(held.contains).joined(separator: "+") : nil
            held.remove(name); alone = false
            return (true, only)
        case let .up(code): return (down.remove(code) != nil, nil)
        case let .down(code):
            alone = false
            guard down.insert(code).inserted else { return (true, nil) }                // 누르고 있어 되풀이됐다.
            // 이름이 없는 키(한/영, 음량 같은 것)는 기록하지 않고 그대로 보낸다.
            guard let key = places.from(code, command: held.contains("Cmd")).flatMap(Keys.name) else { down.remove(code); return (false, nil) }
            return (true, (Combination.order.filter(held.contains) + [key]).joined(separator: "+"))
        }
    }
}

/// 단축키를 기록하는 동안 이 컴퓨터의 키보드를 읽는다. 키가 앱에 갈지 그 자리에서 정해야 하므로 키를 엿듣는 스레드에서 바로 부른다.
package final class Recorder {
    private let lock = NSLock(), captured: (String) -> Void
    private var combination = Combination(), on = false

    /// captured는 조합 하나가 완성됐을 때 엿듣는 스레드에서 부른다.
    package init(_ captured: @escaping (String) -> Void) { self.captured = captured }
    /// held는 기록을 시작할 때 이미 눌려 있는 수정 키
    package func listen(_ on: Bool, held: [String], _ places: KeyPlaces = KeyPlaces()) { lock.lock(); defer { lock.unlock() }; if on, !self.on { combination.reset(held, places) }; self.on = on }
    /// 참이면 앱에 보내지 않는다.
    package func feed(_ s: Combination.Stroke) -> Bool {
        lock.lock(); guard on else { lock.unlock(); return false }
        let (swallow, chord) = combination.feed(s); lock.unlock()
        if let chord { captured(chord) }
        return swallow
    }
}
