import ApplicationServices
import Carbon.HIToolbox
import DeckCore
import DeckHost
import Foundation

/// 앞에 있는 앱에 창과 글자 칸을 묻고, 창을 옮기거나 가져온다. 맥의 손쉬운 사용(AX)을 쓴다. 앱이 답해야 끝나는 일이라 판단하는 줄에서는 부르지 않는다.
/// 사용자가 허용하지 않은 앱에는 묻지 않는다. ‘먼저 묻기’로 고른 앱이면 묻는 것만으로도 맥이 사용자에게 창을 띄운다.
final class Front {
    /// 앱 하나가 답하기를 기다리는 시간(초). 창을 옮기거나 가져올 때는 더 기다린다.
    private static let patience: Float = 0.15, slow: Float = 1
    /// 앞으로 나오기를 기다리는 시간과, 다른 길로도 부탁하기까지(ms)
    private static let arriving: Int64 = 2000, nudge: Int64 = 120
    /// 번호를 기억해 두는 창의 수, 시트를 찾아보는 부품의 수, 받아쓰기를 찾아보는 메뉴의 수
    private static let most = 32, near = 24, menus = 12
    /// 펼친 메뉴가 놓이는 높이
    private static let menu = Int(CGWindowLevelForKey(.popUpMenuWindow))
    private static let writing: Set<String> = ["AXTextField", "AXTextArea", "AXComboBox"]
    /// 앱이 알려 주면 다시 본다. 알려 주지 않는 앱도 있어서, 태블릿이 붙어 있는 동안에는 가끔 스스로도 본다.
    private static let news = ["AXFocusedWindowChanged", "AXMainWindowChanged", "AXFocusedUIElementChanged", "AXWindowMiniaturized", "AXMenuOpened", "AXMenuClosed", "AXSheetCreated", "AXUIElementDestroyed"]

    private let own = ProcessInfo.processInfo.processIdentifier, ahead: () -> Scene.App?, about: (Int32) -> Scene.App?, wake: (Int32) -> Void
    private let every = AXUIElementCreateSystemWide(), worker = DispatchQueue(label: "창", qos: .userInteractive), ring = Ring("앱의 알림")
    private let lock = NSLock()
    private var numbers: [(pane: Pane, number: CGWindowID)] = []
    // 알림을 받는 스레드만 만진다.
    private var watched: (process: Int32, observer: AXObserver)?, wanted: Int32?
    /// 앞 창이나 글자 칸, 메뉴가 달라졌을 수 있다.
    var stirred: () -> Void = {}

    /// ahead는 앞에 있다고 맥이 알려 준 앱, about은 프로세스의 앱, wake는 앱을 앞으로 부르는 다른 길이다.
    init(ahead: @escaping () -> Scene.App?, about: @escaping (Int32) -> Scene.App?, wake: @escaping (Int32) -> Void) {
        self.ahead = ahead; self.about = about; self.wake = wake
        AXUIElementSetMessagingTimeout(every, Front.patience)                                    // 전체에 정하면 따로 정하지 않은 모든 물음에 쓰인다.
    }

    // ── 묻기 ──

    /// 여러 가지를 한 번에 묻는다. 없는 것은 nil이고, 앱이 답하지 않았으면 전체가 nil이다.
    private func read(_ e: AXUIElement, _ names: [String]) -> [AnyObject?]? {
        var out: CFArray?
        switch AXUIElementCopyMultipleAttributeValues(e, cf(names), AXCopyMultipleAttributeOptions(rawValue: 0), &out) {
        case .success:
            guard let all = list(out), all.count == names.count else { return names.map { _ in nil } }
            return all.map { v in wrapped(v).map { AXValueGetType($0) == .axError } ?? (v is NSNull) ? nil : v }
        case .cannotComplete: return nil
        default: return names.map { _ in nil }
        }
    }
    private func box(_ at: AnyObject?, _ size: AnyObject?) -> Box? {
        var p = CGPoint.zero, s = CGSize.zero
        guard let at = wrapped(at), let size = wrapped(size), AXValueGetValue(at, .cgPoint, &p), AXValueGetValue(size, .cgSize, &s) else { return nil }
        return Box(p.x, p.y, s.width, s.height)
    }
    private func may(_ a: Scene.App?, _ now: Grant = Trust.now) -> Bool { a.map { Trust.may($0.id, now) } ?? false }
    private func can(_ e: AXUIElement, _ name: String) -> Bool { var on = DarwinBoolean(false); return AXUIElementIsAttributeSettable(e, cf(name), &on) == .success && on.boolValue }

