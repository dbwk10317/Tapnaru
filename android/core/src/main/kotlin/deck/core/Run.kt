package deck.core

/**
 * 하고 있는 연속 동작 하나. 사건이 있을 때마다, 그리고 [wakeAt]에 [look]을 부른다.
 *
 * 한 단계의 답을 받은 뒤에만 다음 단계로 간다. 앱을 여는 단계는 그 앱이 앞에 와서 자리를 잡아야 끝난 것이다.
 * 뜻하지 않게 앞의 창이 바뀌거나, 제어권을 잃거나, 정한 시간 안에 할 수 없으면 그 자리에서 끝낸다.
 * 끝난 것은 이어지지 않고 이미 한 단계를 되돌리지도 않는다. 실행됐는지 모르는 단계를 다시 보내는 일도 없다.
 */
class Run(private val steps: List<Step>, own: String?, private val desk: Desk, now: Long) {
    interface Desk {
        fun now(): Long
        /** 이 컴퓨터가 지금도 입력을 받는가. 답이 늦을 뿐이면 null이고, 얼마나 기다릴지는 경로가 정한다. */
        fun held(): Boolean?
        /** 입력을 받지 못하게 된 까닭 */
        fun lost(): Reason
        val state: HostState
        /** 지금 앞에 있는 앱에 이 동작을 보낼 수 없는 까닭 */
        fun refusal(a: Steps.Act, target: Target): Reason?
        /** n번째 단계를 보낸다. again이면 컴퓨터가 하지 않은 것을 다시 보낸다. 결과가 정해지면 done을 한 번 부른다. */
        fun send(n: Int, target: Target, again: Boolean, done: (result: String, reason: Reason?) -> Unit)
        fun reason(code: String, app: String? = null): Reason
        /** 끝났다. told면 멈춘 까닭이 이미 기록에 있다. */
        fun ended(told: Boolean)
    }
    class End(val result: String, val at: Long)

    private enum class Stage { NEXT, WAIT, SENT, MOVE }

    private val deeds = steps.map { Steps.of(it.action)!! }
    private val needs = Steps.needs(deeds, own, desk.state.apps)

    /** 지금 단계. 모두 했으면 단계의 수 */
    var at = 0; private set
    /** null이면 하는 중이다. */
    var end: End? = null; private set
    /** 하는 중이면 지금 기다리는 것, 멈췄으면 그 까닭 */
    var reason: Reason? = null; private set
    /** 기다리기 단계가 끝나는 때 */
    var until: Long? = null; private set
    var wakeAt: Long? = null; private set

    private var stage = Stage.NEXT
    /** 이 단계를 시작한 때와, 이때까지는 보내지 않는 때 */
    private var from = now
    private var due = now
    /** 앞에 있어야 하는 앱과, 쓰던 창들. 창은 [Focus.window]로 구별한다. */
    private var app: String? = null
    private val windows = HashSet<Long>()
    /** 쓸 창을 정한 때의 epoch. 이보다 뒤에 처음 나온 창은 앱이 새로 띄운 것이다. */
    private var since = 0L
    /** 앞의 창으로 마지막에 보낸 키에 앱이 답해 창을 바꿀 수 있는 동안 */
    private var reply = LongRange.EMPTY
    /** 어느 창이 앞에 올지 모르는 단계를 지났다. 다음에 앞의 창으로 보낼 때 앞에 있는 것이 쓸 창이 된다. 그때까지는 사용자가 창을 고르고 있는 것이다. */
    private var open = false
    private var epoch = desk.state.focus?.epoch
    private var epochAt = Long.MIN_VALUE / 2
    /** 지금 단계를 보낸 때, 그때 앞에 있던 창, 답을 받은 때 */
    private var sentAt = now
    private var before: Long? = null
    private var answeredAt = now
    private var again = false
    /** 방금 켠 앱이다. 다 켜질 때까지 오래 걸릴 수 있다. */
    private var fresh = false
    /** 컴퓨터에서 실행된 단계의 수와, 그 결과를 모두 확인했는가 */
    private var done = 0
    private var sure = true

