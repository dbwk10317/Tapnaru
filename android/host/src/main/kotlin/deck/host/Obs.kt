package deck.host

import deck.core.Args
import deck.core.FromHost.Live
import deck.core.Job
import deck.core.LiveLimits
import deck.core.json
import deck.core.sound
import deck.core.tidy
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import java.security.MessageDigest
import java.util.Base64
import kotlin.math.abs

/** OBS의 설정 파일에 적힌 WebSocket 서버. password는 OBS가 묻지 않기로 했으면 null. 글로 옮겨도 비밀번호는 나오지 않는다. */
data class ObsServer(val enabled: Boolean, val port: Int, val password: String?) {
    override fun toString() = "ObsServer($enabled, $port)"

    companion object {
        /** obs-websocket의 config.json. 적혀 있지 않은 것은 OBS의 기본값이다. 읽을 수 없으면 null */
        fun read(text: String): ObsServer? {
            val o = parse(text) ?: return null
            val port = o.whole("server_port")?.takeIf { it in 1..65535 } ?: 4455
            return ObsServer(o.flag("server_enabled") ?: false, port.toInt(), if (o.flag("auth_required") == false) null else o.word("server_password") ?: "")
        }
    }
}

/**
 * OBS(obs-websocket 5)와 나누는 말. 언제 붙을지, 무엇을 물을지, 누른 것이 되었는지를 모두 여기서 정한다.
 * 줄과 파일과 프로세스는 부르는 쪽이 다루고 시각도 부르는 쪽이 준다. contract/vectors/obs.json이 기준이다.
 *
 * 부탁은 하나씩 보내고 답을 들은 뒤에 다음 것을 보낸다. OBS는 한꺼번에 받은 부탁을 여러 스레드에서 차례 없이 처리한다.
 * OBS가 보내는 알림은 다시 읽으라는 신호로만 쓴다. 태블릿에 보이는 것은 언제나 물어서 들은 값이다.
 */
class Obs(private val out: Out) {
    /** 기계가 시키는 일. 부르는 동안에 기계를 다시 부르지 않고 나중에 답한다. */
    interface Out {
        /** OBS의 설정 파일을 읽어 [config]로 알린다. */
        fun read()
        /** 이 컴퓨터의 이 포트에 붙는다(WebSocket, obswebsocket.json). 붙으면 [opened], 붙지 못했거나 끊겼으면 [closed]로 알린다. */
        fun dial(port: Int)
        fun send(text: String)
        /** 줄을 놓는다. 붙는 중이면 그만둔다. 놓은 줄에 대해서는 아무것도 알리지 않는다. */
        fun hang()
        /** OBS가 아직 켜져 있는지, 묻는 창을 띄워 두었는지 살펴 [app]으로 알린다. */
        fun look()
        fun live(live: Live)
        /** [jobs]가 달라졌다. */
        fun jobs()
        /** [card]가 달라졌다. */
        fun card()
    }

    /** 창에 보일 상태(contract/host-ui.ts의 AppLink). steps는 contract/native-text.json의 이름 */
    data class Card(val state: String, val steps: String?, val version: String?)

    // ── 바깥의 사정 ──

    private var on = false
    private var wanted = false
    private var lingerUntil = 0L
    private var installed = false
    private var found: String? = null
    /** 켜져 있는 OBS. 다시 켜면 다른 값이다. */
    private var run: String? = null

    // ── 줄 ──

    /** REST: 붙지 않았다, LOOK: 설정 파일을 읽는 중, DIAL: 붙는 중, HELLO: 인사를 기다린다, LOGIN: 비밀번호를 보냈다, UP: 이어졌다 */
    private enum class Phase { REST, LOOK, DIAL, HELLO, LOGIN, UP }
    private var phase = Phase.REST
    private var phaseAt = 0L
    private var tryAt = 0L
    /** 이어지기를 기다리기 시작한 때. 이어져 있거나 그럴 일이 없으면 null */
    private var waitingAt: Long? = null
    private var asked = false
    private var server: ObsServer? = null
    /** OBS가 비밀번호를 받지 않은 설정 */
    private var denied: ObsServer? = null
    private var old = false
    /** OBS가 끝나는 중이라고 했다. */
    private var leaving = false
    private var version: String? = null

    // ── 묻고 답하기 ──

    private class Ask(val type: String, vararg val data: Pair<String, Any>)
    private class Reply(val code: Long, val data: JsonObject)
    /** 답을 기다리는 부탁 하나 */
    private class Flight(val id: String, val at: Long, val got: (List<Reply>, Long) -> Unit)
    private var flight: Flight? = null
    private var ids = 0
    private var again = false
    private var readAt = 0L
    private var retryAt = 0L

    private class Press(val name: String, val args: Args, val at: Long, /** 방송에 내보내라는 장면 */ val target: String?, /** 누른 차례 */ val nth: Int, val done: (Done) -> Unit) {
        val on = args.on == true
        /** 미리 보기에 올리라는 장면 */
        val raise get() = args.ref.takeIf { name == "scene" && target == null }
        /** 앞의 장면이 다 나가기를 기다렸다. */
        var held = false
        /** OBS가 받은 때 */
        var took = 0L
        /** 시작하기를 기다리며 OBS가 창을 띄웠는지 살펴 달라고 한 횟수, 창을 보았는가 */
        var peeks = 0; var asked = false
    }
    private var pressed = 0
    private val queue = ArrayDeque<Press>()
    /** 보냈지만 아직 답이 없는 것 */
    private var sent: Press? = null
    /** OBS가 받은 것. 정말 그렇게 되었는지 살핀다. */
    private val checks = ArrayList<Press>()

    private class Shot(val ref: String, val at: Long, val done: (String?) -> Unit)
    private val shots = ArrayDeque<Shot>()
    private var shooting: Shot? = null
    private var shotId: String? = null
    private var shotAt = 0L

    // ── 읽은 것 ──

    /** 함께 켜고 끄는 것 하나. ref는 이름이나 자리 */
    private class Part(val ref: String, val scene: String, val id: Long, val open: Boolean)
    private class View(/** 물은 때와 그때까지의 [Obs.flips] */ val asked: Long, val flips: Int) {
        var scenes: List<Live.Choice> = emptyList(); var now: String? = null; var next: String? = null; var studio = false
        var record = false; var paused = false; var pausable = true; var recorded = 0L
        var stream = false; var streamed = 0L
        /** 방송 서버와 끊겨 다시 붙어 보는 중이다. 이때도 방송하고 있다고 답한다. */
        var retrying = false
        /** null이면 쓸 수 없다. */
        var replay: Boolean? = null; var camera: Boolean? = null
        var sounds: List<Part> = emptyList(); var mics: List<Part> = emptyList(); var cameras: List<Part> = emptyList()
    }
    private var view: View? = null
    /** OBS가 멈춰 있었다. 다시 읽을 때까지 예전에 읽은 것을 보이지 않는다. */
    private var stale = false
    private var scenes: List<Live.Choice> = emptyList()
    /**
     * 마지막으로 켜져 있던 것들. 끌 때는 모두 끄고 켤 때는 이것만 되돌린다. 일부러 꺼 둔 마이크나 카메라까지 켜지 않는다.
     * 카메라는 장면마다 따로 기억한다.
     */
    private val last = HashMap<String, Set<String>>()

