import DeckCore
import Dispatch
import Foundation

/// 앞 창을 한 번 살핀 것. hint는 묻기 바로 전에 앞에 있다고 알려져 있던 앱이다. began은 묻기 시작한 때다. 답이 오는 사이에 바뀌었을 수 있으므로 시작한 때의 모습으로 친다.
/// order는 물은 차례다. 1 ms 안에 두 번 물을 수 있어서 때로는 앞뒤를 가릴 수 없다.
package struct Look { package let scene: Scene, hint: Int32?, began: Int64, order: Int }

/// 앞에 있는 앱에 창과 글자 칸을 묻는다. 앱이 바쁘면 답이 늦으므로 전용 줄에서 한 번에 하나씩 묻고, 판단하는 줄은 정한 만큼만 기다린다.
package final class Eyes {
    private final class Question { let ready = DispatchSemaphore(value: 0); var over = false, answer: Look? }

    private let ahead: () -> Int32?, ask: () -> Scene, told: (Look) -> Void
    private let queue = DispatchQueue(label: "앞 창", qos: .userInteractive), lock = NSLock(), peeking = Flag()
    private var count = 0, newest: Look?
    /// 가장 늦게 온 답. told가 아직 전하지 못한 것도 여기 있다.
    package var last: Look? { locked { newest } }
    /// 지금까지 물은 횟수. 이보다 큰 차례(Look.order)의 답은 이 뒤에 묻기 시작한 것이다.
    package var asked: Int { locked { count } }

    /// ahead는 앞에 있다고 알려진 앱(기다리지 않고 답한다), ask는 그 앱에 묻는 일(기다릴 수 있다). told는 답이 올 때마다 전용 줄에서 부른다.
    package init(ahead: @escaping () -> Int32?, ask: @escaping () -> Scene, told: @escaping (Look) -> Void) { self.ahead = ahead; self.ask = ask; self.told = told }

    /// 뒤에서 한 번 살핀다. 앞서 살피던 것이 끝나지 않았으면 그것으로 충분하다.
    package func peek() { if peeking.raise() { queue.async { [weak self] in if let self { _ = peeking.take(); _ = look() } } } }
    /// 지금 묻고 ms까지만 기다린다. 늦으면 nil이고, 늦게 온 답은 told로 간다.
    package func look(within ms: Int) -> Look? {
        let q = Question()
        queue.async { [weak self] in
            // 기다리던 쪽이 떠났다. 앞의 물음이 이미 같은 것을 물었고, 바쁜 앱에 물음을 쌓지 않는다.
            guard let self, !locked({ q.over }) else { return }
            let l = look(); locked { q.answer = l }; q.ready.signal()
        }
        _ = q.ready.wait(timeout: .now() + .milliseconds(ms))
        return locked { q.over = true; return q.answer }
    }
    private func look() -> Look { let order = locked { count += 1; return count }, hint = ahead(), began = Uptime.now(), l = Look(scene: ask(), hint: hint, began: began, order: order); locked { newest = l }; told(l); return l }
    private func locked<T>(_ w: () -> T) -> T { lock.lock(); defer { lock.unlock() }; return w() }
}