    init { bind() }

    val live get() = end == null
    /** 앞의 창으로 가는 단계가 창을 바꾸는 단계보다 먼저 남아 있다. 사용자가 다른 키를 누르거나 앱을 바꾸면 끼어드는 것이다. */
    val tied get() = live && stage != Stage.MOVE && tie(at)
    private fun tie(from: Int) = deeds.drop(from).firstOrNull { Steps.front(it) || Steps.move(it) != null }?.let(Steps::front) == true

    fun look(now: Long) {
        while (end == null) {
            wakeAt = null
            desk.state.focus?.epoch.let { if (it != epoch) { epoch = it; epochAt = now } }
            if (!(desk.held() ?: return)) return stop(now, desk.lost())
            val on = when (stage) {
                Stage.SENT -> false
                Stage.MOVE -> settled(now)
                Stage.WAIT -> steady(now) && if (now < due) { sleep(due); false } else next(now)
                Stage.NEXT -> steady(now) && if (now < due) { sleep(due); false } else begin(now)
            }
            if (!on) return
        }
    }

    /** 사용자나 다른 일이 끝낸다. 보내 놓고 답을 받지 못한 단계가 있으면 아무것도 하지 않았다고 말할 수 없다. */
    fun stop(now: Long, why: Reason, result: String = if (done == 0 && stage != Stage.SENT) "cancelled" else "failed") = close(now, result, why, told = false)

    // ── 한 단계 ──

    /** 이 단계를 할 수 있으면 한다. 기다려야 하면 false */
    private fun begin(now: Long): Boolean {
        val d = deeds[at]
        if (d is Steps.Wait) { stage = Stage.WAIT; due = now + d.ms; until = due; return true }
        // 창이 막 바뀌었으면 자리를 잡기를 기다린다.
        val calm = epochAt + SETTLE
        if (open && Steps.front(d) && now < calm) { sleep(calm); return false }
        val target: Target?; val why: Reason?
        if (d is Steps.Act) { target = Steps.target(d); why = astray() ?: desk.refusal(d, target) } else sound(d).let { (t, w) -> target = t; why = w }
        if (why != null) {
            if (why.code in Compose.UNSUPPORTED || now >= from + patience) stop(now, why) else { reason = why; sleep(from + patience) }
            return false
        }
        if (target == null) return next(now)                                       // 이미 그렇다.
        if (d is Steps.Act && Compose.opens(d.action)) fresh = find(d.action.removePrefix(Compose.OPEN))?.running == false
        if (open && Steps.front(d)) bind()
        stage = Stage.SENT; reason = null; sentAt = now; before = epoch
        val more = again; again = true
        desk.send(at, target, more, ::answered)
        return stage != Stage.SENT
    }
    private val patience get() = if (fresh) START else PATIENCE

    private fun answered(result: String, why: Reason?) {
        if (end != null || stage != Stage.SENT) return
        val now = desk.now(); answeredAt = now
        when {
            result == "sent" || result == "done" -> {
                done++; if (result == "sent") sure = false
                if (Steps.front(deeds[at])) { open = false; reply = sentAt..now + REACT }
                // 마지막 단계는 창이 자리를 잡기를 기다릴 까닭이 없다.
                if (at < deeds.lastIndex && Steps.move(deeds[at]) != null) stage = Stage.MOVE else next(now)
            }
            // 컴퓨터가 하지 않았다고 했다. 컴퓨터의 창이나 모드가 화면이 아는 것보다 앞서 있었을 뿐이면 새로 안 뒤에 보낸다.
            result == "cancelled" && why?.code in SOON && now < from + patience -> { stage = Stage.NEXT; due = now + AGAIN; reason = why }
            else -> close(now, if (done > 0 && result == "cancelled") "failed" else result, why ?: desk.reason("unknown"), told = true)
        }
    }

