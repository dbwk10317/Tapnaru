/// 사용자가 이 컴퓨터의 키보드로 기록했거나 승인한 단축키. ref가 nil이면 어느 앱에서나 쓴다.
package struct UserKey: Equatable, Sendable, Jsonable, Parsable {
    package let chord: String, label: String, ref: String?
    package init(chord: String, label: String, ref: String? = nil) { self.chord = chord; self.label = label; self.ref = ref }
    package init(json j: Json) throws { chord = try j.need("chord"); label = try j.need("label"); ref = try j.may("ref") }
    package var json: Json { .object(["chord": chord, "label": label, "ref": ref]) }
}

/// 이 컴퓨터에서 앱 하나에 쓰는 동작표. 태블릿에 보내는 map과 실행 직전의 검사가 같은 값을 쓴다.
/// 화면에 보인 단축키와 실제로 보내는 단축키가 달라질 수 없다.
package final class Keymap {
    package let os: Os
    package var user = Ordered<UserKey>()
    /// 앱의 키 설정에서 읽은 값. 동작 → 단축키. 값이 nil이면 사용자가 그 단축키를 지웠다.
    private var changed: [String: String?] = [:]
    /// 맥이 아직 허용하지 않아 할 수 없는 일(PackAction.host)
    private var barred = Set<String>()
    package init(_ os: Os) { self.os = os }

    /// 달라졌으면 true
    package func set(_ changed: [String: String?]) -> Bool {
        if self.changed == changed { return false }
        self.changed = changed
        return true
    }
    /// 달라졌으면 true
    package func bar(_ deeds: Set<String>) -> Bool { defer { barred = deeds }; return barred != deeds }

    /// 제 표가 따로 있는 앱인가. 쓰기로 했거나 공통 동작의 조합이 다른 앱이다. 나머지는 모두 표 하나를 함께 쓴다.
    package static func apart(_ app: Focus.App) -> Bool { app.state == "active" || Packs.of(app.pack)?.common.isEmpty == false }

    package func items(_ app: Focus.App?, linked: Bool) -> Ordered<MapItem> {
        let active = app?.state == "active", own = active ? app?.pack : nil
        var result = Ordered<MapItem>()
        // 떨어져서 조종하는 동작은 표에 없다. 앞에 있는 앱과 상관없고 지금 모습은 live가 알려 준다.
        func add(_ p: Pack) { for (name, a) in p.actions where !a.far { let id = p.id + "." + name; result[id] = item(id, app?.pack, linked: linked && p.id == own)! } }
        if let p = Packs.of(own), p.id != "common" { add(p) }
        add(Packs.of("common")!)
        for (id, k) in user where k.ref == nil || active && k.ref == app?.ref { result[id] = Self.own(k, os) }
        return result
    }
    /// 기록한 뒤에 규칙이 바뀌어 이제는 보내면 안 되는 조합일 수도 있다.
    private static func own(_ k: UserKey, _ os: Os) -> MapItem {
        if let c = Chord(k.chord, os), !c.blocked { MapItem(chord: k.chord, via: "keys", label: k.label) } else { MapItem(chord: nil, via: "none", code: "unsupported_os", label: k.label) }
    }

    /// 문자 단축키로 보내거나 앱 안에서 실행하는 동작인가. 그러면 글자 칸과 한글 상태를 정확히 알아야 한다.
    package func typing(_ id: String, _ pack: String?, linked: Bool) -> Bool { Packs.action(id)?.command != true && item(id, pack, linked: linked).map(typing) ?? false }
    package func typing(_ i: MapItem) -> Bool { i.via == "link" || i.via == "keys" && Chord(i.chord!, os)?.typing == true }

    /// 이 동작을 pack의 앱에서 지금 어떤 방법으로 실행하는가. 모르는 동작이거나 표에 없는 동작이면 nil
    package func item(_ id: String, _ pack: String?, linked: Bool) -> MapItem? {
        if let u = user[id] { return Self.own(u, os) }
        guard let a = Packs.action(id), !a.far else { return nil }
        if let only = a.os, only != os.id { return MapItem(chord: nil, via: "none", code: "unsupported_os") }
        if let deed = a.host { return barred.contains(deed) ? MapItem(chord: nil, via: "none", code: "permission_denied") : MapItem(chord: nil, via: "host") }
        let usual = Packs.chord(id, pack, os)
        if !usual.here { return MapItem(chord: nil, via: "none", code: "not_in_app") }
        // 앱에서 바꿔 둔 단축키라도 읽을 수 없거나 보내면 안 되는 조합이면 없는 것으로 본다.
        var chord = changed[id] ?? usual.text
        if let c = chord, Chord(c, os)?.blocked != false { chord = nil }
        if a.link, linked { return MapItem(chord: chord, via: "link") }
        return chord != nil ? MapItem(chord: chord, via: "keys") : MapItem(chord: nil, via: "none", code: a.link ? "link_needed" : "unsupported_os")
    }
}

