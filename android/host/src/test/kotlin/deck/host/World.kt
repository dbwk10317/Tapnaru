package deck.host

import deck.core.*
import kotlinx.serialization.json.*
import java.io.File
import java.security.KeyPairGenerator
import java.security.Signature
import java.security.spec.ECGenParameterSpec
import java.util.PriorityQueue
import kotlin.random.Random
import kotlin.test.assertEquals

/** 사용자가 고르지 않아도 쓰기로 돼 있는 앱 */
internal val GIVEN = setOf("windows:explorer")

/** 가상 시간 위의 태블릿 한 대, 컴퓨터 두 대, 그 사이의 네트워크. 태블릿 엔진과 기준 구현은 실제 코드다. twin이면 두 대 모두 Windows다. */
class World(seed: Int, dir: File, twin: Boolean = false) {
    var now = 1_000_000L
    val rng = Random(seed)
    private class Event(val at: Long, val order: Long, val work: () -> Unit)
    private val queue = PriorityQueue(compareBy<Event>({ it.at }, { it.order }))
    private var order = 0L
    var events = 0L

    fun at(delay: Long, work: () -> Unit) { queue += Event(now + delay.coerceAtLeast(0), order++, work) }

    /** 컴퓨터 한 대와 그 안의 프로그램. frozen 동안에는 프로그램이 아무 일도 하지 못한다. */
    inner class Pc(val sim: SimPc, val spki: String) {
        var saved = HostSaved()
        var host: Host? = null; private set
        var online = true
        var frozenUntil = 0L
        val links = ArrayList<Link>()
        private val backlog = ArrayDeque<() -> Unit>()
        val frozen get() = now < frozenUntil

        init { sim.touched = { at(rng.nextLong(1, 15)) { run { tell() } } } }
        fun start() { host = Host(sim, spki, saved) { saved = it }; host!!.live(sim.live) }
        private fun tell() { host?.live(sim.live); host?.changed() }
        /** 멈춰 있던 프로그램은 밀린 일을 하지 못하고 그대로 죽는다. */
        fun stop() { val old = host ?: return; if (frozen) backlog.clear() else run { old.shutdown("shutdown") }; host = null; links.toList().forEach { it.cut() } }
        fun freeze(ms: Long) { frozenUntil = maxOf(frozenUntil, now + ms); at(ms) { drain() } }
        private fun drain() { while (!frozen && backlog.isNotEmpty()) backlog.removeFirst()() }
        fun run(work: () -> Unit) { if (frozen || backlog.isNotEmpty()) backlog += work else work() }

        /** 물리적으로 허브가 오갔다. 운영체제는 조금 뒤에 알아챈다. */
        fun hub(here: Boolean, delay: Long = rng.nextLong(20, 150)) { sim.hub = here; at(delay) { if (sim.seenHub != sim.hub) { sim.seenHub = sim.hub; run { host?.changed() } } } }
        fun change(work: SimPc.() -> Unit) { sim.work(); run { tell(); host?.appsChanged() } }
        /** 확인 창에 답한다. 승인은 키보드로 누르고 거절은 창에서 고른다. */
        fun press(yes: Boolean = true, by: String? = SimPc.KEYBOARD) = run { if (yes) host?.tapped(by) else host?.confirm(false) }
        /** 깨어난 프로그램은 밀린 일부터 한다. */
        val wakeAt: Long? get() = if (frozen || backlog.isNotEmpty()) null else host?.wakeAt
    }

