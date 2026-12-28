package deck.host

import deck.core.Agent
import deck.core.App
import deck.core.AudioReport
import deck.core.Chord
import deck.core.Focus
import deck.core.FromHost
import deck.core.HostCard
import deck.core.Input
import deck.core.Job
import deck.core.Limits
import deck.core.LiveLimits
import deck.core.MapItem
import deck.core.Metrics
import deck.core.Node
import deck.core.Os
import deck.core.Packs
import deck.core.Proof
import deck.core.Socket
import deck.core.Text
import deck.core.ToHost
import deck.core.Usb
import deck.core.VERSION
import deck.core.tidy
import kotlinx.serialization.Serializable

/** 앞에 있는 창. window는 창마다 다른 값이고, root는 대화상자면 그것이 딸린 창이다. link와 mode는 그 앱의 연동이 알려 준 상태 */
class Front(val window: Any, val ref: String, val name: String, val pack: String?, val link: String = "none", val mode: String? = null, val root: Any = window)
/** 설치됐거나 켜져 있는 앱 */
class Seen(val ref: String, val name: String, val pack: String?, val running: Boolean, val icon: Boolean = true, val link: String? = null)
/**
 * 지금의 소리. report의 shared와 speaker는 비워 두면 [Host]가 채운다.
 * node는 지금 출력이, nodes는 쓸 수 있는 모든 출력이 달린 USB 장치의 id. [Machine.devices]의 id와 같은 값이다.
 */
class Heard(val report: AudioReport, val node: String? = null, val nodes: Set<String> = emptySet())
/** 실행한 결과. state는 sent, done, cancelled, failed. key는 눌려 있어서 막은 수정 키 */
class Done(val state: String, val code: String? = null, val key: String? = null)

/** 운영체제에 묻고 부탁하는 일. 물을 때마다 새로 읽는다. 명령마다 부르므로 앞서 읽은 것이 그대로인지 확인하는 정도로 빨라야 한다. */
interface Machine {
    val card: HostCard
    /** 절전 시간까지 흐르는 단조 시계(ms) */
    fun now(): Long
    /** 달력의 시각(epoch ms). 기록과 목록에 보일 때만 쓴다. */
    fun wall(): Long
    /** 창에 쓰는 말. ko 또는 en */
    fun lang(): String
    /** ready, offline, blocked(방화벽이 막음) */
    fun network(): String
    fun random(): String
    fun addresses(): List<String>
    fun features(): List<String>
    fun devices(): List<UsbNode>
    /** ready, locked, asleep */
    fun screen(): String
    fun front(): Front?
    /**
     * lock은 언제나 새로 읽는다. exact면 글자 칸과 한글 상태도 지금 그 앱에 물어본다. 답이 없으면 막힌 것으로 본다.
     * exact가 아니면 text와 ime는 마지막으로 살핀 값이어도 된다. 문자 단축키가 아니면 쓰지 않는 값이다.
     */
    fun input(exact: Boolean): Input
    /** 실제 키보드에서 눌려 있는 수정 키 */
    fun held(): List<String>
    fun audio(): Heard
    fun apps(): List<Seen>
    fun icon(ref: String): String?
    /** 떨어져서 조종하는 앱에 있는 것(장면)의 지금 모습. base64 JPEG를 done으로 한 번만 알린다. 찍을 수 없으면 null */
    fun shot(pack: String, ref: String, done: (String?) -> Unit)
    fun metrics(): Metrics?
    /** 결과는 done으로 한 번만 알린다. 앱이 답해야 아는 일이면 나중에 알려도 된다. 답이 없어도 태블릿이 기다리는 시간 안에는 알린다. */
    fun execute(how: Verdict.Run, a: ToHost.Action, done: (Done) -> Unit)
    /** 사용자가 이 컴퓨터에서 답해야 하는 작은 창. null이면 닫는다. */
    fun ask(what: Ask?)
}
sealed interface Ask {
    /** 직접 고르기. 공유 키보드로 key를 누르면 [Host.confirm] */
    data class Confirm(val tablet: String, val key: String) : Ask
    /** 단축키 기록. 받은 조합을 사용자가 받아들이면 [Host.recorded] */
    data class Record(val app: String?, val label: String) : Ask
    /** 여섯 자리 비교. 사용자가 답하면 [Host.match] */
    data class Compare(val tablet: String, val code: String) : Ask
}

/** paired와 seen은 등록한 때와 마지막으로 이어져 있던 때(epoch ms) */
@Serializable data class PairedTablet(val id: String, val name: String, val key: String, val role: String, val paired: Long = 0, val seen: Long? = null)
/** 이 컴퓨터에 남기는 것. 태블릿의 배열은 여기 없다. */
@Serializable data class HostSaved(
    val tablets: List<PairedTablet> = emptyList(),
    /** 등록한 앱 → active, excluded, blocked */
    val apps: Map<String, String> = emptyMap(),
    /** 등록할 때의 앱 이름. 앱을 지운 뒤에도 목록에 보인다. */
    val names: Map<String, String> = emptyMap(),
    val user: Map<String, UserKey> = emptyMap(),
    /** 가져온 단축키. 이 컴퓨터에서 승인하면 user로 옮긴다. */
    val proposals: Map<String, UserKey> = emptyMap(),
    val boundary: Boundary? = null,
)

