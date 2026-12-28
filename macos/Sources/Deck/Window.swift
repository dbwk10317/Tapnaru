import AppKit
import DeckCore
import DeckHost
import Foundation
import WebKit

/// 화면을 담는 창 하나. 앱에 든 파일만 읽고 인터넷에는 나가지 않는다.
final class Window: NSObject, View, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate {
    /// 작은 창. 앞에 있는 앱의 초점을 가져오지 않는다.
    private final class Slip: NSPanel { override var canBecomeKey: Bool { false }; override var canBecomeMain: Bool { false } }
    /// 웹 화면. 뒤에 있는 창을 누른 첫 번째 클릭도 받고, 웹의 메뉴는 열지 않는다.
    private final class Face: WKWebView {
        override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
        override func willOpenMenu(_ menu: NSMenu, with event: NSEvent) { menu.removeAllItems() }
    }
    private static let round = 16.0
    /// 내용의 높이를 재는 글. Windows의 것과 같다.
    private static let tall = "(()=>{const m=document.querySelector('main');m.style.height='auto';const h=m.scrollHeight;m.style.height='';return h})()"
    /// 열려 있는 큰 창의 수
    private static var mains = 0

    private let window: NSWindow, web: Face, under = NSVisualEffectView(), small: Bool, ears: ViewEars
    private var over = false