    /// 지금 키를 받는 앱과 창
    func scene() -> Scene {
        let known = ahead(), grant = Trust.now
        // 맥이 앞에 있다고 한 앱이 아닌 것이 키를 받을 때가 있다(Spotlight, 다른 앱 위에 뜨는 작은 창). 일부 앱만 허용됐으면 맥이 답하지 않는다. 그때는 키를 앱에 직접 넣으므로 다른 곳으로 가지 않는다.
        var focused: AnyObject?, process: pid_t = 0, app = known
        if grant == .all, AXUIElementCopyAttributeValue(every, cf("AXFocusedApplication"), &focused) == .success, let f = element(focused), AXUIElementGetPid(f, &process) == .success, process != known?.process { app = about(process) ?? known }
        guard let app else { return Scene() }
        if app.process == own { return Scene(app: app) }                                         // 스스로에게 물으면 화면 스레드를 기다린다.
        func shown() -> [[String: Any]] { windows().filter { ($0["kCGWindowOwnerPID"] as? NSNumber)?.int32Value == app.process } }
        func layer(_ w: [String: Any]) -> Int { (w["kCGWindowLayer"] as? NSNumber)?.intValue ?? 0 }
        func place(_ w: [String: Any]) -> Box? {
            guard let b = w["kCGWindowBounds"] as? [String: Any] else { return nil }
            func n(_ k: String) -> Double? { (b[k] as? NSNumber)?.doubleValue }
            guard let x = n("X"), let y = n("Y"), let w = n("Width"), let h = n("Height") else { return nil }
            return Box(x, y, w, h)
        }
        guard may(app, grant) else { return Scene(app: app, field: .unknown, boxes: shown().filter { layer($0) == 0 }.compactMap(place), barred: true) }
        let one = AXUIElementCreateApplication(app.process)
        guard let top = read(one, ["AXFocusedWindow", "AXFocusedUIElement", "AXMainWindow"]) else { return Scene(app: app, busy: true) }
        let list = shown(), plain = list.filter { layer($0) == 0 }, menu = list.contains { layer($0) == Front.menu }
        guard let (field, sheet) = target(element(top[1]), app.process) else { return Scene(app: app, busy: true) }
        guard let w = element(top[0]) else { return Scene(app: app, field: field, menu: menu, boxes: plain.compactMap(place)) }
        guard let v = read(w, ["AXRole", "AXSubrole", "AXModal", "AXPosition", "AXSize"]) else { return Scene(app: app, busy: true) }
        let at = box(v[3], v[4]), pane = Pane(element: w)
        if let at, let n = (plain.first { place($0) == at }?["kCGWindowNumber"] as? NSNumber)?.uint32Value { remember(pane, n) }
        let role = sheet ?? (top[1] == nil && covered(w)) ? "AXSheet" : v[0] as? String ?? ""
        return Scene(app: app, pane: Scene.Pane(key: pane, role: role, subrole: v[1] as? String ?? "", modal: (v[2] as? NSNumber)?.boolValue ?? false, box: at, main: element(top[2]).map { Pane(element: $0) }), field: field, menu: menu, boxes: plain.compactMap(place))
    }
    /// 키가 들어가는 칸과, 그 칸이 창에 붙은 시트에 있는가(모르면 nil). 앱이 답하지 않았으면 nil
    private func target(_ e: AXUIElement?, _ process: Int32) -> (Scene.Field, Bool?)? {
        guard let e else { return (secret(.unknown, process), nil) }
        guard let v = read(e, ["AXRole", "AXSubrole", "AXSelectedTextRange", "AXTopLevelUIElement"]) else { return nil }
        let sheet = element(v[3]).flatMap { read($0, ["AXRole"]) }.map { $0[0] as? String == "AXSheet" }
        guard let role = v[0] as? String else { return (secret(.unknown, process), sheet) }
        if v[1] as? String == "AXSecureTextField" { return (.secret, sheet) }
        // 글자를 고를 수 있고 바꿀 수도 있으면 이름이 무엇이든 글자를 쓰는 곳이다(웹 문서의 편집 칸).
        return (secret(Front.writing.contains(role) || v[2] != nil && (can(e, "AXValue") || can(e, "AXSelectedText")) ? .text : .none, process), sheet)
    }
    /// 앞의 앱이 비밀번호를 받는 중이면 그렇다고 한다. 터미널처럼 칸의 이름으로는 알 수 없는 것이 있다. 뒤에 있는 앱이 켜 둔 것은 세지 않는다.
    private func secret(_ f: Scene.Field, _ process: Int32) -> Scene.Field {
        guard IsSecureEventInputEnabled() else { return f }
        return (facts()["kCGSSessionSecureInputPID"] as? NSNumber).map { $0.int32Value == process } ?? true ? .secret : f
    }
    /// 창에 시트가 붙어 있는가
    private func covered(_ w: AXUIElement) -> Bool {
        guard let inside = read(w, ["AXChildren"])?[0] as? [AnyObject] else { return false }
        return inside.prefix(Front.near).contains { element($0).flatMap { read($0, ["AXRole"]) }?[0] as? String == "AXSheet" }
    }