    /** 연결 하나. 방향마다 순서를 지키고, 늦거나 멈추거나 끊긴다. */
    inner class Link(val pc: Pc, private val events: SocketEvents) : Socket {
        private var alive = true
        private var toHost = 0L; private var toTablet = 0L
        private var session: Host.Session? = null
        private fun send(up: Boolean, work: () -> Unit) {
            val base = maxOf(now + latency(), stalledUntil, if (up) toHost else toTablet)
            if (up) toHost = base else toTablet = base
            at(base - now) { if (alive) work() }
        }
        private val remote = object : Socket {
            override fun send(text: String) { heard?.invoke(pc, text); ear?.invoke("host", text); val t = bend?.invoke(text, false) ?: text; this@Link.send(false) { taken?.invoke(pc, text); events.text(t) } }
            override fun close() = this@Link.send(false) { finish(tablet = true, host = false) }
        }
        fun connect() = send(true) {
            if (pc.host == null || !pc.online) { finish(tablet = true, host = false); return@send }
            send(false) { events.opened(pc.spki) }
            pc.run { if (alive) session = pc.host?.connect(remote) }
        }
        override fun send(text: String) { if (alive) { said?.invoke(pc, text); ear?.invoke("tablet", text); val t = bend?.invoke(text, true) ?: text; send(true) { pc.run { session?.text(t) } } } }
        override fun close() = finish(tablet = false, host = true)
        /** 양쪽이 곧바로 안다. */
        fun cut() = finish(tablet = true, host = true)
        /** 아무 말 없이 사라진다. 침묵으로만 안다. */
        fun vanish() { alive = false; pc.links -= this; at(6000) { pc.run { session?.closed() } } }
        private fun finish(tablet: Boolean, host: Boolean) {
            if (!alive) return
            alive = false; pc.links -= this
            if (tablet) at(1) { events.closed() }
            if (host) at(latency()) { pc.run { session?.closed() } }
        }
    }
    var said: ((Pc, String) -> Unit)? = null
    var heard: ((Pc, String) -> Unit)? = null
    /** 컴퓨터의 말이 태블릿에 닿았다. 엔진보다 먼저 듣는다. */
    var taken: ((Pc, String) -> Unit)? = null
    /** 오가는 말을 바꿔치기한다. up이면 태블릿에서 컴퓨터로 가는 말 */
    var bend: ((text: String, up: Boolean) -> String)? = null
    var stalledUntil = 0L
    var delay = 2L..6L
    private fun latency() = rng.nextLong(delay.first, delay.last + 1)

    val desk = Pc(SimPc("host-desk", "windows", "Windows", { now }, Random(seed + 1)), "spki-desk-".padEnd(43, '0'))
    /** 벽시계만 앞으로 돌린 만큼(ms) */
    var calendar = 0L
    val mac = Pc(SimPc("host-mac0", if (twin) "windows" else "macos", if (twin) "노트북" else "MacBook", { now }, Random(seed + 2)).apply { addresses = listOf("192.168.0.20:47611") }, "spki-mac0-".padEnd(43, '0'))
    val pcs = listOf(desk, mac)
    fun pc(id: String) = pcs.first { it.sim.id == id }

    // ── 태블릿 ──

    val screen = Screen { now }
    val exported = ArrayList<String>()
    private val key = keys
    private val me = object : Identity {
        override val id = "tablet-0001"; override val publicKey: ByteArray = key.public.encoded
        override fun sign(data: ByteArray): ByteArray = Signature.getInstance("SHA256withECDSA").run { initSign(key.private); update(data); sign() }
    }
    val store = Store(dir).also { it.failed = { at(0) { engine.unsaved() } } }
    /** 엔진이 기기에 마지막으로 알린 것 */
    var applied = Prefs(); private set
    var linked = false; private set
    var scanning = false; private set
    var searching = false; private set
    /** 참이면 엔진이 시계를 볼 때마다 조금씩 흐른다. 진짜 시계는 사건 하나를 처리하는 사이에도 흐른다. */
    var creeping = false
    private var read = 0L
    val device = object : Device {
        override val meta = Meta("Deck", "1.0.0", "live", "Tablet", true, Insets())
        override fun now() = if (!creeping) this@World.now else maxOf(this@World.now, read + rng.nextInt(4) / 3).also { read = it }
        override fun wall() = 1_700_000_000_000 + this@World.now + calendar
        override fun random(): String = buildString { repeat(24) { append("ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"[rng.nextInt(56)]) } }
        override fun show(message: String) { ear?.invoke("screen", message); check("Ms\":-" !in message) { "음수로 보낸 시간: " + message.substringBefore("Ms\":-").takeLast(200) }; screen.receive(message) }
        override fun prefs(prefs: Prefs) { applied = prefs }
        override fun linked(on: Boolean) { linked = on }
        override fun scan(on: Boolean) { scanning = on }
        override fun search(on: Boolean) { searching = on }
        override fun exportFile(name: String) { exported += engine.export() }
        override fun importFile() {}
    }
    /** 몇 번째 엔진인가. 앱을 껐다 켜면 앞 엔진이 맺은 연결의 소식은 아무 데도 닿지 않는다. 진짜 앱에서는 [Runner]가 그렇게 한다. */
    private var born = 0
    private inner class Ears(private val to: SocketEvents) : SocketEvents {
        private val of = born
        override fun opened(spki: String) { if (of == born) to.opened(spki) }
        override fun text(text: String) { if (of == born) to.text(text) }
        override fun closed() { if (of == born) to.closed() }
    }
    private val dialer = Dialer { address, pin, to ->
        val events = Ears(to)
        val pc = pcs.firstOrNull { address in it.sim.addresses && it.online && it.host != null && (pin == null || pin == it.spki) }
        if (pc == null) { at(rng.nextLong(5, 40)) { events.closed() }; object : Socket { override fun send(text: String) {}; override fun close() {} } }
        else Link(pc, events).also { pc.links += it; it.connect() }
    }
    var engine: Engine = Engine(me, dialer, store, device); private set
    /** 엔진이 예상하지 못한 오류로 멈춰 새 엔진이 이어받는다. */
    fun recover() = renew(again = true)
    /** 앱을 껐다 켠다. 저장한 것만 남는다. */
    fun relaunch() = renew(again = false)
    private fun renew(again: Boolean) { pcs.forEach { p -> p.links.toList().forEach { it.close() } }; born++; screen.clear(); engine = Engine(me, dialer, store, device); engine.start(again); ui("ready") }

