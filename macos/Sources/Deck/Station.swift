import AppKit
import ApplicationServices
import CoreGraphics
import DeckCore
import DeckHost
import Foundation
import IOKit

/// 맥에 묻고 부탁하는 창구. 하는 일마다 맡은 부품이 따로 있고, 여기서는 그것을 잇고 맥의 알림을 옮긴다.
final class Station: Mac {
    /// 잠겼다는 알림이 왔는데 맥이 적어 둔 것은 조금 늦게 바뀐다. 그사이에는 알림을 믿는다(ms).
    private static let trust: Int64 = 2000
    /// 마지막 입력의 때를 두 번 재면 조금씩 다르다. 이만큼까지는 같은 입력으로 본다.
    private static let jitter: Int64 = 20

    private let usbs = Usb(), speaker = Speaker(), gauge = Gauge(), cards: Cards
    let keyboard = Keyboard(), front: Front
    private let lock = NSLock(), known: Known
    private var lockedAt: Int64?, seats: [Panes.Screen] = [], busy: NSObjectProtocol?, touchedAt = Int64.min / 2
    private var ears: MacEars?

    /// 앞에 있다고 맥이 알려 준 앱. 어느 스레드에서나 읽는다.
    private final class Known {
        private let lock = NSLock(); private var app: Scene.App?
        var now: Scene.App? { get { lock.lock(); defer { lock.unlock() }; return app } set { lock.lock(); app = newValue; lock.unlock() } }
    }

    /// 화면 스레드에서 만든다. cards는 주소가 달라지면 알린다.
    init(_ cards: Cards) {
        let known = Known(); self.known = known; self.cards = cards
        front = Front(ahead: { known.now }, about: Places.app, wake: { p in DispatchQueue.main.async { NSRunningApplication(processIdentifier: p)?.activate() } })
        known.now = NSWorkspace.shared.frontmostApplication.map(Places.app); seats = Screens.plain
    }
    private func locked<T>(_ w: () -> T) -> T { lock.lock(); defer { lock.unlock() }; return w() }

    // ── 알림 ──

    func begin(_ ears: MacEars) {
        self.ears = ears
        front.stirred = ears.stirred; usbs.plugged = ears.plugged; keyboard.turned = ears.changed; keyboard.heard = ears.key
        usbs.begin(); speaker.begin(ears.heard); front.follow(known.now?.process)
        let work = NSWorkspace.shared.notificationCenter, all = DistributedNotificationCenter.default()
        func hear(_ c: NotificationCenter, _ name: Notification.Name, _ w: @escaping @Sendable (Notification) -> Void) { _ = c.addObserver(forName: name, object: nil, queue: .main, using: w) }
        hear(work, NSWorkspace.didActivateApplicationNotification) { [weak self] n in
            guard let self, let a = n.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication else { return }
            known.now = Places.app(a); front.follow(a.processIdentifier); look(); ears.stirred()
        }
        for n in [NSWorkspace.screensDidSleepNotification, NSWorkspace.screensDidWakeNotification, NSWorkspace.sessionDidBecomeActiveNotification, NSWorkspace.sessionDidResignActiveNotification] { hear(work, n) { _ in ears.changed() } }
        hear(work, NSWorkspace.willSleepNotification) { _ in ears.sleep() }
        hear(work, NSWorkspace.didWakeNotification) { [cards] _ in cards.look(); ears.wake() }
        hear(all, Notification.Name("com.apple.screenIsLocked")) { [weak self] _ in self?.locked { self?.lockedAt = Uptime.now() }; ears.changed() }
        hear(all, Notification.Name("com.apple.screenIsUnlocked")) { [weak self] _ in self?.locked { self?.lockedAt = nil }; ears.changed() }
        hear(.default, NSApplication.didChangeScreenParametersNotification) { [weak self] _ in self?.look() }
    }
    func end() { usbs.end(); speaker.end(); front.end(); keyboard.listen(false); _ = keyboard.record(nil); engaged(false) }
    /// 화면의 자리와 Dock이 차지한 곳은 화면 스레드에서만 읽을 수 있다.
    private func look() { let s = Screens.plain; locked { seats = s } }

    // ── 이 컴퓨터 ──

