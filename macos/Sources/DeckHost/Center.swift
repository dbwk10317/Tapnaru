import DeckCore
import Dispatch
import Foundation

/// 메뉴 막대와 창. 화면 스레드(ui)에서만 쓴다. 판단하는 줄이 준 구획과 프로그램이 채우는 구획(허용, 연동, 지켜보기, 설정)을 모아 두고 열린 창에 나눠 준다.
/// 사용자의 뜻 가운데 프로그램에 관한 것은 여기서 하고 나머지는 판단하는 줄에 넘긴다.
package final class Center {
    private static let views: Set = ["overview", "tablets", "apps", "monitor", "settings", "log"]
    /// 창이 이 시간(ms) 안에 이 횟수를 넘겨 죽으면 다시 띄우지 않는다.
    private static let falls = 3, lately: Int64 = 60_000

    /// 창 하나. awake는 화면이 준비됐다고 했다는 뜻이고, live는 첫 상태를 보냈다는 뜻이다. live부터 달라진 구획을 보낸다.
    private final class Seat { let small: Bool; var view: View!, awake = false, live = false; init(_ small: Bool) { self.small = small } }

    private let ui: DispatchQueue, shell: Shell, body: Body
    /// 화면이 이만큼(ms) 지나도 준비됐다고 하지 않으면 죽은 것으로 본다. 화면의 파일이 빠졌거나 읽히지 않으면 아무 알림도 없이 빈 창으로 남는다.
    private let patience: Int
    /// 마지막으로 받은 구획과 마지막으로 채운 구획
    private var now = Ordered<Json>(), own = Ordered<Json>()
    private var skin = "silver", synced = false
    private var theme: Theme, main: Seat?, overlay: Seat?, view = "overview"
    private var notice: String?, grid: (link: String, json: Json)?, fell: [Int64] = []
    private var full = false, asking = false, over = false
    /// 창이 닫힌 채로 등록의 숫자를 비교하고 있다. 끝났다는 것까지 작은 창이 보여 준다.
    private var comparing = false
    /// 작은 창을 띄우지 못했다. 지금 답할 일이 끝날 때까지 다시 띄우지 않는다.
    private var blind = false

    private var lang: String { App.lang(body.setup.now.lang) }
    private var seats: [Seat] { [main, overlay].compactMap { $0 } }
    private func say(_ id: String) -> String { App.say(id).of(lang) }

    package init(_ ui: DispatchQueue, _ shell: Shell, _ body: Body, patience: Int = 15_000) {
        self.ui = ui; self.shell = shell; self.body = body; self.patience = patience; theme = shell.theme
        _ = applyTheme()
        bar()                                                                                    // 알리는 글은 메뉴 막대의 아이콘에 붙는다. 아이콘을 먼저 만든다.
        if body.fell { notice = "restarted"; shell.say(say("restarted")) }
        refresh()
        body.vault.failed.listen { [weak self] in self?.later { $0.notify("saveFailed") } }
        body.changed.listen { [weak self] in self?.later { $0.refresh() } }
        body.setup.listen { [weak self] in self?.later { _ = $0.applyTheme(); $0.meta(); $0.refresh() } }
        body.runner.loop.post { [weak self, body] in body.runner.show = { p in self?.later { $0.merge(p) } } }
    }
    /// 창의 자리를 저장하고 모두 닫는다. 태블릿에는 끝난다고 알린다.
    package func end() {
        if over { return }
        keep(); over = true; for s in seats { s.view.close() }; main = nil; overlay = nil; shell.bar(nil); body.end()
    }
    private func later(_ work: @escaping (Center) -> Void) { ui.async { [weak self] in if let self, !over { work(self) } } }

    // ── 받은 것을 나눠 준다 ──

    private func merge(_ patch: Ordered<Json>) {
        var patch = patch
        if let p = patch["pairing"] { patch["pairing"] = squares(p) }
        for (name, v) in patch { now[name] = v }
        if patch["status"] != nil, applyTheme() { meta() }
        send(patch); bar(); prompt()
    }
    /// 등록 주소를 QR 칸으로 바꾼다.
    private func squares(_ pairing: Json) -> Json {
        guard var m = pairing.map else { return pairing }
        let link = m["link"]?.text; m["link"] = nil
        if let link { if grid?.link != link { grid = Qr.encode(link).map { (link, Json.object(["size": $0.size, "cells": $0.cells])) } } } else { grid = nil }
        m["qr"] = grid?.json ?? .null
        return .map(m)
    }
    private func send(_ patch: Ordered<Json>, to one: Seat? = nil) {
        let all = one.map { [$0] } ?? seats.filter(\.live); if all.isEmpty { return }
        let line = Json.object(["m": "state", "patch": Json.map(patch)]).line; for s in all { s.view.post(line) }
    }

    /// 프로그램이 채우는 구획 가운데 달라진 것을 보낸다.
    private func refresh() {
        let s = body.setup.now, board = body.board
        if body.door.full != full { full.toggle(); if full { notify("portsBusy") } else if notice == "portsBusy" { notice = nil } }
        func both(_ id: String) -> Json { Center.both(App.say(id)) }
        let next: [(String, Json)] = [
            ("permissions", .list(shell.lacking().map { p in
                .object(["id": p.id, "state": p.again ? "restart" : "missing", "title": both(p.title), "why": both(p.why), "required": p.needed])
            })),
            ("links", .list(board.cards.map { c in
                .whole(["id": c.id, "name": c.name, "state": c.state, "version": c.version, "appVersion": c.appVersion, "steps": c.steps.map(Center.both), "action": c.action])
            })),
            ("monitor", .object(["metrics": s.metrics, "nodes": s.nodes.map { n in Json.object(["id": n.id, "name": n.name, "kind": n.kind, "state": board.nodes.first { $0.id == n.id }?.state ?? "unknown"]) }])),
            ("settings", .whole(["autostart": shell.autostart, "lang": s.lang, "skin": s.skin, "appearance": s.appearance, "showInTray": s.tray, "workFolder": s.folder.map(Center.name), "firewall": nil])),
            ("notice", notice.map { .object(["id": $0, "text": both($0), "tone": "warn"]) } ?? .null),
        ]
        var changed = Ordered<Json>(); for (name, v) in next where own[name] != v { own[name] = v; changed[name] = v }
        if !changed.isEmpty { send(changed) }
        bar()
    }
    private static func both(_ t: Text) -> Json { t.json }
    private static func name(_ path: String) -> String { let n = (path as NSString).lastPathComponent; return n.isEmpty ? path : n }
    /// 저장 창에 채워 둘 파일 이름. 파일 이름에 쓸 수 없는 글자는 뺀다. Windows로 옮겨도 열리게 그쪽에서 쓸 수 없는 글자도 뺀다.
    package static func file(_ name: String) -> String {
        let bad = Set("<>:\"/\\|?*".unicodeScalars), n = String(String.UnicodeScalarView(HostWire.tidy(name, 80).unicodeScalars.filter { !bad.contains($0) })).trimmingCharacters(in: CharacterSet(charactersIn: " ."))
        return n.isEmpty ? App.name + ".txt" : n
    }

    private func meta(of s: Seat) -> Json {
        .object(["product": App.name, "version": App.version, "os": "macos", "window": s.small ? "overlay" : "main", "view": view, "lang": lang,
                 "skin": skin, "synced": synced, "dark": theme.dark, "contrast": theme.contrast, "material": theme.material, "motion": theme.still ? "reduced" : "full"])
    }
    private func meta() { for s in seats where s.live { send(["meta": meta(of: s)], to: s) }; bar() }

    /// 창에 띠로 알린다. 창이 닫혀 있으면 메뉴 막대에서 말한다.
    private func notify(_ id: String) {
        if notice == id { return }
        notice = id; if main == nil { shell.say(say(id)) }
        later { $0.refresh() }
    }

    // ── 메뉴 막대 ──

    package struct Item: Equatable { package let id: String, text: String; package init(_ id: String, _ text: String) { self.id = id; self.text = text } }
    private var control: String { now["status"]?["control"]?.text ?? "none" }

    private func bar() {
        let (icon, tip): (Bar.Icon, String) = switch control { case "here", "manual": (.control, "tipHere"); case "elsewhere": (.idle, "tipElsewhere"); case "paused": (.paused, "tipPaused"); default: (.idle, "tipNone") }
        shell.bar(body.setup.now.tray ? Bar(icon, App.name + " · " + say(tip)) : nil)
    }
    /// 메뉴를 열 때마다 새로 만든다. nil은 나누는 줄이다.
    package var menu: [Item?] {
        let action = control == "paused" ? "resume" : "pause"
        return [Item("open", say("trayOpen")), Item("apps", say("trayApps")), Item("log", say("trayLog")),
                Item("settings", say("traySettings")), nil, Item(action, say(action)), Item("pair", say("pair")), nil, Item("quit", say("trayQuit"))]
    }
    /// 메뉴에서 골랐다.
    package func chose(_ id: String) {
        switch id {
        case "open": open()
        case "apps", "log", "settings": open(id)
        case "pair": open("tablets"); body.runner.post { if !$0.pairingOpen { _ = $0.openPairing() } }
        case "pause", "resume": body.runner.post { $0.pause(id == "pause") }
        case "quit": shell.quit()
        default: break
        }
    }

    // ── 창 ──

    /// 큰 창을 연다. 이미 열려 있으면 앞으로 가져온다. at은 먼저 보여 줄 화면
    package func open(_ at: String? = nil) {
        if over { return }
        if let at, at != view { view = at; meta() }
        if let main { return main.view.front() }
        make(small: false); body.shown(true); refresh()                                  // 사용자가 그사이 시스템 설정에서 허용했을 수 있다.
    }
    private func make(small: Bool) {
        let s = Seat(small)
        func ear(_ w: @escaping (Center, Seat) -> Void) -> () -> Void { { [weak self, weak s] in if let self, let s, !over, s === main || s === overlay { w(self, s) } } }
        let ears = ViewEars(heard: { [weak self, weak s] text in if let self, let s, !over, s === main || s === overlay { heard(s, text) } }, shut: ear { $0.close($1) }, fell: ear { $0.fell($1) })
        if small { overlay = s; s.view = shell.small(theme, ears) } else { main = s; s.view = shell.open(Framing.main(body.setup.now.place, shell.screens, shell.title), theme, ears) }
        let late = ear { if !$1.awake { $0.fell($1) } }; ui.asyncAfter(deadline: .now() + .milliseconds(patience)) { late() }
    }
    /// 모양이 바뀌었다.
    /// 연결된 제어용 태블릿의 테마는 창에만 적용한다. 연결 해제 시 컴퓨터의 설정으로 돌아간다.
    private func applyTheme() -> Bool {
        let system = shell.theme, s = body.setup.now
        let tablet = now["status"]?["tablet"]
        let remote = tablet?["skin"]?.text, shade = tablet?["dark"]?.bool
        let follow = s.skin == "tablet" && remote != nil && shade != nil
        let id = (follow ? remote : s.skin) ?? "tablet"
        var dark = system.dark
        if !system.contrast {
            if follow, let shade { dark = shade }
            else if s.appearance == "preset" { dark = Presentation.skins[id]?["dark"]?.bool ?? dark }
            else if s.appearance == "dark" || s.appearance == "light" { dark = s.appearance == "dark" }
        }
        var next = Theme(dark: dark, contrast: system.contrast, clear: system.clear, still: system.still)
        let style = id == "tablet" ? (dark ? "space" : "silver") : id
        if !system.contrast, let hex = Presentation.skins[style]?["paper"]?[dark ? "dark" : "light"]?.text {
            next.paper = Int(hex.dropFirst(), radix: 16) ?? 0
        }
        let update = synced != follow || skin != style || next != theme
        skin = style; synced = follow
        if theme != next { theme = next; for seat in seats { seat.view.wear(next) } }
        return update
    }
    package func worn() { if !over, applyTheme() { meta() } }
    /// 다른 앱에 갔다가 돌아왔다. 시스템 설정에서 무엇인가 바꿨을 수 있다.
    package func returned() { if !over { refresh() } }

    private func close(_ s: Seat) {
        if s === main { leave(s) } else { overlay = nil; s.view.close(); refuse(); unpair() }
    }
    private func leave(_ s: Seat) { keep(); main = nil; s.view.close(); body.shown(false); unpair(); prompt() }
    /// 작은 창을 답하지 않고 닫았다. 묻던 것을 모두 거절한 것으로 본다. 그대로 두면 창이 곧 다시 뜬다.
    private func refuse() {
        let asked = asks("confirm"), recording = asks("recorder"), matching = comparing && step == "compare"
        if asked || recording || matching { body.runner.post { if asked { $0.confirm(false) }; if recording { $0.recordDenied() }; if matching { $0.match(false) } } }
        // 거절한 것이 전해지기 전에 다른 소식이 와도 다시 묻지 않는다.
        if asked { now["confirm"] = .null }; if recording { now["recorder"] = .null }; if matching { now["pairing"] = .object(["step": "closed"]) }
    }
    /// 보고 있던 등록 창이나 그 결과를 닫았다. 숫자를 비교하는 중이면 작은 창이 이어받는다.
    private func unpair() { comparing = false; if ["open", "done", "failed"].contains(step) { body.runner.post { $0.closePairing() } } }
    private func keep() { if let b = main?.view.box { let at = Framing.keep(b, shell.title); body.setup.change { $0.place = at } } }

    /// 태블릿에 등록한 앱들의 번들 ID
    private var registered: [String] { (now["apps"]?.list ?? []).filter { $0["state"]?.text == "active" }.compactMap { $0["ref"]?.text.flatMap(body.programs.program)?.id }.filter { !$0.isEmpty } }

    private var step: String { now["pairing"]?["step"]?.text ?? "closed" }
    private func asks(_ name: String) -> Bool { now[name].map { $0 != .null } ?? false }
    /// 지금 답해야 하는 일이 있으면 작은 창을 띄우고, 없어졌으면 닫는다.
    private func prompt() {
        if step == "compare", main == nil { comparing = true } else if !["compare", "done", "failed"].contains(step) || main != nil { comparing = false }
        let need = asks("confirm") || asks("recorder") || comparing
        if !need { blind = false }
        if need { if let overlay { if overlay.live { overlay.view.fit() } } else if !blind { make(small: true) } } else if let o = overlay { overlay = nil; o.view.close() }
    }

    /// 화면을 그리는 프로세스가 죽었거나 화면이 말이 없다. 되풀이되지 않으면 다시 띄운다.
    private func fell(_ s: Seat) {
        let t = Uptime.now(); fell = fell.filter { t - $0 < Center.lately } + [t]; let again = fell.count <= Center.falls
        if s === overlay { overlay = nil; s.view.close(); blind = !again; prompt() }
        else if again { keep(); s.view.close(); make(small: false) } else { leave(s) }
        if !again { shell.tell(say("viewFailed"), close: say("close")) }
    }

    // ── 사용자의 뜻 ──

    private func heard(_ s: Seat, _ text: String) {
        guard let o = try? Json.parse(text), o.map != nil else { return }
        func word(_ name: String) -> String { o[name]?.text ?? "" }
        func on(_ name: String) -> Bool { o[name]?.bool ?? false }
        func title(_ name: String) -> String { HostWire.tidy(word(name), HostLimits.name) }
        func set(_ how: @escaping (inout Settings) -> Void) { body.setup.change(how) }
        switch word("t") {
        case "ready": ready(s)
        case "view": if Center.views.contains(word("view")) { view = word("view"); meta() }
        case "close": close(s)
        case "quit": shell.quit()
        case "notice.close": if notice == word("id") { notice = nil; refresh() }
        case "computer.rename": if case let n = title("name"), !n.isEmpty, n != body.setup.now.name { set { $0.name = n }; body.door.tell(); body.runner.regreet() }
        case "permission.open": if shell.lacking().contains(where: { $0.id == word("id") }) { shell.grant(word("id"), apps: registered) }
        case "permission.recheck": refresh()
        case "link": body.link(word("id"), word("action"))
        case "monitor.metrics": let v = on("on"); set { $0.metrics = v }
        case "node.add":
            func watch(_ kind: String, _ called: String, _ at: String) {
                let n = HostWire.tidy(called, HostLimits.name), one = Settings.Watched(id: "n-" + Chance.text(10), name: n.isEmpty ? "-" : n, kind: kind, at: at)
                set { if $0.nodes.count < HostLimits.nodes { $0.nodes.append(one) } }
            }
            if body.setup.now.nodes.count >= HostLimits.nodes { break }
            if word("kind") == "folder" { folder("folderWatch") { watch("folder", Center.name($0), $0) } }
            else if word("kind") == "web", let u = Outposts.address(word("url")), let host = u.host { watch("web", host, u.absoluteString) }
        case "node.rename": let id = word("id"), n = title("name"); if !n.isEmpty { set { s in for i in s.nodes.indices where s.nodes[i].id == id { s.nodes[i].name = n } } }
        case "node.remove": let id = word("id"); set { $0.nodes.removeAll { $0.id == id } }
        case "setting":
            switch word("key") {
            case "lang": if case let v = word("value"), v == "system" || Presentation.languages.contains(v) { set { $0.lang = v } }
            case "skin":
                if case let v = word("value"), v == "tablet" || Presentation.skins[v] != nil {
                    set { $0.skin = v; $0.appearance = v == "tablet" ? "system" : "preset" }
                }
            case "appearance":
                if case let v = word("value"), ["preset", "system", "light", "dark"].contains(v) { set { $0.appearance = v } }
            case "showInTray": let v = on("value"); set { $0.tray = v }
            case "autostart": shell.autostart = on("value"); own["settings"] = nil; refresh()   // 바꾸지 못했으면 화면의 스위치도 되돌린다.
            default: break
            }
        case "folder.choose": folder("folderPick") { at in set { $0.folder = at } }
        case "folder.clear": set { $0.folder = nil }
        case "log.export":
            let text = word("text"); if text.isEmpty || text.utf16.count > HostLimits.log || asking { break }
            asking = true; shell.save(Center.file(word("name")), text.replacingOccurrences(of: "\r\n", with: "\n")) { [weak self] ok in if let self { asking = false; if !ok, !over { shell.tell(say("logFailed"), close: say("close")) } } }
        default: body.runner.intent(o)
        }
    }
    /// 대화상자는 한 번에 하나만 연다.
    private func folder(_ title: String, _ chosen: @escaping (String) -> Void) {
        if asking { return }
        asking = true; shell.folder(say(title)) { [weak self] at in if let self { asking = false; if let at, !over { chosen(at) } } }
    }
    /// 화면이 준비됐다. 모든 구획을 한 번에 준다. 남은 시간이 정확하도록 지금 새로 받는다.
    private func ready(_ s: Seat) {
        s.awake = true; s.live = false
        body.runner.whole { [weak self, weak s] w in self?.later { c in
            c.merge(w); c.refresh()
            guard let s, s === c.main || s === c.overlay else { return }
            var first: Ordered<Json> = ["meta": c.meta(of: s)]; for part in [c.now, c.own] { for (name, v) in part { first[name] = v } }
            c.send(first, to: s); s.live = true
            if s.small { s.view.fit() }
        } }
    }
}
