/// 자격 판단에 쓰는 컴퓨터의 상태. cal은 통과한 교정이고 없으면 nil, gen은 기준 장치가 바뀔 때마다 오르는 번호다.
package struct HostEnv: Equatable, Sendable {
    package var paused = false, screen = "ready", cal: String? = nil, basis = "hub", hub = "unknown", keyboard = "unknown", gen: Int64 = 0
    package init(paused: Bool = false, screen: String = "ready", cal: String? = nil, basis: String = "hub", hub: String = "unknown", keyboard: String = "unknown", gen: Int64 = 0) {
        self.paused = paused; self.screen = screen; self.cal = cal; self.basis = basis; self.hub = hub; self.keyboard = keyboard; self.gen = gen
    }
}

/// 한 태블릿에게 주는 제어 자격. 시각은 이 컴퓨터의 단조 시계(절전 시간 포함).
///
/// 명령은 태블릿이 답한 nonce에 매인다. nonce의 수명은 낸 순간에 정해지므로 답이나 명령이 아무리 늦게 와도 늘어나지 않는다.
/// contract/vectors/lease.json이 기준이다.
package final class HostLease {
    private let nonce: () -> String, key: () -> String, send: (FromHost) -> Void
    package private(set) var env = HostEnv()
    /// 지금까지 본 가장 큰 epoch. 태블릿이 다시 붙어도 이어서 쓴다.
    package private(set) var highest = 0
    private var epoch: Int?
    private var basis = ""
    /// 직접 고르기에서는 확인 키를 누른 뒤 열린다.
    private var open = false
    /// 답을 기다리는 nonce와 낸 시각
    private var waiting: (nonce: String, at: Int64)?
    private var good: [(nonce: String, until: Int64)] = []
    private var nextAt: Int64 = 0
    /// 확인을 기다리는 기한
    package private(set) var confirmBy: Int64?
    private var manualGranted = false
    /// 마지막 자격이 끝난 이유. 태블릿이 내려놓았으면 nil
    package private(set) var ended: String?

    package init(nonce: @escaping () -> String, key: @escaping () -> String, send: @escaping (FromHost) -> Void) { self.nonce = nonce; self.key = key; self.send = send }

    package var holding: String? { epoch != nil && open ? basis : nil }
    package var confirming: Bool { confirmBy != nil }
    /// 다음에 tick을 불러야 하는 시각
    package var wakeAt: Int64? { confirmBy ?? (epoch == nil ? nil : waiting.map { $0.at + Limits.lease } ?? nextAt) }

    package func request(_ epoch: Int, _ basis: String, _ now: Int64) {
        guard epoch > highest, epoch <= Limits.epochs else { send(.leaseRefused(epoch: epoch, code: "stale_session")); return }
        highest = epoch
        end("replaced")
        if let code = refusal(basis) { send(.leaseRefused(epoch: epoch, code: code)); return }
        self.epoch = epoch; self.basis = basis
        if basis == "manual", !manualGranted {
            confirmBy = now + Limits.confirm
            send(.leaseConfirm(epoch: epoch, key: key(), ms: Limits.confirm))
        } else { open = true; issue(now) }
    }

    package func answer(_ epoch: Int, _ nonce: String, _ now: Int64) {
        guard self.epoch == epoch, let w = waiting, w.nonce == nonce else { return }
        if now - w.at >= Limits.lease { end("lease_expired"); return }
        good.append((nonce, w.at + Limits.lease))
        waiting = nil
        nextAt = w.at + Limits.renew
        tick(now)
    }

    /// 태블릿이 내려놓았다. 이 번호까지는 다시 받지 않는다.
    package func release(_ epoch: Int) {
        if epoch <= Limits.epochs { highest = max(highest, epoch) }
        // 가장 최근 번호를 내려놓으면 직접 고르기의 허락도 끝난다. 자격이 먼저 끝나 있었더라도 같다.
        if epoch >= highest { manualGranted = false }
        if let mine = self.epoch, mine <= epoch { clear() }
        send(.leaseEnded(epoch: epoch, code: "released"))
    }

    package func confirm(_ yes: Bool, _ now: Int64) {
        guard confirmBy != nil, let e = epoch else { return }
        confirmBy = nil
        if yes { manualGranted = true; open = true; issue(now) } else { clear(); send(.leaseRefused(epoch: e, code: "pick_denied")) }
    }

    package func update(_ next: HostEnv) {
        let moved = next.gen != env.gen
        env = next
        if moved || refusal("manual") != nil { manualGranted = false }
        guard let e = epoch, let code = refusal(basis) ?? (basis == "manual" && moved ? "manual_device_changed" : nil) else { return }
        if confirmBy != nil { clear(); send(.leaseRefused(epoch: e, code: code)) } else { end(code) }
    }

    package func tick(_ now: Int64) {
        guard let e = epoch else { return }
        if let until = confirmBy { if now >= until { clear(); send(.leaseRefused(epoch: e, code: "pick_expired")) }; return }
        if let w = waiting { if now - w.at >= Limits.lease { end("lease_expired") } } else if now >= nextAt { issue(now) }
        good.removeAll { $0.until <= now }
    }

    /// 이 증표로 온 명령을 받아도 되는가. 되면 nil
    package func check(_ epoch: Int, _ nonce: String, _ now: Int64) -> String? {
        guard self.epoch == epoch else { return "route_lost" }
        return good.contains { $0.nonce == nonce && now < $0.until } ? nil : "expired"
    }

    package func close() { manualGranted = false; clear() }

    /// 자동 자격을 지금 줄 수 없는 이유
    package var why: String? { refusal("auto") }

    private func refusal(_ basis: String) -> String? {
        if env.paused { return "host_paused" }
        if env.screen == "locked" { return "host_locked" }
        if env.screen != "ready" { return "host_asleep" }
        // 직접 고르기는 사람이 확인했고, 한 대만 쓰는 태블릿에는 견줄 상대가 없다. 전에 확인해 둔 배선이 남아 있어도 보지 않는다.
        if basis != "auto" { return nil }
        if env.cal == nil { return "not_calibrated" }
        return (env.basis == "keyboard" ? env.keyboard == "on_path" : env.hub == "present") ? nil : "hub_left"
    }

    private func issue(_ now: Int64) {
        let n = nonce()
        waiting = (n, now)
        send(.leaseChallenge(epoch: epoch!, nonce: n))
    }
    private func end(_ code: String) { guard let e = epoch else { return }; clear(); ended = code; send(.leaseEnded(epoch: e, code: code)) }
    private func clear() { ended = nil; epoch = nil; open = false; waiting = nil; good = []; confirmBy = nil }
}
