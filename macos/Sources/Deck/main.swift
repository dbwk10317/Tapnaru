import AppKit
import DeckCore
import DeckHost
import Foundation

// Deck                켜고 창을 연다. 이미 켜져 있으면 그 창을 연다.
// Deck --background   켜기만 한다. 로그인할 때와 오류로 끝나 다시 켤 때 맥(launchd)이 이렇게 켠다.
// Deck --check        이 맥에서 되는 일과 안 되는 일을 적고 끝난다. 설정은 바꾸지 않는다.
// Deck --quit         돌고 있는 것을 끝낸다. 새것으로 바꾸기 전에 쓴다. 끝나지 않았으면 1
// Deck --leave        끝내고, 로그인할 때 켜기와 Blender에 넣은 애드온을 거둔다. 지우기 전에 쓴다. 애드온이 남았으면 2

/// 설정과 신원을 두는 곳. 이 사용자만 읽는다.
let folder = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/" + App.id)
try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true, attributes: Disk.mine(0o700))

let args = CommandLine.arguments.dropFirst(), alone = Alone(folder), launch = Launch(folder, Bundle.main.executableURL ?? URL(fileURLWithPath: CommandLine.arguments[0]))
/// 먼저 켜진 것에 창을 열어 달라고 하는 말
let call = Notification.Name(App.id + ".open")

if args.contains("--quit") { exit(launch.stop(alone) ? 0 : 1) }
if args.contains("--leave") { exit(!launch.leave(alone) ? 1 : Places.tidy(folder) ? 0 : 2) }
if args.contains("--check") { exit(Check.run(launch)) }

// 앞의 것이 막 끝나는 중이거나 launchd에 넘겨주는 중이면 잠깐 기다린다.
guard alone.take(Launch.kept ? 3000 : 0) else {
    if !args.contains("--background") { DistributedNotificationCenter.default().postNotificationName(call, object: nil, userInfo: nil, deliverImmediately: true) }
    exit(0)
}
launch.moved()
/// 처음 켰다. 로그인할 때 켜는 것이 기본이고 설정에서 끌 수 있다.
if !FileManager.default.fileExists(atPath: folder.appendingPathComponent("settings.json").path) { launch.autostart = true }
if !Launch.kept, launch.hand(alone) { exit(0) }

/// 프로그램 전체. 화면 스레드에서 만들고 끝낸다.
final class Entry: NSObject, NSApplicationDelegate {
    private var body: Body?, center: Center?, station: Station?, ends: [DispatchSourceSignal] = [], shade: AnyObject?

    func applicationDidFinishLaunching(_ notification: Notification) {
        let tray = Tray(launch), mark = Mark(folder, boot: boot())
        // 켜지면 곧 또 넘어진다. 다시 켜도 같다.
        if mark.stuck { return quit(tray, mark) }
        do {
            let identity = try Identity(folder), cards = Cards(), station = Station(cards)
            var parts = Body.Parts(mac: station, way: Way(identity.tls), apps: Places.source, dial: Wire.dial), blender: BlenderLink?
            parts.orca = Places.orca
            parts.links = { setup, programs in
                let b = BlenderLink(folder, Addon(folder, places: { Places.blenders(programs) }, running: Places.blending), alive: Places.alive); blender = b
                return [b, ResolveLink(folder, script: App.addons.appendingPathComponent("resolve/watch.lua"), setup, alive: Places.alive) { Places.resolve(programs) }, ObsLink(Places.obsServer, setup, dial: Wire.dial) { Places.obs(programs) }]
            }
            let body = try Body(folder, name: computer(), spki: identity.spki, mark: mark, parts)
            self.body = body; self.station = station; cards.begin(body.lan.set)
            body.runner.loop.post { Way.inside(body.runner.loop, { blender?.inlet?.accept($0) }) { port in try? blender?.inlet?.open(port) } }
            let center = Center(.main, tray, body); self.center = center
            tray.menu = { [weak center] in center?.menu ?? [] }; tray.chose = { [weak center] in center?.chose($0) }
        } catch {
            FileHandle.standardError.write(Data("\(error)\n".utf8)); return quit(tray, mark)
        }
        NSApp.mainMenu = Tray.menu(App.lang(body?.setup.now.lang ?? "system")); listen()
        if launch.asked() || !args.contains("--background") { center?.open() }
    }
    /// 까닭을 말하고 끝낸다. 제대로 끝낸 것이라 launchd가 다시 켜지 않는다. 사용자가 다시 열면 처음부터 한다.
    private func quit(_ tray: Tray, _ mark: Mark) {
        mark.clear(); let lang = App.lang("system"); tray.tell(App.say("ended").of(lang), close: App.say("close").of(lang))
        RunLoop.main.perform { exit(0) }
    }
    private func listen() {
        _ = DistributedNotificationCenter.default().addObserver(forName: call, object: nil, queue: .main) { [weak self] _ in self?.center?.open() }
        shade = shades { [weak self] in DispatchQueue.main.async { self?.center?.worn() } }
        _ = NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.accessibilityDisplayOptionsDidChangeNotification, object: nil, queue: .main) { [weak self] _ in self?.center?.worn() }
        // launchd와 터미널이 끝내라고 할 때도 태블릿에 알리고 끝낸다.
        for s in [SIGTERM, SIGINT] { signal(s, SIG_IGN); let e = DispatchSource.makeSignalSource(signal: s, queue: .main); e.setEventHandler { NSApp.terminate(nil) }; e.resume(); ends.append(e) }
    }
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool { center?.open(); return false }
    func applicationDidBecomeActive(_ notification: Notification) { center?.returned() }
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply { center?.end(); return .terminateNow }

    /// 컴퓨터를 켤 때마다 다른 값
    private func boot() -> String {
        var n = 0; guard sysctlbyname("kern.bootsessionuuid", nil, &n, nil, 0) == 0, n > 1 else { return "" }
        var text = [CChar](repeating: 0, count: n); return sysctlbyname("kern.bootsessionuuid", &text, &n, nil, 0) == 0 ? String(cString: text) : ""
    }
}

let entry = Entry()
NSApplication.shared.setActivationPolicy(.accessory)
NSApplication.shared.delegate = entry
NSApplication.shared.run()
