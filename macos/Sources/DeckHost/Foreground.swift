import DeckCore

/// 화면의 네모. 첫 화면의 왼쪽 위가 0이고 아래로 갈수록 커진다.
package struct Box: Equatable {
    package let x: Double, y: Double, width: Double, height: Double
    package init(_ x: Double, _ y: Double, _ width: Double, _ height: Double) { self.x = x; self.y = y; self.width = width; self.height = height }
}

/// 지금 키를 받는 앱과 창. 맥에 물은 그대로이고 뜻은 Foreground가 정한다.
package struct Scene {
    /// 앱 하나. id는 번들 ID(없으면 빈 글), path는 앱이 있는 자리. 둘 다 이 컴퓨터 밖으로 나가지 않는다.
    package struct App: Equatable {
        package let process: Int32, id: String, name: String, path: String
        package init(process: Int32, id: String, name: String, path: String) { self.process = process; self.id = id; self.name = name; self.path = path }
    }
    /// 키를 받는 창. key는 창마다 다르고, role과 subrole은 접근성의 이름이다. box는 창의 자리(모르면 nil)
    /// main은 앱의 주 창이다. 패널이나 대화상자가 키를 받는 동안에도 그것을 띄운 문서의 창을 가리킨다. 모르면 nil
    package struct Pane {
        package let key: AnyHashable, main: AnyHashable?, role: String, subrole: String, modal: Bool, box: Box?
        package init(key: AnyHashable, role: String = "AXWindow", subrole: String = "AXStandardWindow", modal: Bool = false, box: Box? = nil, main: AnyHashable? = nil) { self.key = key; self.main = main; self.role = role; self.subrole = subrole; self.modal = modal; self.box = box }
    }
    /// 키가 들어가는 곳. unknown은 앱이 말해 주지 않는 것
    package enum Field { case none, text, secret, unknown }

    /// 알 수 없거나 앞에 앱이 없으면 nil
    package var app: App?
    /// 창이 없으면 nil
    package var pane: Pane?
    package var field: Field
    /// 앱의 메뉴가 펼쳐져 있다.
    package var menu: Bool
    /// 그 앱이 화면에 띄운 보통 창들의 자리
    package var boxes: [Box]
    /// 앱이 제때 답하지 않았다. 창과 글자 칸은 알 수 없다.
    package var busy: Bool
    /// 이 앱에 묻고 키를 넣는 것이 허용되지 않았다. 그래서 묻지 않았고, 창과 글자 칸은 알 수 없다.
    package var barred: Bool
    package init(app: App? = nil, pane: Pane? = nil, field: Field = .none, menu: Bool = false, boxes: [Box] = [], busy: Bool = false, barred: Bool = false) { self.app = app; self.pane = pane; self.field = field; self.menu = menu; self.boxes = boxes; self.busy = busy; self.barred = barred }
}