    /// 뒤에 있는 앱이라도 사람이 답할 창(다른 창을 막는 창이나 시트)을 띄워 두었는가. 묻는 것이 허용되지 않았거나 앱이 답하지 않으면 없다고 한다.
    static func asks(_ process: Int32, _ id: String) -> Bool {
        guard Trust.may(id, Trust.now) else { return false }
        func value(_ e: AXUIElement, _ name: String) -> AnyObject? { var v: AnyObject?; return AXUIElementCopyAttributeValue(e, cf(name), &v) == .success ? v : nil }
        func all(_ e: AXUIElement, _ name: String) -> [AXUIElement] { (value(e, name) as? [AnyObject] ?? []).prefix(near).compactMap { element($0) } }
        return all(AXUIElementCreateApplication(process), "AXWindows").contains { w in
            (value(w, "AXModal") as? NSNumber)?.boolValue == true || all(w, "AXChildren").contains { value($0, "AXRole") as? String == "AXSheet" }
        }
    }

    // ── 창의 번호 ──

    private func remember(_ p: Pane, _ n: CGWindowID) {
        lock.lock(); defer { lock.unlock() }
        if let i = numbers.firstIndex(where: { $0.pane == p }) { numbers.remove(at: i) }
        numbers.append((p, n)); if numbers.count > Front.most { numbers.removeFirst() }
    }
    /// 창이 아직 있는가. 앱에 묻지 않는다.
    func stays(_ key: Foreground.Key) -> Bool {
        guard kill(key.process, 0) == 0 || errno == EPERM else { return false }
        guard let p = key.window?.base as? Pane else { return true }
        lock.lock(); let n = numbers.first { $0.pane == p }?.number; lock.unlock()
        return n.map(exists) ?? true
    }

    // ── 알림 ──

    /// 이 앱의 알림을 듣는다.
    func follow(_ process: Int32?) { ring.post { [weak self] in self?.listen(process, 0) } }
    /// 알림을 그만 듣는다. 알림은 이 물건을 붙잡지 않으므로 없어지기 전에 끊어야 한다. 돌아온 뒤에는 오지 않는다.
    func end() {
        let quiet = DispatchSemaphore(value: 0); ring.post { [self] in listen(nil, 0); quiet.signal() }
        _ = quiet.wait(timeout: .now() + 1)
    }
    private func listen(_ process: Int32?, _ tries: Int) {
        if tries == 0 { wanted = process }
        guard wanted == process, tries > 0 || watched?.process != process else { return }
        if let w = watched { ring.remove(AXObserverGetRunLoopSource(w.observer)); watched = nil }
        guard let process, process != own, may(about(process)) else { return }
        var made: AXObserver?
        guard AXObserverCreate(process, { _, _, _, me in Unmanaged<Front>.fromOpaque(me!).takeUnretainedValue().stirred() }, &made) == .success, let made else { return }
        let app = AXUIElementCreateApplication(process), me = Unmanaged.passUnretained(self).toOpaque()
        var late = false
        for n in Front.news where !late { late = AXObserverAddNotification(made, app, cf(n), me) == .cannotComplete }
        ring.add(AXObserverGetRunLoopSource(made)); watched = (process, made)
        // 켜지는 중이라 아직 답하지 못하는 앱이다. 조금 뒤에 다시 한다.
        if late, tries < 6 { DispatchQueue.global().asyncAfter(deadline: .now() + .milliseconds(500)) { [weak self] in self?.ring.post { self?.listen(process, tries + 1) } } }
    }

    // ── 창을 옮긴다 ──

