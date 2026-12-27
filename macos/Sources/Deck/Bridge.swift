import AppKit
import ApplicationServices
import CoreGraphics
import DeckHost
import Foundation
import Security
import SystemConfiguration
import WebKit

// 맥에서만 되는 표기를 여기에 모은다. 나머지 파일은 애플의 문서에 적힌 선언만으로 이 PC에서도 형식을 볼 수 있다(scripts/test_macos.py).

func cf(_ s: String) -> CFString { s as CFString }
func cf(_ a: [String]) -> CFArray { a as CFArray }
func cf(_ d: [String: Any]) -> CFDictionary { d as CFDictionary }
func cf(_ a: [[String: Any]]) -> CFArray { a as CFArray }
func cf(_ d: Data) -> CFData { d as CFData }
func cf(_ on: Bool) -> CFBoolean { if on { return kCFBooleanTrue }; return kCFBooleanFalse }

/// 손쉬운 사용이 돌려준 목록
func list(_ a: CFArray?) -> [AnyObject]? { a.map { ($0 as NSArray) as [AnyObject] } }
/// 손쉬운 사용이 돌려준 값 가운데 다른 앱의 부품인 것
func element(_ v: AnyObject?) -> AXUIElement? { v.flatMap { CFGetTypeID($0) == AXUIElementGetTypeID() ? unsafeBitCast($0, to: AXUIElement.self) : nil } }
/// 자리, 크기, 범위, 오류처럼 한 겹 싸인 값
func wrapped(_ v: AnyObject?) -> AXValue? { v.flatMap { CFGetTypeID($0) == AXValueGetTypeID() ? unsafeBitCast($0, to: AXValue.self) : nil } }

/// 창 하나. 다시 물어도 같은 창이면 같다.
struct Pane: Hashable {
    let element: AXUIElement
    static func == (a: Pane, b: Pane) -> Bool { CFEqual(a.element, b.element) }
    func hash(into h: inout Hasher) { h.combine(CFHash(element)) }
}

/// 창이 아직 있는가. 내려 두었거나 다른 데스크탑에 있어도 있는 것이다.
func exists(_ window: CGWindowID) -> Bool {
    var one = UnsafeRawPointer(bitPattern: UInt(window))
    guard let ask = CFArrayCreate(nil, &one, 1, nil), let got = CGWindowListCreateDescriptionFromArray(ask) else { return false }
    return CFArrayGetCount(got) > 0
}
/// 화면에 보이는 창들. 앞에 있는 것부터
func windows() -> [[String: Any]] { CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? [] }

/// 이 사용자의 화면에 관해 맥이 적어 둔 것. 로그인한 화면이 아니면 비어 있다.
func facts() -> [String: Any] { CGSessionCopyCurrentDictionary() as? [String: Any] ?? [:] }