/**
 * 컴퓨터 쪽 프로그램의 기준 구현. Windows와 macOS의 실제 프로그램은 이 순서와 판단을 그대로 따른다.
 *
 * 스레드 하나에서만 부른다. 운영체제의 알림은 [changed]로 모은다. 알림의 내용을 믿지 않고 상태를 새로 읽는다.
 * 명령을 실행하기 직전과 확인 요청에 답할 때도 새로 읽는다. 알림이 늦거나 프로그램이 멈췄다 깨어나도 옛 상태로 실행하지 않는다.
 * 밖에서 부르는 함수는 모두 [settle]로 끝난다.
 */
class Host(private val machine: Machine, private val spki: String, initial: HostSaved, private val save: (HostSaved) -> Unit) {
    internal var saved = initial; private set
    private val card get() = machine.card
    private val keymap = Keymap(Os.of(machine.card.os)).also { it.user += saved.user }
    private val gate = Gate(keymap)
    private val sessions = ArrayList<Session>()
    private val leases = LinkedHashMap<String, HostLease>()

    // 마지막으로 읽은 상태
    internal val usb = UsbWatch(saved.boundary, { r -> control()?.send(r) }, { b -> store(saved.copy(boundary = b)) })
    private var screen = "ready"
    var paused = false; private set
    private var ahead: Any? = null
    /** 앞에 왔던 창과 그때의 epoch. 마지막에 온 것이 뒤에 있다. */
    private val known = LinkedHashMap<Any, Long>()
    private var focus = Focus(0, 0, null, "none", null, 0, 0)
    private var input = Input(text = false, ime = false, lock = null)
    private var audio: AudioReport? = null
    /** 공유 스피커가 여기 있어야 하는데 보이지 않기 시작한 시각 */
    private var missingAt: Long? = null
    internal var apps: List<App> = emptyList(); private set
    private var appsRev = 0
    private var spotifyRef = "windows:spotify"
    private var jobs: List<Job> = emptyList()
    private var nodes: List<Node> = emptyList()
    private var observedAt = 0L
    /** 이 컴퓨터가 아는 에이전트의 사용량. 아직 읽지 못했으면 null */
    private var agents: List<Agent>? = null
    private var agentsAt = 0L
    internal var usageRevision = 0L
        private set
    internal fun currentAgents(): List<Agent>? {
        val more = machine.now() - agentsAt
        return agents?.map { it.after(more) }
    }
    /** 떨어져서 조종하는 앱의 팩 → 지금 모습. 연동을 켜지 않았어도 그렇다고 알려 준다. */
    private val lives = Packs.far.associateTo(LinkedHashMap()) { it.id to FromHost.Live(it.id, "none", "link_off", emptyMap(), emptyList(), null, null) }
    private val accepted = ArrayDeque<Long>()

    private inner class Sheet(val app: Focus.App?, val linked: Boolean, val rev: Int, val items: Map<String, MapItem>) {
        val typing = items.values.any(keymap::typing)
    }
    private val sheets = LinkedHashMap<String?, Sheet>()
    private var revs = 0

    init { read(); list() }

    private fun store(next: HostSaved) { saved = next; save(next) }

    // ── 상태 읽기 ──

    /** 무엇이든 바뀌었다는 알림. 새로 읽고 달라진 것만 보낸다. replugged는 그 사이 떨어졌다 붙은 USB 장치 */
    fun changed(replugged: Set<String> = emptySet()) { read(replugged); publish(); settle() }
    fun appsChanged() { if (list()) sessions.forEach { it.apps() } }
    /** 앞에 있는 앱의 표에 문자 단축키나 연동이 있고 그것을 보는 태블릿이 있는가. 아니면 글자 칸과 한글 상태를 살피지 않아도 된다. */
    val typing get() = connected && sheets.values.any { it.rev == focus.map && it.typing }
    /** 등록한 태블릿이 붙어 있는가 */
    val connected get() = sessions.any { it.ready }
    /** 앱이 하는 일과 지켜보는 장비. ageMs는 지금 이 순간의 값이다. */
    fun observed(jobs: List<Job>, nodes: List<Node>) {
        if (jobs == this.jobs && nodes == this.nodes) return
        this.jobs = jobs; this.nodes = nodes; observedAt = machine.now()
        sessions.forEach { it.info() }
    }

    /** 부하와 사용량을 보고 있는 태블릿이 있는가. 없으면 사용량을 읽지 않는다. */
    val measuring get() = sessions.any { it.measuring }
    /** 새로 읽은 에이전트의 사용량. 시각은 지금 이 순간의 값이다. 이 컴퓨터에서 읽을 수 없으면 빈 목록 */
    fun usage(agents: List<Agent>) {
        if (agents.isEmpty() && this.agents?.isEmpty() == true) return
        this.agents = agents; agentsAt = machine.now(); usageRevision++
        sessions.forEach { if (it.ready) it.send(FromHost.Info(agents = agents)) }
    }

    /** 떨어져서 조종하는 앱의 모습이 달라졌다. */
    fun live(m: FromHost.Live) {
        if (lives[m.pack].let { it == null || it == m }) return
        lives[m.pack] = m
        sessions.forEach { if (it.ready) it.send(m) }
    }