    /**
     * 장면이 바뀌기 시작한 때. 다 바뀌었으면 null.
     * 스튜디오 모드의 OBS는 바뀌는 중에 다른 장면을 내보내라고 하면 내보내지 않고도 내보냈다고 하고, 그 뒤로도 그 장면이 나가고 있다고 답한다. 그래서 끝나기를 기다렸다가 보낸다.
     */
    private var moving: Long? = null
    /** 바뀌기 시작했다는 알림의 수 */
    private var starts = 0
    /**
     * OBS는 여러 스레드에서 알리므로 가까이 붙은 두 알림은 앞뒤가 바뀔 수 있다.
     * early는 바뀌고 있지 않은데 다 바뀌었다고 한 때다. 아주 짧은 전환은 시작했다는 알림이 뒤에 온다.
     * extra는 바뀌는 중에 또 바뀌기 시작했다고 한 때다. 앞의 것이 끝났다는 알림이 뒤에 온다.
     */
    private var early: Long? = null; private var extra: Long? = null
    /** 내보내라는 말을 OBS가 받은 때. 바뀌기 시작했다는 알림이 아직 오지 않았다. */
    private var taken: Long? = null
    /** 바뀌는 중에 미리 보기에 올린 장면. OBS는 다 바뀌면 앞에 나가던 장면을 미리 보기로 되돌려 놓는다. 그 뒤에 다시 올린다. */
    private var pick: Pick? = null
    private class Pick(val ref: String, /** 누른 차례 */ val nth: Int)
    /** 마지막으로 보낸 내보내기의 차례. 스튜디오 모드를 끄는 것도 같다. 그보다 먼저 고른 미리 보기는 지나간 것이다. */
    private var passed = 0
    /**
     * 누른 사람이 지금 미리 보기에 있다고 여기는 장면. OBS는 미리 보기에 올리라는 말에 답부터 하고 창이 한가해지면 올린다.
     * 그사이에 누른 장면 전환은 방금 고른 것을 내보내라는 뜻이다.
     */
    private val chosen get() = ((queue + listOfNotNull(sent) + checks).mapNotNull { p -> p.raise?.let { Pick(it, p.nth) } } + listOfNotNull(pick)).filter { it.nth > passed }.maxByOrNull { it.nth }?.ref ?: view?.next
    /** 스튜디오 모드를 켜거나 껐다고 들은 횟수. 읽은 것보다 많으면 지금 켜져 있는지 모른다. */
    private var flips = 0
    /** 다른 장면을 내보낼 수 없다. */
    private val turning get() = moving != null && view.let { it != null && (it.studio || it.flips != flips) }
    /** 내보내고 있다. 바뀌기 시작했다고 듣기 전도 마찬가지다. */
    private val airing get() = turning || taken != null

    /** OBS가 내보내는 것 하나 */
    private class Output(val kind: String?, val patience: Long) {
        /** starting, stopping. 그 밖에는 null */
        var stage: String? = null; var since = 0L
        /** 끝내라는 말이 있었다. 그런 말 없이 끝나면 실패한 것이다. */
        var ending = false
        var ran = false
        /** 끝났다는 알림보다 먼저 멈춘 것을 보았다. */
        var quietAt: Long? = null
        /** 끝났다고 알려 온 때. OBS는 그 뒤로도 파일을 마무리하는 동안에는 하는 중이라고 답한다. 그 답을 듣고 되살리지 않는다. */
        var overAt: Long? = null
        /** 그 뒤에 물어서 들은 시간. 마무리하는 동안에는 늘지 않는다. */
        var overSpan: Long? = null
        /** 시작하기를 기다리며 OBS가 창을 띄웠는지 살펴 달라고 한 횟수, 창을 보았는가 */
        var peeks = 0; var asked = false
        /** 끊겼다가 다시 붙은 적이 있다. OBS는 그때부터 시간을 처음부터 다시 센다. OBS의 창에 보이는 것처럼 이어서 센다. */
        var loose = false
        // 작업으로 보일 때(kind가 있을 때)
        var state: String? = null; var elapsed = 0L; var at = 0L
    }
    // 파일로 내보내는 것은 바로 시작하거나 바로 실패한다. 방송은 서버에 붙기까지 오래 걸리기도 한다.
    private val record = Output("record", WAIT); private val stream = Output("stream", 60_000)
    private val replay = Output(null, WAIT); private val camera = Output(null, WAIT)
    private val outputs = linkedMapOf("RecordStateChanged" to record, "StreamStateChanged" to stream, "ReplayBufferStateChanged" to replay, "VirtualcamStateChanged" to camera)
    private val names = mapOf("record" to record, "stream" to stream, "replay" to replay, "virtualCamera" to camera)
    private var upAt = 0L
    /** 하던 작업을 남기고 줄이 끊긴 때 */
    private var goneAt: Long? = null

    private var told: Live? = null
    private var shown: Card? = null
    private var clock = 0L

    // ── 부르는 쪽이 알리는 것 ──

    /** 사용자가 연동을 켜거나 껐다. */
    fun enable(on: Boolean, now: Long) {
        if (this.on != on) {
            this.on = on
            if (on) { denied = null; old = false; tryAt = now } else { scenes = emptyList(); last.clear(); outputs.values.forEach { it.state = null }; out.jobs() }
        }
        settle(now)
    }
    /** 태블릿이 붙어 있거나 창이 열려 있다. 그럴 일이 없어져도 얼마 동안은 붙어 있는다. */
    fun want(wanted: Boolean, now: Long) {
        if (this.wanted && !wanted) lingerUntil = now + LINGER
        this.wanted = wanted
        settle(now)
    }
    /** 깔린 OBS와 켜져 있는 OBS. run은 프로세스마다 다른 값이고 꺼져 있으면 null. asking이면 사람이 닫아야 하는 창이 OBS에 떠 있다. */
    fun app(installed: Boolean, version: String?, run: String?, asking: Boolean, now: Long) {
        this.installed = installed; found = version
        if (run != this.run) { this.run = run; leaving = false; denied = null; old = false; asked = false; server = null; waitingAt = null; this.version = null; tryAt = now }
        if (asking) { checks.forEach { if (it.peeks > 0) it.asked = true }; outputs.values.forEach { if (it.stage == "starting" && it.peeks > 0) it.asked = true } }
        settle(now)
    }
    /** [Out.read]의 답. 파일이 없거나 읽을 수 없으면 null */
    fun config(s: ObsServer?, now: Long) {
        if (phase != Phase.LOOK) return
        asked = true; server = s
        if (s == null || !s.enabled || s == denied) enter(Phase.REST, now) else { enter(Phase.DIAL, now); out.dial(s.port) }
        settle(now)
    }
    fun opened(now: Long) { if (phase == Phase.DIAL) enter(Phase.HELLO, now); settle(now) }
    /** 줄이 끊겼거나 붙지 못했다. code는 WebSocket을 닫은 까닭 */
    fun closed(code: Int?, now: Long) {
        if (phase < Phase.DIAL) return
        if (code == DENIED) denied = server
        if (phase == Phase.UP) out.look()
        ended(now)
        settle(now)
    }
    /** OBS가 보낸 글 하나. 알아들을 수 없는 것은 버린다. */
    fun heard(text: String, now: Long) {
        val m = parse(text) ?: return
        val d = m["d"] as? JsonObject ?: return
        clock = now
        when (m.whole("op")) {
            0L -> hello(d, now)
            2L -> if (phase == Phase.LOGIN) { enter(Phase.UP, now); upAt = now; waitingAt = null; again = true; retryAt = now }
            5L -> if (phase == Phase.UP) event(d, now)
            9L -> if (phase == Phase.UP) answer(d, now)
        }
        settle(now)
    }

