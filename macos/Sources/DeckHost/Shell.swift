import DeckCore

/// 맥의 모양. contrast는 대비 증가, clear는 투명도를 줄이지 않았는가, still은 동작 줄이기
package struct Theme: Equatable {
    package let dark: Bool, contrast: Bool, clear: Bool, still: Bool
    package var paper: Int = 0
    package init(dark: Bool, contrast: Bool, clear: Bool, still: Bool) { self.dark = dark; self.contrast = contrast; self.clear = clear; self.still = still }
    /// 창 뒤에 반투명 재질을 까는가. 화면은 이때 바탕을 칠하지 않는다.
    package var material: Bool { clear && !contrast }
}

/// 화면을 담는 창 하나. 화면은 ui/dist/host이고 인터넷에는 나가지 않는다. 큰 창은 보통 창이고, 작은 창은 앞에 있는 앱의 초점을 빼앗지 않고 맨 위에 뜬다.
package protocol View: AnyObject {
    /// 지금의 자리. 최소화해 두었으면 nil
    var box: Box? { get }
    func post(_ text: String)
    func wear(_ theme: Theme)
    /// 앞으로 가져온다.
    func front()
    /// 작은 창을 내용의 높이에 맞춰 띄운다. 이미 떠 있으면 크기만 맞춘다.
    func fit()
    func close()
}
/// 창에서 온 알림
package struct ViewEars {
    /// 화면이 보낸 글, 사용자가 창을 닫았다, 화면을 그리는 프로세스가 죽었다(이 창은 더 쓸 수 없다)
    package let heard: (String) -> Void, shut: () -> Void, fell: () -> Void
    package init(heard: @escaping (String) -> Void, shut: @escaping () -> Void, fell: @escaping () -> Void) { self.heard = heard; self.shut = shut; self.fell = fell }
}

/// 아직 쓸 수 없는 허용 하나. id는 contract/host-ui.ts의 Permission.id, title과 why는 native-text.json에 있는 이름이다. again은 허용했지만 다시 켜야 한다는 뜻이다.
package struct Lack: Equatable {
    package let id: String, title: String, why: String, needed: Bool, again: Bool

    /// 지금 모자란 것들. 먼저 안내할 것이 앞에 온다. 다른 앱에 키를 넣는 허용은 설정에서 부르는 이름이 macOS 27과 27.3에서 바뀌었다.
    /// picks는 앱을 골라 허용할 수 있는 맥(27.3부터), reads는 입력 모니터링이 허용됐는가, asked는 그것을 이미 물었는가
    package static func all(_ grant: Grant, macOS: Int, picks: Bool, reads: Bool, asked: Bool) -> [Lack] {
        func control(_ why: String, _ needed: Bool) -> Lack { Lack(id: "accessibility", title: picks ? "overrideTitle" : macOS >= 27 ? "controlTitle" : "accessibilityTitle", why: why, needed: needed, again: false) }
        let input = reads ? [] : [Lack(id: "input", title: "inputTitle", why: "inputWhy", needed: false, again: asked)]
        return switch grant {
        case .none: [control(picks ? "overrideWhy" : "accessibilityWhy", true)] + input
        case .some: input + [control("overrideSome", false)]                                     // 앱을 고른 것은 사용자의 뜻일 수 있다. 다른 것을 먼저 안내한다.
        case .all: input
        }
    }
}