/// 앞에 있는 앱의 창. 물을 때마다 맥에 새로 묻는다.
/// Spotlight나 Dock, 이 프로그램의 창이 잠깐 앞에 나온 것은 앱이 바뀐 것이 아니다. 앞의 앱을 그대로 두고 입력만 잠근다.
/// 바탕 화면이 앞이거나 쓰던 창이 닫히고 다른 창이 앞에 나오지 않으면 앞에 앱이 없다.
package final class Foreground {
    /// 창 하나. 값이 같으면 같은 창이다. 창이 없는 앱이면 window가 nil이다.
    package struct Key: Hashable { package let process: Int32, window: AnyHashable?; package init(process: Int32, window: AnyHashable?) { self.process = process; self.window = window } }
    /// root는 패널이나 대화상자면 그것이 딸린 창, 아니면 key와 같다. box는 창의 자리, boxes는 그 앱의 창들의 자리
    package struct Ahead {
        package let key: Key, root: Key, app: Scene.App, box: Box?, boxes: [Box]
        package var frame: Frame? { box.map { Frame($0, among: boxes) } }
    }

    package static let finder = "com.apple.finder"
    /// 앞에 앱의 창이 없는 상태가 이만큼 이어져야 그렇다고 한다. 창을 바꾸는 사이에는 잠깐 비어 있는 것이 정상이다.
    private static let between: Int64 = 200
    /// 기억해 두는 창의 수
    private static let steps = 8
    /// 맥이 잠깐 띄우는 창의 주인. 소문자로 적는다.
    package static let passing: Set<String> = [
        "com.apple.spotlight", "com.apple.dock", "com.apple.notificationcenterui", "com.apple.controlcenter", "com.apple.loginwindow", "com.apple.systemuiserver", "com.apple.windowmanager",
        "com.apple.screencaptureui", "com.apple.textinputmenuagent", "com.apple.textinputswitcher", "com.apple.characterpaletteim", "com.apple.securityagent", "com.apple.coreservices.uiagent", "com.apple.usernotificationcenter", "com.apple.siri",
    ]

    private let own: Int32, stays: (Key) -> Bool
    private var empty: Int64?
    /// 앞에 있거나, 맥이 가리기 전까지 앞에 있던 앱의 창. 앞에 앱이 없으면 nil
    package private(set) var app: Ahead?
    /// 지금 그 앱에 키를 보내면 안 되는 이유
    package private(set) var lock: String?
    /// 마지막으로 살폈을 때 app이 정말 앞에 있었다. 다른 것에 가려졌거나 앱이 답하지 않았으면 거짓이다.
    package private(set) var sure = false
    package private(set) var field = Scene.Field.unknown
    /// 앞에 있던 앱의 창. 지금 앞에 있는 것부터 거슬러 올라간다.
    package private(set) var trail: [Key] = []

    /// own은 이 프로그램의 프로세스. stays는 그 창이 아직 화면에 있는가
    package init(own: Int32, stays: @escaping (Key) -> Bool) { self.own = own; self.stays = stays }

    package func look(_ s: Scene, _ now: Int64) {
        sure = false
        guard let a = s.app else { return cover(nil, now) }
        if a.process == own || Foreground.passing.contains(a.id.lowercased()) { return cover("dialog_open", now) }
        // 답이 늦으면 어느 창인지 모른다. 보던 앱이면 그 창이라고 본다. 어차피 잠근다.
        let key = !s.busy ? Key(process: a.process, window: s.pane?.key) : app?.key.process == a.process ? app!.key : Key(process: a.process, window: nil)
        empty = nil
        // Finder는 언제나 켜져 있다. 창이 없으면 바탕 화면이 앞이다. 바탕 화면은 창이 아닌 역할로 나오기도 한다. 물을 수 없으면 화면에 보이는 창으로 안다.
        if a.id.lowercased() == Foreground.finder, !s.busy, s.barred ? s.boxes.isEmpty : s.pane.map({ $0.role == "AXScrollArea" }) ?? true { app = nil; lock = nil; return }
        let known = s.busy && app?.key == key ? app : nil
        app = Ahead(key: key, root: known?.root ?? s.pane?.main.map { Key(process: a.process, window: $0) } ?? key, app: a, box: known?.box ?? s.pane?.box, boxes: known?.boxes ?? s.boxes); lock = Foreground.why(s); field = s.busy ? .unknown : s.field
        if s.busy { return }
        sure = true
        // 창을 모르던 앱의 창을 알게 됐으면, 모르던 때의 것으로는 돌아갈 일이 없다.
        trail.removeAll { $0 == key || $0.process == key.process && $0.window == nil }; trail.insert(key, at: 0)
        if trail.count > Foreground.steps { trail.removeLast() }
    }

    private static func why(_ s: Scene) -> String? {
        if s.barred { return "permission_denied" }
        if s.busy { return "app_busy" }
        if s.menu { return "dialog_open" }
        // 대화상자처럼 생긴 보통 창이 있다. 다른 창을 막는 것(modal)과 창에 붙은 시트, 시스템 대화상자만 대화상자로 본다.
        if let p = s.pane, p.modal || p.role == "AXSheet" || p.subrole == "AXSystemDialog" { return "dialog_open" }
        return s.field == .secret ? "secure_input" : nil
    }

    /// 앱의 창이 아닌 것이 앞에 있거나 앞에 무엇이 있는지 모른다. 쓰던 창이 화면에 남아 있으면 그 앱을 그대로 두고 why로 잠근다.
    /// 닫히거나 숨은 채로 다른 창이 나오지 않으면 앞에 앱이 없는 것이다.
    private func cover(_ why: String?, _ now: Int64) {
        if empty == nil { empty = now }
        let late = now - empty! >= Foreground.between
        if late, let a = app, !stays(a.key) { app = nil }
        if app == nil { lock = nil } else if let why { lock = why } else if late { lock = "app_busy" }
    }
}

extension Frame {
    /// 네모가 box인 창이 같은 앱의 창들 가운데 어느 것인가. 다른 창에 딸린 창인지는 맥이 말해 주지 않는다.
    package init(_ box: Box, among all: [Box]) {
        func near(_ a: Double) -> Int { Int(a.rounded()) }
        var tops = all.filter { near($0.x) == near(box.x) && near($0.width) == near(box.width) && near($0.height) == near(box.height) }.map { near($0.y) }
        // 옮기는 도중이면 두 물음 사이에 자리가 달라져 있을 수 있다.
        if !tops.contains(near(box.y)) { tops.append(near(box.y)) }
        let above = tops.filter { $0 < near(box.y) }.count, alone = tops.filter { $0 == near(box.y) }.count == 1
        self.init(x: near(box.x), width: near(box.width), height: near(box.height), child: nil, nth: alone ? above : nil, same: tops.count)
    }
}