    /** 태블릿이 누른 것. 이름은 팩 안의 이름이고 args.on은 바라는 상태다. 결과는 [WAIT] 안에 한 번 알린다. */
    fun press(name: String, args: Args, now: Long, done: (Done) -> Unit) {
        if (phase != Phase.UP || view == null) done(Done("cancelled", "link_lost")) else queue += Press(name, args, now, if (name == "transition") chosen else args.ref.takeIf { name == "scene" && args.on == true }, ++pressed, done)
        settle(now)
    }
    /** 장면의 지금 모습. base64 JPEG를 [WAIT] 안에 한 번 알린다. 찍을 수 없으면 null */
    fun shot(ref: String, now: Long, done: (String?) -> Unit) {
        if (phase != Phase.UP || view == null) done(null) else shots += Shot(ref, now, done)
        settle(now)
    }

    fun tick(now: Long) = settle(now)

    /** 때가 지난 것들을 끝낸다. */
    private fun expire(now: Long) {
        if (phase == Phase.LOOK && now - phaseAt >= GREET) enter(Phase.REST, now)
        if (phase in Phase.DIAL..Phase.LOGIN && now - phaseAt >= GREET) { out.hang(); ended(now) }
        // 답이 이만큼 없으면 줄이 잘못된 것이다. 새로 붙는다.
        if (flight.let { it != null && now - it.at >= DEAD }) { out.hang(); ended(now) }
        if (flight.let { it != null && now - it.at >= STUCK }) stale = true
        if (shotId != null && now - shotAt >= DEAD) shotId = null

        if (moving.let { it != null && now - it >= STOPPING }) moving = null
        if (taken.let { it != null && now - it >= SOON }) taken = null

        // 오래 기다린 것은 보내지 않는다. 늦게 실행되느니 실행하지 않는 편이 낫다.
        while (queue.isNotEmpty() && now - queue.first().at >= LATE) queue.removeFirst().let { it.done(Done("cancelled", if (it.held) "working" else "app_busy")) }
        sent?.takeIf { now - it.at >= WAIT }?.let { sent = null; it.done(Done("sent")) }
        checks.filter { now - it.at >= WAIT }.let { over -> checks -= over.toSet(); over.forEach { it.done(late(it, now)) } }
        var look = false
        for (p in checks) while (peek(p).let { it != null && now >= it }) { p.peeks++; look = true }
        for (o in outputs.values) while (peek(o).let { it != null && now >= it }) { o.peeks++; look = true }
        if (look) out.look()
        blocked(now)
        shooting?.takeIf { now - it.at >= WAIT }?.let { shooting = null; it.done(null) }
        while (shots.isNotEmpty() && now - shots.first().at >= WAIT) shots.removeFirst().done(null)

        for (o in outputs.values) if (o.quietAt.let { it != null && now - it >= HUSH }) { o.quietAt = null; o.ran = false; o.ending = false; if (o.state != null && o.state != "failed") { o.state = null; out.jobs() } }
        goneAt?.takeIf { now - it >= BACK }?.let { gone(now) }
        for (o in outputs.values) if (o.state == "failed" && now - o.at >= KEEP) { o.state = null; out.jobs() }
    }

    /** 시작하라고 했는데 아직 시작하지 않았을 때 창을 띄워 묻고 있는지 다음에 볼 때. 다 보았으면 null */
    private fun peek(p: Press) = if (p.on && p.name in names) PEEKS.getOrNull(p.peeks)?.let { p.at + it } else null
    private fun peek(o: Output) = if (o.stage == "starting") PEEKS.getOrNull(o.peeks)?.let { o.since + it } else null

    /** 다음에 [tick]을 불러야 하는 때. 부를 일이 없으면 null */
    val wakeAt: Long? get() {
        val t = ArrayList<Long>()
        if (phase == Phase.REST && due(clock) && !old) t += tryAt
        if (phase != Phase.REST && !wanted) t += lingerUntil
        if (phase in Phase.LOOK..Phase.LOGIN) t += phaseAt + GREET
        waitingAt?.let { if (clock - it < DEAF) t += it + DEAF }
        flight?.let { t += if (clock - it.at < STUCK) it.at + STUCK else it.at + DEAD }
        if (phase == Phase.UP && flight == null) t += if (again) maxOf(retryAt, clock) else readAt + pace
        queue.firstOrNull()?.let { t += it.at + LATE }
        sent?.let { t += it.at + WAIT }; checks.forEach { t += peek(it) ?: (it.at + WAIT) }
        moving?.let { t += it + if (turning && clock - it < SLOW) SLOW else STOPPING }; taken?.let { t += it + SOON }
        shooting?.let { t += it.at + WAIT }; shots.firstOrNull()?.let { t += it.at + WAIT }
        if (shotId != null) t += shotAt + DEAD
        for (o in outputs.values) { if (o.stage != null && clock - o.since < SOON) t += o.since + SOON; peek(o)?.let { t += it }; o.quietAt?.let { t += it + HUSH }; if (o.state == "failed") t += o.at + KEEP }
        goneAt?.let { t += it + BACK }
        return t.minOrNull()
    }

    /** 지금 하고 있는 녹화와 방송, 실패로 끝난 것 */
    fun jobs(now: Long): List<Job> = outputs.values.filter { it.state != null }.sortedByDescending { it.at }.map { Job("obs:${it.kind}", NAME, it.kind!!, it.state!!, null, null, "percent", it.elapsed, (now - it.at).coerceAtLeast(0)) }

    val card: Card get() {
        val t = trouble(clock)
        val state = when { !installed && run == null -> "not_found"; !on -> "off"; view != null -> "connected"; t == "obsPassword" || t == "obsOld" -> "failed"; else -> "installed" }
        return Card(state, if (state == "off") "obsWhat" else if (state == "connected" || state == "not_found") null else t, version ?: found)
    }

    // ── 붙고 끊기 ──

    private fun enter(next: Phase, now: Long) { phase = next; phaseAt = now }
    private fun due(now: Long) = on && !leaving && run != null && (wanted || now < lingerUntil)

    /** 붙어 있어야 하면 붙고 그럴 일이 없으면 놓는다. 이어져 있는 동안에는 프로세스 목록보다 줄을 믿는다. */
    private fun attend(now: Long) {
        if (!due(now)) {
            waitingAt = null
            if (phase == Phase.UP && on && !leaving && (wanted || now < lingerUntil)) return
            if (phase >= Phase.DIAL) { out.hang(); ended(now, mine = true) } else enter(Phase.REST, phaseAt)
        } else if (phase != Phase.UP) {
            if (waitingAt == null) waitingAt = now
            if (phase == Phase.REST && !old && now >= tryAt) { enter(Phase.LOOK, now); tryAt = now + RETRY; out.read() }
        }
    }