    /** action은 지금 실행하려는 동작 */
    private fun read(replugged: Set<String> = emptySet(), action: String? = null) {
        usb.seen(machine.devices(), machine.now(), replugged)
        screen = machine.screen()
        look(machine.front())
        input = machine.input(exact = action != null && keymap.typing(action, focus.app?.pack, focus.link == "on"))
        // 소리와 상관없는 명령은 소리를 읽느라 늦어지지 않는다.
        if (action == null || action.startsWith("host.")) hear()
        env()
    }
    /** 공유 스피커는 허브보다 늦게 나타난다. 기다리는 동안과 끝내 오지 않은 것을 구별해 알린다. */
    private fun hear() {
        val now = machine.now()
        val h = machine.audio(); val id = usb.speakerId
        val there = id != null && id in h.nodes
        missingAt = if (!usb.speakerDue || there) null else missingAt ?: now
        val speaker = if (there) "here" else missingAt?.let { if (now - it < Limits.SPEAKER) "pending" else "absent" } ?: "none"
        audio = h.report.copy(output = h.report.output?.copy(shared = id != null && h.node == id), speaker = speaker)
    }
    private fun env() { for (l in leases.values) l.update(HostEnv(paused, screen, usb.usb.cal, usb.boundary?.basis ?: "hub", usb.usb.hub, usb.usb.keyboard, usb.usb.gen)) }

    private fun look(f: Front?) {
        val app = f?.let { Focus.App(it.ref, it.name, it.pack, saved.apps[it.ref] ?: "available") }
        val link = f?.link ?: "none"
        val sheet = sheet(app, link == "on")
        val epoch = focus.epoch + if (f?.window != ahead) 1 else 0
        val first = if (f == null) 0 else known.remove(f.root) ?: epoch
        if (f != null) { known[f.root] = first; if (known.size > Limits.WINDOWS) known -= known.keys.first() }
        focus = Focus(
            epoch, window = first, app, link, f?.mode,
            modeEpoch = focus.modeEpoch + if (link != focus.link || f?.mode != focus.mode) 1 else 0, map = sheet.rev,
        )
        ahead = f?.window
    }
    /** 앱 하나의 동작표. 내용이 달라질 때만 새 번호를 준다. */
    private fun sheet(app: Focus.App?, linked: Boolean): Sheet {
        val own = app?.takeIf(Packs::apart)
        val old = sheets[own?.ref]
        val items = keymap.items(own, linked && own?.state == "active")
        return if (old != null && old.items == items) old else Sheet(own, linked, ++revs, items).also { sheets[own?.ref] = it }
    }
    /** 단축키나 앱의 등록 상태가 바뀌었다. 태블릿이 이미 받은 표까지 다시 계산한다. */
    private fun keysChanged() {
        // 표는 처음 만든 순서대로 다시 센다. 번호와 보내는 순서가 구현마다 같아야 한다.
        for (s in sheets.values.toList()) {
            val app = s.app?.let { it.copy(state = saved.apps[it.ref] ?: "available") }
            if (app == null || Packs.apart(app)) sheet(app, s.linked) else sheets -= app.ref
        }
        look(machine.front()); publish()
    }

    private fun list(): Boolean {
        val seen = machine.apps()
        // 운영체제에 딸린 앱은 사용자가 고르지 않아도 전용 배열을 쓴다. 처음 본 때 적어 두고 그 뒤로는 사용자가 정한 대로 둔다.
        val given = seen.filter { it.ref !in saved.apps && Packs.initial(it.pack) == "active" }
        if (given.isNotEmpty()) { store(saved.copy(apps = saved.apps + given.map { it.ref to "active" }, names = saved.names + given.map { it.ref to it.name })); keysChanged() }
        val next = seen.map { App(it.ref, it.name, it.pack, it.icon, saved.apps[it.ref] ?: "available", it.running, it.link) }
        if (next == apps) return false
        spotifyRef = next.firstOrNull { it.pack == "spotify" && it.running }?.ref
            ?: next.firstOrNull { it.pack == "spotify" }?.ref ?: "windows:spotify"
        apps = next; appsRev++
        return true
    }

    private fun publish() = sessions.toList().forEach { it.publish() }

    // ── 연결 ──

    /** 새 연결. 돌려준 [Session]으로 받은 글자와 끊김을 알린다. */
    fun connect(socket: Socket): Session {
        val s = Session(socket)
        // 인사를 마치지 않은 연결이 쌓이면 오래된 것부터 끊는다. 사용자가 숫자를 견주고 있는 연결은 밀려나지 않는다.
        sessions.filter { !it.settled }.let { w -> if (w.size >= Limits.STRANGERS) w.first().end() }
        sessions += s
        s.send(FromHost.Challenge(VERSION, card.id, s.nonce))
        return s
    }
    internal val tabletLook get() = control()?.look
    private fun control() = sessions.firstOrNull { it.tablet?.role == "control" }