    /// at이 있으면 큰 창이고 곧바로 보인다. 없으면 작은 창이고 fit을 부를 때 보인다.
    init(_ at: Box?, _ theme: Theme, _ ears: ViewEars) {
        self.ears = ears; small = at == nil
        window = small ? Slip(contentRect: NSRect(x: 0, y: 0, width: Framing.small, height: Framing.tallest), styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: true)
            : NSWindow(contentRect: NSRect(x: 0, y: 0, width: Framing.start.width, height: Framing.start.height), styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView], backing: .buffered, defer: true)
        let room = NSView(frame: NSRect(origin: .zero, size: window.frame.size)), title = small ? 0 : Screens.title, relay = Relay(), c = WKWebViewConfiguration()
        c.websiteDataStore = .nonPersistent(); c.userContentController.add(relay, name: "host"); c.setURLSchemeHandler(relay, forURLScheme: Relay.scheme)
        web = Face(frame: NSRect(x: 0, y: 0, width: room.bounds.width, height: room.bounds.height - title), configuration: c)
        super.init()
        relay.heard = { [weak self] text in self?.tell { $0.heard(text) } }
        window.delegate = self; web.navigationDelegate = self; web.uiDelegate = self
        window.isReleasedWhenClosed = false; window.title = App.name; window.contentView = room; room.wantsLayer = true
        under.frame = room.bounds; under.autoresizingMask = [.width, .height]; web.autoresizingMask = [.width, .height]; room.addSubview(under); room.addSubview(web)
        under.blendingMode = .behindWindow; under.state = small ? .active : .followsWindowActiveState; under.material = small ? .popover : .underWindowBackground
        if small {
            window.level = .floating; window.hidesOnDeactivate = false; window.canHide = false; window.hasShadow = true; window.isOpaque = false; window.backgroundColor = .clear
            window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
            room.layer?.cornerRadius = Window.round; room.layer?.masksToBounds = true
        } else {
            window.titlebarAppearsTransparent = true; window.titlebarSeparatorStyle = .none; window.collectionBehavior = [.fullScreenNone]
            window.contentMinSize = NSSize(width: Framing.widths.lowerBound, height: Framing.heights.lowerBound + title); window.contentMaxSize = NSSize(width: Framing.widths.upperBound, height: Framing.heights.upperBound + title)
        }
        empty(web); wear(theme); web.load(URLRequest(url: Relay.page))
        if let at { Window.mains += 1; window.setFrame(Screens.rect(at), display: false); front() }
    }

    var box: Box? { window.isMiniaturized ? nil : Screens.box(window.frame) }
    func post(_ text: String) { web.callAsyncJavaScript("hostReceive(text)", arguments: ["text": text], in: nil, in: .page, completionHandler: nil) }
    /// 재질이 없을 때의 바탕은 ui/src/host.css의 --base와 같다. 화면이 그려지기 전에도 흰 창이 번쩍이지 않는다.
    func wear(_ theme: Theme) {
        func color(_ r: Int, _ g: Int, _ b: Int) -> NSColor { NSColor(srgbRed: Double(r) / 255, green: Double(g) / 255, blue: Double(b) / 255, alpha: 1) }
        let paper = theme.contrast ? theme.dark ? color(0, 0, 0) : color(0xFF, 0xFF, 0xFF) : color(theme.paper >> 16, (theme.paper >> 8) & 255, theme.paper & 255)
        window.appearance = theme.contrast ? nil : NSAppearance(named: theme.dark ? .darkAqua : .aqua)
        under.isHidden = !theme.material; web.underPageBackgroundColor = theme.material ? .clear : paper
        if !small { window.backgroundColor = theme.material ? .windowBackgroundColor : paper }
    }
    func front() {
        Window.show(); if window.isMiniaturized { window.deminiaturize(nil) }
        // 앞으로 나오는 일은 부탁이라 맥이 들어주지 않을 수 있다. 그래도 창은 보이게 한다.
        NSApp.setActivationPolicy(.regular); NSApp.activate(); window.makeKeyAndOrderFront(nil); window.orderFrontRegardless()
    }
    func fit() {
        web.evaluateJavaScript(Window.tall) { [weak self] v, _ in
            guard let self, !over else { return }
            window.setFrame(Screens.rect(Framing.overlay((v as? NSNumber)?.doubleValue, window.isVisible ? box : nil, Screens.all)), display: true)
            Window.show(); window.invalidateShadow(); window.orderFrontRegardless()
        }
    }
    /// 큰 창을 모두 닫으면서 앱을 숨겨 두었다. 숨긴 앱의 창은 순서를 앞으로 옮겨도 보이지 않는다.
    private static func show() { if NSApp.isHidden { NSApp.unhideWithoutActivation() } }
    func close() {
        if over { return }
        over = true; window.delegate = nil; web.navigationDelegate = nil; web.uiDelegate = nil; web.stopLoading()
        web.configuration.userContentController.removeScriptMessageHandler(forName: "host"); window.close()
        guard !small else { return }
        // 큰 창이 없으면 Dock과 앱 바꾸기에서 빠지고, 앞에 있던 앱으로 돌아간다. 곧바로 다시 여는 일도 있다.
        Window.mains -= 1; DispatchQueue.main.async { if Window.mains == 0 { NSApp.hide(nil); NSApp.setActivationPolicy(.accessory) } }
    }
    /// 부른 자리에서 곧바로 알리지 않는다.
    private func tell(_ what: @escaping (ViewEars) -> Void) { DispatchQueue.main.async { [weak self] in if let self, !over { what(ears) } } }

    // ── 창과 웹 화면이 묻는 것 ──

    func windowShouldClose(_ sender: NSWindow) -> Bool { tell { $0.shut() }; return false }
    /// 처음 연 화면 말고는 어디로도 가지 않는다.
    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction) async -> WKNavigationActionPolicy {
        navigationAction.targetFrame?.isMainFrame == true && navigationAction.request.url == Relay.page ? .allow : .cancel
    }
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? { nil }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { tell { $0.fell() } }
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { tell { $0.fell() } }
}