    private func set(_ e: AXUIElement, _ name: String, _ on: Bool) -> Bool { AXUIElementSetAttributeValue(e, cf(name), cf(on)) == .success }
    private func put(_ e: AXUIElement, _ name: String, _ type: AXValueType, _ v: UnsafeRawPointer) -> Bool { AXValueCreate(type, v).map { AXUIElementSetAttributeValue(e, cf(name), $0) == .success } ?? false }
    /// 앱에 부탁할 창. 닫혔으면 nil
    private func live(_ key: Foreground.Key) -> AXUIElement? {
        guard let w = (key.window?.base as? Pane)?.element else { return nil }
        AXUIElementSetMessagingTimeout(w, Front.slow)
        var role: AnyObject?; return AXUIElementCopyAttributeValue(w, cf("AXRole"), &role) == .success ? w : nil
    }
    func arrange(_ key: Foreground.Key, _ to: Box, _ done: @escaping (Box?) -> Void) {
        worker.async { [self] in
            guard let w = live(key) else { return done(nil) }
            // 화면 읽기 도구를 위한 값이 켜져 있으면 창이 천천히 움직여, 놓인 자리를 바로 읽을 수 없다.
            let app = AXUIElementCreateApplication(key.process), calm = "AXEnhancedUserInterface", on = (read(app, [calm])?[0] as? NSNumber)?.boolValue ?? false
            if on { _ = set(app, calm, false) }; defer { if on { _ = set(app, calm, true) } }
            var p = CGPoint(x: to.x, y: to.y), s = CGSize(width: to.width, height: to.height)
            // 맥은 창이 지금 있는 화면에 맞춰 크기를 줄인다. 옮긴 뒤에 한 번 더 맞춘다.
            _ = put(w, "AXSize", .cgSize, &s); let moved = put(w, "AXPosition", .cgPoint, &p); _ = put(w, "AXSize", .cgSize, &s)
            let v = read(w, ["AXPosition", "AXSize"]); done(moved ? v.flatMap { box($0[0], $0[1]) } ?? to : nil)
        }
    }
    func minimize(_ key: Foreground.Key, _ done: @escaping (Bool) -> Void) { worker.async { [self] in done(live(key).map { set($0, "AXMinimized", true) } ?? false) } }

    /// 창을 앞으로 가져온다. 창이 없는 앱이면 앱을 가져온다.
    func raise(_ key: Foreground.Key, _ done: @escaping (Bool) -> Void) {
        worker.async { [self] in
            let app = AXUIElementCreateApplication(key.process)
            if key.window != nil {
                guard let w = live(key) else { return done(false) }
                if (read(w, ["AXMinimized"])?[0] as? NSNumber)?.boolValue == true { _ = set(w, "AXMinimized", false) }
                _ = set(w, "AXMain", true); _ = AXUIElementPerformAction(w, cf("AXRaise"))
            }
            if may(about(key.process)) { _ = set(app, "AXFrontmost", true) } else { wake(key.process) }
            done(arrives(key.process) { self.wake(key.process) })
        }
    }
    /// 그 앱이 앞에 나올 때까지 기다린다. 늦으면 한 번 더 부른다.
    private func arrives(_ process: Int32, _ again: () -> Void) -> Bool {
        let from = Uptime.now(); var asked = false
        while Uptime.now() - from < Front.arriving {
            if ahead()?.process == process { return true }
            if !asked, Uptime.now() - from >= Front.nudge { asked = true; again() }
            usleep(15_000)
        }
        return false
    }

    /// 앞에 있는 앱의 메뉴에서 받아쓰기 시작을 고른다. 이 줄의 이름은 말에 따라 다르지만 부르는 명령은 같다.
    func dictate(_ done: @escaping (Bool) -> Void) {
        worker.async { [self] in
            guard let a = ahead(), a.process != own, may(a) else { return done(false) }
            func inside(_ e: AXUIElement) -> [AXUIElement] { (read(e, ["AXChildren"])?[0] as? [AnyObject])?.compactMap(element) ?? [] }
            guard let bar = element(read(AXUIElementCreateApplication(a.process), ["AXMenuBar"])?[0] ?? nil) else { return done(false) }
            // 편집 메뉴는 앞쪽에 있다. 애플 메뉴는 건너뛴다.
            for title in inside(bar).dropFirst().prefix(Front.menus) { for menu in inside(title) { for item in inside(menu) where read(item, ["AXIdentifier"])?[0] as? String == "startDictation:" {
                return done(AXUIElementPerformAction(item, cf("AXPress")) == .success)
            } } }
            done(false)
        }
    }
}