    inner class Session(private val socket: Socket) {
        internal val nonce = machine.random()
        var tablet: PairedTablet? = null; internal set
        internal val ready get() = tablet != null
        /** 인사를 마쳤거나 사용자가 숫자를 견주고 있다. */
        internal val settled get() = ready || window?.session === this
        private val openedAt = machine.now()
        private var heardAt = openedAt
        private var saidAt = openedAt
        private var seq = 0L
        private var sent: FromHost.Context? = null
        private val maps = HashMap<String?, Int>()
        /** 실행한 명령과 그 결과. 결과가 null이면 앱의 답을 기다리는 중 */
        private val done = LinkedHashMap<Int, Pair<ToHost.Action, FromHost.ActionResult?>>()
        private var want = ToHost.Want(metrics = false, activity = false)
        private var metricsAt = 0L
        private var activityAt = Long.MIN_VALUE / 2
        /** 장면의 모습을 찍는 중이다. 한 번에 한 장만 찍는다. */
        private var shooting = false
        private val open get() = this in sessions
        private val lease get() = leases.getValue(tablet!!.id)

        internal val wakeAt: Long get() = if (!settled) openedAt + Limits.HELLO else minOf(heardAt + Limits.SILENT, saidAt + Limits.BEAT, if (want.metrics) metricsAt + METRICS else Long.MAX_VALUE)

        internal fun send(m: FromHost) { if (open) { saidAt = machine.now(); socket.send(HostWire.write(m)) } }
        internal fun end() { if (sessions.remove(this)) { gone(); socket.close() } }
        internal fun bye(code: String) { send(FromHost.Bye(code)); end() }
        private fun reject(code: String) { send(FromHost.Reject(code)); end() }

        fun closed() { if (sessions.remove(this)) gone(); settle() }
        private fun gone() {
            // 끊긴 연결의 자격, 기록, 비교는 그 자리에서 끝난다.
            tablet?.let { t ->
                leases[t.id]?.close()
                if (saved.tablets.any { it.id == t.id }) {
                    store(saved.copy(tablets = saved.tablets.map { if (it.id == t.id) it.copy(seen = machine.wall()) else it }))
                    // 같은 태블릿이 새 연결로 바꿔 탔으면 끊긴 것이 아니다.
                    if (sessions.none { it.tablet?.id == t.id }) note("link", "down", name = t.name)
                }
            }
            if (recording?.session === this) recording = null
            if (window?.session === this) window = window?.copy(session = null, tablet = null, nonce = null, theirs = null, yes = false, accepted = false)
        }

        internal fun tick(now: Long) {
            when {
                !settled -> if (now >= openedAt + Limits.HELLO) end()
                now - heardAt >= Limits.SILENT -> end()
                else -> {
                    if (want.metrics && now >= metricsAt + METRICS) { metricsAt = now; send(FromHost.Info(metrics = machine.metrics())) }
                    if (now - saidAt >= Limits.BEAT) send(FromHost.Beat)
                }
            }
        }

        fun text(text: String) {
            if (!open) return
            heardAt = machine.now()
            val m = try { HostWire.read(text, if (ready) Limits.MESSAGE_BYTES else Limits.HELLO_BYTES) } catch (_: deck.core.BadMessage) { end(); settle(); return } ?: return
            if (ready) known(m) else stranger(m)
            settle()
        }

        // 아직 누구인지 모른다.
        private fun stranger(m: ToHost) {
            when (m) {
                is ToHost.Hello -> {
                    val t = saved.tablets.firstOrNull { it.id == m.tablet }
                    if (m.v.firstOrNull() != VERSION[0]) return reject(if ((m.v.firstOrNull() ?: 0) > VERSION[0]) "update_host" else "update_tablet")
                    if (t == null || !HostWire.verify(t.key, m.proof, "deck.1 hello", card.id, t.id, nonce, spki)) { note("security", "stranger", within = QUIET); return reject("unpaired") }
                    welcome(t.copy(name = clean(m.name)))
                }
                is ToHost.Pair -> pair(m)
                is ToHost.PairNonce -> window?.takeIf { it.session === this && it.theirs == null && Proof.plain(m.nonce) }?.let { w ->
                    window = w.copy(theirs = m.nonce)
                    send(FromHost.PairReveal(w.nonce!!))
                }
                is ToHost.PairAccept -> window?.takeIf { it.session === this && it.theirs != null }?.let { w -> window = w.copy(accepted = true); compared() }
                else -> Unit
            }
        }

        private fun pair(m: ToHost.Pair) {
            if (m.v.firstOrNull() != VERSION[0]) return reject(if ((m.v.firstOrNull() ?: 0) > VERSION[0]) "update_host" else "update_tablet")
            val w = window ?: return reject("pair_expired")
            if (!Proof.plain(m.tablet) || !HostWire.verify(m.key, m.proof, "deck.1 pair", card.id, m.tablet, nonce, spki, m.token ?: "")) return reject("pair_denied")
            val t = PairedTablet(m.tablet, clean(m.name), m.key, "")
            if (m.token != null) {
                // 토큰은 짐작할 수 없을 만큼 길다. 틀린 연결만 끊고 창은 그대로 둔다. 닫으면 옆 기기가 등록을 방해할 수 있다.
                if (!HostWire.same(m.token!!, w.token)) return reject("pair_expired")
                register(t); return
            }
            if (w.session != null) return reject("pair_denied")
            val mine = machine.random()
            window = w.copy(session = this, tablet = t, nonce = mine)
            send(FromHost.PairCommit(Proof.commit(spki, Proof.hash(Proof.decode(t.key)), mine)))
        }

        internal fun register(t: PairedTablet) {
            val others = saved.tablets.filter { it.id != t.id }
            store(saved.copy(tablets = others + t.copy(role = if (others.any { it.role == "control" }) "observe" else "control", paired = machine.wall())))
            window = null; outcome = Outcome("done", t.name, null); note("security", "paired", name = t.name)
            // 태블릿은 이 연결을 닫고 새로 인사한다. 등록과 평소 연결이 같은 길을 지난다.
            send(FromHost.Paired); end()
        }

        private fun welcome(t: PairedTablet) {
            tablet = t
            if (sessions.none { it !== this && it.tablet?.id == t.id }) note("link", "up", name = t.name)
            if (t !in saved.tablets) store(saved.copy(tablets = saved.tablets.map { if (it.id == t.id) it.copy(name = t.name) else it }))
            sessions.filter { it !== this && it.tablet?.id == t.id }.forEach { it.bye("replaced") }
            val lease = leases.getOrPut(t.id) { HostLease(machine::random, { CONFIRM_KEY }) { m -> sessions.firstOrNull { it.tablet?.id == t.id }?.send(m) } }
            read()
            send(FromHost.Welcome(machine.random(), t.role, lease.highest, card, machine.addresses(), machine.features()))
            lives.values.forEach(::send)
            publish(full = true)
            apps(); info()
            currentAgents()?.let { send(FromHost.Info(agents = it)) }
        }

        // ── 상태 알리기 ──

        /** 달라진 구획만 보낸다. 단축키 표는 그 번호를 쓰는 상태보다 먼저 간다. */
        internal fun publish(full: Boolean = false, probe: String? = null) {
            if (!ready) return
            for ((ref, s) in sheets) if (maps[ref] != s.rev && (ref == null || ref in maps || s.rev == focus.map)) { maps[ref] = s.rev; send(FromHost.ActionMap(ref, s.rev, s.items)) }
            val old = sent.takeIf { !full }
            fun <T> diff(now: T, was: T?): T? = now.takeIf { old == null || it != was }
            val c = FromHost.Context(
                0, full, probe,
                usb = usb.usb.takeIf { probe != null || old == null || it != old.usb }, screen = screen.takeIf { probe != null || old == null || it != old.screen },
                paused = diff(paused, old?.paused), focus = diff(focus, old?.focus), input = diff(input, old?.input), audio = diff(audio, old?.audio),
            )
            if (!full && probe == null && c == FromHost.Context(0, false)) return
            sent = FromHost.Context(0, true, null, usb.usb, screen, paused, focus, input, audio)
            send(c.copy(seq = ++seq))
        }
        internal fun apps() {
            if (!ready) return
            val parts = apps.chunked(APPS).ifEmpty { listOf(emptyList()) }
            parts.forEachIndexed { i, items -> send(FromHost.Apps(appsRev, i + 1, parts.size, items)) }
        }
        internal fun info() {
            if (!ready) return
            val more = machine.now() - observedAt                               // 나이는 보내는 순간의 값이다.
            send(FromHost.Info(jobs = jobs.map { it.copy(ageMs = it.ageMs + more) }, nodes = nodes.map { it.copy(ageMs = it.ageMs?.plus(more)) }))
        }
        internal val look get() = want.takeIf { it.dark != null && it.skin in deck.core.Presentation.skins }
        internal val watching get() = ready && want.activity
        internal val measuring get() = ready && want.metrics
        internal fun activity(now: Long) { if (watching && now - activityAt >= 1000) { activityAt = now; send(FromHost.Activity) } }

        // ── 태블릿의 요청 ──

        private fun known(m: ToHost) {
            val now = machine.now()
            val mine = tablet!!.role == "control"
            when (m) {
                is ToHost.Resync -> { maps.replaceAll { _, _ -> 0 }; publish(full = true) }
                is ToHost.Probe -> { read(); sessions.toList().forEach { if (it !== this) it.publish() }; publish(probe = m.id) }
                is ToHost.Want -> { if (m.metrics && !want.metrics) metricsAt = now - METRICS; want = if (mine) m else ToHost.Want(m.metrics, m.activity) }
                is ToHost.IconGet -> send(FromHost.Icon(m.ref, machine.icon(m.ref)))
                is ToHost.ShotGet -> shoot(m)
                is ToHost.LeaseRequest -> if (!mine) send(FromHost.LeaseRefused(m.epoch, "observe_only")) else { read(); publish(); lease.request(m.epoch, m.basis, now) }
                is ToHost.LeaseAnswer -> lease.answer(m.epoch, m.nonce, now)
                is ToHost.LeaseRelease -> lease.release(m.epoch)
                is ToHost.Action -> act(m, now)
                // 아래는 제어 태블릿만 할 수 있다.
                is ToHost.AppSet -> if (mine) setApp(m.ref, m.state)
                is ToHost.Record -> if (mine) record(this, m, now)
                is ToHost.RecordCancel -> if (recording?.let { it.session === this && it.req == m.req } == true) recording = null
                is ToHost.ShortcutPropose -> if (mine) propose(m.items)
                is ToHost.CalBegin -> if (mine && Proof.plain(m.run)) { read(); usb.begin(m.run, now); publish() }
                is ToHost.CalMark -> if (mine) { read(); usb.mark(m.run, m.leg, now); publish() }
                is ToHost.CalEnd -> if (mine) { usb.end(m.run, m.accept, m.basis); env(); publish() }
                else -> Unit
            }
        }

        private fun shoot(m: ToHost.ShotGet) {
            if (shooting || lives[m.pack]?.takeIf { it.link == "on" }?.list?.any { it.ref == m.ref } != true) { send(FromHost.Shot(m.pack, m.ref, null)); return }
            shooting = true
            machine.shot(m.pack, m.ref) { jpg -> if (shooting) { shooting = false; send(FromHost.Shot(m.pack, m.ref, jpg?.takeIf { it.length <= LiveLimits.SHOT })) } }
        }

        private fun act(a: ToHost.Action, now: Long) {
            done[a.id]?.let { (before, result) -> if (before != a) send(FromHost.ActionResult(a.id, "cancelled", "duplicate_mismatch")) else if (result != null) send(result); return }
            read(action = a.action); publish()
            while (accepted.isNotEmpty() && now - accepted.first() >= 1000) accepted.removeFirst()
            val verdict = gate.judge(a, if (tablet!!.role == "control") lease.check(a.epoch, a.nonce, now) else "observe_only", Now(focus, input, machine.held(), saved.apps, audio, accepted.size, lives, spotifyRef))
            done[a.id] = a to null
            if (done.size > Limits.RESULTS) done.remove(done.keys.first())
            val app = when {
                a.action == "host.focus" || a.action == "host.open" -> apps.firstOrNull { it.ref == a.args?.ref }?.name
                a.action.startsWith("host.") -> null
                else -> Packs.owner(a.action)?.name?.ko ?: focus.app?.name
            }
            val text = named(a)
            var waiting = true
            fun finish(r: Done) {
                if (!waiting) return
                waiting = false
                val m = FromHost.ActionResult(a.id, r.state, r.code, r.key)
                if (a.id in done) done[a.id] = a to m
                note("command", a.action, text = text, result = r.state, code = r.code, app = app, key = r.key, within = QUIET); send(m)
            }
            when (verdict) {
                is Verdict.No -> finish(Done("cancelled", verdict.code, verdict.key))
                is Verdict.Run -> { accepted.addLast(now); machine.execute(verdict, a, ::finish) }
            }
        }
    }

