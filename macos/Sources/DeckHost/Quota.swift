import DeckCore
import Dispatch
import Foundation

/// 코딩 에이전트의 사용량. 이 컴퓨터에 Orca가 깔려 있고 켜져 있을 때 거기에 딸린 명령에 묻는다. 태블릿이 보고 있는 동안에만 가끔 묻고, Orca를 켜거나 계정을 건드리지 않는다.
/// 답에는 계정의 주소도 들어 있다. 한도의 숫자만 꺼내고(Usage) 그 자리에서 버린다.
package final class Quota {
    /// 깔린 Orca. tool은 딸린 명령, open은 그 앱이 켜져 있는가
    package struct Spot { package let tool: URL, open: Bool; package init(tool: URL, open: Bool) { self.tool = tool; self.open = open } }

    /// Orca도 몇 분에 한 번 새로 알아본다. 이보다 자주 물을 까닭이 없다.
    private static let every: Int64 = 90_000
    /// 깔렸는지는 가끔만 다시 본다.
    private static let absent: Int64 = 300_000
    private static let most = 1 << 20

    private let patience: Int64, place: () -> Spot?, tell: ([Agent]) -> Void
    private let worker = DispatchQueue(label: "사용량", qos: .utility), lock = NSLock()
    private var allowed = true, none = false, over = false, busy = false, misses = 0
    /// 지금 묻고 있는가. 들은 것을 전할 때까지다.
    package var asking: Bool { lock.lock(); defer { lock.unlock() }; return busy }
    /// 다음에 물을 때. 시험은 때를 앞당긴다.
    package var dueAt = Int64.min / 2

    /// place는 깔린 Orca를 찾는다. 깔리지 않았으면 nil이다. 뒤에서 부른다. tell은 새로 읽은 값을 받는다. 이 컴퓨터에서 읽을 수 없으면 빈 목록이다. 다른 스레드에서 부르고, 여기로 다시 부르면 안 된다.
    package init(patience: Int64 = 20_000, place: @escaping () -> Spot?, tell: @escaping ([Agent]) -> Void) { self.patience = patience; self.place = place; self.tell = tell }
    package func end() { lock.lock(); over = true; lock.unlock() }

    /// 물을 때가 됐으면 묻는다. 자주 불러도 된다. wanted는 보고 있는 태블릿이 있는가, allow는 이 컴퓨터의 부하와 사용량을 보내도록 해 두었는가
    package func look(_ wanted: Bool, _ allow: Bool) {
        lock.lock(); defer { lock.unlock() }
        if over { return }
        // 보내지 않기로 했으면 앞서 보낸 것도 거둔다. 다시 허락하면 곧바로 묻는다.
        if allow != allowed { allowed = allow; dueAt = .min / 2 }
        guard allow else { if !none { none = true; tell([]) }; return }
        guard wanted, !busy, Uptime.now() >= dueAt else { return }
        busy = true
        worker.async { [weak self] in if let self { told(ask()) } }
    }

    private func ask() -> (here: Bool, agents: [Agent]?) {
        guard let spot = place() else { return (false, []) }
        guard spot.open, let raw = Tool.read(spot.tool, ["account", "list", "--json"], in: spot.tool.deletingLastPathComponent(), patience: patience, most: Quota.most) else { return (true, nil) }
        return (true, Usage.read(String(decoding: raw, as: UTF8.self), now: Int64(Date().timeIntervalSince1970 * 1000)))
    }
    private func told(_ seen: (here: Bool, agents: [Agent]?)) {
        lock.lock(); defer { lock.unlock() }
        busy = false; let now = Uptime.now()
        if over || !allowed { return }
        // Orca가 꺼져 있거나 답하지 않는다. 앞서 보낸 값은 낡아 갈 뿐 지워지지 않는다.
        guard let agents = seen.agents else { dueAt = now + min(15_000 << misses, Quota.absent); misses = min(misses + 1, 5); return }
        misses = 0
        // 한도가 다시 찰 때는 바로 이어서 읽는다.
        let soon = agents.flatMap(\.limits).compactMap(\.leftMs).min().map { $0 + 5000 } ?? Quota.every
        dueAt = now + (seen.here ? min(max(soon, 15_000), Quota.every) : Quota.absent)
        if agents.isEmpty, none { return }
        none = agents.isEmpty; tell(agents)
    }
}