/// 메뉴 막대와 창에 관해 맥에 부탁하는 일. 부르는 것도 알리는 것도 화면 스레드에서만 하고, 부른 자리에서 곧바로 알리지 않는다.
package protocol Shell: AnyObject {
    /// 지금의 모양. 바뀌면 Center.worn을 부른다.
    var theme: Theme { get }
    /// 쓸 수 있는 화면. 사용자가 보고 있는 화면이 앞에 온다. 큰 창의 제목 줄 높이
    var screens: [Panes.Screen] { get }
    var title: Double { get }
    /// 큰 창을 이 자리에 연다. 곧바로 보인다.
    func open(_ at: Box, _ theme: Theme, _ ears: ViewEars) -> View
    /// 작은 창을 만든다. fit을 부를 때까지 보이지 않는다.
    func small(_ theme: Theme, _ ears: ViewEars) -> View
    /// 메뉴 막대의 아이콘. nil이면 감춘다.
    func bar(_ bar: Bar?)
    /// 메뉴 막대의 아이콘에서 한 문장을 알린다. 아이콘이 없으면 하지 않는다.
    func say(_ text: String)
    /// 한 문장을 알리고 닫기를 기다린다.
    func tell(_ text: String, close: String)
    /// 폴더를 고르게 한다. 고르지 않았으면 nil
    func folder(_ title: String, _ done: @escaping (String?) -> Void)
    /// 저장할 곳을 묻고 받은 글을 그대로 쓴다. 쓰지 못했으면 거짓. 고르지 않은 것은 참이다.
    func save(_ name: String, _ text: String, _ done: @escaping (Bool) -> Void)
    /// 아직 쓸 수 없는 허용
    func lacking() -> [Lack]
    /// 맥이 사용자에게 묻게 하거나, 허용하는 설정을 연다. apps는 태블릿에 등록한 앱들의 번들 ID
    func grant(_ id: String, apps: [String])
    /// 로그인할 때 저절로 켜는가. 바꾸지 못할 수도 있다.
    var autostart: Bool { get set }
    /// 끝내겠다고 했다. 맥이 끝낼 때 Center.end를 부른다.
    func quit()
}
/// 메뉴 막대의 아이콘과 그 이름
package struct Bar: Equatable {
    package enum Icon { case idle, control, paused }
    package let icon: Icon, tip: String
    package init(_ icon: Icon, _ tip: String) { self.icon = icon; self.tip = tip }
}

/// 창이 놓일 자리. 첫 화면의 왼쪽 위에서 잰다. 크기는 contract/host-ui.ts가 정한다.
package enum Framing {
    /// 큰 창 안쪽의 폭과 높이. 작은 창의 폭과 가장 큰 높이, 메뉴 막대와의 사이
    package static let widths = 720.0...1100.0, heights = 560.0...800.0, start = (width: 980.0, height: 700.0), small = 460.0, tallest = 420.0, gap = 28.0

    /// 큰 창의 자리(제목 줄까지). saved는 keep이 돌려준 값이다. 그 화면이 없어졌으면 보고 있는 화면의 가운데에 연다.
    package static func main(_ saved: [Int]?, _ screens: [Panes.Screen], _ title: Double) -> Box {
        var size = start, from: (x: Double, y: Double)?, on = screens.first?.visible
        if let s = saved, s.count == 4, case let (x, y, w, h) = (Double(s[0]), Double(s[1]), Double(s[2]), Double(s[3])), widths.contains(w), heights.contains(h),
           let screen = screens.first(where: { has($0.whole, x + 200, y + title / 2) }) { size = (w, h); from = (x, y); on = screen.visible }
        guard let on else { return Box(0, 0, size.width, size.height + title) }
        let w = min(size.width, on.width), h = min(size.height + title, on.height)
        guard let from else { return Box(on.x + ((on.width - w) / 2).rounded(), on.y + ((on.height - h) / 2).rounded(), w, h) }
        return Box(min(max(from.x, on.x), on.x + on.width - w), min(max(from.y, on.y), on.y + on.height - h), w, h)
    }
    /// 다음에 같은 자리에 열도록 저장할 값: 왼쪽, 위, 안쪽의 폭과 높이
    package static func keep(_ b: Box, _ title: Double) -> [Int] {
        [Int(b.x), Int(b.y), Int(min(max(b.width, widths.lowerBound), widths.upperBound)), Int(min(max(b.height - title, heights.lowerBound), heights.upperBound))]
    }
    /// 작은 창의 자리. 이미 떠 있으면(at) 왼쪽 위는 그대로 두고, 아니면 보고 있는 화면의 위쪽 가운데다. tall은 화면이 잰 내용의 높이(재지 못했으면 nil)
    package static func overlay(_ tall: Double?, _ at: Box?, _ screens: [Panes.Screen]) -> Box {
        let h = tall.map { $0 > 0 ? min($0, tallest) : tallest } ?? tallest
        if let at { return Box(at.x, at.y, small, h) }
        guard let on = screens.first?.visible else { return Box(0, 0, small, h) }
        return Box(on.x + ((on.width - small) / 2).rounded(), on.y + gap, small, h)
    }
    private static func has(_ b: Box, _ x: Double, _ y: Double) -> Bool { x >= b.x && x < b.x + b.width && y >= b.y && y < b.y + b.height }
}