    private fun next(now: Long): Boolean {
        val d = deeds[at]
        if (Steps.front(d)) fresh = false
        at++; stage = Stage.NEXT; again = false; reason = null; until = null; from = now
        // 앱이 앞의 것을 받아들일 틈을 둔다. 기다리기 단계는 그 자체가 틈이다.
        due = now + if (d is Steps.Wait || deeds.getOrNull(at) is Steps.Wait) 0 else if (Steps.front(d)) KEYS else HOST
        if (at == deeds.size) close(now, if (sure) "done" else "sent", null, told = true)
        return true
    }

    private fun close(now: Long, result: String, why: Reason?, told: Boolean) {
        if (end != null) return
        end = End(result, now); reason = why; until = null; wakeAt = null
        desk.ended(told)
    }
    private fun sleep(at: Long) { wakeAt = minOf(wakeAt ?: at, at) }

    // ── 앞의 창 ──

    private fun find(ref: String?) = desk.state.apps.firstOrNull { it.ref == ref }

    /** 지금 앞에 있는 것을 쓸 창으로 정한다. */
    private fun bind() { val f = desk.state.focus; app = f?.app?.ref; since = f?.epoch ?: 0; windows.clear(); if (f != null) windows += f.window }
    /**
     * 쓰던 창이 앞에 있는가. 앱이 새로 띄운 창과 우리 키에 답해 바꾼 창은 쓰던 창에 든다.
     * 그 밖에 전부터 있던 같은 앱의 창이 나왔으면 사용자가 옮겨 간 것이다. 대화상자가 떠 있을 때는 어느 창의 것인지 모를 수 있어 닫히기를 기다린다.
     */
    private fun mine(): Boolean {
        val f = desk.state.focus
        if (f?.app?.ref != app) return false
        if (f == null || f.app == null || f.window in windows) return true
        if (f.window > since || epochAt in reply) { windows += f.window; return true }
        return desk.state.input.lock == "dialog_open"
    }
    /** 앞의 창으로 가는 단계가 남았는데 다른 창이 앞에 나오면 멈춘다. 창이 오가는 사이에 잠깐 스친 것이면 돌아오기를 기다린다. */
    private fun steady(now: Long): Boolean {
        if (open || !tie(at) || mine()) return true
        if (now - epochAt >= ASTRAY) stop(now, desk.reason("run_window")) else sleep(epochAt + ASTRAY)
        return false
    }
    /** 어느 앱이 앞에 올지 모르는 단계 뒤에서, 이 단계가 바라는 앱이 앞에 없다. */
    private fun astray(): Reason? = needs[at]?.ref?.takeIf { it != desk.state.focus?.app?.ref }?.let { desk.reason("away", find(it)?.name) }

    /** 창을 바꾸는 단계를 보냈다. 새 창이 자리를 잡았으면 다음으로 간다. */
    private fun settled(now: Long): Boolean {
        val m = Steps.move(deeds[at])!!; val front = desk.state.focus?.app; val tied = tie(at + 1)
        val calm = epochAt + if (fresh) FRESH else SETTLE
        fun go(): Boolean { bind(); open = !m.sure; return next(now) }
        fun late(limit: Long, name: String?): Boolean {
            if (now >= sentAt + limit) stop(now, desk.reason("run_late", name)) else { reason = desk.reason("run_opening", name); sleep(sentAt + limit) }
            return false
        }
        if (m.ref != null) {
            val a = find(m.ref)
            if (front?.ref == m.ref) {
                if (now < calm) { sleep(calm); return false }
                // 연동이 이어질 앱은 이어져야 다 켜진 것이다. 꺼 두었거나 설치하지 않은 연동은 기다리지 않는다.
                if (fresh && a?.link == "wait" && desk.state.focus?.link != "on" && now < epochAt + LINK) { reason = desk.reason("run_linking", a.name); sleep(epochAt + LINK); return false }
                return go()
            }
            // 떨어져서 조종하는 앱은 뒤에서 켜져도 연동만 이어지면 쓸 수 있다.
            if (!tied && desk.state.live(a?.pack)?.link == "on") return go()
            return late(if (fresh) START else OPEN, a?.name)
        }
        val turned = epoch != before; val waited = answeredAt + CHANGE
        if (m.pack != null) {
            if (front?.pack == m.pack && (turned || now >= waited)) { if (now >= calm) return go(); sleep(calm); return false }
            if (!tied && now >= waited) return go()
            if (now < waited) sleep(waited)
            return if (tied) late(OPEN, desk.state.apps.firstOrNull { it.pack == m.pack }?.name) else false
        }
        if (turned && now >= calm) return go()
        if (now < waited || turned) { sleep(if (turned) calm else waited); return false }
        if (tied && m.sure) { stop(now, desk.reason("run_same")); return false }
        return go()
    }

