import Dispatch
import Foundation

/// 맡긴 일을 차례로 하는 줄. 밀린 일을 마칠 때마다 idle을 한 번 부른다.
/// 네트워크의 알림도 이 줄에서 바로 받는다. 태블릿의 말이 스레드를 건너다니지 않는다.
package final class Loop {
    package let queue: DispatchQueue
    /// 한 차례가 끝날 때마다 부른다. 돌려주는 값은 아무 일이 없어도 다시 부를 때까지의 ms. nil이면 새 일이 올 때까지 쉰다.
    package var idle: (() -> Int64?)?
    /// 일이 끊임없이 밀려와도 이만큼마다 idle을 부른다.
    private static let batch = 64
    private static let key = DispatchSpecificKey<ObjectIdentifier>()
    private let lock = NSLock(), timer: DispatchSourceTimer
    private var work: [() -> Void] = [], called = false, stopped = false

    package init(_ name: String, _ qos: DispatchQoS = .userInteractive) {
        queue = DispatchQueue(label: name, qos: qos, autoreleaseFrequency: .workItem)
        timer = DispatchSource.makeTimerSource(flags: .strict, queue: queue)
        queue.setSpecific(key: Loop.key, value: ObjectIdentifier(self))
        timer.schedule(deadline: .distantFuture)
        timer.setEventHandler { [weak self] in self?.run() }
        timer.activate()
    }

    package var here: Bool { DispatchQueue.getSpecific(key: Loop.key) == ObjectIdentifier(self) }
    package func post(_ w: @escaping () -> Void) {
        lock.lock(); work.append(w); let first = !called; called = true; lock.unlock()
        if first { queue.async { self.run() } }
    }
    /// 이미 이 줄에서 받은 알림을 곧바로 처리한다.
    package func now(_ w: () -> Void) { if !stopped { w() }; run() }
    /// ms 뒤에 한다. 돌려받은 것을 cancel하면 하지 않는다.
    @discardableResult package func after(_ ms: Int, _ w: @escaping () -> Void) -> DispatchWorkItem {
        let item = DispatchWorkItem { [weak self] in self?.now(w) }
        queue.asyncAfter(deadline: .now() + .milliseconds(ms), execute: item)
        return item
    }
    /// 하던 일을 마치고 끝낸다. 이 뒤에 맡긴 일은 하지 않는다.
    package func stop() {
        let end = { self.stopped = true; self.idle = nil; self.timer.cancel() }
        if here { end() } else { queue.sync(execute: end) }
    }

    private func run() {
        lock.lock(); called = false; let todo = work; work.removeAll(keepingCapacity: true); lock.unlock()
        for (i, w) in todo.enumerated() { if stopped { return }; w(); if i % Loop.batch == Loop.batch - 1, i + 1 < todo.count { rest() } }
        rest()
    }
    private func rest() {
        guard !stopped, let idle else { return }
        guard let ms = idle() else { timer.schedule(deadline: .distantFuture); return }
        if ms <= 0 { post {} } else { timer.schedule(deadline: .now() + .milliseconds(Int(min(ms, 60_000))), leeway: .nanoseconds(0)) }
    }
}

/// 여러 스레드에서 올리고 한 곳에서 내리는 표시
package final class Flag {
    private let lock = NSLock(); private var on: Bool
    package init(_ on: Bool = false) { self.on = on }
    /// 내려가 있던 것을 올렸으면 true
    package func raise() -> Bool { lock.lock(); defer { on = true; lock.unlock() }; return !on }
    /// 올라가 있던 것을 내렸으면 true
    package func take() -> Bool { lock.lock(); defer { on = false; lock.unlock() }; return on }
}

/// 여러 스레드에서 울리고 한 곳에서 듣는다. 듣는 쪽이 아직 없을 때 울렸으면 듣기 시작할 때 한 번 알린다.
package final class Bell {
    private let lock = NSLock(); private var ear: (() -> Void)?, rung = false
    package init() {}
    package func ring() { lock.lock(); let e = ear; if e == nil { rung = true }; lock.unlock(); e?() }
    package func listen(_ to: @escaping () -> Void) { lock.lock(); ear = to; let late = rung; rung = false; lock.unlock(); if late { to() } }
}
