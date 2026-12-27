/// USB 장치 하나. 여러 인터페이스로 보이는 장치는 하나로 묶는다.
/// id는 이 컴퓨터에서의 자리와 제품을 합친 값, product는 제품만의 값이다. 둘 다 밖으로 내보내지 않는다.
package struct UsbNode: Equatable, Sendable, Parsable {
    package let id: String, parent: String?, product: String, kinds: Set<String>
    package init(id: String, parent: String?, product: String, kinds: Set<String>) { self.id = id; self.parent = parent; self.product = product; self.kinds = kinds }
    package init(json j: Json) throws { id = try j.need("id"); parent = try j.may("parent"); product = try j.need("product"); kinds = Set(try j.need("kinds") as [String]) }
    func has(_ kind: String) -> Bool { kinds.contains(kind) }
}

/// 교정으로 정한 기준. 이 컴퓨터에만 저장한다. hub는 통째로 움직이는 허브이고 basis가 keyboard면 nil이다.
package struct Boundary: Equatable, Sendable, Jsonable, Parsable {
    /// only는 교정할 때 이 컴퓨터에 같은 제품이 따로 없었다는 뜻이다. 그러면 자리가 달라져도 알아본다(노트북의 다른 포트에 꽂은 경우).
    package struct Device: Equatable, Sendable, Jsonable, Parsable {
        package let id: String, product: String, only: Bool
        package init(id: String, product: String, only: Bool) { self.id = id; self.product = product; self.only = only }
        package init(json j: Json) throws { id = try j.need("id"); product = try j.need("product"); only = try j.need("only") }
        package var json: Json { .object(["id": id, "product": product, "only": only]) }
    }
    package let cal: String, basis: String, keyboards: [Device], speakers: [Device], hub: Device?
    package init(cal: String, basis: String, keyboards: [Device], speakers: [Device], hub: Device?) { self.cal = cal; self.basis = basis; self.keyboards = keyboards; self.speakers = speakers; self.hub = hub }
    package init(json j: Json) throws { cal = try j.need("cal"); basis = try j.need("basis"); keyboards = try j.need("keyboards"); speakers = try j.need("speakers"); hub = try j.may("hub") }
    package var json: Json { .object(["cal": cal, "basis": basis, "keyboards": keyboards, "speakers": speakers, "hub": hub]) }
}