    /** 줄이 없어졌다. 기다리던 것을 모두 끝낸다. 보낸 것은 실행됐는지 알 수 없다. mine이면 쓸 일이 없어 스스로 놓은 것이다. */
    private fun ended(now: Long, mine: Boolean = false) {
        enter(Phase.REST, now)
        flight = null; again = false; view = null; stale = false; moving = null; taken = null; early = null; extra = null; pick = null
        val waiting = queue.toList(); val doubtful = listOfNotNull(sent) + checks; val pictures = listOfNotNull(shooting) + shots
        queue.clear(); sent = null; checks.clear(); shooting = null; shots.clear(); shotId = null
        // 끝났다고 들은 것(overAt)은 잊지 않는다. 곧바로 다시 붙으면 아직 마무리하고 있을 수 있다.
        for (o in outputs.values) { o.stage = null; o.ran = false; o.ending = false; o.quietAt = null; o.loose = false }
        if (outputs.values.any { it.state != null && it.state != "failed" }) if (leaving || mine) gone(now, false) else goneAt = now
        waiting.forEach { it.done(Done("cancelled", "link_lost")) }; doubtful.forEach { it.done(Done("failed", "link_lost")) }; pictures.forEach { it.done(null) }
    }
    /** 끊긴 뒤로 다시 이어지지 않았다. 스스로 끝낸 것이 아닌데 OBS가 사라졌으면 하던 것이 끝까지 가지 못한 것이다. */
    private fun gone(now: Long, fell: Boolean = run == null) {
        goneAt = null
        if (view != null) return
        for (o in outputs.values) if (o.state != null && o.state != "failed") { if (fell) fail(o, now) else o.state = null }
        out.jobs()
    }

    private fun hello(d: JsonObject, now: Long) {
        if (phase != Phase.HELLO) return
        version = d.word("obsStudioVersion")?.let { tidy(it, 16) }
        // 장면을 이름이 아니라 바뀌지 않는 값으로 가리키는 것은 5.4부터, 설정 파일이 지금 자리에 있는 것은 5.5(OBS 30.2)부터다.
        if (below(d.word("obsWebSocketVersion"), 5, 5)) { old = true; out.hang(); ended(now); return }
        val lock = d["authentication"] as? JsonObject
        val salt = lock?.word("salt"); val challenge = lock?.word("challenge")
        val body = linkedMapOf<String, JsonElement>("rpcVersion" to JsonPrimitive(1), "eventSubscriptions" to JsonPrimitive(EVENTS))
        if (salt != null && challenge != null) body["authentication"] = JsonPrimitive(hash(hash(server?.password.orEmpty() + salt) + challenge))
        enter(Phase.LOGIN, now)
        out.send(JsonObject(linkedMapOf("op" to JsonPrimitive(1), "d" to JsonObject(body))).toString())
    }
    /** 그 판보다 낮은가. 판을 모르면 낮다고 본다. */
    private fun below(version: String?, major: Int, minor: Int): Boolean { val v = version.orEmpty().split('.').map { it.toIntOrNull() ?: 0 }; return v[0] < major || v[0] == major && (v.getOrNull(1) ?: 0) < minor }
    private fun hash(text: String) = Base64.getEncoder().encodeToString(MessageDigest.getInstance("SHA-256").digest(text.toByteArray()))

    /** 켜져 있는데 이어지지 않는 까닭. contract/native-text.json의 이름 */
    private fun trouble(now: Long): String? {
        val w = waitingAt ?: return null
        val s = server
        return when {
            old -> "obsOld"
            s != null && s == denied -> "obsPassword"
            s != null && !s.enabled -> "obsServer"
            now - w < DEAF -> null
            // 옛 OBS는 설정 파일을 남기지 않는다. 새 OBS인데 파일을 읽지 못한 것을 옛것이라고 하지는 않는다.
            else -> if (asked && s == null && below(found, 30, 2)) "obsOld" else "obsDeaf"
        }
    }

    // ── 보내기 ──

    private fun ask(asks: List<Ask>): String {
        val id = (++ids).toString()
        val body = linkedMapOf<String, JsonElement>("requestId" to JsonPrimitive(id))
        body["requests"] = JsonArray(asks.map { a ->
            val r = linkedMapOf<String, JsonElement>("requestType" to JsonPrimitive(a.type))
            if (a.data.isNotEmpty()) r["requestData"] = JsonObject(a.data.associateTo(LinkedHashMap()) { (k, v) -> k to when (v) { is Boolean -> JsonPrimitive(v); is Number -> JsonPrimitive(v); else -> JsonPrimitive(v as String) } })
            JsonObject(r)
        })
        out.send(JsonObject(linkedMapOf("op" to JsonPrimitive(8), "d" to JsonObject(body))).toString())
        return id
    }
    private fun fly(asks: List<Ask>, now: Long, got: (List<Reply>, Long) -> Unit) { flight = Flight(ask(asks), now, got) }

    private fun answer(d: JsonObject, now: Long) {
        val id = d.word("requestId")
        val replies = d.list("results").map { r -> val code = (r["requestStatus"] as? JsonObject)?.whole("code") ?: 0; Reply(code, (r["responseData"] as? JsonObject)?.takeIf { code == OK } ?: NOTHING) }
        if (id == shotId && id != null) {
            shotId = null
            shooting?.let { shooting = null; it.done(replies.singleOrNull()?.data?.word("imageData")?.let(::picture)) }
        } else flight?.takeIf { it.id == id }?.let { flight = null; it.got(replies, now) }
    }

    /** 보낼 것이 있으면 하나를 보낸다. 누른 것이 읽는 것보다 먼저다. */
    private fun next(now: Long) {
        if (phase != Phase.UP) return
        val v = view
        if (v != null && shotId == null) shots.removeFirstOrNull()?.let {
            shooting = it; shotAt = now
            shotId = ask(listOf(Ask("GetSourceScreenshot", "sourceUuid" to it.ref, "imageFormat" to "jpg", "imageHeight" to LiveLimits.SHOT_HEIGHT, "imageCompressionQuality" to LiveLimits.SHOT_QUALITY)))
        }
        while (flight == null && v != null) {
            // 지금 나가고 있는 장면을 또 내보내라는 말은 두 번 눌린 것이다. 기다렸다가 하면 앞의 장면으로 되돌아간다.
            val twice = if (turning && v.studio) queue.firstOrNull { it.target != null && it.target == v.now } else null
            if (twice != null) { queue -= twice; twice.done(Done("cancelled", "working")); continue }
            if (airing) for (q in queue) if (q.target != null) q.held = true
            val p = queue.firstOrNull { !it.held || !airing } ?: break
            queue -= p
            val asks = asks(p, v)
            if (asks == null) { p.done(Done("cancelled", "update_host")); continue }
            if (asks.isEmpty()) { checks += p; again = true; continue }
            sent = p
            // 내보내려고 기다리는 동안 고른 것은 그 장면이 나간 뒤에도 남아야 한다. 그보다 먼저 고른 것은 잊는다.
            if (p.raise != null) pick = p.raise?.takeIf { airing }?.let { Pick(it, p.nth) }
            else if (p.name == "scene" || p.name == "transition" || p.name == "studio" && !p.on) { passed = maxOf(passed, p.nth); pick = pick?.takeIf { it.nth > passed } }
            val before = starts
            fly(asks, now) { replies, at -> if (p.target != null && v.studio && starts == before) taken = at; replied(p, asks, replies, at) }
        }
        if (flight == null && (again && now >= retryAt || now - readAt >= pace)) { again = false; readAt = now; look() }
    }