    let laptop: Bool = {
        let battery = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("AppleSmartBattery")); guard battery != 0 else { return false }
        defer { IOObjectRelease(battery) }
        return (IORegistryEntryCreateCFProperty(battery, cf("BatteryInstalled"), kCFAllocatorDefault, 0)?.takeRetainedValue() as? NSNumber)?.boolValue ?? false
    }()
    func session() -> (locked: Bool, dark: Bool) {
        let f = facts(), told = locked { lockedAt.map { Uptime.now() - $0 < Station.trust } ?? false }
        func on(_ key: String) -> Bool? { (f[key] as? NSNumber)?.boolValue }
        // 로그인한 화면이 아니면 아무것도 적혀 있지 않다.
        return (f.isEmpty || told || on("CGSSessionScreenIsLocked") ?? false || on("kCGSSessionOnConsoleKey") == false, CGDisplayIsAsleep(CGMainDisplayID()) != 0)
    }
    func touched() -> Int64 {
        guard let any = CGEventType(rawValue: ~0) else { return touchedAt }
        let at = Uptime.now() - Int64(CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: any) * 1000)
        if abs(at - touchedAt) > Station.jitter { touchedAt = at }
        return touchedAt
    }
    func load() -> Metrics { gauge.read() }
    func engaged(_ on: Bool) {
        let i = ProcessInfo.processInfo
        locked {
            if let b = busy { i.endActivity(b); busy = nil }
            if on { busy = i.beginActivity(options: [.userInitiatedAllowingIdleSystemSleep, .latencyCritical], reason: "태블릿이 이 컴퓨터를 제어하는 중") }
        }
    }
    func usb() -> [UInt64] { usbs.all() }
    func usb(_ entry: UInt64) -> Ports.Fact? { usbs.fact(entry) }

    // ── 앞에 있는 앱 ──

    func granted() -> Grant { Trust.now }
    func ahead() -> Scene.App? { known.now }
    func scene() -> Scene { front.scene() }
    func stays(_ key: Foreground.Key) -> Bool { front.stays(key) }
    func ime() -> Bool { keyboard.ime }
    func flags() -> UInt64 { keyboard.flags() }

    // ── 부탁 ──

    func press(_ strokes: [Stroke], to: Int32?) -> Bool { keyboard.press(strokes, to) }
    func media(_ key: Int32) -> Bool { keyboard.media(key) }
    func places() -> KeyPlaces { keyboard.places }
    func shortcuts() -> [String: Any]? { UserDefaults(suiteName: "com.apple.symbolichotkeys")?.dictionary(forKey: "AppleSymbolicHotKeys") }
    func screens() -> [Panes.Screen] { locked { seats } }
    func arrange(_ key: Foreground.Key, _ to: Box, _ done: @escaping (Box?) -> Void) { front.arrange(key, to, done) }
    func minimize(_ key: Foreground.Key, _ done: @escaping (Bool) -> Void) { front.minimize(key, done) }
    func raise(_ key: Foreground.Key, _ done: @escaping (Bool) -> Void) { front.raise(key, done) }
    func focus(_ program: Program, _ done: @escaping (Bool?) -> Void) {
        let apps = NSWorkspace.shared.runningApplications.filter { app in
            guard !app.isTerminated, app.activationPolicy == .regular else { return false }
            return program.id.isEmpty ? app.bundleURL?.path == program.path : app.bundleIdentifier?.lowercased() == program.id.lowercased()
        }
        guard let app = apps.first(where: { $0.isActive }) ?? apps.first else { return done(nil) }
        front.raise(Foreground.Key(process: app.processIdentifier, window: nil)) { done($0) }
    }
    func open(_ what: String, _ done: @escaping (Bool?) -> Void) {
        let how = NSWorkspace.OpenConfiguration(); how.activates = true
        // 연 뒤에 앞에 나올 때까지 본다. 아직 켜지는 중이면 그렇다고 한다.
        let after: @Sendable (NSRunningApplication?, Error?) -> Void = { [front] app, _ in
            guard let app else { return done(false) }
            front.raise(Foreground.Key(process: app.processIdentifier, window: nil)) { done($0 ? true : nil) }
        }
        if what.hasSuffix(".app") { NSWorkspace.shared.openApplication(at: URL(fileURLWithPath: what), configuration: how, completionHandler: after) }
        else if let u = what.hasPrefix("/") ? URL(fileURLWithPath: what) : URL(string: what) { NSWorkspace.shared.open(u, configuration: how, completionHandler: after) }
        else { done(false) }
    }
    func dictate(_ done: @escaping (Bool) -> Void) { front.dictate(done) }
    func sound(_ name: String, _ device: String, _ a: ToHost.Args, _ done: @escaping (Bool) -> Void) { speaker.set(name, device, a.value, a.on, done) }

    // ── 이 컴퓨터의 키보드 ──

    func listen(_ on: Bool) { keyboard.listen(on) }
    func record(_ recorder: Recorder?) -> Bool { keyboard.record(recorder) }
}
