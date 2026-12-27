package deck.host

import deck.core.FromHost
import deck.core.Limits

/** 자격 판단에 쓰는 컴퓨터의 상태 */
data class HostEnv(
    val paused: Boolean = false,
    val screen: String = "ready",
    /** 통과한 교정. 없으면 null */
    val cal: String? = null,
    val basis: String = "hub",
    val hub: String = "unknown",
    val keyboard: String = "unknown",
    /** 기준 장치가 바뀔 때마다 오르는 번호 */
    val gen: Long = 0,
)

/**
 * 한 태블릿에게 주는 제어 자격. 시각은 이 컴퓨터의 단조 시계(절전 시간 포함).
 *
 * 명령은 태블릿이 답한 nonce에 매인다. nonce의 수명은 낸 순간에 정해지므로 답이나 명령이 아무리 늦게 와도 늘어나지 않는다.
 */
class HostLease(private val nonce: () -> String, private val key: () -> String, private val send: (FromHost) -> Unit) {
    var env = HostEnv(); private set
    /** 지금까지 본 가장 큰 epoch. 태블릿이 다시 붙어도 이어서 쓴다. */
    var highest = 0
    private var epoch: Int? = null
    private var basis = ""
    private var open = false                                // 직접 고르기에서는 확인 키를 누른 뒤 열린다.
    private var waiting: Pair<String, Long>? = null         // 답을 기다리는 nonce와 낸 시각
    private var good = ArrayList<Pair<String, Long>>()      // 답을 받은 nonce와 만료 시각
    private var nextAt = 0L
    private var confirmUntil: Long? = null
    private var manualGranted = false

    val holding: String? get() = if (epoch != null && open) basis else null
    val confirming: Boolean get() = confirmUntil != null
    val confirmBy: Long? get() = confirmUntil
    /** 마지막 자격이 끝난 이유. 태블릿이 내려놓았으면 null */
    var ended: String? = null; private set
    /** 다음에 [tick]을 불러야 하는 시각 */
    val wakeAt: Long? get() = confirmUntil ?: if (epoch == null) null else waiting?.let { it.second + Limits.LEASE } ?: nextAt

    fun request(epoch: Int, basis: String, now: Long) {
        if (epoch <= highest || epoch > Limits.EPOCHS) { send(FromHost.LeaseRefused(epoch, "stale_session")); return }
        highest = epoch
        end("replaced")
        refusal(basis)?.let { send(FromHost.LeaseRefused(epoch, it)); return }
        this.epoch = epoch; this.basis = basis
        if (basis == "manual" && !manualGranted) {
            confirmUntil = now + Limits.CONFIRM
            send(FromHost.LeaseConfirm(epoch, key(), Limits.CONFIRM))
        } else { open = true; issue(now) }
    }

    fun answer(epoch: Int, nonce: String, now: Long) {
        val w = waiting
        if (this.epoch != epoch || w == null || w.first != nonce) return
        if (now - w.second >= Limits.LEASE) { end("lease_expired"); return }
        good.add(nonce to w.second + Limits.LEASE)
        waiting = null
        nextAt = w.second + Limits.RENEW
        tick(now)
    }

    /** 태블릿이 내려놓았다. 이 번호까지는 다시 받지 않는다. */
    fun release(epoch: Int) {
        if (epoch <= Limits.EPOCHS) highest = maxOf(highest, epoch)
        // 가장 최근 번호를 내려놓으면 직접 고르기의 허락도 끝난다. 자격이 먼저 끝나 있었더라도 같다.
        if (epoch >= highest) manualGranted = false
        if (this.epoch?.let { it <= epoch } == true) clear()
        send(FromHost.LeaseEnded(epoch, "released"))
    }

    fun confirm(yes: Boolean, now: Long) {
        val e = epoch
        if (confirmUntil == null || e == null) return
        confirmUntil = null
        if (yes) { manualGranted = true; open = true; issue(now) } else { clear(); send(FromHost.LeaseRefused(e, "pick_denied")) }
    }

    fun update(next: HostEnv) {
        val moved = next.gen != env.gen
        env = next
        if (moved || refusal("manual") != null) manualGranted = false
        val e = epoch ?: return
        val code = refusal(basis) ?: if (basis == "manual" && moved) "manual_device_changed" else return
        if (confirmUntil != null) { clear(); send(FromHost.LeaseRefused(e, code)) } else end(code)
    }

    fun tick(now: Long) {
        val e = epoch ?: return
        confirmUntil?.let { if (now >= it) { clear(); send(FromHost.LeaseRefused(e, "pick_expired")) }; return }
        val w = waiting
        if (w != null) { if (now - w.second >= Limits.LEASE) end("lease_expired") } else if (now >= nextAt) issue(now)
        good.removeIf { it.second <= now }
    }

    // 정지한 프로세스에서는 tick을 아직 받지 못해도 증표의 실제 수명은 흐른다.
    internal fun acceptsAt(now: Long) = epoch != null && good.any { now < it.second }

    /** 이 증표로 온 명령을 받아도 되는가. 되면 null */
    fun check(epoch: Int, nonce: String, now: Long): String? = when {
        this.epoch != epoch -> "route_lost"
        good.any { it.first == nonce && now < it.second } -> null
        else -> "expired"
    }

    fun close() { manualGranted = false; clear() }

    /** 자동 자격을 지금 줄 수 없는 이유 */
    val why: String? get() = refusal("auto")

    private fun refusal(basis: String): String? {
        val e = env
        return when {
            e.paused -> "host_paused"
            e.screen == "locked" -> "host_locked"
            e.screen != "ready" -> "host_asleep"
            // 직접 고르기는 사람이 확인했고, 한 대만 쓰는 태블릿에는 견줄 상대가 없다. 전에 확인해 둔 배선이 남아 있어도 보지 않는다.
            basis == "single" || basis == "manual" -> null
            basis != "auto" -> "update_tablet"
            e.cal == null -> "not_calibrated"
            else -> if (if (e.basis == "keyboard") e.keyboard == "on_path" else e.hub == "present") null else "hub_left"
        }
    }

    private fun issue(now: Long) {
        waiting = nonce() to now
        send(FromHost.LeaseChallenge(epoch!!, waiting!!.first))
    }

    private fun end(code: String) { val e = epoch ?: return; clear(); ended = code; send(FromHost.LeaseEnded(e, code)) }
    private fun clear() { ended = null; epoch = null; open = false; waiting = null; good.clear(); confirmUntil = null }
}