/// 실행 직전에 새로 읽은 이 컴퓨터의 상태. held는 키보드에서 지금 눌려 있는 수정 키, apps는 보관함의 앱 → 상태, recent는 최근 1초 동안 받은 명령 수,
/// lives는 떨어져서 조종하는 앱의 팩 → 지금 모습이다.
package struct Now {
    package let focus: Focus, input: Input, held: [String], apps: Ordered<String>, audio: AudioReport?, recent: Int, lives: Ordered<Live>
    package init(focus: Focus, input: Input, held: [String], apps: Ordered<String>, audio: AudioReport?, recent: Int, lives: Ordered<Live>) {
        self.focus = focus; self.input = input; self.held = held; self.apps = apps; self.audio = audio; self.recent = recent; self.lives = lives
    }
}

/// 명령을 실행하는 방법. 새로 생기면 실행하는 쪽이 받아 줄 때까지 빌드되지 않는다.
package enum Way: Equatable, Sendable { case keys(Chord), link, host, audio }

package enum Verdict: Equatable, Sendable {
    case run(Way)
    /// key는 눌려 있어서 막은 수정 키
    case no(String, key: String? = nil)
}

/// 명령을 실행하기 직전의 마지막 검사. 태블릿이 이미 같은 조건을 봤어도 여기서 처음부터 다시 본다.
/// 하나라도 다르면 실행하지 않는다. contract/vectors/gate.json이 기준이다.
package struct Gate {
    private let keymap: Keymap
    package init(_ keymap: Keymap) { self.keymap = keymap }

    /// lease는 자격 검사의 결과. nil이면 유효하다.
    package func judge(_ a: ToHost.Action, lease: String?, _ now: Now) -> Verdict {
        if let lease { return .no(lease) }
        if now.recent >= Limits.actionsPerSecond { return .no("rate_limited") }
        if a.name.hasPrefix("host.") { return host(a.name, a.args ?? .init(), now) }

        let known = a.name.contains(":") ? nil : Packs.action(a.name), mine = keymap.user[a.name]
        if let known, known.far { return far(known, a.name, a.args ?? .init(), now) }
        if known == nil, !a.name.hasPrefix("user.") { return .no("update_host") }
        if known == nil, mine == nil { return .no("not_approved") }
        let scope = known?.scope ?? (mine!.ref == nil ? "foreground" : "app")
        let focus = now.focus

        if scope != "host" {
            guard let app = focus.app, a.focus == focus.epoch else { return .no("focus_changed") }
            if app.state == "blocked" { return .no("app_blocked") }
            if scope == "app" {
                if known != nil ? app.pack != Packs.split(a.name).pack : mine!.ref != app.ref { return .no("focus_changed") }
                if app.state != "active" { return .no("not_approved") }
            }
            if a.map != focus.map { return .no("keys_changed") }
            // 열린 프로젝트가 없으면 받은 키를 버리는 앱이다. 사용자가 기록한 키는 바로 그 창에서 쓰려는 것일 수 있어 막지 않는다.
            if known != nil, scope == "app", focus.link == "on", focus.mode == nil, Packs.of(app.pack)?.blank == true { return .no("no_project") }
            if let modes = known?.modes {
                if focus.link == "on", a.mode != focus.modeEpoch || !modes.contains(mode(app.pack, focus.mode)) { return .no("mode_changed") }
                if focus.link == "lost" { return .no("link_lost") }
            }
        }

        let item = keymap.item(a.name, focus.app?.pack, linked: focus.link == "on" && scope == "app")!
        // 연동이 있어야만 하는 동작이다. 끊긴 것은 곧 돌아온다. 새로 깔라고 하지 않는다.
        if let code = item.code { return .no(code == "link_needed" && focus.link == "lost" ? "link_lost" : code) }
        if item.via == "host", scope == "host" { return .run(.host) }

        if let lock = now.input.lock { return .no(lock) }
        if item.via == "host" { return .run(.host) }
        // 앱 안에서 실행해도 열려 있던 글자 칸은 쓰던 글자를 잃을 수 있다. 한글 상태와 눌린 수정 키는 상관없다.
        if item.via == "link" { return now.input.text ? .no("text_input") : .run(.link) }
        guard let chord = Chord(item.chord!, keymap.os) else { return .no("unsupported_os") }
        if now.input.text, chord.typing, known?.command != true { return .no("text_input") }
        if now.input.ime, chord.composing, known?.command != true { return .no("ime_active") }
        if let key = now.held.first { return .no("modifiers_held", key: key) }
        return .run(.keys(chord))
    }

    /// 떨어져서 조종하는 동작. 그 앱이 앞에 있는지, 글자를 쓰는 중인지, 어떤 키가 눌려 있는지는 상관없다. 그 앱의 연동이 알려 준 모습만 본다.
    /// 뒤집으라는 말은 받지 않는다. 바라는 상태가 적혀 있어야 한다.
    private func far(_ known: Pack.Action, _ id: String, _ a: ToHost.Args, _ now: Now) -> Verdict {
        let (pack, name) = Packs.split(id)
        guard let live = now.lives[pack] else { return .no("link_off") }
        if live.link != "on" { return .no(live.code ?? (live.link == "none" ? "link_off" : "link_lost")) }
        let item = live.items[name]
        // 고르는 것에 붙은 까닭은 지금 내보낼 수 없다는 뜻이다. 다음에 내보내려고 올려 두는 것은 된다.
        if let code = item?.code, !(known.list && a.on == false) { return .no(code) }
        if known.list || known.lit != nil, a.on == nil { return .no("update_host") }
        if known.list, a.ref == nil { return .no("update_host") }
        if known.lit != nil, item?.on == nil { return .no("observing") }
        if known.list {
            if !live.list.contains(where: { $0.ref == a.ref }) { return .no("choice_gone") }
            // 다음에 내보내려고 올려 두는 자리는 그런 방식일 때만 있다.
            if a.on == false, live.next == nil { return .no("mode_changed") }
        }
        return .run(.link)
    }

    private func mode(_ pack: String?, _ state: String?) -> String { state.flatMap { s in Packs.of(pack)?.modes.first { $0.link?.contains(s) == true }?.id } ?? "" }

    private func host(_ name: String, _ a: ToHost.Args, _ now: Now) -> Verdict {
        func audio(_ ok: Bool, _ code: String) -> Verdict { ok ? .run(.audio) : .no(code) }
        let o = now.audio?.output.flatMap { $0.ref == a.ref && $0.gen == a.gen ? $0 : nil }
        let m = now.audio?.mic.flatMap { $0.ref == a.ref && $0.gen == a.gen ? $0 : nil }
        switch name {
        case "host.volume":
            guard let v = a.value, (0...100).contains(v) else { return .no("update_host") }
            return o.map { audio($0.canVolume, "output_no_volume") } ?? .no("endpoint_changed")
        case "host.mute": return a.on == nil ? .no("update_host") : o.map { audio($0.canMute, "output_no_volume") } ?? .no("endpoint_changed")
        case "host.mic": return a.on == nil ? .no("update_host") : m.map { audio($0.canMute, "mic_unreadable") } ?? .no("endpoint_changed")
        case "host.output":
            guard let now = now.audio, now.switchable else { return .no("output_switch_unsupported") }
            return audio(now.choices.contains { $0.ref == a.ref }, "endpoint_changed")
        case "host.output.open": return .run(.host)
        case "host.focus":
            return a.ref.flatMap { now.apps[$0] } == "active" ? .run(.host) : .no("not_approved")
        case "host.open":
            let state = a.ref.flatMap { now.apps[$0] }
            return state == "active" || state == "excluded" ? .run(.host) : .no("not_approved")
        default: return .no("update_host")
        }
    }
}