/// 화면이 보내는 글을 받고, 화면이 달라는 파일을 앱 안에서 찾아 준다. 웹 화면은 이것을 놓아주지 않으므로 창과 따로 둔다.
final class Relay: NSObject, WKScriptMessageHandler, WKURLSchemeHandler {
    static let scheme = "deck", page = URL(string: "deck://host/index.html")!
    private static let kinds = ["html": "text/html; charset=utf-8", "js": "text/javascript; charset=utf-8", "css": "text/css; charset=utf-8", "otf": "font/otf", "webp": "image/webp", "txt": "text/plain; charset=utf-8"]
    /// 묶은 앱에서는 contract의 옆에 있고, 개발할 때는 ui가 만들어 둔 자리에 있다.
    static let files: URL = {
        let near = Contract.folder.deletingLastPathComponent(), packed = near.appendingPathComponent("host")
        return FileManager.default.fileExists(atPath: packed.path) ? packed : near.appendingPathComponent("ui/dist/host")
    }()
    var heard: (String) -> Void = { _ in }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.name == "host", message.frameInfo.isMainFrame, message.frameInfo.request.url == Relay.page,
              let text = message.body as? String, text.utf16.count <= HostLimits.log * 6 + 2048 else { return }
        // 기록은 JSON 이스케이프와 파일 이름을 포함하므로 본문의 길이로 한도를 확인한다.
        if text.utf16.count > 65536 {
            guard let request = try? Json.parse(text), request["t"]?.text == "log.export",
                  let log = request["text"]?.text, !log.isEmpty, log.utf16.count <= HostLimits.log else { return }
        }
        heard(text)
    }
    func webView(_ webView: WKWebView, start urlSchemeTask: any WKURLSchemeTask) {
        let request = urlSchemeTask.request
        guard let url = request.url, request.httpMethod == "GET", url.scheme == Relay.scheme, url.host == "host",
              url.port == nil, url.user == nil, url.password == nil, url.query == nil, url.fragment == nil
        else { return urlSchemeTask.didFailWithError(URLError(.badURL)) }
        let root = Relay.files.resolvingSymlinksInPath()
        let file = root.appendingPathComponent(url.path).standardizedFileURL.resolvingSymlinksInPath()
        let kind = Relay.kinds[file.pathExtension]
        let data = kind != nil && file.path.hasPrefix(root.path + "/") ? try? Data(contentsOf: file) : nil
        // 화면 자체가 없으면 빈 창으로 두지 않고 열지 못했다고 알린다(didFailProvisionalNavigation).
        if data == nil, url == Relay.page { return urlSchemeTask.didFailWithError(URLError(.fileDoesNotExist)) }
        let head = data == nil ? [:] : ["Content-Type": kind ?? "", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"]
        guard let answer = HTTPURLResponse(url: url, statusCode: data == nil ? 404 : 200, httpVersion: "HTTP/1.1", headerFields: head) else { return urlSchemeTask.didFailWithError(URLError(.badServerResponse)) }
        urlSchemeTask.didReceive(answer); if let data { urlSchemeTask.didReceive(data) }; urlSchemeTask.didFinish()
    }
    func webView(_ webView: WKWebView, stop urlSchemeTask: any WKURLSchemeTask) {}
}

/// 화면들의 자리. 맥은 첫 화면의 왼쪽 아래에서 위로 재고, 이 프로그램은 왼쪽 위에서 아래로 잰다. 화면 스레드에서만 부른다.
enum Screens {
    private static var top: Double { NSScreen.screens.first.map { Double($0.frame.maxY) } ?? 0 }
    static func box(_ r: NSRect) -> Box { Box(r.minX, top - r.maxY, r.width, r.height) }
    static func rect(_ b: Box) -> NSRect { NSRect(x: b.x, y: top - b.y - b.height, width: b.width, height: b.height) }
    private static func screen(_ s: NSScreen) -> Panes.Screen { Panes.Screen(whole: box(s.frame), visible: box(s.visibleFrame)) }
    /// 첫 화면이 앞에 온다.
    static var plain: [Panes.Screen] { NSScreen.screens.map(screen) }
    /// 사용자가 보고 있는 화면이 앞에 온다. 키를 받는 창이 있는 화면이다.
    static var all: [Panes.Screen] { let main = NSScreen.main; return (NSScreen.screens.filter { $0 == main } + NSScreen.screens.filter { $0 != main }).map(screen) }
    /// 제목 줄의 높이
    static let title = Double(NSWindow.frameRect(forContentRect: .zero, styleMask: [.titled]).height)
}