    fun raw(intent: String) = engine.intent(intent)
    fun ui(t: String, vararg fields: Pair<String, Any?>) = raw(buildJsonObject {
        put("t", t)
        for ((k, v) in fields) put(k, when (v) { null -> JsonNull; is Boolean -> JsonPrimitive(v); is Number -> JsonPrimitive(v); is JsonElement -> v; else -> JsonPrimitive("$v") })
    }.toString())
    private var refs = 0
    fun press(cell: Int, gesture: String = "tap"): Int { val ref = ++refs; ui("press", "ref" to ref, "cell" to cell, "token" to screen.deck.slots[cell - 1].token, "gesture" to gesture); return ref }

    // ── 시간 ──

    fun run(ms: Long) = until(now + ms) { false }
    /** 조건이 맞을 때까지 흐르게 한다. 맞으면 걸린 시간, 끝내 맞지 않으면 null */
    fun wait(limit: Long, done: () -> Boolean): Long? { val from = now; return if (until(now + limit, done)) now - from else null }

    private fun until(end: Long, done: () -> Boolean): Boolean {
        while (true) {
            if (done()) return true
            var at = queue.peek()?.at ?: Long.MAX_VALUE
            var turn: (() -> Unit)? = null
            engine.wakeAt?.let { if (it < at) { at = it; turn = { engine.tick(); slept("태블릿", engine.wakeAt) } } }
            for (p in pcs) p.wakeAt?.let { if (it < at) { at = it; turn = { p.run { p.host?.let { h -> h.tick(); slept(p.sim.name, h.wakeAt) } } } } }
            if (at > end) { now = end; return false }
            now = maxOf(now, at)
            events++
            check(events < 2_000_000) { "끝없이 돈다: $now 다음 $at 태블릿 ${engine.wakeAt} ${pcs.map { "${it.sim.name} ${it.wakeAt} 언 때 ${it.frozenUntil}" }}" }
            (turn ?: queue.poll().work)()
        }
    }

    /** 할 일을 마치고도 지난 시각에 깨우라고 하면 부르는 쪽이 쉬지 않고 돈다. */
    private fun slept(who: String, next: Long?) = check(next == null || next > now) { "$who: 이미 지난 시각($next)에 깨우라고 한다" }

    // ── 자주 쓰는 절차 ──

    fun boot() { pcs.forEach { it.start() }; engine.start(); ui("ready") }
    fun pair(pc: Pc) {
        val invite = pc.host!!.openPairing()
        ui("pair.scan"); engine.scanned(invite)
        checkNotNull(wait(3000) { screen.setup.pairing.step == "done" }) { "등록 실패: ${screen.setup.pairing}" }
        checkNotNull(wait(3000) { screen.hosts.any { it.id == pc.sim.id && it.link == "up" } }) { "연결 실패" }
    }
    fun switch(to: Pc) { ui("route.pick", "hostId" to to.sim.id) }

    /** 두 컴퓨터가 등록된 상태. 장치나 키 입력은 필요 없다. */
    fun ready(): World {
        for (p in pcs) p.sim.desktopSpeaker = true
        boot(); pair(desk); pair(mac); ui("pair.cancel"); switch(desk)
        for (p in pcs) for (a in listOf("blender", "chrome")) ui("app.add", "hostId" to p.sim.id, "ref" to "${p.sim.os}:$a")
        for (p in pcs) p.change { open(SimPc.Window("$os:blender", "Blender", "blender", "on", "OBJECT")) }
        checkNotNull(wait(5000) { screen.route.target != null && screen.deck.app?.link == "linked" }) { "${screen.route} ${screen.deck.app}" }
        run(500)
        return this
    }
    val target get() = screen.route.target?.let(::pc)
    /** 파일을 고르고, 미리보기에서 그대로 넣는다. 넣을 것이 없으면 닫는다. */
    fun bring(file: String, prefs: Boolean = true, pick: (Incoming.Item) -> Boolean = { true }) {
        engine.imported(file); run(200); val seen = checkNotNull(screen.incoming) { "미리보기가 없다: ${screen.notice}" }
        val chosen = seen.layouts.filter(pick).map { JsonPrimitive(it.id) }
        if (chosen.isEmpty() && (!prefs || seen.prefs == Incoming.Look())) ui("import.cancel") else ui("import.apply", "layouts" to JsonArray(chosen), "prefs" to prefs)
        run(200)
    }

