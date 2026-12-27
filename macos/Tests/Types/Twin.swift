// Bridge.swift의 짝. 형식을 볼 때만 쓴다(scripts/test_macos.py). 이름과 자리는 원본과 같다. 같은지도 그때 견준다.
import DeckCore
import DeckHost
import Foundation
import MacKit

func cf(_ s: String) -> CFString { fatalError() }
func cf(_ a: [String]) -> CFArray { fatalError() }
func cf(_ d: [String: Any]) -> CFDictionary { fatalError() }
func cf(_ a: [[String: Any]]) -> CFArray { fatalError() }
func cf(_ d: Data) -> CFData { fatalError() }
func cf(_ on: Bool) -> CFBoolean { fatalError() }
func list(_ a: CFArray?) -> [AnyObject]? { fatalError() }
func element(_ v: AnyObject?) -> AXUIElement? { fatalError() }
func wrapped(_ v: AnyObject?) -> AXValue? { fatalError() }
struct Pane: Hashable {
    let element: AXUIElement
    static func == (a: Pane, b: Pane) -> Bool { fatalError() }
    func hash(into h: inout Hasher) {}
}
func exists(_ window: CGWindowID) -> Bool { fatalError() }
func windows() -> [[String: Any]] { fatalError() }
func facts() -> [String: Any] { fatalError() }
final class Act: NSObject {
    static func item(_ title: String, _ key: String = "", _ work: @escaping () -> Void) -> NSMenuItem { fatalError() }
    static func button(_ b: NSButton, _ work: @escaping () -> Void) -> AnyObject { fatalError() }
}
enum Edit { static let undo = Selector("undo:"), redo = Selector("redo:"), cut = Selector("cut:"), copy = Selector("copy:"), paste = Selector("paste:"), all = Selector("selectAll:"), close = Selector("performClose:") }
func shades(_ told: @escaping () -> Void) -> AnyObject { fatalError() }
let hollow = true
func empty(_ v: WKWebView) { fatalError() }
func adapters() -> [String: String] { fatalError() }
func services(_ store: SCDynamicStore?, _ pattern: String) -> [[String: Any]] { fatalError() }
func computer() -> String { fatalError() }
func signer(_ key: Data) -> SecKey? { fatalError() }
enum Trust {
    static var picks: Bool { fatalError() }
    static var now: Grant { fatalError() }
    static func may(_ app: String, _ now: Grant) -> Bool { fatalError() }
    static func ask(_ apps: [String]) { fatalError() }
}