/// 공유 장치가 지금 이 컴퓨터에 있는지 본다. 교정하는 동안에는 무엇이 함께 움직이는지 찾는다.
/// 시각은 이 컴퓨터의 단조 시계. contract/vectors/usb.json이 기준이다.
package final class UsbWatch {
    private let report: (CalReport) -> Void, save: (Boundary) -> Void
    private var tree: [UsbNode] = []
    private var gen: Int64 = 0
    package private(set) var boundary: Boundary?
    package private(set) var usb: Usb
    /// 교정한 자리에 지금 있는 공유 키보드들의 id
    package private(set) var keyboards: [String] = []

    package init(_ saved: Boundary?, report: @escaping (CalReport) -> Void, save: @escaping (Boundary) -> Void) {
        boundary = saved; usb = Usb(cal: saved?.cal, gen: 0, hub: "unknown", keyboard: "unknown")
        self.report = report; self.save = save
    }

    /// 공유 스피커가 지금 붙어 있는가. 교정에서 찾지 못했으면 nil
    package var speaker: Bool? { boundary.flatMap { b in b.speakers.isEmpty ? nil : b.speakers.contains { Self.find($0, tree) != nil } } }
    /// 지금 붙어 있는 공유 스피커의 id
    package var speakerId: String? { boundary?.speakers.lazy.compactMap { [tree] in Self.find($0, tree) }.first?.id }
    /// 공유 장치가 이 컴퓨터에 와 있으니 공유 스피커도 있어야 한다.
    package var speakerDue: Bool { boundary.map { !$0.speakers.isEmpty && (usb.hub == "present" || $0.hub == nil && usb.keyboard == "on_path") } ?? false }

    /// 장치 목록을 새로 읽었다. replugged는 그 사이 떨어졌다 다시 붙은 장치의 id. 목록이 같아도 연결은 끊겼던 것이다.
    /// 돌려주는 값은 usb가 달라졌는지다.
    @discardableResult
    package func seen(_ next: [UsbNode], _ now: Int64, replugged: Set<String> = []) -> Bool {
        let before = tree
        if replugged.isEmpty, before == next { return false }
        tree = next
        let moved: Bool
        if let b = boundary {
            let id = Self.basis(b, next)
            moved = Self.basis(b, before) != id || id.map(replugged.contains) == true
        } else {
            func watched(_ n: UsbNode) -> Bool { n.has("hub") || n.has("keyboard") }
            moved = Set(before.filter(watched).map(\.id)) != Set(next.filter(watched).map(\.id)) || next.contains { replugged.contains($0.id) && watched($0) }
        }
        if moved { gen += 1 }
        if run?.old(now) == true { run = nil }
        if let r = run, r.changed(now) { say(r) }
        return refresh()
    }

    private func refresh() -> Bool {
        let next: Usb
        if let b = boundary {
            let hub = Self.hub(b, tree)
            if hub == nil, b.hub != nil { keyboards = [] } else {
                let here = hub.map { Self.under($0.id, tree) }
                keyboards = b.keyboards.compactMap { k in here == nil ? Self.find(k, tree) : here!.first { $0.product == k.product } }.map(\.id).distinct()
            }
            let off = hub != nil && tree.contains { n in b.keyboards.contains { $0.product == n.product } }
            next = Usb(cal: b.cal, gen: gen, hub: b.hub == nil ? "unknown" : hub != nil ? "present" : "absent", keyboard: !keyboards.isEmpty ? "on_path" : off ? "off_path" : "absent")
        } else { next = Usb(cal: nil, gen: gen, hub: "unknown", keyboard: "unknown") }
        defer { usb = next }
        return next != usb
    }

    private static func basis(_ b: Boundary, _ t: [UsbNode]) -> String? { b.hub != nil ? hub(b, t)?.id : b.keyboards.lazy.compactMap { find($0, t) }.first?.id }
    private static func find(_ d: Boundary.Device, _ t: [UsbNode]) -> UsbNode? { t.first { $0.id == d.id } ?? (d.only ? t.first { $0.product == d.product } : nil) }
    /// 다른 포트에 꽂힌 허브는 교정한 키보드까지 그 아래에 있어야 같은 허브로 본다. 나중에 산 같은 허브에 속지 않는다.
    private static func hub(_ b: Boundary, _ t: [UsbNode]) -> UsbNode? {
        guard let d = b.hub else { return nil }
        if let h = t.first(where: { $0.id == d.id }) { return h }
        return d.only ? t.first { h in h.product == d.product && under(h.id, t).contains { n in b.keyboards.contains { $0.product == n.product } } } : nil
    }
    fileprivate static func under(_ root: String, _ nodes: [UsbNode]) -> [UsbNode] {
        let parents = Dictionary(nodes.map { ($0.id, $0.parent) }) { $1 }
        return nodes.filter { n in
            var p = n.parent
            while let q = p { if q == root { return true }; p = parents[q] ?? nil }
            return false
        }
    }

    // ── 교정 ──

    private var run: Run?
    package var wakeAt: Int64? { run?.settleAt }

    package func begin(_ id: String, _ now: Int64) { run = Run(id, tree, now) }
    package func mark(_ id: String, _ leg: Int, _ now: Int64) { if let r = run, r.id == id { r.mark(leg, tree, now); say(r) } }
    package func tick(_ now: Int64) { if let r = run, r.tick(tree, now) { say(r) } }
    /// 통과했으면 기준을 저장한다. 그 밖에는 앞서 쓰던 기준을 그대로 둔다.
    @discardableResult
    package func end(_ id: String, accept: Bool, basis: String) -> Bool {
        guard let r = run, r.id == id else { return false }
        run = nil
        guard accept, let b = r.boundary(basis) else { return false }
        boundary = b; save(b)
        return refresh()
    }
    private func say(_ r: Run) { report(r.report(tree)) }

    /// 교정 한 번. 구간마다 앞 구간이 끝났을 때의 모습과 견준다. changed와 tick은 태블릿에 알려야 하면 true를 준다.
    private final class Run {
        let id: String
        private var leg = 0
        private var from: [UsbNode]
        /// 마지막으로 조용했을 때의 모습. 구간은 이 모습에서 끝난다. 다음 전환이 일찍 시작돼도 섞이지 않는다.
        private var calm: [UsbNode]
        /// 지금 모습이 calm인가
        private var still = true
        /// 지금까지의 모든 구간에서 빠짐없이 오간 장치
        private var moving: Ordered<UsbNode>?
        private let startedAt: Int64
        private var changedAt: Int64
        init(_ id: String, _ tree: [UsbNode], _ at: Int64) { self.id = id; from = tree; calm = tree; startedAt = at; changedAt = at }

        var settleAt: Int64? { still ? nil : changedAt + Limits.settle }
        func old(_ now: Int64) -> Bool { now - startedAt > Limits.cal }
        func changed(_ now: Int64) -> Bool { changedAt = now; still = false; return leg > 0 }
        func tick(_ tree: [UsbNode], _ now: Int64) -> Bool { settle(tree, now) && leg > 0 }
        private func settle(_ tree: [UsbNode], _ now: Int64) -> Bool {
            guard !still, now >= changedAt + Limits.settle else { return false }
            calm = tree; still = true
            return true
        }

        /// 새 구간. 같은 번호가 다시 오면(다시 이어졌다) 견주는 모습은 그대로 두고 지금 모습만 다시 알린다.
        func mark(_ next: Int, _ tree: [UsbNode], _ now: Int64) {
            if next > leg {
                if leg > 0 { moving = together(calm); from = calm }
                leg = next
            }
            _ = settle(tree, now)
        }

        private func gained(_ to: [UsbNode]) -> [UsbNode] { to.filter { n in !from.contains { $0.id == n.id } } }
        private func lost(_ to: [UsbNode]) -> [UsbNode] { from.filter { n in !to.contains { $0.id == n.id } } }
        private func together(_ to: [UsbNode]) -> Ordered<UsbNode> {
            let changed = Self.map(gained(to) + lost(to))
            return moving?.keeping { changed[$0.key] != nil } ?? changed
        }
        /// 키보드와 같은 때에 붙고 같은 때에 떨어진 장치만. 공유 장치가 떠날 때 나타나는 것은 다른 일로 움직인 것이다.
        private func shared(_ to: [UsbNode]) -> Ordered<UsbNode> {
            let all = together(to), here = Set(to.map(\.id)), keyboards = all.values.filter { $0.has("keyboard") }
            guard let key = keyboards.first(where: { Self.top($0, all) != nil }) ?? keyboards.first else { return all }
            return all.keeping { here.contains($0.key) == here.contains(key.id) }
        }
        /// 키보드 위쪽에서 함께 움직인 허브 가운데 가장 위의 것
        private static func top(_ keyboard: UsbNode, _ among: Ordered<UsbNode>) -> UsbNode? {
            var top: UsbNode?, h = keyboard
            while let p = h.parent, let up = among[p] { if up.has("hub") { top = up }; h = up }
            return top
        }
        private static func top(_ among: Ordered<UsbNode>) -> UsbNode? { among.values.lazy.filter { $0.has("keyboard") }.compactMap { top($0, among) }.first }
        private static func map(_ nodes: [UsbNode]) -> Ordered<UsbNode> { var m = Ordered<UsbNode>(); for n in nodes { m[n.id] = n }; return m }

        func report(_ tree: [UsbNode]) -> CalReport {
            let m = shared(tree)
            func has(_ kind: String) -> Bool? { m.isEmpty ? nil : m.values.contains { $0.has(kind) } }
            return CalReport(run: id, leg: leg, settled: still, gained: Self.count(gained(tree)), lost: Self.count(lost(tree)), hub: m.isEmpty ? nil : Self.top(m) != nil, keyboard: has("keyboard"), speaker: has("speaker"), tablet: has("tablet"))
        }
        private static func count(_ nodes: [UsbNode]) -> CalCount {
            func of(_ kind: String) -> Int { nodes.filter { $0.has(kind) }.count }
            return CalCount(hub: of("hub"), keyboard: of("keyboard"), mouse: of("mouse"), speaker: of("speaker"), other: nodes.filter { $0.kinds.isDisjoint(with: ["hub", "keyboard", "mouse", "speaker"]) }.count)
        }

        func boundary(_ basis: String) -> Boundary? {
            let m = shared(calm), all = calm + lost(calm)
            func device(_ n: UsbNode) -> Boundary.Device { .init(id: n.id, product: n.product, only: !all.contains { $0.product == n.product && m[$0.id] == nil }) }
            let hub = basis == "hub" ? Self.top(m) : nil
            if basis == "hub", hub == nil { return nil }
            let keyboards = (hub.map { UsbWatch.under($0.id, m.values) } ?? m.values).filter { $0.has("keyboard") }.map(device)
            if keyboards.isEmpty { return nil }
            return Boundary(cal: id, basis: basis, keyboards: keyboards, speakers: m.values.filter { $0.has("speaker") }.map(device), hub: hub.map(device))
        }
    }
}

extension Array where Element: Hashable {
    /// 처음 나온 것만 순서대로
    func distinct() -> [Element] { var seen = Set<Element>(); return filter { seen.insert($0).inserted } }
}