    // ── 등록 ──

    /** 등록 창. session은 숫자를 비교하고 있는 연결 하나 */
    internal data class Pairing(
        val token: String, val until: Long,
        val session: Host.Session? = null, val tablet: PairedTablet? = null, val nonce: String? = null, val theirs: String? = null,
        /** 컴퓨터에서 같다고 했다 / 태블릿에서 같다고 했다 */
        val yes: Boolean = false, val accepted: Boolean = false,
    )
    /** 끝난 등록의 결과. 창에서 닫을 때까지 보여 준다. */
    internal data class Outcome(val step: String, val tablet: String?, val code: String?)
    internal var window: Pairing? = null; private set
    internal var outcome: Outcome? = null; private set
    val pairing get() = window != null

    /** 등록 창을 연다. 돌려주는 글자열을 QR로 보여 준다. */
    fun openPairing(): String {
        window?.session?.end()
        outcome = null
        val w = Pairing(machine.random(), machine.now() + Limits.PAIR)
        window = w; settle()
        return link(w)
    }
    internal fun link(w: Pairing): String {
        fun q(s: String) = java.net.URLEncoder.encode(s, "UTF-8").replace("+", "%20").replace("*", "%2A").replace("%7E", "~")
        return "deck://pair?v=1&h=${card.id}&n=${q(card.name)}&o=${card.os}&a=${machine.addresses().take(4).joinToString(",")}&k=$spki&t=${w.token}"
    }
    /** 사용자가 등록 창이나 그 결과를 닫았다. */
    fun closePairing() { shut(null); settle() }
    private fun shut(code: String?) {
        val w = window
        window = null; outcome = if (w != null && code != null) Outcome("failed", w.tablet?.name, code) else null
        if (outcome != null) note("security", "pair", code = code)
        w?.session?.let { it.send(FromHost.Reject(code ?: "pair_expired")); it.end() }
    }
    /** 사용자가 이 컴퓨터에서 숫자가 같다고(다르다고) 했다. */
    fun match(same: Boolean) {
        val w = window?.takeIf { it.theirs != null } ?: return
        if (same) { window = w.copy(yes = true); compared() } else shut("pair_denied")
        settle()
    }
    private fun compared() { window?.let { w -> if (w.yes && w.accepted) w.session!!.register(w.tablet!!) } }

