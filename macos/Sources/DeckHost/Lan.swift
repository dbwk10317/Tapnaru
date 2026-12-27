import DeckCore
import Foundation

/// 태블릿이 찾아올 수 있는 주소. 집 안 주소만 쓴다. VPN과 가상 장치의 것은 뺀다. 어느 스레드에서나 부른다.
package final class Lan {
    /// 네트워크 장치 하나. real은 유선이나 Wi-Fi, way는 인터넷으로 나가는 길이 있다, at은 그 장치의 주소들
    package struct Card: Equatable { package let real: Bool, way: Bool, at: [String]; package init(real: Bool, way: Bool, at: [String]) { self.real = real; self.way = way; self.at = at } }
    private static let most = 4

    private let lock = NSLock(), changed: () -> Void, only: String?
    private var local: [String] = [], port = 0, away = false

    /// changed는 주소나 포트가 달라졌을 때 부른다. only는 시험할 때 이 컴퓨터 안에서만 쓰는 주소
    package init(only: String? = nil, _ changed: @escaping () -> Void) { self.only = only; self.changed = changed; if let only { local = [only] } }

    /// 주소:포트. 인터넷으로 나가는 장치의 것이 앞에 온다.
    package var addresses: [String] { locked { port == 0 ? [] : local.map { "\($0):\(port)" } } }
    /// ready 또는 offline. 맥의 방화벽이 막는지는 알 수 있는 방법이 없다.
    package var state: String { locked { local.isEmpty || away ? "offline" : "ready" } }
    /// 집 안 주소가 있다.
    package var home: Bool { locked { !local.isEmpty } }
    /// 이 주소로 들어온 연결만 받는다.
    package func ours(_ address: String) -> Bool { locked { local.contains(address) } }

    package func set(_ cards: [Card]) { if only == nil { put { local = Lan.pick(cards) } } }
    /// 문을 연 포트. 0이면 닫혔다. away면 맥이 네트워크가 없다고 한다.
    package func opened(_ port: Int, away: Bool = false) { put { self.port = port; self.away = away } }

    private func locked<T>(_ w: () -> T) -> T { lock.lock(); defer { lock.unlock() }; return w() }
    private func put(_ w: () -> Void) { if locked({ let before = (local, port, away); w(); return before != (local, port, away) }) { changed() } }

    /// 바깥으로 나가는 길이 없는 장치는 대개 가상 컴퓨터의 것이다. 진짜 길이 하나라도 있으면 쓰지 않는다.
    package static func pick(_ cards: [Card]) -> [String] {
        let real = cards.filter { c in c.real && c.at.contains(where: home) }, best = real.contains(where: \.way) ? real.filter(\.way) : real
        var all: [String] = []; for a in best.flatMap(\.at) where home(a) && !all.contains(a) { all.append(a) }
        return Array(all.prefix(most))
    }
    package static func home(_ address: String) -> Bool {
        let w = address.split(separator: ".", omittingEmptySubsequences: false), b = w.compactMap { $0.count <= 3 && $0.allSatisfy { $0.isASCII && $0.isNumber } ? UInt8($0) : nil }
        guard w.count == 4, b.count == 4 else { return false }
        return b[0] == 10 || b[0] == 172 && b[1] & 0xF0 == 16 || b[0] == 192 && b[1] == 168
    }
}