    companion object {
        /** 모든 세계에서 오간 말을 듣는다. MessagesTest만 쓴다. */
        @Volatile var ear: ((kind: String, text: String) -> Unit)? = null
        private val keys = KeyPairGenerator.getInstance("EC").run { initialize(ECGenParameterSpec("secp256r1")); generateKeyPair() }
    }
}

internal fun World.tap(action: String, gesture: String = "tap") = press(screen.slot(action).cell, gesture)
internal fun World.result(ref: Int, limit: Long = 4000): Screen.Result { checkNotNull(wait(limit) { ref in screen.results }) { "결과 없음" }; return screen.results.getValue(ref) }
internal fun World.sent(ref: Int) = result(ref).let { check(it.result in setOf("sent", "done")) { "${it.result} ${it.reason}" } }
internal fun World.refused(ref: Int, code: String?) { val r = result(ref); assertEquals("cancelled", r.result); assertEquals(code, r.reason?.code) }
internal fun World.actions(pc: World.Pc = desk) = pc.sim.executed.map { it.action }
internal fun World.bare() { desk.change { front = null }; run(300) }
internal fun SimPc.app(name: String) = windows.firstOrNull { it.ref == "$os:$name" } ?: installed.first { it.ref == "$os:$name" }.let { SimPc.Window(it.ref, it.name, it.pack) }

/** 화면이 받은 것. 엔진이 보낸 글자만 읽는다. */
class Screen(private val clock: () -> Long) {
    class Result(val result: String, val reason: Reason?, val at: Long)
    private val state = HashMap<String, JsonElement>()
    val results = HashMap<Int, Result>()
    var messages = 0; private set
    var bytes = 0L; private set
    var changed: ((Set<String>) -> Unit)? = null
    var told: ((Int, Result) -> Unit)? = null

    fun clear() { state.clear(); results.clear() }
    fun receive(message: String) {
        messages++; bytes += message.length
        val o = json.parseToJsonElement(message).jsonObject
        when (o.getValue("m").jsonPrimitive.content) {
            "result" -> {
                val ref = o.getValue("ref").jsonPrimitive.int
                check(ref !in results) { "같은 누름의 결과가 두 번 왔다: $ref" }
                results[ref] = Result(o.getValue("result").jsonPrimitive.content, o["reason"]?.takeIf { it !is JsonNull }?.let { json.decodeFromJsonElement(Reason.serializer(), it) }, clock()).also { told?.invoke(ref, it) }
            }
            "state" -> { val patch = o.getValue("patch").jsonObject; state.putAll(patch); parsed.keys.removeAll(patch.keys); changed?.invoke(patch.keys) }
            else -> error(message)
        }
    }
    private val parsed = HashMap<String, Any?>()
    @Suppress("UNCHECKED_CAST")
    private fun <T> read(name: String, s: kotlinx.serialization.KSerializer<T>): T = parsed.getOrPut(name) { json.decodeFromJsonElement(s, state.getValue(name)) } as T
    val route get() = read("route", RouteView.serializer())
    val deck get() = read("deck", DeckView.serializer())
    val agents get() = read("agents", kotlinx.serialization.builtins.ListSerializer(AgentUsage.serializer()))
    val audio get() = read("audio", AudioView.serializer())
    val hosts get() = read("hosts", kotlinx.serialization.builtins.ListSerializer(HostView.serializer()))
    val setup get() = read("setup", Setup.serializer())
    val edit get() = read("edit", EditView.serializer())
    val library get() = read("library", Library.serializer())
    val monitor get() = read("monitor", Monitor.serializer())
    val jobs get() = read("jobs", kotlinx.serialization.builtins.ListSerializer(JobView.serializer()))
    val log get() = read("log", kotlinx.serialization.builtins.ListSerializer(LogEntry.serializer()))
    val prefs get() = read("prefs", Prefs.serializer())
    private fun <T> maybe(name: String, s: kotlinx.serialization.KSerializer<T>): T? = if (state[name].let { it == null || it is JsonNull }) null else read(name, s)
    val notice: Notice? get() = maybe("notice", Notice.serializer())
    val run: RunView? get() = maybe("run", RunView.serializer())
    val incoming: Incoming? get() = maybe("incoming", Incoming.serializer())
    fun slot(action: String) = deck.slots.first { it.actionId == action }
}