    fun role(id: String, role: String) {
        val t = saved.tablets.firstOrNull { it.id == id } ?: return
        if (role != t.role) note("security", role, name = t.name)
        store(saved.copy(tablets = saved.tablets.map { t -> if (t.id == id) t.copy(role = role) else if (role == "control") t.copy(role = "observe") else t }))
        // 역할은 인사할 때 정해진다. 바뀐 태블릿은 다시 붙게 한다.
        sessions.filter { s -> s.tablet?.let { t -> saved.tablets.any { it.id == t.id && it.role != t.role } } == true }.forEach { it.bye("replaced") }
        settle()
    }
    fun remove(id: String) {
        val t = saved.tablets.firstOrNull { it.id == id } ?: return
        store(saved.copy(tablets = saved.tablets.filter { it.id != id })); note("security", "removed", name = t.name)
        sessions.filter { it.tablet?.id == id }.forEach { it.bye("unpaired") }
        leases -= id
        settle()
    }

    // ── 직접 고르기, 멈춤, 활동 ──

    fun pause(on: Boolean) { if (on != paused) { paused = on; note("control", if (on) "pause" else "resume"); env(); publish() }; settle() }
    fun confirm(yes: Boolean) { read(); decide(yes); publish(); settle() }
    /**
     * 확인하는 키를 혼자 눌렀다 뗐다. place는 그 키보드가 달린 USB 장치([UsbNode.id])이고 모르면 null이다.
     * 공유 키보드가 이 컴퓨터에 와 있으면 그것으로 누른 것만 승인이다. 키보드가 정말 여기 있다는 증거가 되어야 하기 때문이다.
     */
    fun tapped(place: String?) { read(); if (usb.keyboards.isEmpty() || place in usb.keyboards) decide(true); publish(); settle() }
    private fun decide(yes: Boolean) { leases.values.firstOrNull { it.confirming }?.confirm(yes, machine.now()) }
    /** 사용자가 이 컴퓨터의 키보드나 마우스를 직접 썼다. 태블릿이 보낸 입력은 세지 않는다. */
    fun activity() { val now = machine.now(); sessions.forEach { it.activity(now) } }
    /** 실제 입력이 있었는지 알고 싶어 하는 태블릿이 있는가. 아니면 입력 장치를 보지 않는다. */
    val watching get() = sessions.any { it.watching }

