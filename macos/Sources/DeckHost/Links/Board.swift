import DeckCore

/// 앱이 알려 온 작업. 진행은 모아서 알리고 시작과 끝은 곧바로 알린다. 끝난 것은 한동안 보여 둔다. 판단하는 줄에서만 쓴다.
package final class Board {
    /// step은 진행을 알리는 간격, keep은 끝난 작업을 보여 두는 시간, back은 줄이 끊긴 앱이 다시 이어 오기를 기다리는 시간
    package struct Pace { package var step: Int64 = 250, keep: Int64 = 3_600_000, back: Int64 = 3000; package init() {} }

    private let ears: () -> Ears?, alive: (Int32) -> Bool, pace: Pace
    private var all: [Int32: (job: Job, at: Int64)] = [:]
    private var told = Int64.min / 2, telling = false

    /// alive는 그 프로세스가 아직 켜져 있는지 묻는다.
    package init(_ pace: Pace = Pace(), alive: @escaping (Int32) -> Bool, _ ears: @escaping () -> Ears?) { self.pace = pace; self.alive = alive; self.ears = ears }

    /// 최근 것부터. ageMs는 부른 순간의 값이다.
    package var list: [Job] {
        let now = Uptime.now()
        return all.sorted { ($0.value.at, $1.key) > ($1.value.at, $0.key) }.map { var j = $0.value.job; j.ageMs = now - $0.value.at; return j }
    }

    /// 프로세스 하나의 마지막 작업. age는 끝난 뒤로 지난 시간이다. 줄이 다시 이어지면 앱은 오래전에 끝난 작업도 알려 온다.
    package func put(_ process: Int32, _ job: Job, age: Int64 = 0) {
        let before = all[process]?.job
        if age >= pace.keep { if all.removeValue(forKey: process) != nil { tell(true) }; return }
        all[process] = (job, Uptime.now() - (job.state == "running" ? 0 : age))
        if job.state != "running" { ears()?.after(pace.keep - age) { [weak self] in if let self, all[process]?.job == job { all[process] = nil; tell(true) } } }
        tell(before?.id != job.id || before?.state != job.state)
    }
    /// 앱과의 줄이 끊겼다. 하던 작업이 있었는데 앱이 사라졌으면 끝까지 하지 못한 것이다. back은 다시 이어졌는지 묻는다.
    package func lost(_ process: Int32, _ back: @escaping () -> Bool) {
        guard all[process]?.job.state == "running" else { return }
        ears()?.after(pace.back) { [weak self] in
            guard let self, !back(), let last = all[process], last.job.state == "running" else { return }
            if alive(process) { all[process] = nil; return tell(true) }
            let j = last.job
            put(process, Job(id: j.id, app: j.app, kind: j.kind, state: "failed", done: j.done, total: j.total, unit: j.unit, elapsedMs: j.elapsedMs.map { $0 + Uptime.now() - last.at }, ageMs: 0))
        }
    }
    private func tell(_ now: Bool) {
        let tick = Uptime.now()
        if now || tick - told >= pace.step { told = tick; ears()?.jobs() } else if !telling {
            telling = true
            ears()?.after(told + pace.step - tick) { [weak self] in guard let self else { return }; telling = false; told = Uptime.now(); ears()?.jobs() }
        }
    }
}