    // ── 소리 ──

    /** 보낼 명령과, 지금 보낼 수 없는 까닭. 둘 다 없으면 이미 그렇게 되어 있다. */
    private fun sound(d: Steps.Deed): Pair<Target?, Reason?> {
        fun no(code: String) = null to desk.reason(code)
        fun set(name: String, args: Args) = Target(name, args, "host") to null
        val r = desk.state.audio ?: return no("observing")
        if (d is Steps.Mic) {
            val m = r.mic ?: return no("mic_absent")
            return if (m.live == d.on) null to null else if (!m.canMute) no("mic_unreadable") else set("host.mic", Args(m.ref, m.gen, on = d.on))
        }
        if (r.speaker == "pending") return no("speaker_connecting")
        val o = r.output
        return when (d) {
            is Steps.Output -> r.choices.firstOrNull { it.name == d.device }.let { c -> if (o?.name == d.device) null to null else if (c == null || !r.switchable) no("output_other") else set("host.output", Args(c.ref)) }
            is Steps.Mute -> if (o == null) no("output_absent") else if (o.muted == d.on) null to null else if (!o.canMute) no("output_no_volume") else set("host.mute", Args(o.ref, o.gen, on = d.on))
            is Steps.Volume -> if (o == null) no("output_absent") else if (o.volume == d.value) null to null else if (!o.canVolume) no("output_no_volume") else set("host.volume", Args(o.ref, o.gen, value = d.value))
            else -> error(d.id)
        }
    }

    companion object {
        /** 한 단계를 할 수 있게 되기를 기다리는 시간. 막 켠 앱은 더 오래 기다린다. */
        const val PATIENCE = 5000L
        const val START = 60_000L
        /** 이미 켜져 있던 앱이 앞으로 오기를 기다리는 시간 */
        const val OPEN = 10_000L
        /** 앞의 창이 이만큼 그대로여야 자리를 잡은 것이다. */
        const val SETTLE = 300L
        const val FRESH = 1500L
        /**
         * 켜 둔 연동이 이어지기를 기다리는 시간. 창이 앞에 나온 때부터 센다. Resolve는 프로젝트 관리자가 뜨고도 12초 뒤에야 답했다.
         * 이어지지 못할 연동은 컴퓨터가 먼저 그렇다고 말한다.
         */
        const val LINK = 60_000L
        /** 창이 바뀌는 단계의 답을 받은 뒤 창이 바뀌기를 기다리는 시간 */
        const val CHANGE = 1500L
        /** 다른 창이 앞에 이만큼 있으면 스친 것이 아니다. */
        const val ASTRAY = 300L
        /** 키를 받은 앱이 다른 창을 앞에 내놓기까지 걸리는 시간 */
        const val REACT = 700L
        /** 다음 단계까지의 틈 */
        const val KEYS = 200L
        const val HOST = 100L
        const val AGAIN = 250L
        /** 컴퓨터가 하지 않았다고 한 까닭 가운데 곧 풀릴 수 있는 것 */
        private val SOON = setOf(
            "focus_changed", "mode_changed", "keys_changed", "no_project", "text_input", "ime_active", "modifiers_held", "secure_input", "dialog_open", "app_busy", "observing", "link_lost", "app_closed", "link_closed",
            "endpoint_changed", "rate_limited", "wrong_area", "unfinished", "working", "not_recording", "record_paused", "replay_off", "studio_off", "no_window", "app_asking",
        )
    }
}