    // ── 앱과 단축키 ──

    /** 앱에서 읽은 사용자의 키 설정(동작 → 단축키). 지웠으면 null */
    fun keys(changed: Map<String, String?>) {
        if (keymap.changed == changed) return
        keymap.changed.clear(); keymap.changed += changed
        keysChanged()
    }
    /** 다른 프로그램이 먼저 가져가는 조합 */
    fun take(chords: Set<String>) { if (keymap.taken != chords) { keymap.taken.clear(); keymap.taken += chords; keysChanged() } }
    /** 이 컴퓨터가 아직 허용하지 않아 할 수 없는 일. 눌러 보기 전에 까닭과 함께 잠가 둔다. */
    fun bar(deeds: Set<String>) { if (keymap.barred != deeds) { keymap.barred.clear(); keymap.barred += deeds; keysChanged() } }

    fun setApp(ref: String, state: String) {
        if (state !in STATES || state != "available" && apps.none { it.ref == ref } && ref !in saved.apps) return
        // 지우기로 한 앱은 기록한 단축키까지 지운다.
        val name = apps.firstOrNull { it.ref == ref }?.name ?: saved.names[ref]
        store(if (state == "available") saved.copy(apps = saved.apps - ref, names = saved.names - ref, user = saved.user.filterValues { it.ref != ref }, proposals = saved.proposals.filterValues { it.ref != ref }) else saved.copy(apps = saved.apps + (ref to state), names = if (name == null) saved.names else saved.names + (ref to name)))
        keymap.user.clear(); keymap.user += saved.user
        keysChanged(); appsChanged()
    }

    internal class Recording(val session: Session, val req: Int, val ref: String?, val label: String, val until: Long) {
        /** 사용자가 누른 조합과 받을 수 없는 이유 */
        var chord: Chord? = null
        var code: String? = null
    }
    internal var recording: Recording? = null; private set

    /** 단축키를 더 저장할 수 있는 수. 승인을 기다리는 것의 자리도 남겨 둔다. */
    private val room get() = maxOf(0, Limits.SHORTCUTS - saved.user.size - saved.proposals.size)
    private fun record(s: Session, m: ToHost.Record, now: Long) {
        val no = if (m.ref != null && m.ref !in saved.apps) "not_approved" else if (room == 0) "rec_full" else null
        if (no != null) { s.send(FromHost.RecordState(m.req, "failed", null, null, no)); return }
        recording = Recording(s, m.req, m.ref, clean(m.label), now + Limits.RECORD)
        s.send(FromHost.RecordState(m.req, "waiting", null, null, null))
    }
    /** 기록 창이 떠 있는 동안 사용자가 이 컴퓨터의 키보드로 누른 조합. 받을 만한 조합을 보인 뒤에는 Enter가 승인, Esc가 취소다. */
    fun captured(chord: String) {
        val r = recording ?: return
        if (r.chord != null && r.code == null && chord == "Enter") { val _ = recorded(r.chord!!.text); return }
        if (r.chord != null && r.code == null && chord == "Esc") { recordDenied(); return }
        r.chord = Chord.parse(chord, keymap.os)
        r.code = refusal(r.chord, chord)
        settle()
    }
    fun retry() { recording?.let { it.chord = null; it.code = null }; settle() }
    /** 읽을 수 없는 조합은 수정 키만 눌렀거나, Win처럼 앱이 쓰지 않는 수정 키를 함께 누른 것이다. */
    private fun refusal(c: Chord?, chord: String) = if (c == null && chord.substringAfterLast('+').let { it == "Win" || it in keymap.os.modifiers }) "rec_modifier_only" else if (c == null || c.blocked) "rec_os_combo" else null
    /** 사용자가 받아들인 조합을 저장한다. 쓸 수 없는 조합이면 이유를 돌려주고 계속 기다린다. */
    fun recorded(chord: String): String? {
        val r = recording ?: return "rec_timeout"
        val c = Chord.parse(chord, keymap.os)
        refusal(c, chord)?.let { return it }
        val id = "user.${machine.random().take(10)}"
        store(saved.copy(user = saved.user + (id to UserKey(r.ref, c!!.text, r.label)))); keymap.user += saved.user
        recording = null; note("security", "recorded", name = r.label)
        keysChanged()                                              // 새 단축키가 담긴 표가 먼저 간다.
        r.session.send(FromHost.RecordState(r.req, "saved", c.text, id, null))
        settle()
        return null
    }
    fun recordDenied() { recording?.let { r -> recording = null; r.session.send(FromHost.RecordState(r.req, "denied", null, null, "rec_denied")) }; settle() }

    val proposals: Map<String, UserKey> get() = saved.proposals
    private fun propose(items: List<ToHost.ShortcutPropose.Item>) {
        val good = items.filter { i -> i.action.startsWith("user.") && Proof.plain(i.action.drop(5)) && i.action !in saved.user && Chord.parse(i.chord, keymap.os)?.blocked == false && (i.ref == null || i.ref in saved.apps || apps.any { it.ref == i.ref }) }
        store(saved.copy(proposals = (saved.proposals + good.associate { it.action to UserKey(it.ref, it.chord, clean(it.label)) }).entries.toList().takeLast(minOf(PROPOSALS, room + saved.proposals.size)).associate { it.toPair() }))
    }
    fun approve(id: String, allow: Boolean) {
        val k = saved.proposals[id] ?: return
        store(saved.copy(proposals = saved.proposals - id, user = if (allow) saved.user + (id to k) else saved.user)); keymap.user += saved.user
        note("security", if (allow) "approved" else "denied", name = k.label)
        if (allow) keysChanged()
        settle()
    }
    /** 사용자가 이 컴퓨터의 창에서 단축키를 지웠다. 태블릿의 단추는 남지만 더는 눌리지 않는다. */
    fun forget(id: String) {
        val k = saved.user[id] ?: return
        store(saved.copy(user = saved.user - id)); keymap.user -= id
        note("security", "forgotten", name = k.label); keysChanged(); settle()
    }

