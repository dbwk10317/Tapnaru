package deck.core

data class Permit(val host: String, val epoch: Int, val nonce: String)

/**
 * 연결된 컴퓨터 한 대만 입력을 받는다. 다시 열 때 두 대가 응답하면 마지막 선택을 우선한다.
 * 쓰던 컴퓨터가 잠기거나 끊겨도 다른 컴퓨터로 키를 넘기지 않는다. 시간은 태블릿 단조 시계다.
 */
class Route(private val send: (host: String, message: ToHost) -> Unit) {
    private class Side(val id: String) {
        var link = false
        var control = false
        var screen: String? = null
        var paused = false
        var refusal: String? = null
        var retryAt = 0L
        fun reset() { screen = null; paused = false; refusal = null; retryAt = 0 }
        fun blocked(): String? = when {
            !link -> "target_unreachable"
            !control -> "observe_only"
            paused -> "host_paused"
            screen == "locked" -> "host_locked"
            screen == "asleep" -> "host_asleep"
            screen != "ready" -> "observing"
            else -> null
        }
    }

    private class Lease(val host: String, val epoch: Int, var saidAt: Long) {
        var nonce: String? = null
        var at = 0L
        var renewing = false
    }
    // 등록을 지운 뒤에도 이전 컴퓨터가 마지막 답을 받아들일 수 있는 시간은 남는다.
    private data class Held(val host: String, val epoch: Int, val until: Long)

    private val sides = linkedMapOf<String, Side>()
    private var preferred: String? = null
    private var selected: String? = null
    private var lease: Lease? = null
    private var held: Held? = null
    private var epoch = 0
    private var online = true
    private var awake = true
    private var candidate: String? = null
    private var chooseAt = 0L
    private var coldUntil = 0L
    private var episodeAt = 0L
    private var from: String? = null
    var phase = Phase.UNPAIRED; private set
    var target: String? = null; private set
    var expected: String? = null; private set
    var reason: Reason? = null; private set
    var wakeAt: Long? = null; private set

    fun configure(hosts: List<String>, now: Long, preferred: String? = null) {
        // 프로세스가 다시 시작되면 이전 답의 기록도 사라진다. 재접속하지 못한 상대가
        // 남아 있으면 그 답의 최대 수명이 지난 후 새 자격을 요청한다.
        if (sides.isEmpty() && hosts.size > 1) coldUntil = now + Limits.LEASE + Limits.MARGIN
        if (lease?.host !in hosts) drop()
        sides.keys.retainAll(hosts.toSet())
        for (host in hosts) if (host !in sides) sides[host] = Side(host)
        this.preferred = preferred?.takeIf { it in sides }
        selected = selected?.takeIf { it in sides }
        if (from !in sides) from = null
        candidate = null
        step(now)
    }

    fun visible(on: Boolean, now: Long) {
        awake = on
        if (!on) selected = null
        restart(now)
    }

    fun restart(now: Long) {
        drop()
        candidate = null
        episodeAt = now
        step(now)
    }

    fun network(online: Boolean, now: Long) { this.online = online; step(now) }

    fun linkUp(host: String, highest: Int, now: Long, control: Boolean = true) {
        val s = sides[host] ?: return
        if (lease?.host == host) lease = null
        if (highest in 0..Limits.EPOCHS) epoch = maxOf(epoch, highest)
        s.reset(); s.link = true; s.control = control
        // 연결 뒤의 첫 화면이 오기 전에 다른 쪽을 확정하지 않는다.
        if (host == preferred && selected == null) candidate = null
        step(now)
    }

    fun linkDown(host: String, now: Long) {
        val s = sides[host] ?: return
        s.link = false; s.reset()
        step(now)
    }

    fun resync(host: String, now: Long) {
        sides[host]?.reset()
        step(now)
    }

    fun context(host: String, c: FromHost.Context, now: Long) {
        val s = sides[host]?.takeIf { it.link } ?: return
        if (c.screen != null && c.screen != s.screen || c.paused != null && c.paused != s.paused) {
            s.refusal = null; s.retryAt = 0
        }
        c.screen?.let { s.screen = it }
        c.paused?.let { s.paused = it }
        step(now)
    }

    fun challenge(host: String, epoch: Int, nonce: String, now: Long) {
        step(now)
        val l = lease?.takeIf { it.host == host && it.epoch == epoch } ?: return
        // 오래 걸린 첫 응답은 갱신만 한다. 새 증표를 받아야 키가 열린다.
        val old = now - l.saidAt >= Limits.LEASE
        l.saidAt = now
        held = Held(host, epoch, now + Limits.LEASE + Limits.MARGIN)
        send(host, ToHost.LeaseAnswer(epoch, nonce))
        if (!old) { l.nonce = nonce; l.at = now }
        step(now)
    }

    fun refused(host: String, epoch: Int, code: String, now: Long) {
        if (lease?.host != host || lease?.epoch != epoch) return
        lease = null
        sides.getValue(host).apply { refusal = code; retryAt = now + RETRY }
        step(now)
    }

