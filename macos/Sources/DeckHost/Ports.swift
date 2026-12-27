import DeckCore
import Foundation

/// 지금 꽂혀 있는 USB 장치. 물을 때마다 맥의 목록을 새로 읽어 견주고, 달라졌을 때만 나무를 다시 만든다.
/// 알림은 다시 볼 때를 알려 줄 뿐이다. 알림이 빠져도 다음에 물을 때 바로 안다.
package final class Ports {
    /// 장치 하나. 맥이 말한 그대로다. at은 꽂힌 자리(locationID: 맨 위 두 자리가 버스이고 그 아래로 한 자리가 포트 하나), parts는 장치가 가진 기능의 종류
    package struct Fact: Equatable {
        package struct Part: Equatable { package let kind: Int, sub: Int, way: Int, name: String; package init(_ kind: Int, _ sub: Int, _ way: Int, _ name: String = "") { self.kind = kind; self.sub = sub; self.way = way; self.name = name } }
        package let at: UInt32, vendor: Int, product: Int, kind: Int, serial: String, name: String, parts: [Part]
        package init(at: UInt32, vendor: Int, product: Int, kind: Int, serial: String = "", name: String = "", parts: [Part]) { self.at = at; self.vendor = vendor; self.product = product; self.kind = kind; self.serial = serial; self.name = name; self.parts = parts }
    }
    /// 소리 장치가 USB의 어디에 있는가를 찾는 실마리. id는 CoreAudio의 UID, name은 장치의 이름
    package struct Voice: Equatable { package let id: String, name: String, plays: Bool; package init(id: String, name: String, plays: Bool) { self.id = id; self.name = name; self.plays = plays } }

    private let about: (UInt64) -> Fact?
    private var known: [UInt64: (id: String, fact: Fact)] = [:], entries: [UInt64] = [], stale = true, voices: [Voice] = []
    private var again = Set<String>()
    /// 기능이 아직 보이지 않는 장치가 있다. 막 꽂혔다. 알림을 놓쳐도 보일 때까지 다시 본다.
    private var raw = false
    package private(set) var nodes: [UsbNode] = []

    /// about은 장치 하나를 읽는다. 막 떨어졌으면 nil
    package init(_ about: @escaping (UInt64) -> Fact?) { self.about = about }

    /// 장치나 그 기능이 붙거나 떨어졌다. 기능은 장치보다 조금 늦게 나타난다.
    package func stir() { stale = true }
    /// 지난번에 물은 뒤로 떨어졌다가 같은 자리에 다시 붙은 장치. 자리만 견주면 놓친다.
    package var waiting: Bool { !again.isEmpty }
    package func replugged() -> Set<String> { defer { again = [] }; return again.intersection(nodes.map(\.id)) }

    /// entries는 지금 꽂혀 있는 장치의 번호. 꽂힐 때마다 새 번호가 붙는다. voices는 USB로 이어진 소리 장치
    package func read(_ entries: [UInt64], _ voices: [Voice]) -> [UsbNode] {
        if !stale, !raw, entries == self.entries, voices == self.voices { return nodes }
        let before = Dictionary(known.map { ($1.id, $0) }) { a, _ in a }
        var next: [UInt64: (id: String, fact: Fact)] = [:], used = Set<String>()
        for e in entries.sorted() {
            guard let f = known[e].flatMap({ stale || Ports.bare($0.fact) ? nil : $0.fact }) ?? about(e) else { continue }
            var id = "\(Ports.hex(f.at))|\(Ports.product(f))"; if !used.insert(id).inserted { id += "|\(e)"; used.insert(id) }
            next[e] = (id, f)
            if let old = before[id], old != e { again.insert(id) }
        }
        stale = false; self.entries = entries; self.voices = voices; known = next; raw = next.values.contains { Ports.bare($0.fact) }
        let all = next.values.sorted { $0.id < $1.id }, spots = Dictionary(all.map { ($0.fact.at, $0.id) }) { a, _ in a }
        nodes = all.map { d in
            let mine = voices.filter { Ports.place($0, all) == d.id }
            return UsbNode(id: d.id, parent: Ports.up(d.fact.at, spots), product: Ports.product(d.fact), kinds: Ports.kinds(d.fact, plays: mine.contains(where: \.plays), records: mine.contains { !$0.plays }))
        }
        return nodes
    }
    /// 소리 장치가 달린 USB 장치. USB가 아니면 nil
    package func place(of v: Voice) -> String? { Ports.place(v, known.values.sorted { $0.id < $1.id }) }
    /// 꽂힌 자리로 찾는다(키보드는 자기가 꽂힌 자리를 말해 준다).
    package func place(at: UInt32) -> String? { known.values.filter { $0.fact.at == at }.map(\.id).min() }

    // ── 뜻을 읽기 ──

    package static func hex(_ n: UInt32) -> String { String(n, radix: 16, uppercase: true) }
    private static func four(_ n: Int) -> String { let s = String(n & 0xFFFF, radix: 16, uppercase: true); return String(repeating: "0", count: 4 - s.count) + s }
    private static func product(_ f: Fact) -> String { "\(four(f.vendor)):\(four(f.product))" }

    private static func bare(_ f: Fact) -> Bool { f.kind != 9 && f.parts.isEmpty }

    /// 위쪽의 허브. 컴퓨터에 바로 꽂혀 있으면 nil. 자리의 마지막 한 자리를 지우면 위쪽 허브의 자리다.
    private static func up(_ at: UInt32, _ spots: [UInt32: String]) -> String? {
        for shift in stride(from: UInt32(0), to: 24, by: 4) where at >> shift & 0xF != 0 { let above = at & ~(0xF << shift); return above & 0xFFFFFF == 0 ? nil : spots[above] }
        return nil
    }
    private static func kinds(_ f: Fact, plays: Bool, records: Bool) -> Set<String> {
        func has(_ kind: Int, _ sub: Int? = nil, _ way: Int? = nil) -> Bool { f.parts.contains { $0.kind == kind && (sub == nil || $0.sub == sub) && (way == nil || $0.way == way) } }
        var all = Set<String>()
        if f.kind == 9 || has(9) { all.insert("hub") }
        if has(3, 1, 1) { all.insert("keyboard") }
        if has(3, 1, 2) { all.insert("mouse") }
        // 웹캠의 마이크는 스피커가 아니다.
        if has(1), !has(14), plays || !records { all.insert("speaker") }
        // 안드로이드 기기: 파일 전송(사진 장치의 규격이나 제조사 규격에 MTP라는 이름)이나 USB 디버깅
        if has(6, 1, 1) || has(255, 66, 1) || f.parts.contains(where: { $0.kind == 255 && $0.name.uppercased().contains("MTP") }) { all.insert("tablet") }
        return all
    }
    /// USB 소리 장치의 UID에는 "종류:제조사:이름:일련번호나 꽂힌 자리:번호"가 들어 있다. 자리, 일련번호, 이름의 차례로 맞춰 본다.
    private static func place(_ v: Voice, _ all: [(id: String, fact: Fact)]) -> String? {
        // 장치가 말하는 글은 앞뒤에 빈칸이 붙어 있기도 하다. 자리는 수로 견준다. 버스의 번호가 작으면 맨 앞의 0을 적기도 하고 빼기도 한다.
        func bare(_ s: some StringProtocol) -> String { s.trimmingCharacters(in: .whitespacesAndNewlines) }
        let words = v.id.split(separator: ":").map(bare), able = all.filter { $0.fact.parts.contains { $0.kind == 1 } }
        if let d = able.first(where: { d in words.contains { $0.utf8.count <= 8 && UInt32($0, radix: 16) == d.fact.at } }) { return d.id }
        if let d = able.first(where: { let s = bare($0.fact.serial); return !s.isEmpty && words.contains(s) }) { return d.id }
        let called = bare(v.name), named = able.filter { let n = bare($0.fact.name); return !n.isEmpty && (n == called || words.contains(n)) }
        return named.count == 1 ? named[0].id : nil
    }
}