    /** 누른 것을 OBS의 말로 옮긴다. 뒤집으라는 말(Toggle…)은 쓰지 않는다. 모르는 것이면 null, 할 일이 없으면 빈 목록 */
    private fun asks(p: Press, v: View): List<Ask>? = when (p.name) {
        "scene" -> p.args.ref?.let { listOf(if (p.on) take(it) else Ask("SetCurrentPreviewScene", "sceneUuid" to it)) }
        "studio" -> listOf(Ask("SetStudioModeEnabled", "studioModeEnabled" to p.on))
        "transition" -> listOf(p.target?.let(::take) ?: Ask("TriggerStudioModeTransition"))
        "record" -> listOf(Ask(if (p.on) "StartRecord" else "StopRecord"))
        "pause" -> listOf(Ask(if (p.on) "PauseRecord" else "ResumeRecord"))
        "chapter" -> listOf(Ask("CreateRecordChapter"))
        "stream" -> listOf(Ask(if (p.on) "StartStream" else "StopStream"))
        "replay" -> listOf(Ask(if (p.on) "StartReplayBuffer" else "StopReplayBuffer"))
        "replaySave" -> listOf(Ask("SaveReplayBuffer"))
        "virtualCamera" -> listOf(Ask(if (p.on) "StartVirtualCam" else "StopVirtualCam"))
        "muteSound" -> turn(v.sounds, last["muteSound"], p.on).map { Ask("SetInputMute", "inputName" to it.ref, "inputMuted" to p.on) }
        "muteMic" -> turn(v.mics, last["muteMic"], p.on).map { Ask("SetInputMute", "inputName" to it.ref, "inputMuted" to p.on) }
        "hideCamera" -> turn(v.cameras, last["camera:${v.now}"], p.on).map { Ask("SetSceneItemEnabled", "sceneUuid" to it.scene, "sceneItemId" to it.id, "sceneItemEnabled" to !p.on) }
        else -> null
    }
    /**
     * 장면을 내보낸다. 스튜디오 모드에서도 고른 전환으로 바뀌고 앞의 장면이 미리 보기로 돌아온다.
     * 전환하라는 말(TriggerStudioModeTransition)은 그때 올라와 있는 것을 내보내므로 쓰지 않는다. 바로 앞에 올리라고 한 것이 아직 올라오지 않았으면 엉뚱한 장면이 나간다.
     */
    private fun take(ref: String) = Ask("SetCurrentProgramScene", "sceneUuid" to ref)
    private fun turn(parts: List<Part>, last: Set<String>?, off: Boolean) = if (off) parts else parts.filter { last != null && it.ref in last }.ifEmpty { parts }

    private fun replied(p: Press, asks: List<Ask>, replies: List<Reply>, now: Long) {
        val told = sent !== p
        sent = null; again = true; retryAt = now
        if (p.name == "studio") flips++
        if (told) return                                                 // 늦어서 이미 알렸다.
        val bad = asks.indices.firstOrNull { i -> val c = replies.getOrNull(i)?.code ?: 0L; c != OK && c != ALREADY[asks[i].type] }
        // 끝나는 중에 시작하라거나 시작하는 중에 끝내라는 말도 이미 그렇다는 답을 받는다.
        val midway = names[p.name]?.let { if (p.on) it.stage == "stopping" || it.ending else it.stage == "starting" } == true
        val code = when {
            bad == null -> if (midway && replies.any { it.code != OK }) "working" else null
            // 여러 개 가운데 하나라도 되었으면 된 것이다. 나머지는 그사이 없어진 것이다.
            asks.size > 1 && replies.any { it.code == OK } -> null
            else -> why(p, replies.getOrNull(bad)?.code ?: 0L)
        }
        if (code == null) { p.took = now; checks += p } else p.done(Done(if (code == "app_busy") "cancelled" else "failed", code))
    }
    private fun why(p: Press, code: Long) = when (code) {
        BUSY -> "app_busy"
        501L -> if (p.name == "chapter") "not_recording" else if (p.name == "replaySave") "replay_off" else "app_refused"
        506L -> "studio_off"
        600L -> when (p.name) { "scene", "transition" -> "choice_gone"; "muteSound", "muteMic" -> "no_source"; "hideCamera" -> "no_camera"; else -> "app_refused" }
        604L -> when (p.name) { "replay", "replaySave" -> "replay_unavailable"; "virtualCamera" -> "camera_unavailable"; else -> "app_refused" }
        702L -> if (p.name != "chapter") "app_refused" else if (view?.paused == true) "record_paused" else "no_chapters"
        else -> "app_refused"
    }

    /** OBS가 받은 뒤에 읽은 모습이 바란 대로인가. 받았다는 답만으로는 되었는지 알 수 없는 것들이 있다. */
    private fun met(p: Press, v: View) = when (p.name) {
        "record" -> !p.on || v.record
        "pause" -> v.paused == p.on
        "stream" -> !p.on || v.stream
        "replay" -> !p.on || v.replay == true
        "virtualCamera" -> !p.on || v.camera == true
        "replaySave" -> false                                           // 저장했다는 알림이 온다.
        // 올라온 것을 보았거나 그 뒤에 누른 것이 대신했으면 끝난 것이다. 사람이 OBS에서 곧바로 다른 것을 올렸을 수도 있으므로 오래 기다리지 않는다.
        "scene" -> p.raise.let { it == null || !v.studio || it == v.next } || p.nth < passed || checks.any { it.raise != null && it.nth > p.nth } || v.asked - p.took >= RISE
        else -> true
    }
    /** 기다려도 확인하지 못했다. 되지 않은 것을 보았을 때만 되지 않았다고 한다. */
    private fun late(p: Press, now: Long): Done {
        val o = names[p.name]
        return when {
            p.name == "replaySave" -> Done("sent")
            o == null && p.name != "pause" -> Done("done")
            p.on && o?.ran == true -> Done("done")                          // 시작했다는 알림은 들었다.
            // 방송 서버에 아직 붙어 보는 중이거나 OBS가 답하지 않아 볼 수 없었다.
            o === stream && stream.stage == "starting" || flight.let { it != null && now - it.at >= PAUSE } -> Done("sent")
            else -> { if (o?.stage == "starting") o.stage = null; Done("failed", "not_applied") }
        }
    }
    /**
     * 시작하라고 했는데 끝내 시작하지 않고 창을 띄웠다. 디스크가 모자란다거나 방송 설정이 없다는 창이다. OBS는 그럴 때 아무것도 알리지 않는다.
     * 다른 일로 떠 있는 창일 수도 있으므로 마지막으로 볼 때까지 기다린다. 창은 사람이 벌써 닫았을 수도 있다.
     */
    private fun blocked(now: Long) {
        for ((name, o) in names) {
            if (o.ran) continue
            val mine = checks.filter { it.name == name && it.asked && it.peeks == PEEKS.size }
            if (mine.isEmpty() && (o.stage != "starting" || !o.asked || o.peeks < PEEKS.size)) continue
            if (o.stage == "starting") o.stage = null
            if (mine.isEmpty() && o.kind != null) { fail(o, now); out.jobs() }
            checks -= mine.toSet(); mine.forEach { it.done(Done("failed", "app_asking")) }
        }
    }

