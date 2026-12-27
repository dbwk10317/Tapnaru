import AppKit
import DeckCore
import DeckHost
import Foundation

/// 이 맥에 깔려 있거나 켜져 있는 앱을 찾는다. 앱을 켜지도 바꾸지도 않는다. 어느 스레드에서나 부른다.
enum Places {
    private static let home = FileManager.default.homeDirectoryForCurrentUser
    private static func running(_ id: String) -> [NSRunningApplication] { NSRunningApplication.runningApplications(withBundleIdentifier: id) }
    /// 프로세스가 아직 있는가
    static func alive(_ process: Int32) -> Bool { kill(process, 0) == 0 || errno == EPERM }

    static func app(_ a: NSRunningApplication) -> Scene.App {
        Scene.App(process: a.processIdentifier, id: a.bundleIdentifier ?? "", name: a.localizedName ?? "", path: (a.bundleURL ?? a.executableURL)?.path ?? "")
    }
    static func app(_ process: Int32) -> Scene.App? { NSRunningApplication(processIdentifier: process).map(app) }

    /// 앱 목록이 묻는 것
    static let source = Programs.Source(
        shelf: { Shelf.apps(in: [URL(fileURLWithPath: "/Applications"), home.appendingPathComponent("Applications"), URL(fileURLWithPath: "/System/Applications")]) },
        open: { NSWorkspace.shared.runningApplications.filter { $0.activationPolicy == .regular }.map { let a = app($0); return Found(id: a.id, name: a.name, path: a.path) } },
        picture: picture)

    /// 앱의 그림. 96×96 PNG
    private static func picture(_ path: String) -> String? {
        let size = 96, icon = NSWorkspace.shared.icon(forFile: path)
        guard let bits = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: size, pixelsHigh: size, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0), let page = NSGraphicsContext(bitmapImageRep: bits) else { return nil }
        NSGraphicsContext.saveGraphicsState(); NSGraphicsContext.current = page; page.imageInterpolation = .high
        icon.draw(in: NSRect(x: 0, y: 0, width: size, height: size), from: .zero, operation: .copy, fraction: 1)
        NSGraphicsContext.restoreGraphicsState()
        return bits.representation(using: .png, properties: [:])?.base64EncodedString()
    }

    // ── 연동하는 앱 ──

    /// 깔린 Blender. 앱 안에 portable 폴더가 있으면 설정을 거기에 둔다.
    static func blenders(_ programs: Programs) -> [Addon.Spot] {
        programs.places("blender").compactMap { path in
            let app = URL(fileURLWithPath: path), exe = app.appendingPathComponent("Contents/MacOS/Blender"), own = app.appendingPathComponent("Contents/Resources/portable")
            guard FileManager.default.isExecutableFile(atPath: exe.path), let v = Shelf.read(app).flatMap({ Version($0.version) }), v.parts.count >= 2 else { return nil }
            return Addon.Spot(exe: exe, version: v, home: FileManager.default.fileExists(atPath: own.path) ? own : home.appendingPathComponent("Library/Application Support/Blender/\(v.parts[0]).\(v.parts[1])"))
        }
    }
    /// 켜진 지 ms가 지난 Blender가 있는가
    static func blending(_ ms: Int64) -> Bool { running("org.blenderfoundation.blender").contains { a in a.launchDate.map { -$0.timeIntervalSinceNow * 1000 >= Double(ms) } ?? true } }

    /// 이 프로그램이 Blender에 넣은 애드온을 거두고, 끝날 때까지 기다린다. 남은 것이 없으면 참
    static func tidy(_ folder: URL) -> Bool {
        let programs = Programs(salt: "", source) {}, until = Uptime.now() + 8000; programs.look(catalog: true)
        while programs.list().isEmpty, Uptime.now() < until { usleep(20_000) }
        return Addon(folder, places: { blenders(programs) }, running: blending).clear()
    }

    /// 깔린 DaVinci Resolve. 켜져 있으면 그것을, 아니면 가장 새것을 고른다.
    static func resolve(_ programs: Programs) -> ResolveLink.Spot? {
        let open = Packs.of("resolve")?.macos.flatMap(running) ?? [], found = programs.places("resolve").compactMap { path -> ResolveLink.Spot? in
            let app = URL(fileURLWithPath: path), tool = app.appendingPathComponent("Contents/Libraries/Fusion/fuscript")
            guard FileManager.default.isExecutableFile(atPath: tool.path) else { return nil }
            return ResolveLink.Spot(tool: tool, version: Shelf.read(app)?.version ?? "", process: open.first { $0.bundleURL?.path == path }?.processIdentifier)
        }
        return found.first { $0.process != nil } ?? found.max { (Version($0.version) ?? Version("0")!) < (Version($1.version) ?? Version("0")!) }
    }
    /// OBS가 WebSocket 설정을 적어 두는 파일. 맥의 OBS에는 들고 다니는 방식이 없어서 자리가 하나다.
    static let obsServer = home.appendingPathComponent("Library/Application Support/obs-studio/plugin_config/obs-websocket/config.json")
    /// 켜 둔 OBS. 여럿이면 먼저 켠 것이다. 꺼져 있으면 깔린 것 가운데 가장 새것을 본다.
    static func obs(_ programs: Programs) -> ObsLink.Spot? {
        func since(_ a: NSRunningApplication) -> TimeInterval { a.launchDate?.timeIntervalSince1970 ?? 0 }
        func version(_ app: URL?) -> String? { app.flatMap(Shelf.read)?.version }
        let open = (Packs.of("obs")?.macos.flatMap(running) ?? []).filter { !$0.isTerminated }.min { since($0) < since($1) }
        if let open { return ObsLink.Spot(version: version(open.bundleURL), run: "\(open.processIdentifier)/\(since(open))", asking: Front.asks(open.processIdentifier, open.bundleIdentifier ?? "")) }
        let found = programs.places("obs").compactMap { version(URL(fileURLWithPath: $0)) }
        return found.max { (Version($0) ?? Version("0")!) < (Version($1) ?? Version("0")!) }.map { ObsLink.Spot(version: $0, run: nil) }
    }
    /// 깔린 Orca와 거기에 딸린 명령
    static func orca() -> Quota.Spot? {
        let id = "com.stablyai.orca", open = running(id)
        guard let app = open.first?.bundleURL ?? NSWorkspace.shared.urlForApplication(withBundleIdentifier: id), case let tool = app.appendingPathComponent("Contents/Resources/bin/orca"), FileManager.default.isExecutableFile(atPath: tool.path) else { return nil }
        return Quota.Spot(tool: tool, open: !open.isEmpty)
    }
}