    // ── 시간 ──

    val wakeAt: Long? get() = (sequenceOf(window?.until, recording?.until, usb.wakeAt, missingAt?.takeIf { audio?.speaker == "pending" }?.plus(Limits.SPEAKER)) + leases.values.asSequence().map { it.wakeAt } + sessions.asSequence().map { it.wakeAt }).filterNotNull().minOrNull()
    fun tick() {
        val now = machine.now()
        usb.tick(now)
        for (l in leases.values) l.tick(now)
        sessions.toList().forEach { it.tick(now) }
        window?.let { if (now >= it.until) shut("pair_expired") }
        if (audio?.speaker == "pending" && missingAt.let { it != null && now >= it + Limits.SPEAKER }) { hear(); publish() }
        recording?.let { if (now >= it.until) { recording = null; it.session.send(FromHost.RecordState(it.req, "failed", null, null, "rec_timeout")) } }
        settle()
    }

    fun shutdown(code: String) { sessions.toList().forEach { it.bye(code) }; settle() }

    private var asked: Ask? = null
    private var holder: String? = null
    /** 한 번의 부름이 끝날 때마다. 제어가 시작되거나 끝난 것을 적고, 지금 물어야 할 것 하나만 띄운다. */
    private fun settle() {
        val held = leases.entries.firstOrNull { it.value.holding != null }?.key
        if (held != holder) {
            holder?.let { note("control", "end", name = named(it), code = leases[it]?.ended) }
            held?.let { note("control", "begin", name = named(it)) }
            holder = held
        }
        val w = window
        val confirming = leases.entries.firstOrNull { it.value.confirming }
        val next = if (w?.theirs != null) Ask.Compare(w.tablet!!.name, code(w)) else confirming?.let { Ask.Confirm(named(it.key) ?: "", CONFIRM_KEY) } ?: recording?.let { r -> Ask.Record(apps.firstOrNull { it.ref == r.ref }?.name, r.label) }
        if (next != asked) { asked = next; machine.ask(next) }
    }
    internal fun code(w: Pairing) = Proof.code(spki, Proof.hash(Proof.decode(w.tablet!!.key)), w.theirs!!, w.nonce!!)
    internal fun named(tablet: String) = saved.tablets.firstOrNull { it.id == tablet }?.name

    /** 제어를 맡은 태블릿 */
    internal val controller get() = saved.tablets.firstOrNull { it.role == "control" }
    internal fun up(tablet: String) = sessions.any { it.tablet?.id == tablet }
    internal fun lease(tablet: String) = leases[tablet]

    // ── 기록 ──

    /** 기록 화면의 한 줄. 새것이 앞에 온다. 창 제목과 입력 내용은 담지 않는다. */
    data class Entry(val id: Int, val what: String, val at: Long, val kind: String, val text: Text, val result: String?, val code: String?, val app: String?, val key: String? = null)
    val entries = ArrayDeque<Entry>()
    private var noted = 0
    /** within(ms) 안에 같은 일이 잇달아 일어나면 줄을 늘리지 않고 마지막 줄을 고친다. */
    private fun note(kind: String, what: String, name: String? = null, text: Text = Texts.log(what, name), result: String? = null, code: String? = null, app: String? = null, key: String? = null, within: Long = 0) {
        val at = machine.wall(); val last = entries.firstOrNull()
        if (last != null && last.kind == kind && last.what == what && at - last.at < within) { entries[0] = last.copy(at = at, text = text, result = result, code = code, app = app, key = key); return }
        entries.addFirst(Entry(++noted, what, at, kind, text, result, code, app, key))
        if (entries.size > ENTRIES) entries.removeLast()
    }
    /** 기록에 적을 이름. 끄라고 한 동작은 끄는 이름으로, 고른 장면은 장면의 이름으로 적는다. */
    private fun named(a: ToHost.Action): Text {
        saved.user[a.action]?.let { return Text(it.label) }
        val known = Packs.action(a.action)?.takeIf { ':' !in a.action } ?: return Texts.action(a.action)
        if (known.list) lives[a.action.substringBefore('.')]?.list?.firstOrNull { it.ref == a.args?.ref }?.let { return Text(it.name) }
        return known.lit?.label?.takeIf { a.args?.on == false } ?: known.label
    }

    private fun clean(name: String) = tidy(name, 24).ifEmpty { "-" }

    companion object {
        /** 직접 고르기를 확인하는 키. 혼자 누르면 앞에 있는 앱에서 아무 일도 일어나지 않는 키여야 한다. */
        const val CONFIRM_KEY = "Shift"
        private val STATES = setOf("active", "excluded", "blocked", "available")
        private const val METRICS = 1000L
        private const val QUIET = 2000L
        private const val ENTRIES = 50
        private const val APPS = 120
        private const val PROPOSALS = 100
    }
}
