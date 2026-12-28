/// 창과 프로그램이 함께 지키는 한계(contract/host-ui.ts의 HOST_LIMITS)
package enum HostLimits {
    package static let name = 32, nodes = 32, url = 400, log = 65536
}

/// 컴퓨터 창이 보여 줄 상태(contract/host-ui.ts의 HostState)와 그 창에서 온 사용자의 뜻(HostIntent).
/// 권한, 연동 설치, 상태 표시, 설정과 창의 모양은 운영체제마다 달라 프로그램이 채운다. pairing의 link는 프로그램이 QR 칸으로 바꾼다.
package final class HostScreen {
    private let host: Host, machine: Machine, includeAvailable: Bool
    private var shown: [String: Json] = [:]
    /// 긴 목록을 만들 때 쓴 것. 모두 그대로면 다시 만들지 않는다. 창에 보낼 것은 키를 판단하는 큐가 만들므로 앱의 그림을 매번 새로 엮으면 키가 늦는다.
    private var used: [String: Material] = [:]
    package init(_ host: Host, _ machine: Machine, includeAvailable: Bool = false) {
        self.host = host; self.machine = machine; self.includeAvailable = includeAvailable
    }

    /// 지금의 모든 구획. 새로 연 창에 보낸다.
    package func whole() -> Ordered<Json> {
        var m = Ordered<Json>()
        for name in Self.names { if let now = material(name) { used[name] = now }; let v = make(name); shown[name] = v; m[name] = timed(name, v) }
        return m
    }
    /// 앞의 whole이나 patch 뒤에 달라진 구획. 없으면 nil. 창이 닫혀 있으면(all이 거짓) 알림 영역과 작은 창이 쓰는 것만 본다.
    package func patch(all: Bool = true) -> Ordered<Json>? {
        var m = Ordered<Json>()
        for name in all ? Self.names : Self.brief {
            if let now = material(name) { if used[name]?.same(now) == true { continue }; used[name] = now }
            let v = make(name)
            if shown[name] != v { shown[name] = v; m[name] = timed(name, v) }
        }
        return m.isEmpty ? nil : m
    }

    private static let names = ["status", "devices", "pairing", "tablets", "apps", "approvals", "shortcuts", "recorder", "confirm", "log", "agents"], brief = ["status", "pairing", "recorder", "confirm"]
    private func make(_ name: String) -> Json {
        switch name {
        case "status": status(); case "devices": devices(); case "pairing": pairing(); case "tablets": tablets(); case "apps": apps()
        case "approvals": approvals(); case "shortcuts": shortcuts(); case "recorder": recorder(); case "confirm": confirm(); case "agents": .int(host.usageRevision); default: log()
        }
    }
    /// 목록이 달라지게 하는 모든 것. 짧은 구획은 만들어 견주는 것이 더 싸다.
    private struct Material {
        var states = Ordered<String>(), names = Ordered<String>(), keys = Ordered<UserKey>(), apps: [App] = [], entries: [Host.Entry] = [], words: [String?] = []
        func same(_ o: Material) -> Bool { states.same(o.states) && names.same(o.names) && keys.same(o.keys) && apps.same(o.apps) && entries.same(o.entries) && words == o.words }
    }
    private func material(_ name: String) -> Material? {
        let s = host.saved
        switch name {
        case "apps": return Material(states: s.apps, names: s.names, keys: s.user, apps: host.apps, words: s.apps.map { machine.icon($0.key) })
        case "approvals": return Material(names: s.names, keys: s.proposals, apps: host.apps, words: [machine.lang()])
        case "shortcuts": return Material(names: s.names, keys: s.user, apps: host.apps, words: [machine.lang()])
        case "log": return Material(entries: host.entries, words: [machine.card.name])
        default: return nil
        }
    }
    /// 기한은 절대 시각으로 견주고 보낼 때 남은 시간으로 바꾼다. 시간이 흐른 것만으로는 다시 보내지 않는다.
    private func timed(_ name: String, _ v: Json) -> Json {
        // 같은 측정값은 다시 보내지 않는다. 창을 다시 열면 그동안 지난 시간만 반영한다.
        if name == "agents" {
            return .list((host.currentAgents() ?? []).map { a in
                Json.whole(["id": a.id, "ageMs": a.ageMs, "limits": a.limits.map { l in
                    Json.whole(["minutes": l.minutes, "model": l.model, "used": l.used, "leftMs": l.leftMs])
                }])
            })
        }
        guard var m = v.map, let until = m["until"] else { return v }
        m["until"] = nil
        m["expiresInMs"] = until.int.map { .int(max(0, $0 - machine.now())) } ?? .null
        return .map(m)
    }

    private var os: Os { Os(id: machine.card.os) }
    private func reason(_ code: String?, app: String? = nil, key: String? = nil) -> Json? {
        code.map { .object(["code": $0, "params": Json.object(["host": machine.card.name, "app": app, "key": key.map { Keys.label($0, os) }])]) }
    }
    private func legend(_ c: Chord?) -> Json? { c.map { .object(["kind": "keys", "keys": $0.legend]) } }
    private func name(_ app: String?) -> String { app.map { ref in host.apps.first { $0.ref == ref }?.name ?? host.saved.names[ref] ?? ref } ?? Texts.anywhere.of(machine.lang()) }

    private func status() -> Json {
        let t = host.controller, lease = t.flatMap { host.lease(of: $0.id) }, up = t.map { host.up($0.id) } ?? false, usb = host.usb.usb
        let control = host.paused ? "paused" : lease?.holding.map { $0 == "manual" ? "manual" : "here" } ?? (up ? "elsewhere" : "none")
        let hub = host.usb.boundary.map { ($0.hub != nil ? usb.hub == "present" : usb.keyboard == "on_path") ? "here" : "away" } ?? "unknown"
        // 키보드가 저쪽에 있는 것은 정상이다. 그 밖의 이유로 제어하지 못할 때만 알린다.
        let look = up ? host.tabletLook : nil
        let why = control == "elsewhere" && lease?.why != "hub_left" ? lease?.why : nil
        return .whole(["computer": machine.card.name, "control": control, "reason": reason(why), "tablet": t.map { Json.object(["name": $0.name, "link": up ? "up" : "down", "skin": look?.skin, "dark": look?.dark]) }, "hub": hub, "network": machine.network()])
    }
    private func devices() -> Json {
        func one(_ role: String, _ present: Bool?, _ basis: Bool) -> Json { .whole(["role": role, "present": present, "basis": basis]) }
        guard let b = host.usb.boundary else { return .list([one("hub", nil, false), one("keyboard", nil, false)]) }
        var a: [Json] = []
        if b.hub != nil { a.append(one("hub", host.usb.usb.hub == "present", true)) }
        a.append(one("keyboard", host.usb.usb.keyboard == "on_path", b.hub == nil))
        if let speaker = host.usb.speaker { a.append(one("speaker", speaker, false)) }
        return .list(a)
    }
    private func pairing() -> Json {
        let w = host.window, o = host.last, compare = w?.theirs != nil
        return .whole([
            "step": compare ? "compare" : w != nil ? "open" : o?.step ?? "closed",
            "link": compare ? nil : w.map(host.link), "until": w?.until,
            "tablet": compare ? w!.tablet!.name : o?.tablet, "code": compare ? host.code(of: w!) : nil, "matched": compare && w!.yes,
            "reason": w == nil ? reason(o?.code) : nil,
        ])
    }
    private func tablets() -> Json { .list(host.saved.tablets.map { .whole(["id": $0.id, "name": $0.name, "role": $0.role, "link": host.up($0.id) ? "up" : "down", "pairedAt": $0.paired, "lastSeenAt": $0.seen]) }) }
    private func apps() -> Json {
        let installed = Dictionary(host.apps.map { ($0.ref, $0) }, uniquingKeysWith: { first, _ in first })
        var keys: [String: Int] = [:], rows: [Json] = []
        for k in host.saved.user.values { if let ref = k.ref { keys[ref, default: 0] += 1 } }
        func add(_ ref: String, _ state: String) {
            let a = installed[ref]
            let icon = state != "available" && a?.icon == true ? machine.icon(ref).map { "data:image/png;base64," + $0 } : nil
            rows.append(.whole([
                "ref": ref, "name": a?.name ?? host.saved.names[ref] ?? ref, "icon": icon, "state": state,
                "running": a?.running == true, "support": Packs.of(a?.pack)?.support ?? "template", "customKeys": keys[ref, default: 0],
            ]))
        }
        for (ref, state) in host.saved.apps where state != "available" { add(ref, state) }
        if includeAvailable { for a in host.apps where a.state == "available" { add(a.ref, "available") } }
        return .list(rows)
    }
    private func approvals() -> Json { .list(host.saved.proposals.map { id, k in .whole(["id": id, "app": name(k.ref), "label": k.label, "legend": legend(Chord(k.chord, os))]) }) }
    private func shortcuts() -> Json { .list(host.saved.user.map { id, k in .whole(["id": id, "ref": k.ref, "app": name(k.ref), "label": k.label, "legend": legend(Chord(k.chord, os))]) }) }
    private func recorder() -> Json {
        guard let r = host.recording else { return .null }
        return .whole(["app": name(r.ref), "label": r.label, "state": r.code != nil ? "rejected" : r.chord != nil ? "captured" : "waiting", "legend": legend(r.chord), "reason": reason(r.code), "until": r.until])
    }
    private func confirm() -> Json {
        for t in host.saved.tablets { if let until = host.lease(of: t.id)?.confirmBy { return .whole(["tablet": t.name, "key": Host.confirmKey, "shared": !host.usb.keyboards.isEmpty, "until": until]) } }
        return .null
    }
    private func log() -> Json {
        .list(host.entries.map { e in
            func with(_ s: String) -> String { e.app.map { "\(s) · \($0)" } ?? s }
            return .whole(["id": String(e.id), "at": e.at, "kind": e.kind, "text": e.text.applying(with), "result": e.result, "reason": reason(e.code, app: e.app, key: e.key)])
        })
    }

    /// 창에서 온 사용자의 뜻. 여기서 정하지 않는 것(설정, 연동, 창)이면 false
    package func intent(_ o: Json) -> Bool {
        func text(_ name: String) -> String { o[name]?.text ?? "" }
        func flag(_ name: String) -> Bool { o[name]?.bool ?? false }
        switch text("t") {
        case "control.pause": host.pause(flag("on"))
        // 이미 열려 있으면 그대로 둔다. 새로 열면 태블릿이 읽고 있던 QR과 비교하던 숫자가 못 쓰게 된다.
        case "pair.open": if !host.pairingOpen { host.openPairing() }
        case "pair.close": host.closePairing()
        case "pair.match": host.match(flag("same"))
        case "tablet.role": if ["control", "observe"].contains(text("role")) { host.role(text("id"), text("role")) }
        case "tablet.remove": host.remove(text("id"))
        case "app.state": if ["active", "excluded", "blocked"].contains(text("state")) { host.setApp(text("ref"), text("state")) }
        case "approval": host.approve(text("id"), flag("allow"))
        case "approval.all": for id in host.saved.proposals.keys { host.approve(id, flag("allow")) }
        case "shortcut.remove": host.forget(text("id"))
        case "recorder.accept": if let c = host.recording?.chord { host.recorded(c.text) }
        case "recorder.retry": host.retry()
        case "recorder.cancel": host.recordDenied()
        case "confirm.deny": host.confirm(false)
        default: return false
        }
        return true
    }
}