    // ── 읽기 ──

    /** 다시 읽는 간격. 누른 것이 되기를 기다리는 동안에는 알림이 오지 않더라도 자주 본다. */
    private val pace get() = if (checks.any { it.name != "replaySave" }) HASTE else EVERY

    /** 세 번에 나누어 읽는다. 앞의 답을 알아야 다음에 물을 것이 정해진다. 장면 모음을 바꾸는 동안에는 OBS가 답하지 않는다. */
    private fun look() { val v = View(clock, flips); fly(if (view == null) FIRST else STATUS, clock) { r, now -> read(r, v, now) } }
    private fun read(r: List<Reply>, v: View, now: Long) {
        val list = r.getOrNull(0)?.takeIf { it.code == OK }?.data
        if (list == null || r.any { it.code == BUSY }) { later(now); return }
        val scenes = list.list("scenes")
        if (scenes.any { it.word("sceneUuid") == null }) { old = true; out.hang(); ended(now); return }
        // OBS는 화면에 보이는 것과 거꾸로 알려 준다.
        v.scenes = scenes.asReversed().take(LiveLimits.LIST).map { Live.Choice(it.word("sceneUuid")!!, tidy(it.word("sceneName").orEmpty(), LiveLimits.NAME).ifEmpty { "…" }) }
        v.now = list.word("currentProgramSceneUuid")
        v.studio = r.data(1).flag("studioModeEnabled") == true
        v.next = if (v.studio) list.word("currentPreviewSceneUuid") ?: v.now else null
        r.data(2).let { v.record = it.flag("outputActive") == true; v.paused = v.record && it.flag("outputPaused") == true; v.recorded = it.span("outputDuration") }
        r.data(3).let { v.stream = it.flag("outputActive") == true; v.retrying = v.stream && it.flag("outputReconnecting") == true; v.streamed = it.span("outputDuration") }
        v.replay = r.data(4).flag("outputActive"); v.camera = r.data(5).flag("outputActive")
        v.pausable = pausable(r.drop(7).map { it.data.word("parameterValue").orEmpty() })
        // 이어지기 전에 바뀌기 시작한 것은 알림을 듣지 못했다. 처음에 한 번 묻는다. 장면마다 따로 정해 둔 전환은 물어도 알려 주지 않는다.
        if (moving == null && early == null && r.data(STATUS.size).part("transitionCursor").let { it > 0 && it < 1 }) moving = v.asked
        val special = r.data(6)
        val sounds = DESKTOPS.mapNotNull(special::word); val mics = MICS.mapNotNull(special::word)
        details(v, sounds, mics)
    }
    private fun details(v: View, sounds: List<String>, mics: List<String>) {
        val inputs = sounds + mics
        val asks = inputs.map { Ask("GetInputMute", "inputName" to it) } + listOfNotNull(v.now?.let { Ask("GetSceneItemList", "sceneUuid" to it) })
        if (asks.isEmpty()) { finish(v, clock); return }
        fly(asks, clock) { r, now ->
            if (r.any { it.code == BUSY }) { later(now); return@fly }
            fun parts(names: List<String>, from: Int) = names.mapIndexedNotNull { i, name -> r.data(from + i).flag("inputMuted")?.let { Part(name, "", 0, !it) } }
            v.sounds = parts(sounds, 0); v.mics = parts(mics, sounds.size)
            val items = r.data(inputs.size).list("sceneItems")
            v.cameras = cameras(items, v.now.orEmpty())
            // 켜져 있는 묶음과 장면 안까지 본다. 카메라를 따로 만든 장면에 두고 여러 장면에서 불러 쓰는 일이 많다.
            val inner = items.filter { it.flag("sceneItemEnabled") == true && it.word("sourceType") == "OBS_SOURCE_TYPE_SCENE" && it.word("sourceUuid") != null }.distinctBy { it.word("sourceUuid") }.take(INNER)
            if (inner.isEmpty()) finish(v, now) else fly(inner.map { Ask(if (it.flag("isGroup") == true) "GetGroupSceneItemList" else "GetSceneItemList", "sceneUuid" to it.word("sourceUuid")!!) }, now) { more, then ->
                if (more.any { it.code == BUSY }) { later(then); return@fly }
                v.cameras += inner.flatMapIndexed { i, it -> cameras(more.data(i).list("sceneItems"), it.word("sourceUuid")!!) }
                finish(v, then)
            }
        }
    }
    private fun cameras(items: List<JsonObject>, scene: String) = items.filter { it.word("inputKind") in CAMERAS }.mapNotNull { o -> val id = o.whole("sceneItemId") ?: return@mapNotNull null; Part("$scene/$id", scene, id, o.flag("sceneItemEnabled") == true) }
    private fun later(now: Long) { again = true; retryAt = now + PAUSE }

    /** OBS와 같은 셈. 방송과 같은 인코더로 녹화하면 멈출 수 없다. 처음 깔았을 때의 설정이 그렇다. */
    private fun pausable(p: List<String>): Boolean {
        if (p.size < 5) return true
        val (mode, quality, type, encoder, toFile) = p
        return if (!mode.equals("Advanced", true)) quality != "Stream" else if (type.equals("FFmpeg", true)) !toFile.equals("true", true) else !encoder.equals("none", true)
    }

    private fun finish(v: View, now: Long) {
        view = v; scenes = v.scenes; readAt = now; stale = false
        if (!v.studio) pick = null
        for ((key, parts) in listOf("muteSound" to v.sounds, "muteMic" to v.mics, "camera:${v.now}" to v.cameras)) parts.filter { it.open }.takeIf { it.isNotEmpty() }?.let { open -> last[key] = open.mapTo(HashSet()) { it.ref } }
        // 없어진 장면의 것까지 끝없이 기억하지 않는다.
        last.keys.retainAll { !it.startsWith("camera:") || v.scenes.any { s -> it == "camera:${s.ref}" } || it == "camera:${v.now}" }
        goneAt = null
        track(record, v.record, if (v.paused) "paused" else "running", v.recorded, v.asked, now); track(stream, v.stream, if (v.retrying) "reconnecting" else "running", v.streamed, v.asked, now)
        track(replay, v.replay == true, "running", 0, v.asked, now); track(camera, v.camera == true, "running", 0, v.asked, now)
        show(now)
        checks.filter { met(it, v) }.let { ok -> checks -= ok.toSet(); ok.forEach { it.done(Done("done")) } }
    }

    // ── 내보내는 것들 ──

