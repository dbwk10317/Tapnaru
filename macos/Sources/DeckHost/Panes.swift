import DeckCore

/// 창을 화면의 반쪽이나 전체에 맞추는 자리. 메뉴 막대와 Dock이 차지한 곳은 뺀다.
package struct Panes {
    package enum Place { case left, right, full }
    /// 화면 하나. visible은 메뉴 막대와 Dock을 뺀 곳
    package struct Screen: Equatable { package let whole: Box, visible: Box; package init(whole: Box, visible: Box) { self.whole = whole; self.visible = visible } }

    private static let most = 16
    /// 우리가 옮긴 창. 옮기기 전의 자리와, 옮긴 뒤에 실제로 놓인 자리(글자 크기에 맞춰 스스로 줄이는 앱이 있다)
    private var moved: [(key: Foreground.Key, before: Box, after: Box)] = []
    package init() {}

    /// 창을 어디에 놓아야 하는가. 이미 화면 전체에 맞춘 창을 다시 맞추면 앞의 자리로 돌아간다. 화면을 모르면 nil
    package func target(_ key: Foreground.Key, _ box: Box, _ place: Place, _ screens: [Screen]) -> Box? {
        if place == .full, let m = moved.first(where: { $0.key == key }), Panes.near(m.after, box) { return m.before }
        guard let s = screens.max(by: { Panes.shared($0.whole, box) < Panes.shared($1.whole, box) })?.visible else { return nil }
        let half = (s.width / 2).rounded(.down)
        return switch place { case .full: s; case .left: Box(s.x, s.y, half, s.height); case .right: Box(s.x + half, s.y, s.width - half, s.height) }
    }
    /// 창이 옮겨졌다. after는 옮긴 뒤에 다시 읽은 자리
    package mutating func placed(_ key: Foreground.Key, _ before: Box, _ after: Box, _ place: Place) {
        moved.removeAll { $0.key == key }
        if place == .full, !Panes.near(before, after) { moved.append((key, before, after)) }
        if moved.count > Panes.most { moved.removeFirst() }
    }
    private static func shared(_ a: Box, _ b: Box) -> Double { max(0, min(a.x + a.width, b.x + b.width) - max(a.x, b.x)) * max(0, min(a.y + a.height, b.y + b.height) - max(a.y, b.y)) }
    private static func near(_ a: Box, _ b: Box) -> Bool { [a.x - b.x, a.y - b.y, a.width - b.width, a.height - b.height].allSatisfy { abs($0) <= 2 } }
}