/// 메뉴를 고르면 하는 일
final class Act: NSObject {
    private let work: () -> Void
    private init(_ work: @escaping () -> Void) { self.work = work; super.init() }
    @objc private func go() { work() }
    /// 메뉴 한 줄. 누르면 work를 한다.
    static func item(_ title: String, _ key: String = "", _ work: @escaping () -> Void) -> NSMenuItem {
        let act = Act(work), i = NSMenuItem(title: title, action: #selector(Act.go), keyEquivalent: key); i.target = act; i.representedObject = act; return i
    }
    /// 메뉴 막대의 단추
    static func button(_ b: NSButton, _ work: @escaping () -> Void) -> AnyObject { let act = Act(work); b.target = act; b.action = #selector(Act.go); return act }
}
/// 첫 응답자가 스스로 하는 편집 명령
enum Edit { static let undo = Selector(("undo:")), redo = Selector(("redo:")), cut = #selector(NSText.cut(_:)), copy = #selector(NSText.copy(_:)), paste = #selector(NSText.paste(_:)), all = #selector(NSText.selectAll(_:)), close = #selector(NSWindow.performClose(_:)) }

/// 밝게와 어둡게가 바뀌면 알린다.
func shades(_ told: @escaping () -> Void) -> AnyObject { NSApp.observe(\.effectiveAppearance, options: []) { _, _ in told() } }
/// 웹 화면이 칠하지 않은 자리를 비울 수 있는가. 공개된 길이 없어서, 없어지면 한 가지 색으로 칠한다.
let hollow = WKWebView.instancesRespond(to: Selector(("_setDrawsBackground:")))
func empty(_ v: WKWebView) { if hollow { v.setValue(false, forKey: "drawsBackground") } }

/// 네트워크 장치의 이름과 종류(Ethernet, IEEE80211 …). 가상 컴퓨터나 VPN이 만든 것은 여기에 없다.
func adapters() -> [String: String] {
    var out: [String: String] = [:]
    for one in list(SCNetworkInterfaceCopyAll()) ?? [] where CFGetTypeID(one) == SCNetworkInterfaceGetTypeID() {
        let one = unsafeBitCast(one, to: SCNetworkInterface.self)
        if let name = SCNetworkInterfaceGetBSDName(one) as String?, let kind = SCNetworkInterfaceGetInterfaceType(one) as String? { out[name] = out[name] ?? kind }
    }
    return out
}
/// 네트워크 설정이 적어 둔 것 가운데 이름이 맞는 것
func services(_ store: SCDynamicStore?, _ pattern: String) -> [[String: Any]] {
    (SCDynamicStoreCopyMultiple(store, nil, [pattern] as CFArray) as? [String: Any] ?? [:]).sorted { $0.key < $1.key }.compactMap { $0.value as? [String: Any] }
}
/// 사용자가 시스템 설정에 적은 이 컴퓨터의 이름
func computer() -> String { SCDynamicStoreCopyComputerName(nil, nil) as String? ?? "" }

/// 파일에서 읽은 개인키(X9.63)
func signer(_ key: Data) -> SecKey? { SecKeyCreateWithData(key as CFData, [kSecAttrKeyType: kSecAttrKeyTypeECSECPrimeRandom, kSecAttrKeyClass: kSecAttrKeyClassPrivate] as CFDictionary, nil) }

/// 다른 앱에 묻고 키를 넣는 허용. macOS 27.3부터는 앱을 골라 허용할 수 있어서, 어느 앱인지 정해 물어야 맞는 답이 나온다(정하지 않으면 한 앱만 골라도 참이다).
/// 그렇게 묻는 데 쓰는 이름은 그 앞의 맥에 없어서 켜진 뒤에 찾는다. CGPreflightPostEventAccess는 처음 한 답을 끝까지 되풀이하므로 쓰지 않는다.
enum Trust {
    private static func word(_ name: String) -> String? {
        guard let at = dlsym(UnsafeMutableRawPointer(bitPattern: -2), name) else { return nil }
        return at.assumingMemoryBound(to: Unmanaged<CFString>?.self).pointee.map { $0.takeUnretainedValue() as String }
    }
    private static let target = word("kAXTrustedCheckOptionTargetBundleIdentifier"), every = word("kAXTrustedCheckTargetAllApplications")
    /// 늘 있던 이름이지만 개발 도구의 판마다 형이 달라서 같은 길로 읽는다.
    private static let prompt = word("kAXTrustedCheckOptionPrompt") ?? "AXTrustedCheckOptionPrompt"
    private static func check(_ apps: Any?, ask: Bool = false) -> Bool {
        var o: [String: Any] = [prompt: ask]; if let target, let apps { o[target] = apps }
        return AXIsProcessTrustedWithOptions(o as CFDictionary)
    }
    /// 앱을 골라 허용할 수 있는 맥인가
    static var picks: Bool { target != nil && every != nil }
    static var now: Grant { !AXIsProcessTrusted() ? .none : !picks || check(every) ? .all : .some }
    /// 이 앱에 묻고 키를 넣어도 되는가. 번들 ID가 없는 앱은 고를 수 없다.
    static func may(_ app: String, _ now: Grant) -> Bool { now == .all || now == .some && !app.isEmpty && check(app) }
    /// 맥이 사용자에게 묻게 한다. 앱을 골라 허용한 맥에서는 apps 가운데 아직 고르지 않은 것을 묻고, 없으면 모든 앱을 묻는다. 고를 수 없는 맥이면 대상을 적지 않는다.
    static func ask(_ apps: [String]) {
        let g = now, left = g == .some ? apps.filter { !may($0, g) } : []
        if left.isEmpty { _ = check(every, ask: true) } else { _ = check(left, ask: true) }
    }
}