    private fun track(o: Output, active: Boolean, state: String, elapsed: Long, asked: Long, now: Long) {
        o.overAt?.let { over ->
            // 끝났다고 듣기 전에 물은 것은 끝나기 전의, 어쩌면 시작하기도 전의 모습이다. 들은 뒤에 다시 읽는다.
            if (asked < over) return
            // 시간이 늘면 마무리하는 것이 아니라 하고 있는 것이다. 끝나자마자 다시 시작해서 알림의 앞뒤가 바뀐 때가 그렇다.
            val going = now - over >= STOPPING || o.overSpan.let { it != null && elapsed > it }
            if (active && !going) {
                o.overSpan = elapsed
                // 시간을 알려 주지 않는 것은 가릴 수 없다. 끝났는지 계속 묻되 누르지 못하게 오래 붙잡지는 않는다.
                if (o.kind == null && now - over >= BACK) o.stage = null
                val then = now + if (now - over < BRIEF) CALM else HASTE
                retryAt = if (again) minOf(retryAt, then) else then; again = true
                return
            }
            o.overAt = null; if (o.stage == "stopping") o.stage = null
        }
        if (o.stage == "starting") {
            if (active) o.stage = null
            // 시작한다고 해 놓고 되지도 끝나지도 않았다. 설정이 모자라면 OBS는 창만 띄우고 알리지 않는다.
            else if (now - o.since >= o.patience) { o.stage = null; if (o === stream) { fail(o, now); out.jobs() } }
        }
        if (o.stage == "stopping" && (!active || now - o.since >= STOPPING)) o.stage = null
        if (active) {
            o.ran = true; o.quietAt = null
            if (o.kind == null) return
            if (state == "reconnecting") o.loose = true
            val ours = span(o, now); val real = if (o.loose && o.state != null && o.state != "failed") ours else elapsed
            if (o.state == state && abs(ours - real) <= DRIFT) return
            o.state = state; o.elapsed = real; o.at = now; out.jobs()
        } else if (o.ran && o.quietAt == null) o.quietAt = now
        else if (!o.ran && o.state != null && o.state != "failed") { o.state = null; out.jobs() }
    }
    /** 지금까지 흐른 시간 */
    private fun span(o: Output, now: Long) = if (o.state == null) 0 else if (o.state == "paused") o.elapsed else o.elapsed + now - o.at
    private fun fail(o: Output, now: Long) { o.elapsed = span(o, now); o.state = "failed"; o.at = now }

    private fun event(d: JsonObject, now: Long) {
        val type = d.word("eventType") ?: return
        val data = d["eventData"] as? JsonObject ?: NOTHING
        outputs[type]?.let { o ->
            when (data.word("outputState")?.removePrefix("OBS_WEBSOCKET_OUTPUT_")) {
                "STARTING" -> { o.stage = "starting"; o.since = now; o.peeks = 0; o.asked = false; o.loose = false; o.ending = false; o.overAt = null; if (o.state == "failed") { o.state = null; out.jobs() } }
                // 끝났다고 들은 바로 뒤에, 시작한다는 말도 없이 시작했다고 하면 앞뒤가 바뀐 것이다. 시작하자마자 끝났다.
                "STARTED" -> if (o.kind == null || o.overAt.let { it == null || now - it >= CALM }) { o.stage = null; o.loose = false; o.ending = false; o.ran = true; o.quietAt = null; o.overAt = null }
                "STOPPING" -> { o.stage = "stopping"; o.since = now; o.ending = true }
                "STOPPED" -> stopped(o, now)
                "RECONNECTING", "RECONNECTED" -> o.loose = true
            }
        }
        when (type) {
            "ReplayBufferSaved" -> checks.firstOrNull { it.name == "replaySave" }?.let { checks -= it; it.done(Done("done")) }
            "SceneTransitionStarted" -> { starts++; taken = null; if (early.let { it == null || now - it >= CALM }) { extra = now.takeIf { moving != null }; moving = now }; early = null }
            "SceneTransitionEnded" -> if (extra.let { it != null && now - it < CALM }) extra = null else {
                if (moving == null) early = now
                moving = null
                pick?.let { c -> pick = null; if (queue.none { it.nth > c.nth && (it.target != null || it.name == "scene") }) queue += Press("scene", Args(ref = c.ref, on = false), now, null, c.nth) {} }
            }
            "CurrentSceneCollectionChanged" -> { moving = null; pick = null }
            "StudioModeStateChanged" -> flips++
            "ExitStarted" -> { leaving = true; out.hang(); ended(now); return }
        }
        if (type !in NEWS) return
        // 첫 알림에는 곧바로 읽고, 알림이 쏟아지면 쉬어 가며 읽는다. 장면 모음이나 스튜디오 모드가 바뀐 것과 누른 것이 되었는지는 기다리지 않는다.
        val whole = type == "CurrentSceneCollectionChanged" || type == "StudioModeStateChanged"
        val soon = if (whole || checks.isNotEmpty()) now else maxOf(now, readAt + CALM)
        retryAt = if (again && !whole) maxOf(retryAt, soon) else soon
        again = true
    }
    private fun stopped(o: Output, now: Long) {
        // 붙자마자 온 것은 끝내라는 말을 우리가 듣지 못했을 뿐일 수 있다.
        val fell = !o.ending && now - upAt >= BACK && (o.ran || o.stage == "starting" && now - o.since >= WAIT)
        if (o.kind != null) { if (fell) fail(o, now) else if (o.state != "failed") o.state = null; out.jobs() }
        // 마무리가 끝나 멈췄다고 답할 때까지는 끝나는 중이다.
        if (o.stage != "stopping") { o.stage = "stopping"; o.since = now }
        o.overAt = now; o.overSpan = null; o.loose = false; o.ending = false; o.ran = false; o.quietAt = null
        checks.filter { it.on && names[it.name] === o }.let { no -> checks -= no.toSet(); no.forEach { it.done(Done("failed", "not_applied")) } }
    }

    // ── 보이기 ──

    private fun settle(now: Long) { clock = now; expire(now); attend(now); next(now); show(now) }
    private fun show(now: Long) {
        clock = now
        val live = compose(now); if (live != told) { told = live; out.live(live) }
        val card = card; if (card != shown) { shown = card; out.card() }
    }
    private fun compose(now: Long): Live {
        if (!on) return Live(PACK, "none", "link_off", emptyMap(), emptyList(), null, null)
        val v = view
        if (v == null || stale) return Live(PACK, "lost", if (leaving || run == null && v == null) "app_closed" else if (trouble(now) != null) "link_closed" else if (stale) "app_busy" else "observing", emptyMap(), scenes, null, null)
        fun item(on: Boolean?, code: String?) = Live.Item(on, code)
        // 금방 끝나는 것은 하는 중이라고 하지 않는다. 화면이 깜박일 뿐이다.
        fun busy(o: Output) = "working".takeIf { o.stage != null && now - o.since >= SOON }
        fun bunch(parts: List<Part>, none: String) = if (parts.isEmpty()) item(null, none) else item(parts.none { it.open }, null)
        // 오래 걸리는 전환이 끝날 때까지 다른 것을 내보낼 수 없다. 미리 보기에 올리는 것은 된다.
        val wait = "working".takeIf { v.studio && moving.let { it != null && now - it >= SLOW } }
        return Live(PACK, "on", null, linkedMapOf(
            "scene" to item(null, wait),
            "studio" to item(v.studio, null),
            "transition" to item(null, if (v.studio) wait else "studio_off"),
            "record" to item(v.record, busy(record)),
            "pause" to item(v.paused, busy(record) ?: if (!v.record) "not_recording" else if (!v.pausable && !v.paused) "pause_unavailable" else null),
            "chapter" to item(null, busy(record) ?: if (!v.record) "not_recording" else if (v.paused) "record_paused" else null),
            "stream" to item(v.stream, busy(stream)),
            "replay" to item(v.replay, if (v.replay == null) "replay_unavailable" else busy(replay)),
            "replaySave" to item(null, if (v.replay == null) "replay_unavailable" else busy(replay) ?: if (v.replay == false) "replay_off" else if (v.paused) "record_paused" else null),
            "virtualCamera" to item(v.camera, if (v.camera == null) "camera_unavailable" else busy(camera)),
            "muteSound" to bunch(v.sounds, "no_source"), "muteMic" to bunch(v.mics, "no_source"), "hideCamera" to bunch(v.cameras, "no_camera"),
        ), v.scenes, v.now, v.next)
    }

