import AppKit
import ApplicationServices
import DeckCore
import DeckHost
import Foundation
import IOKit.hidsystem

/// 메뉴 막대의 아이콘과 창, 대화상자, 허용. 화면 스레드에서만 쓴다.
final class Tray: NSObject, Shell, NSMenuDelegate {
    /// 알리는 글이 떠 있는 시간(초)
    private static let glance = 6.0
    /// 메뉴 막대에 새로 생긴 아이콘이 제자리에 놓이기까지(ms)
    private static let settling: Int64 = 500
    private static let icons: [Bar.Icon: String] = [.idle: "MenuIdle", .control: "MenuControl", .paused: "MenuPaused"]
    private let launch: Launch
    private var item: NSStatusItem?, born = Int64.min / 2, shown: Bar?, said: NSPopover?
    /// 입력 모니터링을 이미 물었다. 허용해도 이 프로그램을 다시 켜야 쓸 수 있다.
    private var asked = false
    /// 메뉴를 열 때 묻는다. Center를 만든 뒤에 정한다.
    var menu: () -> [Center.Item?] = { [] }, chose: (String) -> Void = { _ in }

    init(_ launch: Launch) { self.launch = launch }

    // ── 모양과 화면 ──

    var theme: Theme {
        let w = NSWorkspace.shared
        return Theme(dark: NSApp.effectiveAppearance.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua, contrast: w.accessibilityDisplayShouldIncreaseContrast,
                     clear: hollow && !w.accessibilityDisplayShouldReduceTransparency, still: w.accessibilityDisplayShouldReduceMotion)
    }
    var screens: [Panes.Screen] { Screens.all }
    var title: Double { Screens.title }
    func open(_ at: Box, _ theme: Theme, _ ears: ViewEars) -> View { Window(at, theme, ears) }
    func small(_ theme: Theme, _ ears: ViewEars) -> View { Window(nil, theme, ears) }

    // ── 메뉴 막대 ──

    func bar(_ bar: Bar?) {
        if bar == shown { return }
        shown = bar
        guard let bar else { said?.close(); if let i = item { item = nil; NSStatusBar.system.removeStatusItem(i) }; return }
        let i = item ?? NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        if item == nil { item = i; born = Uptime.now(); let m = NSMenu(); m.delegate = self; i.menu = m }
        let icon = Bundle.main.image(forResource: Tray.icons[bar.icon] ?? "")
        // 메뉴 막대의 색에 맞춰 맥이 칠한다.
        icon?.isTemplate = true; i.button?.image = icon; i.button?.toolTip = bar.tip; i.button?.setAccessibilityLabel(bar.tip)
    }
    func menuNeedsUpdate(_ m: NSMenu) {
        m.removeAllItems()
        for one in menu() { m.addItem(one.map { i in Act.item(i.text) { [weak self] in self?.chose(i.id) } } ?? .separator()) }
    }
    func say(_ text: String) { DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(Int(max(born + Tray.settling - Uptime.now(), 0)))) { [weak self] in self?.pop(text) } }
    private func pop(_ text: String) {
        guard let b = item?.button, b.window != nil else { return }
        let words = NSTextField(wrappingLabelWithString: text), room = NSView(); words.preferredMaxLayoutWidth = 280
        let size = words.fittingSize; room.addSubview(words); words.frame = NSRect(x: 14, y: 12, width: size.width, height: size.height)
        let page = NSViewController(); page.view = room; page.preferredContentSize = NSSize(width: size.width + 28, height: size.height + 24)
        said?.close(); let p = NSPopover(); p.contentViewController = page; p.behavior = .transient; said = p
        p.show(relativeTo: b.bounds, of: b, preferredEdge: .minY)
        DispatchQueue.main.asyncAfter(deadline: .now() + Tray.glance) { [weak self, weak p] in p?.close(); if let self, said === p { said = nil } }
    }

    // ── 대화상자 ──

    /// 대화상자가 떠 있는 동안 화면 스레드의 줄이 멈추지 않도록, 줄 밖에서 연다.
    func tell(_ text: String, close: String) {
        RunLoop.main.perform { MainActor.assumeIsolated { NSApp.activate(); let a = NSAlert(); a.messageText = App.name; a.informativeText = text; a.addButton(withTitle: close); a.runModal() } }
    }
    func folder(_ title: String, _ done: @escaping (String?) -> Void) {
        let p = NSOpenPanel(); p.canChooseFiles = false; p.canChooseDirectories = true; p.allowsMultipleSelection = false; p.message = title
        NSApp.activate(); p.begin { done($0 == .OK ? p.url?.path : nil) }
    }
    func save(_ name: String, _ text: String, _ done: @escaping (Bool) -> Void) {
        let p = NSSavePanel(); p.nameFieldStringValue = name; p.canCreateDirectories = true
        NSApp.activate(); p.begin { r in
            guard r == .OK, let at = p.url else { return done(true) }
            done((try? Data(text.utf8).write(to: at, options: .atomic)) != nil)
        }
    }

    // ── 허용 ──

    func lacking() -> [Lack] {
        Lack.all(Trust.now, macOS: ProcessInfo.processInfo.operatingSystemVersion.majorVersion, picks: Trust.picks, reads: IOHIDCheckAccess(kIOHIDRequestTypeListenEvent) == kIOHIDAccessTypeGranted, asked: asked)
    }
    /// 맥이 묻게 한다. 그래야 설정의 목록이나 최근에 요청한 앱에 이 프로그램이 나타난다. 맥은 판에 따라, 또 한 번 거절하면 묻지 않으므로 그 설정도 연다.
    func grant(_ id: String, apps: [String]) {
        func settings(_ part: String) { if let u = URL(string: "x-apple.systempreferences:com.apple.preference.security?" + part) { NSWorkspace.shared.open(u) } }
        if id == "accessibility" { Trust.ask(apps); settings("Privacy_Accessibility") }
        // 이 물음은 사용자가 답할 때까지 부른 스레드를 붙들어 둔다. 화면 스레드에서 부르면 창과 메뉴가 멈춘다.
        if id == "input" { asked = true; DispatchQueue.global().async { _ = IOHIDRequestAccess(kIOHIDRequestTypeListenEvent) }; settings("Privacy_ListenEvent") }
    }
    var autostart: Bool { get { launch.autostart } set { launch.autostart = newValue } }
    func quit() { NSApp.terminate(nil) }

    /// 큰 창이 앞에 있을 때의 메뉴. 편집 명령의 단축키는 여기에 있어야 듣는다.
    static func menu(_ lang: String) -> NSMenu {
        func word(_ id: String) -> String { App.say(id).of(lang) }
        func plain(_ id: String, _ what: Selector, _ key: String) -> NSMenuItem { NSMenuItem(title: word(id), action: what, keyEquivalent: key) }
        func part(_ title: String, _ items: [NSMenuItem]) -> NSMenuItem { let m = NSMenu(title: title); for one in items { m.addItem(one) }; let i = NSMenuItem(); i.submenu = m; return i }
        let bar = NSMenu()
        bar.addItem(part(App.name, [plain("close", Edit.close, "w"), .separator(), Act.item(word("quit"), "q") { NSApp.terminate(nil) }]))
        bar.addItem(part(word("edit"), [plain("undo", Edit.undo, "z"), plain("redo", Edit.redo, "Z"), .separator(), plain("cut", Edit.cut, "x"), plain("copy", Edit.copy, "c"), plain("paste", Edit.paste, "v"), plain("selectAll", Edit.all, "a")]))
        return bar
    }
}