    fun ended(host: String, epoch: Int, code: String, now: Long) {
        if (held?.host == host && held?.epoch == epoch) held = null
        val previous = lease
        val renewing = previous?.host == host && previous.epoch == epoch && previous.nonce != null &&
            code == "lease_expired" && now - previous.at < ANSWER
        if (lease?.host == host && lease?.epoch == epoch) {
            lease = null
            if (code != "lease_expired") sides[host]?.apply { refusal = code; retryAt = now + RETRY }
        }
        step(now)
        // 같은 연결에서 짧은 지연으로 갱신만 놓친 경우 진행 중인 연속 동작을 잠시 기다린다.
        if (renewing && lease?.host == host) {
            lease?.renewing = true
            step(now)
        }
    }

    fun pick(host: String, now: Long): Boolean {
        if (!awake || !online || sides[host]?.link != true || sides[host]?.control != true) return false
        selected = host; preferred = host
        step(now)
        return true
    }

    fun refresh(now: Long) {
        sides.values.forEach { it.retryAt = 0 }
        step(now)
    }

    fun permit(now: Long): Permit? {
        val l = lease ?: return null
        return l.nonce?.takeIf { l.host == target && now - l.at in 0 until LATE }?.let { Permit(l.host, l.epoch, it) }
    }

    fun leaseHost(): String? = lease?.host

    private fun drop() {
        val l = lease ?: return
        lease = null
        if (sides[l.host]?.link == true) send(l.host, ToHost.LeaseRelease(l.epoch))
    }

    fun step(now: Long) {
        wakeAt = null
        fun wake(t: Long) { if (t > now) wakeAt = minOf(wakeAt ?: t, t) }
        val ready = sides.values.filter { it.blocked() == null }
        if (selected == null && awake && online) {
            // 앱을 켠 시각에는 두 컴퓨터 모두 연결 중일 수 있다. 먼저 제어할 수 있게 된
            // 후보가 생겼을 때부터 기다린다. 이전 권한이 만료될 때까지는 선택도 열어 둔다.
            val first = ready.firstOrNull()?.id
            if (first != candidate) { candidate = first; chooseAt = now + SETTLE }
            val settled = sides.values.all { it.link && (!it.control || it.screen != null) }
            val deadline = if (settled) chooseAt else maxOf(chooseAt, coldUntil)
            selected = when {
                sides.size == 1 -> sides.keys.first()
                ready.any { it.id == preferred } -> preferred
                first == null -> null
                ready.size == sides.size || now >= deadline -> first
                else -> { wake(deadline); null }
            }
        }
        val id = selected ?: sides.values.firstOrNull { it.link }?.id ?: sides.keys.firstOrNull()
        val s = sides[id]
        fun show(p: Phase, code: String? = null, host: String? = id) {
            val next = if (p == Phase.CONTROLLING) id else null
            if (target != next || next == null && expected != id) episodeAt = now
            phase = p; target = next; expected = if (next == null) id else null
            if (next != null) from = next
            reason = code?.let { Reason(it, host?.let { name -> mapOf("host" to name) }) }
        }

        val block = when {
            !awake -> "released"
            !online -> "wifi_off"
            else -> s?.blocked()
        }
        if (lease?.host != selected || block != null) drop()
        if (s == null) return show(Phase.UNPAIRED)
        if (block != null) return show(if (block == "observing") Phase.OBSERVING else Phase.WAITING, block)
        if (selected == null) return show(Phase.OBSERVING, "observing")
        if (sides.values.all { it.link }) coldUntil = 0
        if (now < coldUntil) { wake(coldUntil); return show(Phase.OBSERVING, "observing") }
        held?.let {
            if (it.until <= now) held = null
            else if (it.host != s.id) { wake(it.until); return show(Phase.SWITCHING, "prior_release", it.host) }
        }
        lease?.let { l ->
            if (l.nonce != null && now - l.at < LATE) {
                wake(l.at + LATE)
                return show(Phase.CONTROLLING)
            }
            if (now - l.saidAt < ANSWER) {
                wake(l.saidAt + ANSWER)
                return if (l.nonce != null || l.renewing) show(Phase.DELAYED, "link_delayed") else show(Phase.OBSERVING, "observing")
            }
            drop()
            s.refusal = "target_unreachable"; s.retryAt = now + RETRY
        }
        if (now < s.retryAt) { wake(s.retryAt); return show(Phase.WAITING, s.refusal) }
        if (epoch >= Limits.EPOCHS) return show(Phase.WAITING, "route_lost")
        lease = Lease(s.id, ++epoch, now)
        // 두 대를 등록해도 선택한 컴퓨터에는 단일 연결과 같은 요청을 보낸다.
        send(s.id, ToHost.LeaseRequest(epoch, "single"))
        wake(now + ANSWER)
        show(Phase.OBSERVING, "observing")
    }

    fun view(now: Long) = RouteView(phase, lease?.epoch ?: epoch, target, expected, from, reason,
        if (target != null) 0 else (now - episodeAt).coerceAtLeast(0))

    companion object {
        const val LATE = 700L
        const val ANSWER = 3000L
        const val RETRY = 1000L
        private const val SETTLE = 400L
    }
}