    companion object {
        const val PACK = "obs"
        const val NAME = "OBS Studio"
        /** 누른 것의 결과를 이 안에 알린다. 태블릿은 3초까지 기다린다. */
        const val WAIT = 2500L
        /** 이만큼 기다리고도 보내지 못한 것은 보내지 않는다. */
        const val LATE = 1000L
        /** 시작하라고 한 지 이만큼 지나도록 시작하지 않으면 OBS가 창을 띄워 묻고 있는지 본다. 뜨자마자 닫는 사람도 있으므로 여러 번 보고 마지막에 정한다. */
        val PEEKS = listOf(150L, 800L, 2000L)
        /** 붙어 보는 간격, 인사까지 기다리는 시간, 이어지지 않는 까닭을 말하기까지 */
        const val RETRY = 3000L
        const val GREET = 5000L
        const val DEAF = 20_000L
        /** 쓸 일이 없어져도 붙어 있는 시간. 태블릿이 잠깐 끊겼다 이어지는 일이 잦다. */
        const val LINGER = 30_000L
        /** 알림이 없어도 이만큼마다 다시 읽는다. 장면의 차례를 바꾸면 OBS는 알리지 않는다. */
        const val EVERY = 5000L
        private const val HASTE = 250L
        /** 알림이 이어질 때 다시 읽는 간격 */
        const val CALM = 50L
        /** 파일을 마무리하는 동안 CALM마다 다시 묻는 시간. 대개는 몇 밀리초면 끝난다. 더 걸리면 HASTE마다 묻는다. */
        private const val BRIEF = 1000L
        /** 장면 모음을 바꾸는 중일 때 다시 묻기까지 */
        const val PAUSE = 500L
        /** 답이 이만큼 없으면 OBS가 멈춘 것, 이만큼 없으면 줄이 잘못된 것 */
        const val STUCK = 3000L
        const val DEAD = 20_000L
        /** 하는 중이라고 보이기까지. 장면 전환은 대개 0.3초쯤 걸리므로 더 기다린다. */
        const val SOON = 200L
        const val SLOW = 500L
        /** 미리 보기에 올라오기를 기다리는 시간. 대개는 1밀리초도 걸리지 않지만 OBS의 창이 바쁘면 늦는다. */
        const val RISE = 500L
        /** 끝내는 데 이만큼 걸리면 다시 끝내 볼 수 있게 한다. OBS는 두 번째에는 마무리를 기다리지 않는다. 장면이 바뀌는 데 이만큼 걸리면 끝났다는 알림을 놓친 것이다. */
        private const val STOPPING = 60_000L
        /** 줄이 끊긴 뒤 다시 이어지기를 기다리는 시간, 끝났다는 알림을 기다리는 시간, 실패를 보여 두는 시간 */
        private const val BACK = 3000L
        const val HUSH = 1000L
        private const val KEEP = 3_600_000L
        private const val DRIFT = 1000L

        private const val INNER = 20

        private const val OK = 100L
        private const val BUSY = 207L
        private const val DENIED = 4009
        /** 이미 바란 대로라는 답 */
        private val ALREADY = mapOf(
            "StartRecord" to 500L, "StartStream" to 500L, "StartReplayBuffer" to 500L, "StartVirtualCam" to 500L,
            "StopRecord" to 501L, "StopStream" to 501L, "StopReplayBuffer" to 501L, "StopVirtualCam" to 501L, "PauseRecord" to 502L, "ResumeRecord" to 503L,
        )
        /** 일반, 설정, 장면, 입력, 전환, 출력, 장면의 항목, 화면의 알림 */
        private const val EVENTS = 1 or 2 or 4 or 8 or 16 or 64 or 128 or 1024
        private val NEWS = setOf(
            "CurrentProgramSceneChanged", "CurrentPreviewSceneChanged", "SceneListChanged", "SceneCreated", "SceneRemoved", "SceneNameChanged", "StudioModeStateChanged", "SceneTransitionStarted", "SceneTransitionEnded",
            "RecordStateChanged", "StreamStateChanged", "ReplayBufferStateChanged", "VirtualcamStateChanged", "InputMuteStateChanged", "InputCreated", "InputRemoved", "InputNameChanged",
            "SceneItemEnableStateChanged", "SceneItemCreated", "SceneItemRemoved", "CurrentSceneCollectionChanged", "CurrentProfileChanged",
        )
        private val STATUS = listOf(
            Ask("GetSceneList"), Ask("GetStudioModeEnabled"), Ask("GetRecordStatus"), Ask("GetStreamStatus"), Ask("GetReplayBufferStatus"), Ask("GetVirtualCamStatus"), Ask("GetSpecialInputs"),
            setting("Output", "Mode"), setting("SimpleOutput", "RecQuality"), setting("AdvOut", "RecType"), setting("AdvOut", "RecEncoder"), setting("AdvOut", "FFOutputToFile"),
        )
        private val FIRST = STATUS + Ask("GetCurrentSceneTransitionCursor")
        private fun setting(category: String, name: String) = Ask("GetProfileParameter", "parameterCategory" to category, "parameterName" to name)
        private val DESKTOPS = listOf("desktop1", "desktop2")
        private val MICS = listOf("mic1", "mic2", "mic3", "mic4")
        private val CAMERAS = setOf("dshow_input", "av_capture_input", "av_capture_input_v2", "macos-avcapture", "macos-avcapture-fast", "v4l2_input")
        private val NOTHING = JsonObject(emptyMap())
        private const val PREFIX = "data:image/jpg;base64,"

        private fun List<Reply>.data(i: Int) = getOrNull(i)?.takeIf { it.code == OK }?.data ?: NOTHING
        private fun picture(data: String) = data.takeIf { it.startsWith(PREFIX) }?.substring(PREFIX.length)?.takeIf { it.length in LiveLimits.BLANK + 1..LiveLimits.SHOT }
    }
}

private fun parse(text: String) = if (sound(text)) json.parseToJsonElement(text) as? JsonObject else null
private fun JsonObject.word(name: String) = (get(name) as? JsonPrimitive)?.takeIf { it.isString }?.content
private fun JsonObject.flag(name: String) = (get(name) as? JsonPrimitive)?.takeIf { !it.isString && it !is JsonNull }?.booleanOrNull
/** 소수점이나 지수가 없는 수만 읽는다. */
private fun JsonObject.whole(name: String) = (get(name) as? JsonPrimitive)?.takeIf { !it.isString }?.content?.toLongOrNull()
private fun JsonObject.part(name: String) = (get(name) as? JsonPrimitive)?.takeIf { !it.isString }?.content?.toDoubleOrNull() ?: 0.0
private fun JsonObject.span(name: String) = whole(name)?.coerceIn(0, 1_000_000_000_000) ?: 0
private fun JsonObject.list(name: String) = (get(name) as? JsonArray)?.filterIsInstance<JsonObject>() ?: emptyList()
