package deck.core

import kotlinx.serialization.KSerializer
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.nullable
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull
import java.util.EnumSet
import java.util.concurrent.ConcurrentHashMap

/** 엔진이 기기에 부탁하는 일. 모두 엔진의 스레드에서 부른다. */
interface Device {
    val meta: Meta
    /** 절전 시간까지 흐르는 단조 시계(ms) */
    fun now(): Long
    /** 표시용 벽시계(epoch ms) */
    fun wall(): Long
    fun random(): String
    fun show(message: String)
    /** 지금 적용할 설정. 진동, 조작음, 화면 밝기는 기기가 이 값에 따라 스스로 맡는다. */
    fun prefs(prefs: Prefs)
    /** 연결된 컴퓨터가 하나라도 있으면 앱이 앞에 있는 동안 화면을 켜 둔다. */
    fun linked(on: Boolean)
    fun scan(on: Boolean)
    fun search(on: Boolean)
    /** 저장할 곳을 사용자가 고르게 한다. 고르면 [Engine.export]의 글을 거기에 쓰고 [Engine.exported]로 알린다. */
    fun exportFile(name: String)
    fun importFile()
}

/**
 * 태블릿의 두뇌. 화면의 의도, 컴퓨터의 메시지, 시간을 받아 화면 상태를 만든다.
 *
 * 스레드 하나에서만 부른다. 부를 때마다 [wakeAt]이 바뀔 수 있으므로 부르는 쪽은 그 시각에 [tick]을 예약한다.
 * 모든 사건은 [enter]를 지난다. 사건 하나를 끝까지 처리한 뒤 바뀐 구획만 한 번 보낸다.
 */
class Engine(private val me: Identity, private val dialer: Dialer, private val store: Store, private val device: Device) {

    /** 등록한 컴퓨터 한 대 */
    private inner class Host(var record: HostRecord) : Peer.Events {
        var pendingApp: Pair<App, String>? = null
        val id get() = record.id
        val state = HostState(record.id, Os.of(record.os)).also { it.name = record.name }
        val peer = Peer(me, { device.meta.device }, device.meta.version, sockets, this)
        val load = Load()
        /** 앱 → 그림 이름. 컴퓨터가 그림이 없다고 했으면 null */
        private val icons = HashMap<String, String?>()
        private val iconsAsked = HashSet<String>()
        private val visibleIcons = ArrayDeque<String>()
        private val otherIcons = ArrayDeque<String>()
        val shots = Shots()
        var nodes: List<Node> = emptyList(); private set
        var nodesAt = 0L; private set
        /** 이 컴퓨터가 마지막으로 알려 준 에이전트의 사용량. 끊겨도 남아 나이만 든다. */
        private var agents: List<Agent> = emptyList()
        private var agentsAt = 0L
        var refusal: String? = null
        var want: ToHost.Want? = null
        /** 이 컴퓨터가 설정을 바꾸도록 허락한 태블릿인가. 아니면 상태만 본다. */
        var control = false; private set
        var canFocus = false; private set
        /** 이 컴퓨터가 마지막으로 확정해서 알린 장치 상태. 내 교정과 다르면 다시 알려 줄 기회를 준 뒤의 것만 믿는다. */
        /** 화면에 마지막으로 보인 연결 상태 */
        var shownLink = ""
        val link get() = if (peer.isUp) "up" else if (peer.connecting) "connecting" else "down"
        private var seq = 0L
        /** 잠든다고 말하고 떠났다. 다시 이어질 때까지 그렇게 본다. */
        var asleep = false; private set
        private var parts = ArrayList<App>()
        private var part = 0
        private var partsRev: Int? = null

        fun say(m: ToHost) = peer.send(m, device.now())

        override fun up(welcome: FromHost.Welcome, address: String) {
            val now = device.now()
            state.begin(welcome.session)
            seq = 0; asleep = false; refusal = null; want = null; partsRev = null; iconsAsked.clear(); shots.up(now)
            control = welcome.role == "control"
            canFocus = "host.focus" in welcome.features
            learn(listOf(address) + welcome.addresses, record.copy(
                name = if (record.renamed) record.name else tidy(welcome.host.name, NAME).ifEmpty { record.name },
                os = welcome.host.os, form = welcome.host.form, version = tidy(welcome.host.version, NAME),
            ))
            route.linkUp(id, welcome.epoch, now, control)
            mark(Part.HOSTS, Part.ROUTE, Part.DECK, Part.AGENTS, Part.AUDIO, Part.LIBRARY, Part.SETUP)
        }

        override fun down() {
            pendingApp = null
            val now = device.now()
            state.lost(); shots.down(now)
            commands.lost(id)
            route.linkDown(id, now)
            recording?.takeIf { it.host == id && it.live }?.fail(reason("target_unreachable", id))
            mark(Part.HOSTS, Part.ROUTE, Part.DECK, Part.AGENTS, Part.AUDIO, Part.JOBS, Part.EDIT, Part.SETUP, Part.MONITOR)
        }

        override fun refused(code: String) { refusal = code; mark(Part.HOSTS, Part.ROUTE, Part.SETUP) }

        override fun message(m: FromHost) {
            val now = device.now()
            when (m) {
                is FromHost.Context -> context(m, now)
                is FromHost.ActionMap -> { if (!state.put(m)) peer.reset(now) else keepKeys(); mark(Part.DECK, Part.EDIT) }
                is FromHost.LeaseChallenge -> route.challenge(id, m.epoch, m.nonce, now)
                is FromHost.LeaseEnded -> route.ended(id, m.epoch, m.code, now)
                is FromHost.LeaseRefused -> route.refused(id, m.epoch, m.code, now)
                is FromHost.LeaseConfirm, is FromHost.CalReport, is FromHost.Activity -> Unit // 구버전 호스트
                is FromHost.ActionResult -> commands.result(id, m, m.code?.let { c -> reason(c, id).let { r -> if (m.key == null) r else r.copy(params = r.params.orEmpty() + ("key" to Keys.label(m.key, state.os))) } })
                is FromHost.Info -> {
                    // 수치 공유를 끈 PC는 빈 info를 보낸다. 작업·장비·에이전트만 바뀐 알림은 기록을 유지한다.
                    if (m.metrics != null || m.jobs == null && m.nodes == null && m.agents == null) {
                        load.put(m.metrics, now); mark(Part.MONITOR)
                    }
                    m.jobs?.let { jobs.put(id, it, now); mark(Part.JOBS) }
                    m.nodes?.let { nodes = it; nodesAt = now; mark(Part.MONITOR) }
                    m.agents?.let { usage(it, now) }
                }
                is FromHost.Live -> {
                    // 앱이 바빠 답이 늦었을 뿐이면 같은 연결이다. 그때마다 숨은 장면을 새로 찍으면 바쁜 앱을 더 바쁘게 하고 웹캠을 깨운다.
                    state.live(m.pack).let { if (m.link == "on" && it?.link != "on" && it?.code != "app_busy") shots.again() }
                    state.put(m); mark(Part.DECK, Part.EDIT)
                }
                is FromHost.Apps -> apps(m)
                is FromHost.Icon -> icon(m)
                is FromHost.Shot -> shot(m, now)
                is FromHost.RecordState -> recorded(this, m)
                is FromHost.Bye -> asleep = m.code == "asleep"
                else -> Unit
            }
        }

        private fun usage(told: List<Agent>, now: Long) {
            agents = Agents.all.mapNotNull { a -> told.firstOrNull { it.id == a.id }?.sane() }; agentsAt = now
            val ids = agents.map { it.id }; val day = device.wall() / DAY
            // 에이전트가 있다고만 하고 값을 읽지 못했으면 읽은 날로 적지 않는다.
            val known = if (ids.isEmpty()) saved.agents - id else saved.agents + (id to ids)
            val read = if (ids.isEmpty()) saved.read - id else if (agents.any { it.ageMs != null }) saved.read + (id to day) else saved.read
            if (known != saved.agents || read != saved.read) { saved = saved.copy(agents = known, read = read); remember(); mark(Part.DECK, Part.EDIT) }
            mark(Part.AGENTS)
        }
        /** 그 에이전트의 지금 사용량 */
        fun agent(name: String, now: Long): Agent? = agents.firstOrNull { it.id == name }?.after(now - agentsAt)

        private fun context(c: FromHost.Context, now: Long) {
            if (!c.full && c.seq != seq + 1) {
                // 하나라도 빠졌으면 지금 아는 상태는 믿을 수 없다. 전체를 다시 받을 때까지 이 컴퓨터를 처음 본 것처럼 다룬다.
                if (seq >= 0) { seq = -1; state.lost(); say(ToHost.Resync); route.resync(id, now); mark(Part.DECK, Part.AUDIO, Part.SETUP) }
                return
            }
            seq = c.seq
            if (c.full) state.whole()
            c.focus?.let { next ->
                val before = state.focus
                state.focus = next
                if (before?.epoch != next.epoch || before.modeEpoch != next.modeEpoch) refocused(this, now)
                mark(Part.DECK, Part.LIBRARY)
            }
            c.input?.let { state.input = it; mark(Part.DECK) }
            c.audio?.let { state.audio = it; mark(Part.AUDIO) }
            if (c.screen != null && c.screen != "ready" && pin?.host == id) pin = null
            route.context(id, c, now)
        }

        private fun apps(m: FromHost.Apps) {
            // 조각은 1번부터 차례로 온다. 어긋나면 그 목록은 버린다.
            if (m.part == 1) { partsRev = m.rev; part = 0; parts = ArrayList() }
            if (m.rev != partsRev || m.part != part + 1 || m.part > m.parts || m.parts > PARTS) { partsRev = null; return }
            part = m.part; parts += m.items
            if (m.part < m.parts) return
            state.apps = parts.distinctBy { it.ref }; partsRev = null
            Packs.order(saved.programs[id] ?: emptyList(), state.apps, saved.programs.entries.firstOrNull { it.key != id }?.value ?: emptyList())
                .let { if (it != (saved.programs[id] ?: emptyList<Program>())) { saved = saved.copy(programs = saved.programs + (id to it)); remember() } }
            pin?.let { p -> if (p.host == id && state.apps.none { it.ref == p.ref && it.running && it.state == "active" }) pin = null }
            pendingApp?.let { (a, wanted) ->
                if (state.apps.any { it.ref == a.ref && it.state == wanted }) {
                    pendingApp = null
                    val text = when (wanted) {
                        "active" -> word("addedNamed", "app" to a.name)
                        "excluded" -> word("archivedNamed", "app" to a.name)
                        else -> word("blockedNamed", "app" to a.name)
                    }
                    notice(text, word("undo")) {
                        if (state.apps.any { it.ref == a.ref && it.state == wanted }) say(ToHost.AppSet(a.ref, a.state))
                    }
                }
            }
            askIcons(); mark(Part.LIBRARY, Part.DECK, Part.EDIT)
        }

        private fun icon(m: FromHost.Icon) {
            if (!iconsAsked.remove(m.ref)) return
            icons[m.ref] = m.png?.takeIf { it.length <= 45_000 }?.let { picture("icon", it, "png") }
            sendIcons(); mark(Part.LIBRARY, Part.DECK)
        }
        /** 화면이 부를 그림의 주소. 아직 받지 못했으면 null */
        fun iconOf(app: String?): String? = icons[app]
        fun uses(picture: String) = shots.uses(picture) || icons.containsValue(picture)
        /** 이 컴퓨터가 떠난다. 받아 둔 그림을 모두 내놓는다. */
        fun leave() = (icons.values.filterNotNull() + shots.names).forEach(::retire)

        private fun shot(m: FromHost.Shot, now: Long) {
            val scene = Shots.Scene(m.pack, m.ref)
            if (!shots.awaits(scene)) return
            val name = m.jpg?.takeIf { it.length <= LiveLimits.SHOT }?.let { picture("shot", it, "jpg") }
            shots.got(scene, name, now).forEach(::retire)
            if (name != null) mark(Part.DECK)
        }
        fun viewOf(pack: String, ref: String): String? = shots.name(Shots.Scene(pack, ref))
        /** 화면에 보이는 장면의 그림을 한 장 부탁한다. */
        fun shoot(slots: List<Slot>, now: Long) {
            val scenes = slots.mapNotNull { s -> Packs.choice(s.actionId)?.let { Shots.Scene(s.actionId!!.substringBefore('.'), it) } }
            val live = state.live(scenes.firstOrNull()?.pack)?.takeIf { it.link == "on" }
            fun scene(ref: String?) = if (live == null || ref == null) null else Shots.Scene(live.pack, ref)
            shots.next(if (live == null) emptyList() else scenes.filter { s -> live.list.any { it.ref == s.ref } }, scene(live?.now), scene(live?.next), now)?.let { say(ToHost.ShotGet(it.pack, it.ref)) }
        }
        /** 기본 덱에 차례로 놓을 앱. 목록을 아직 받지 못했으면 null */
        val programs: List<String>? get() { if (state.apps.isEmpty()) return null; val here = state.apps.filter { Packs.offered(it, state.apps) }.mapTo(HashSet()) { it.ref }; return saved.programs[id].orEmpty().map { it.ref }.filter { it in here } }
        /**
         * 켜졌거나 등록한 앱, 기본 덱과 가져오려는 배열에 놓이는 앱의 그림부터 넷씩 받는다.
         * 나머지는 그 뒤에 하나씩 받아 두어 보관함을 열면 모든 앱이 제 그림으로 보인다. 자리가 모자라면 받지 않는다.
         */
        fun askIcons() {
            // 목록이 바뀔 때 한 번만 나눈다. 그림 한 장이 올 때마다 모든 앱을 검색하지 않는다.
            val available = state.apps.filter { it.icon }.mapTo(HashSet()) { it.ref }
            iconsAsked.retainAll(available)
            for (ref in icons.keys - available) icons.remove(ref)?.let(::retire)
            visibleIcons.clear(); otherIcons.clear()
            val coming = incoming?.land(shores())?.first.orEmpty().filter { it.host == id }.mapTo(HashSet()) { it.app?.ref }
            for (a in state.apps) {
                if (!a.icon || a.ref in icons || a.ref in iconsAsked) continue
                if (a.state != "available" || a.running || a.ref in coming || Packs.offered(a, state.apps)) visibleIcons += a.ref
                else otherIcons += a.ref
            }
            sendIcons()
        }
        private fun sendIcons() {
            fun ask(ref: String) { iconsAsked += ref; say(ToHost.IconGet(ref)) }
            while (iconsAsked.size < 4 && visibleIcons.isNotEmpty()) ask(visibleIcons.removeFirst())
            if (iconsAsked.isEmpty() && pictures.size < PICTURES / 2) otherIcons.removeFirstOrNull()?.let(::ask)
        }

        /** 배열에 놓은 사용자 단축키의 조합과 이름을 기억한다. 컴퓨터가 꺼져 있어도 내보낼 수 있다. */
        fun keepKeys() {
            val own = "$id|"
            val used = saved.profiles.filterKeys { it.startsWith(own) }.values.flatMapTo(HashSet()) { p -> (p.versions.map { it.cells } + p.cells).flatMap { cells -> cells.values.flatMap { it.user } } }
            val seen = state.maps.values.flatMap { it.items.entries }.filter { it.key in used && it.value.chord != null }.associate { own + it.key to SavedKey(it.value.chord!!, it.value.label ?: "") }
            val next = saved.keys.filterKeys { !it.startsWith(own) || it.removePrefix(own) in used } + seen
            if (next != saved.keys) { saved = saved.copy(keys = next); remember() }
        }

        /** 새로 안 주소를 앞에 둔다. 마지막으로 통한 주소는 언제나 남는다. */
        fun learn(addresses: List<String>, next: HostRecord = record) {
            val all = (addresses.filter(Invite::address) + next.addresses).distinct().take(Peer.ADDRESSES)
            val now = next.copy(addresses = all)
            if (now == record) return
            record = now; state.name = now.name; peer.update(now); remember()
        }
    }

    /** 화면의 구획. lazy는 급하지 않아 조금 모았다가 보낸다. 앱을 바꿀 때 배열이 먼저 뜬다. */
    private enum class Part(val lazy: Boolean = false) { META, PREFS, HOSTS, ROUTE, DECK, RUN, AGENTS, AUDIO, EDIT, INCOMING, SETUP, NOTICE, MONITOR(true), JOBS(true), LIBRARY(true), LOG(true) }

    private class Pin(val host: String, val ref: String, val name: String)
    /** 앞에 있는 앱의 배열 대신 기본 덱을 펼쳐 두었다. 그 앱(ref)이 앞에 있는 동안만이다. */
    private class Opened(val host: String, val ref: String?)
    /**
     * 지금 화면에 놓인 배열이 누구의 무엇인지. 누름과 편집은 언제나 이 값으로 해석한다.
     * situation은 기본 덱이 뜬 까닭이다. 까닭마다 처음 보일 모드가 다르고, 사용자가 고른 모드는 앞의 앱이 바뀔 때까지만 이어진다.
     */
    private class Shown(val host: String, val ref: String, val name: Text, val pack: Pack, val mode: String, val app: Focus.App?, val card: DeckApp, val home: Home?, val tabs: List<ModeTab>, situation: String?) {
        val key = "$host|$ref"
        val memory = if (situation == null) key else "$key|$situation|${app?.ref}"
    }
    /**
     * 하고 있는 연속 동작과 그것이 놓인 칸. 단계는 하나씩 보통 명령으로 나간다. 시작할 때의 연결에서만 하고, 끊기거나 컴퓨터가 바뀌면 끝이다.
     * slot은 누른 순간의 모습이다.
     */
    private inner class Going(val h: Host, val key: String, val place: Place, val ref: Int, val slot: Slot, own: String?, private val steps: List<Step>, val at: Long) : Run.Desk {
        val name = "r${++runs}"
        private val session = h.state.session
        private var line: String? = null
        val run = Run(steps, own, this, at)
        override val state get() = h.state
        override fun now() = device.now()
        override fun held() = if (hosts[h.id] !== h || h.state.session != session || !awake) false else if (route.permit(now())?.host == h.id) true else if (route.phase == Phase.DELAYED && route.expected == h.id) null else false
        override fun lost() = if (!awake) Reason("released") else named(route.reason) ?: reason("route_lost")
        override fun refusal(a: Steps.Act, target: Target) = front(h).refusal(a.action, target)
        override fun reason(code: String, app: String?) = Reason(code, mapOf("host" to h.record.name, "app" to (app ?: h.state.focus?.app?.name ?: "?")))
        override fun send(n: Int, target: Target, again: Boolean, done: (String, Reason?) -> Unit) {
            if (target.action == "host.open") adopt(h, target.args!!.ref!!)
            line = act(target, step(n), now(), entry = line.takeIf { again }, after = done)
        }
        private fun step(n: Int) = slot.steps!![n].label.let { word("stepTitle", "title" to slot.label, "step" to it) }
        override fun ended(told: Boolean) {
            val why = run.reason
            if (!told) commands.refuse(h.id, null, step(run.at), null, why)
            commands.finish(ref, run.end!!.result, why)
            if (why != null && why.code != STOPPED) Reasons.short(why, device.meta.product).let { notice(word("stepFailed", "title" to slot.label, "n" to run.at + 1, "error" to it), null, work = null) }
            mark(Part.RUN, Part.DECK)
        }
        /** 사용자가 멈췄으면 실패한 것이 아니다. */
        fun stop(code: String) { if (run.live) if (code == STOPPED) run.stop(now(), reason(code), "cancelled") else run.stop(now(), reason(code)) }
        /** 화면에 마지막으로 보인 것과 달라졌는가. 컴퓨터의 답을 받는 순간에도 단계가 넘어가므로 그때그때의 앞뒤만 견주면 놓친다. */
        fun moved(): Boolean { val next = listOf(run.at, run.reason, run.until); val turned = next != seen; seen = next; return turned }
        private var seen: List<Any?> = emptyList()
        /** 지금 보이는 배열에 이 키가 있는가. 하는 동안 배열을 되돌리거나 가져와서 그 자리에 다른 키가 왔을 수 있다. */
        fun on(s: Shown) = h.id == s.host && key == s.key && place.mode == s.mode && place.page == page && layout(s).at(place)?.steps == steps
    }
    private inner class Taking(val req: Int, val host: String, val place: Place, val label: String, val until: Long) {
        var state = "opening"; var legend: Legend? = null; var reason: Reason? = null
        val live get() = state == "opening" || state == "waiting"
        fun fail(why: Reason) { state = "failed"; reason = why }
    }

    /** 소켓 사건도 [enter]를 지난다. */
    private val sockets = Dialer { address, pin, events ->
        dialer.dial(address, pin, object : SocketEvents {
            override fun opened(spki: String) = enter { events.opened(spki) }
            override fun text(text: String) = enter { events.text(text) }
            override fun closed() = enter { events.closed() }
        })
    }
    private var saved: Saved
    private val hosts = LinkedHashMap<String, Host>()
    private val route = Route { host, m -> hosts[host]?.say(m) }
    private val commands = Commands({ host, m -> hosts[host]?.say(m) }, device::wall, object : Commands.Events {
        override fun finished(ref: Int, result: String, reason: Reason?) { if (attached) device.show(json.encodeToString(Finished.serializer(), Finished(ref, result, reason))) }
        override fun logged() = mark(Part.LOG)
    })
    private val jobs = Jobs()
    private val onboarding = Onboarding(me, sockets, device, object : Onboarding.Desk {
        override val hosts get() = this@Engine.hosts.keys.toList()
        override fun paired(host: String) = this@Engine.hosts[host].let { it != null && it.refusal != "unpaired" }
        override fun register(record: HostRecord) = this@Engine.register(record)
        override fun changed() = mark(Part.SETUP)
    })

    // 화면에만 있는 상태. 앱을 다시 켜면 처음부터다.
    private var attached = false
    private var awake = true
    private var searching = false
    private var told: Prefs? = null
    private var linked: Boolean? = null
    private var deck = blank()
    private var shown: Shown? = null
    private var asked = false
    private val modes = HashMap<String, String>()
    /** 지금 보이는 기본 덱의 기억. 앞의 앱이 바뀌면 버린다. 같은 까닭으로 뜬 기본 덱은 언제나 같은 모습으로 시작한다. */
    private var stay: String? = null
    /** 연동 중에 앱의 상태(over) 대신 펼친 모드. 그 상태가 바뀌면 접힌다. */
    private class Peek(val over: String, val mode: String)
    private var peek: Peek? = null
    /** 지금 보이는 연동 배열이 따르는 앱의 상태. 연동 중이 아니면 null */
    private var stance: String? = null
    private var page = 0
    private var pageOf = ""
    private var pin: Pin? = null
    private var opened: Opened? = null
    private var focusAt = NEVER
    private var settleAt: Long? = null
    private var draft: Draft? = null
    private var recording: Taking? = null
    private var recordings = 0
    /** 가져오려고 고른 파일. 사용자가 넣겠다고 할 때까지 아무것도 바꾸지 않는다. */
    private var incoming: Transfer? = null
    /** 하고 있는 연속 동작. 한 번에 하나뿐이고, 끝난 뒤에도 잠깐 결과를 보이려고 남는다. */
    private var going: Going? = null
    private var runs = 0
    private var runKey: RunView? = null
    private var libraryHost: String? = null
    private var switching: Intent.AppFocus? = null
    private var focusUntil: Long? = null
    private var notice: Notice? = null
    private var noticeUntil: Long? = null
    private var undo: (() -> Unit)? = null
    private var notices = 0
    private var sliding = false
    private var slideNext: (() -> Unit)? = null
    private var repeating: String? = null
    private var repeatAt = NEVER
    private var repeatOpen = false

    private val dirty = EnumSet.allOf(Part::class.java)
    private var lazyAt: Long? = null
    private val last = HashMap<Part, Any?>()
    private var routeKey: RouteView? = null
    private val pictures = ConcurrentHashMap<String, ByteArray>()
    /** 물러난 그림. 화면이 막 부르던 참일 수 있어 몇 장은 더 둔다. */
    private val retired = ArrayDeque<String>()

    init {
        val loaded = store.load()
        saved = loaded.saved
        for (r in saved.hosts) hosts[r.id] = Host(r)
        if (loaded.recovered) notice(Reason("recovered"))
    }

    val wakeAt: Long? get() = (sequenceOf(route.wakeAt, commands.wakeAt, onboarding.wakeAt, noticeUntil, settleAt, focusUntil, lazyAt, recording?.takeIf { it.live }?.until, watching?.shots?.wakeAt, going?.run?.let { r -> r.end?.let { it.at + LINGER } ?: r.wakeAt }) + hosts.values.asSequence().map { it.peer.wakeAt }).filterNotNull().minOrNull()

    // ── 바깥에서 부르는 것 ──

    private inline fun enter(work: (now: Long) -> Unit) {
        val began = device.now()
        for (h in hosts.values) h.peer.time(began)
        work(began)
        // 처리하는 사이에도 시간은 흐른다. 시작한 때를 지금이라고 하면 방금 받아 적은 것이 앞날의 것이 되어 나이가 음수로 보인다.
        val now = device.now()
        // 단계는 사건 하나를 다 처리한 뒤에 나아간다. 반쯤 바뀐 상태를 보고 보내는 일이 없다.
        going?.let { g ->
            g.run.look(now)
            if (g.moved()) mark(Part.RUN)
            if (going === g && g.run.end.let { it != null && now >= it.at + LINGER }) { going = null; mark(Part.RUN) }
        }
        flush(now)
    }

    /** again이면 앞의 엔진이 예상하지 못한 오류로 멈췄다. 저장하지 않은 편집은 사라졌으므로 사용자에게 알린다. */
    fun start(again: Boolean = false) = enter { now ->
        // 앞의 엔진이 켜 둔 카메라와 찾기를 끈다. 이 엔진은 아직 아무것도 부탁하지 않았다.
        if (again) { device.scan(false); device.search(false); notice(Reason("restarted"), stay = true) }
        configure()
        for (h in hosts.values) h.peer.start(h.record, now)
    }

    fun tick() = enter { now ->
        for (h in hosts.values) h.peer.tick(now)
        route.step(now); commands.tick(now); onboarding.tick(now)
        if (due(noticeUntil, now)) clearNotice()
        if (due(focusUntil, now)) {
            switching?.let { i ->
                val host = hosts[i.hostId]
                val name = host?.state?.apps?.firstOrNull { it.ref == i.ref }?.name
                notice(if (name != null) Reason("run_late", mapOf("app" to name)) else Reason("no_answer"))
                host?.say(ToHost.Resync)
            }
            clearSwitch()
        }
        if (due(settleAt, now)) { settleAt = null; mark(Part.DECK) }
        recording?.let { r -> if (r.live && now >= r.until) { hosts[r.host]?.say(ToHost.RecordCancel(r.req)); r.fail(reason("rec_timeout", r.host)); mark(Part.EDIT, Part.DECK) } }
    }

    /** 네트워크가 끊겼거나, 새로 이어졌거나, 주소가 바뀌었다. 앞의 연결은 살아 있는 것처럼 보여도 더는 닿지 않는다. */
    fun network(online: Boolean) = enter { now ->
        for (h in hosts.values) h.peer.reset(now)
        route.network(online, now)
        if (online) for (h in hosts.values) h.peer.hurry(now)
    }

    /** 화면이 켜졌거나 꺼졌다. 꺼지면 제어권을 내려놓고, 켜지면 상태를 처음부터 다시 확인한다. */
    fun visible(on: Boolean) = enter { now ->
        if (on != awake) {
            awake = on
            // 기기가 잠든 사이에 조용해진 연결부터 가려낸다. 그대로 믿으면 몇 초를 헛되이 기다린다.
            for (h in hosts.values) { if (on) h.peer.tick(now); h.peer.quiet(!on, now) }
            route.visible(on, now)
            mark(Part.DECK)
        }
    }

    fun metaChanged() = enter { mark(Part.META) }

    /** 네트워크에서 찾은 컴퓨터. 등록한 것이면 그 주소로도 걸어 본다. 신원을 확인하고 이어진 뒤에야 주소를 기억한다. */
    fun found(list: List<Invite>) = enter { now ->
        for (i in list) hosts[i.host]?.peer?.found(i.addresses, now)
        onboarding.found(list)
    }

    fun scanned(text: String) = enter { now -> onboarding.scanned(text, now) }
    fun scanClosed(denied: Boolean) = enter { onboarding.scanClosed(denied) }
    /** 지금 내보낼 글 */
    fun export(): String = Transfer.write(saved) { hosts[it]?.record?.os ?: saved.once[it] }
    /** 사용자가 고른 곳에 다 썼는가 */
    fun exported(ok: Boolean) = enter { if (ok) notice(word("exportDone"), null, good = true, work = null) else notice(Reason("export_failed")) }
    /** 사용자가 고른 파일의 글. 고르지 않았으면 null */
    fun imported(text: String?) = enter {
        // 편집하는 동안 가져오면 편집을 저장할 때 가져온 것이 사라진다.
        if (text != null && draft == null) Transfer.read(text)?.let(::arrive) ?: notice(Reason(if (Transfer.newer(text)) "import_newer" else "import_invalid"))
    }

    fun intent(text: String) {
        val i = try { json.decodeFromString(Intent.serializer(), text) } catch (_: IllegalArgumentException) { return }
        enter { now ->
            if (i is Intent.Ready) { attached = true; last.clear(); dirty.addAll(Part.entries) } else handle(i, now)
            // 사용자가 연 화면은 바로 답한다. 키와 음량은 결과와 배열이 급하고 기록은 나중이어도 된다.
            if (i !is Intent.Press && i !is Intent.Volume) lazyAt = now
        }
    }

    /** 뒤에서 쓰던 설정을 쓰지 못했다. */
    fun unsaved() = enter { notice(Reason("storage_failed")) }

    /** 앱과 장면의 그림. 화면이 icon/<이름>, shot/<이름>으로 부른다. 어느 스레드에서나 불러도 된다. */
    fun picture(path: String): ByteArray? = pictures[path]

    // ── 화면의 의도 ──

    private fun handle(i: Intent, now: Long) {
        when (i) {
            is Intent.Ready, is Intent.Drawn, is Intent.Feel -> Unit
            is Intent.Press -> press(i, now)
            is Intent.RunStop -> going?.stop(STOPPED)
            is Intent.Mode -> {
                val tab = deck.modes.firstOrNull { it.id == i.id && it.open && turnable } ?: return
                val over = stance.takeIf { draft == null }
                if (over == null) modes[draft?.key ?: shown!!.memory] = tab.id
                // 펼친 탭을 다시 누르거나 앱의 지금 상태를 누르면 접는다.
                else peek = Peek(over, tab.id).takeIf { tab.id != deck.modeId && tab.id != modes[shown!!.memory] }
                turned()
            }
            is Intent.Page -> if (turnable) { page = i.page.coerceIn(0, deck.pages - 1); turned() }
            is Intent.Home -> {
                val s = shown?.takeIf { draft == null && turnable && (it.home == null || it.home.back != null) } ?: return
                opened = if (i.on) Opened(s.host, hosts.getValue(s.host).state.focus?.app?.ref) else null
                turned()
            }
            is Intent.Pin -> if (!i.on || opened == null) {
                // 전용 배열을 쓰는 앱만 고정한다. 그 밖의 앱은 지킬 배열이 없다.
                val s = shown?.takeIf { i.on && draft == null && route.target == it.host && it.app?.state == "active" }
                pin = s?.let { Pin(it.host, it.app!!.ref, it.app.name) }
                mark(Part.DECK)
            }
            is Intent.PinReturn -> pin?.let { p -> act(Target("host.open", Args(ref = p.ref), "host"), word("openNamed", "app" to p.name), now) }

            is Intent.RoutePick -> if (draft == null && recording?.live != true && route.pick(i.hostId, now) && saved.preferred != i.hostId) {
                saved = saved.copy(preferred = i.hostId)
                remember()
            }
            is Intent.RouteRefresh -> {
                for (h in hosts.values) if (h.refusal != null) { h.refusal = null; h.peer.start(h.record, now); mark(Part.HOSTS) } else h.peer.hurry(now)
                route.refresh(now)
            }

            is Intent.ChannelMute -> channel(i.token, i.ref, null, i.on, now)
            is Intent.ChannelVolume -> channel(i.token, i.ref, i.value, null, now)
            is Intent.Spotify -> {
                val h = target()?.state
                val p = h?.audio?.spotify
                val allowed = p != null && p.gen == i.gen && Sound.token(h) == i.token && when (i.command) {
                    "previous" -> p.previous
                    "play" -> p.toggle && i.on != null
                    "next" -> p.next
                    else -> false
                }
                if (allowed) act(Target("host.spotify.${i.command}", Args(gen = i.gen, on = i.on), "host"), Text("Spotify", "Spotify"), now)
                else notice(Reason("choice_gone"))
            }
            is Intent.Volume -> slide(i.token, percent(i.value), i.final, now)
            is Intent.Mute -> output(i.token, word(if (i.on) "mute" else "unmute"), now) { Target("host.mute", Args(it.ref, it.gen, on = i.on), "host") }
            is Intent.Output -> {
                // 지금 쓰는 출력이 없어도 고를 수 있는 것이 있으면 고른다.
                val h = target()
                val label = word("output")
                if (h == null || Sound.token(h.state) != i.token || h.state.audio?.choices?.any { it.ref == i.ref } != true) commands.refuse(h?.id ?: shown?.host, null, label, null, Reason("endpoint_changed"))
                else act(Target("host.output", Args(i.ref), "host"), label, now)
            }
            is Intent.Mic -> {
                val h = target()
                val m = h?.state?.audio?.mic
                val label = if (i.live) word("micOn") else word("micOff")
                if (h == null || m == null || Sound.token(h.state, m.ref, m.gen) != i.token) commands.refuse(h?.id ?: shown?.host, null, label, null, Reason("endpoint_changed"))
                else act(Target("host.mic", Args(m.ref, m.gen, on = i.live), "host"), label, now)
            }
            is Intent.OutputSettings -> act(Target("host.output.open", null, "host"), word("soundSettings"), now)
            is Intent.Capture -> act(Target("common.capture", null, "host"), Packs.action("common.capture")!!.label, now)

            is Intent.LibraryHost -> if (i.hostId in hosts) { libraryHost = i.hostId; mark(Part.LIBRARY) }
            is Intent.AppFocus -> switchApp(i, now)
            is Intent.AppOpen -> {
                val h = target()?.takeIf { it.id == i.hostId } ?: return
                val a = h.state.apps.firstOrNull { it.ref == i.ref && it.state == "active" } ?: return
                act(Target("host.open", Args(ref = a.ref), "host"), Text(a.name), now)
            }
            is Intent.AppPlace -> placeApp(i)
            is Intent.AppAdd -> setApp(i.hostId, i.ref, "active")
            is Intent.AppRestore -> setApp(i.hostId, i.ref, "active")
            is Intent.AppExclude -> setApp(i.hostId, i.ref, "excluded")
            is Intent.AppBlock -> setApp(i.hostId, i.ref, "blocked")
            is Intent.AppPurge -> purge(i.hostId, i.ref)

            is Intent.EditBegin -> beginEdit()
            is Intent.EditCommit -> commitEdit()
            is Intent.EditDiscard -> endEdit()
            is Intent.EditStarter -> edit { d ->
                if (i.starter in starters(d, editActions(d))) d.starter(i.starter.changes)
            }
            is Intent.EditUndo -> edit { it.undo() }
            is Intent.EditRedo -> edit { it.redo() }
            is Intent.EditSwap -> edit { it.swap(mode(it), page, i.a, i.b) }
            is Intent.EditAssign -> edit { d -> place(d, i.cell)?.let { p -> if (i.actionId == null || editActions(d).any { it.id == i.actionId && it.only != "step" }) d.assign(p, i.actionId) } }
            is Intent.EditSteps -> edit { d -> place(d, i.cell)?.let { p ->
                // 이미 있던 단계는 지금 고를 수 없는 것이라도 그대로 둘 수 있다.
                val known = editActions(d, i.steps).filter { it.only != "key" }.mapTo(HashSet()) { it.id } + d.layout.at(p)?.steps.orEmpty().map { it.action }
                if (i.steps.size <= Steps.MOST && i.steps.all { it in known }) d.steps(p, i.steps)
            } }
            is Intent.EditStyle -> edit { d -> place(d, i.cell)?.let { d.style(it, i.label, i.icon?.takeIf { g -> g.isEmpty() || Icons.known(g) }) } }
            is Intent.EditGesture -> edit { d -> place(d, i.cell)?.let { p ->
                // 길게 눌러야 하는 동작에는 다른 누르기를 얹지 않는다.
                if (d.layout.at(p)?.action?.let(Layout::plain) == false) return@let
                val ids = editActions(d).filter { it.only != "step" }.map { it.id }.filterNot(Agents::cell)
                d.gesture(p, i.hold.takeIf { it == "repeat" || it in ids }, i.double?.takeIf { it in ids && !Layout.heavy(it) })
            } }
            is Intent.EditRecord -> record(i.cell, i.label)
            is Intent.EditRecordCancel -> { stopRecording(); mark(Part.EDIT, Part.DECK) }
            is Intent.EditReset -> edit { it.reset() }
            is Intent.EditRestore -> edit { d -> saved.profiles[d.key]?.versions?.firstOrNull { it.id == i.version }?.let { d.restore(it.cells) } }

            is Intent.Pref -> preference(i.key, i.value)?.let { if (it != saved.prefs) { saved = saved.copy(prefs = it); remember() }; mark(Part.PREFS) }
            is Intent.HostRename -> rename(i.hostId, i.name)
            is Intent.HostForget -> forget(i.hostId, now)
            is Intent.Export -> device.exportFile("deck-profile.json")
            is Intent.Import -> if (draft == null) device.importFile()
            is Intent.ImportApply -> merge(i.layouts.toSet(), i.prefs)
            is Intent.ImportCancel -> arrive(null)

            is Intent.PairOpen -> onboarding.open()
            is Intent.PairScan -> onboarding.scan(now)
            is Intent.PairNearby -> onboarding.choose(i.key, now)
            is Intent.PairAccept -> onboarding.accept()
            is Intent.PairCancel -> onboarding.close()

            is Intent.NoticeAct -> if (notice?.id == i.id) { val work = undo; clearNotice(); work?.invoke() }
            is Intent.NoticeClose -> if (notice?.id == i.id) clearNotice()
        }
    }
    /** 잠긴 동안에는 배열을 넘기지 않는다. 다시 열렸을 때 보던 것과 다른 배열이 나오면 안 된다. */
    private val turnable get() = draft != null || shown != null && route.target == shown!!.host
    private fun turned() { asked = true; mark(Part.DECK, Part.EDIT) }

    // ── 키 ──

    /** 독에서는 실행 중인 등록 앱으로만 이동한다. 전환을 확인하기 전에는 이전 배열의 키를 받지 않는다. */
    private fun switchApp(i: Intent.AppFocus, now: Long) {
        if (!saved.prefs.dock || draft != null || switching != null || deck.pending || going?.run?.live == true) return
        val h = target()?.takeIf { it.id == i.hostId && it.canFocus && it.control && route.permit(now)?.epoch == i.epoch } ?: return
        val app = h.state.apps.firstOrNull { it.ref == i.ref && it.state == "active" && it.running } ?: return
        if (h.state.focus?.app?.ref == i.ref) { followFront(); return }
        switching = i
        mark(Part.DECK)
        act(Target("host.focus", Args(ref = app.ref), "host"), Text(app.name), now) { result, why ->
            if (switching !== i) return@act
            if (route.permit(device.now())?.let { it.host == h.id && it.epoch == i.epoch } != true) clearSwitch()
            else if (h.state.focus?.app?.ref == i.ref) followFront()
            else if (result == "done" || result == "sent") {
                // 응답과 새 창의 상태는 따로 온다. 새 창이 확인될 때까지 이전 키를 다시 열지 않는다.
                focusUntil = device.now() + 1_500
            } else {
                clearSwitch()
                notice(why ?: Reason("run_late", mapOf("app" to app.name)))
            }
        }
    }

    private fun clearSwitch() { switching = null; focusUntil = null; mark(Part.DECK) }
    private fun followFront() {
        clearSwitch()
        pin = null; opened = null; peek = null; turned()
    }

    private fun press(i: Intent.Press, now: Long) {
        val slot = deck.slots.getOrNull(i.cell - 1)
        val s = shown
        fun refuse(why: Reason?) = commands.refuse(s?.host.takeIf { draft == null }, i.ref, slot?.label ?: Text("?"), deck.app?.name?.of(saved.prefs.lang), why)
        // 화면이 보고 누른 배열과 지금 배열이 다르면 새 배열의 같은 자리로 넘기지 않는다.
        if (draft != null || s == null || slot?.actionId == null || slot.token != i.token || deck.pending) return refuse(reason("settling"))
        if (slot.state != "ready") return refuse(slot.reason)
        val h = hosts.getValue(s.host)
        val cell = layout(s).at(Place(s.mode, deck.page, i.cell))!!
        val id = when (i.gesture) {
            "tap" -> cell.action.takeIf { slot.gesture == "tap" }
            "hold" -> if (slot.gesture == "hold") cell.action else slot.hold?.action
            "double" -> slot.double?.action
            "repeat" -> cell.action.takeIf { slot.hold?.kind == "repeat" }
            else -> null
        } ?: return refuse(reason("unknown"))
        if (id == Steps.RUN) return sequence(h, s, i, slot, cell, now, ::refuse)
        val c = compose(h, s)
        val target = c.target(id)
        c.refusal(id, target)?.let { return refuse(it) }
        // 화면이 스스로 창을 연다. 보낼 것이 없다.
        if (Compose.silent(id)) return commands.refuse(null, i.ref, slot.label, null, null)
        if (Compose.decks(id)) { spread(h, id.removePrefix(Compose.DECK)); return commands.refuse(null, i.ref, slot.label, null, null) }
        val label = if (id == cell.action && cell.label != null) Text(cell.label) else c.describe(id).label
        // 하던 연속 동작의 단계 사이에 다른 키가 끼면 뜻한 것과 다른 일이 된다. 사용자가 누른 것을 하고 하던 것은 멈춘다.
        if (target.scope != "host" && going?.run?.tied == true) going?.stop("run_key")
        if (target.action == "host.open") adopt(h, target.args!!.ref!!)
        if (i.gesture != "repeat") {
            act(target, label, now, i.ref)
            // 이미 그 화면인 앱은 바뀐 것이 없어 아무 말도 하지 않는다. 펼쳐 둔 모드는 여기서 접는다.
            if (peek != null && Packs.action(id)?.to.let { it != null && it == h.state.focus?.mode }) { peek = null; turned() }
            return
        }
        // 반복은 앞의 것이 답을 받은 뒤에만 이어 보낸다. 쌓아 두면 연결이 풀릴 때 손을 뗀 뒤까지 몰려 실행된다.
        val again = repeating == slot.token && now - repeatAt < REPEAT
        repeating = slot.token; repeatAt = now
        if (again && repeatOpen) { commands.refuse(null, i.ref, label, null, null); return }
        repeatOpen = true
        act(target, label, now, i.ref, quiet = again) { _, _ -> repeatOpen = false }
    }
    /** 기본 덱에서 처음 여는 앱이면 쓰기로 하고 연다. 두 말은 보낸 차례대로 닿는다. */
    private fun adopt(h: Host, ref: String) { if (h.state.apps.any { it.ref == ref && it.state == "available" }) setApp(h.id, ref, "active") }

    /** 연속 동작을 시작한다. 하고 있는 것을 다시 누르면 멈춘다. */
    private inline fun sequence(h: Host, s: Shown, i: Intent.Press, slot: Slot, cell: Cell, now: Long, refuse: (Reason?) -> Unit) {
        val g = going?.takeIf { it.run.live }
        if (g != null && g.on(s) && g.place.cell == i.cell) {
            // 손이 튀어 두 번 눌린 것으로 갓 시작한 것을 멈추지 않는다.
            if (now - g.at >= BOUNCE) g.stop(STOPPED)
            return commands.refuse(null, i.ref, slot.label, null, null)
        }
        if (g != null) return refuse(Reason("run_busy"))
        going = Going(h, s.key, Place(s.mode, deck.page, i.cell), i.ref, slot, s.ref.takeIf { it != COMMON }, cell.steps!!, now)
        mark(Part.RUN, Part.DECK)
    }

    /** 앱은 뒤에 두고 배열만 펼쳐 고정한다. 기본 덱에서 처음 고른 앱이면 쓰기로 한다. */
    private fun spread(h: Host, ref: String) {
        val a = h.state.apps.first { it.ref == ref }
        if (a.state != "active") { setApp(h.id, ref, "active"); if (unable(h) != null) return }
        pin = Pin(h.id, ref, a.name); opened = null; turned()
    }

    private fun target(): Host? = route.target?.let(hosts::get)

    /** 돌려주는 값은 기록의 이름이다. */
    private fun act(target: Target, label: Text, now: Long, ref: Int? = null, quiet: Boolean = false, entry: String? = null, after: (String, Reason?) -> Unit = { _, _ -> }): String? {
        val permit = route.permit(now)
        val h = permit?.let { hosts[it.host] }
        val focus = h?.state?.focus
        val app = when {
            target.scope != "host" -> focus?.app?.name
            target.action == "host.focus" || target.action == "host.open" -> h?.state?.apps?.firstOrNull { it.ref == target.args?.ref }?.name
            else -> Packs.owner(target.action)?.name?.of(saved.prefs.lang)
        }
        if (h == null || target.scope != "host" && focus == null) { val why = named(route.reason) ?: reason("route_lost"); commands.refuse(shown?.host, ref, label, app, why); after("cancelled", why); return null }
        return commands.send(permit, target, focus, ref, label, app, now, quiet, entry, after)
    }

    // ── 소리 ──

    private fun channel(token: String, ref: String, value: Int?, mute: Boolean?, now: Long) {
        val h = target()?.state
        val report = h?.audio
        val o = report?.output
        if (o == null || report.speaker == "pending" || token != Sound.token(h) || report.mixer?.any { it.ref == ref } != true) {
            notice(Reason("endpoint_changed"))
            return
        }
        val action = if (mute != null) "host.app.mute" else if (value in 0..100) "host.app.volume" else return
        act(Target(action, Args(ref, o.gen, value, mute), "host"), word("appVolume"), now)
    }

    private fun output(token: String, label: Text, now: Long, make: (AudioReport.Output) -> Target) {
        val h = target()
        val o = h?.state?.audio?.output
        if (o == null || Sound.token(h.state, o.ref, o.gen) != token) commands.refuse(h?.id ?: shown?.host, null, label, null, Reason("endpoint_changed")) else act(make(o), label, now)
    }

    /** 끄는 동안에는 앞 명령의 답을 받은 뒤 가장 새 값 하나만 보낸다. 느린 연결에서도 값이 줄지어 밀리지 않는다. */
    private fun slide(token: String, value: Int, final: Boolean, now: Long) {
        if (sliding) { slideNext = { slide(token, value, final, device.now()) }; return }
        val h = target()
        val o = h?.state?.audio?.output
        val label = word("volumeAt", "n" to value)
        if (o == null || Sound.token(h.state, o.ref, o.gen) != token) { if (final) commands.refuse(h?.id ?: shown?.host, null, label, null, Reason("endpoint_changed")); return }
        sliding = true
        act(Target("host.volume", Args(o.ref, o.gen, value = value), "host"), label, now, quiet = !final) { _, _ -> sliding = false; val next = slideNext; slideNext = null; next?.invoke() }
    }

    // ── 배열 ──

    // 전용 팩이 새로 생겨도 사용자가 이미 편집한 그 앱의 공통 배열은 유지한다.
    private fun appLayout(key: String, pack: String?): Pack {
        val old = saved.apps[key]
        if (old != null && !saved.profiles[key]?.cells.isNullOrEmpty() && Packs.layout(old.pack) === Packs.common) return Packs.common
        return Packs.layout(pack)
    }
    private fun layout(s: Shown) = layout(s.pack, s.host, s.key)
    private fun layout(pack: Pack, host: String, key: String) = Layout(pack, saved.profiles[key]?.cells ?: emptyMap(), fill(pack, host))
    private fun fill(pack: Pack, host: String) = hosts[host].let { h ->
        Fill(if (pack === Packs.common) h?.programs else null, agents, Packs.far.associate { it.id to h?.state?.live(it.id)?.list.orEmpty() }) { id ->
            if (Transfer.user(id)) h?.state?.maps?.values?.firstNotNullOfOrNull { it.items[id]?.label } ?: saved.keys["$host|$id"]?.label
            else id.substringAfter(':').let { ref -> h?.state?.apps?.firstOrNull { it.ref == ref }?.name }
        }
    }
    /** 등록한 컴퓨터 가운데 하나라도 사용량을 읽을 수 있는 에이전트 */
    private val agents: List<String> get() {
        val old = (device.wall() - Agents.GONE) / DAY; val told = hosts.keys.filter { h -> saved.read[h].let { it != null && it > old } }.flatMapTo(HashSet()) { saved.agents[it].orEmpty() }
        return Agents.all.map { it.id }.filter { it in told }
    }
    /** 제어하는 컴퓨터가 아는 값을 보인다. 컴퓨터마다 계정이 다를 수 있다. 거기서 읽을 수 없거나 끊겼거나 많이 뒤처졌으면 가장 새것을 쓴다. */
    private fun usage(now: Long): List<AgentUsage> {
        val here = (route.target ?: shown?.host)?.takeIf { hosts[it]?.peer?.isUp == true }
        return agents.map { id ->
            val seen = hosts.values.mapNotNull { h -> h.agent(id, now)?.let { h.id to it } }.filter { (_, a) -> a.ageMs != null }
            val newest = seen.minByOrNull { (_, a) -> a.ageMs!! }
            val best = (seen.firstOrNull { (h, a) -> h == here && a.ageMs!! - newest!!.second.ageMs!! < Agent.BEHIND } ?: newest)
            AgentUsage(id, Agents.name(Agents.CELL + id)!!.en, best?.second?.ageMs, best?.second?.limits.orEmpty(), best?.first)
        }
    }
    private fun compose(h: Host, s: Shown, lock: Reason? = null): Compose {
        // 앞에 있지 않은 앱의 배열은 그 앱의 표로 그린다. 앞에 있는 앱의 표에는 그 앱의 키가 없다.
        val away = s.app != null && h.state.focus?.app?.ref != s.app.ref
        val own = if (lock == null && !away) h.state.map else h.state.mapOf(s.app?.ref)
        // 다시 이어진 컴퓨터는 앞에 있는 앱의 표부터 준다. 그때까지는 공통 표로 그린다.
        return Compose(h.state, own ?: h.state.mapOf(null), s.app?.let { Text(it.name) } ?: s.name, s.app?.pack, layout(s), s.mode, page, lock, away, borrowed = own == null && s.app?.let(Packs::apart) == true, picture = h::iconOf, view = h::viewOf,
            own = s.ref.takeIf { it != COMMON }, lang = saved.prefs.lang, busy = going?.takeIf { it.run.live && it.on(s) }?.let { it.place.cell to it.name })
    }
    /** 지금 앞에 있는 앱에 무엇을 보낼 수 있는지 본다. 어느 배열이 보이는지와는 상관없다. */
    private fun front(h: Host): Compose {
        val app = h.state.focus?.app; val own = h.state.map
        return Compose(h.state, own ?: h.state.mapOf(null), Text(app?.name ?: "?"), app?.pack, Layout(Packs.layout(app?.pack), emptyMap()), "", 0, borrowed = own == null && app?.let(Packs::apart) == true, lang = saved.prefs.lang)
    }
    private fun compose(d: Draft): Compose {
        val h = hosts.getValue(d.host)
        return Compose(h.state, h.state.mapOf(d.app.takeIf { it != COMMON }), d.name, packOf(d), d.layout, mode(d), page, editing = true, lang = saved.prefs.lang, recording = recording?.takeIf { it.live && it.place == Place(mode(d), page, it.place.cell) }?.place?.cell, picture = h::iconOf, view = h::viewOf, own = d.app.takeIf { it != COMMON })
    }

    /** 창이나 모드가 바뀌었다. 첫 변화는 바로 그리고, 잇달아 바뀌면 조용해질 때까지 모은다. 그동안 입력은 잠겨 있다. */
    private fun refocused(h: Host, now: Long) {
        if (route.target != h.id) return
        if (focusUntil != null && h.state.focus?.app?.ref == switching?.ref) followFront()
        settleAt = if (now - focusAt < QUIET) now + QUIET else null
        focusAt = now
    }

    /** 고정했으면 앞에 있는 앱 대신 고정한 앱의 배열을 보여 준다. 쓰기로 한 앱만 고정한다. */
    private fun appFor(h: Host): Focus.App? {
        val front = h.state.focus?.app
        val p = pin?.takeIf { it.host == h.id && it.ref != front?.ref } ?: return front
        return h.state.apps.firstOrNull { it.ref == p.ref }?.let { Focus.App(it.ref, it.name, it.pack, "active") } ?: front
    }

    private fun turnTo(key: String, mode: String, pages: Int) {
        val now = "$key/$mode"
        if (now != pageOf) { page = 0; pageOf = now }
        page = page.coerceIn(0, pages - 1)
    }
    /** 고치는 배열의 앱이 어느 팩의 것인가. 배열이 없는 팩의 앱은 공통 배열을 고친다. */
    private fun packOf(d: Draft) = hosts[d.host]?.state?.apps?.firstOrNull { it.ref == d.app }?.pack ?: d.pack.id
    /** 모르는 앱이면 null */
    private fun palette(pack: String?) = Packs.all[pack]?.palette
    private val base = DeckApp(COMMON, Packs.common.name, "keys", null, Packs.common.palette)
    /** 앱의 상태를 보여 주는 탭은 누를 수 없다. open은 지금 눌러도 되는 모드다. */
    private fun tabs(pack: Pack, open: (PackMode) -> Boolean = { true }) = if (pack.modes.size > 1) pack.modes.map { ModeTab(it.id, it.label, open(it)) } else emptyList()

    private fun buildDeck(): DeckView {
        draft?.let { return editing(it) }
        val h = target()
        val focus = h?.state?.focus
        if (h == null || focus == null) return resting()

        // 앞의 앱이 바뀌면 펼쳐 둔 기본 덱을 닫고 그 앱을 따라간다.
        val open = opened?.takeIf { it.host == h.id && it.ref == focus.app?.ref }
        val over = open != null
        val app = if (over) focus.app else appFor(h)
        // 전용 배열은 쓰기로 한 앱에만 있다. 나머지와 앞에 앱이 없을 때는 그 컴퓨터의 기본 덱을 쓴다.
        val own = app?.state == "active" && !over
        val pack = if (own) appLayout("${h.id}|${app.ref}", app.pack) else Packs.common
        val front = app?.ref == focus.app?.ref
        // 떨어져서 조종하는 앱의 배열은 앱이 뒤에 있어도 그 모드를 그대로 쓴다. 앞에서 어떤 창이 오가든 상관없다.
        val live = h.state.live(pack.id); val behind = !front && live != null && live.link != "none"
        if (settleAt != null && !behind) return deck.copy(pending = true)
        opened = open
        val ref = if (own) app.ref else COMMON
        val key = "${h.id}|$ref"
        val layout = layout(pack, h.id, key)
        val linked = own && front && pack.support == "linked" && focus.link == "on"
        val actual = if (linked) layout.linked(focus.mode) else null
        val tie = if (live != null) when (live.link) { "on" -> "linked"; "none" -> "keys"; else -> "lost" } else if (!own || !front) "keys" else if (linked) "linked" else if (focus.link == "lost") "lost" else "keys"
        val card = if (over || app == null) base else DeckApp(app.ref, Text(app.name), tie, h.iconOf(app.ref), palette(app.pack), if (own) pack.id else null)
        // 아무것도 보내지 않기로 한 앱이 앞이면 편집 키가 모두 잠긴다. 앱을 고르는 홈을 먼저 보인다.
        val situation = if (own) null else if (over || app == null || app.state == "blocked") NOTHING else ANOTHER
        val home = if (own) null else Home(if (over) appFor(h)?.name else null)
        fun shown(mode: String, tabs: List<ModeTab> = emptyList()) = Shown(h.id, ref, if (own) Text(app.name) else Packs.common.name, pack, mode, app, card, home, tabs, situation)
        val memory = shown("").memory
        if (memory != stay) { stay?.let { modes -= it }; stay = memory.takeIf { situation != null } }
        // 전용 배열이 없는 앱은 쓰기로 했어도 편집부터 보인다.
        stance = if (linked) "$memory|${focus.mode}" else null
        peek = peek?.takeIf { it.over == stance }
        val spread = peek?.let { p -> pack.modes.first { it.id == p.mode } }
        // 떨어져서 조종하는 앱은 연동을 켜 두었으면 그 모드부터 보인다. 앱이 뒤에 있으면 그 모드만 쓸 수 있다.
        val far = if (live == null) null else pack.modes.firstOrNull { Packs.distant(pack, it) == (live.link != "none") }
        val mode = spread ?: actual ?: far?.takeIf { behind } ?: layout.mode(modes[memory] ?: far?.id ?: layout.linked(situation ?: if (pack === Packs.common) ANOTHER else focus.mode)?.id)
        if (actual != null) modes[memory] = actual.id
        val pages = layout.pages(mode.id, false)
        turnTo(memory, mode.id, pages)
        val s = shown(mode.id, if (behind) emptyList() else tabs(pack) { !linked || it.open || spread != null && it === actual })
        shown = s
        return DeckView(
            revision = 0, cause = "", hostId = h.id, app = card,
            pending = false, pinned = pin != null && !over, away = if (front || behind) null else Away(focus.app?.name ?: "", canReturn = own), home = home,
            unregistered = if (app?.state == "available" && !over) Unregistered(app.ref, app.name) else null,
            blocked = app?.state == "blocked",
            modes = s.tabs, modeId = if (linked && actual == null && spread == null) null else mode.id,
            page = page, pages = pages, slots = compose(h, s).slots(), shape = mode.pages.getOrNull(page)?.shape,
        )
    }

    /** 제어하던 컴퓨터가 떠나면 배열은 그 자리에 흐리게 남고 이름만 사라진다. 새 배열은 새 컴퓨터가 정해진 뒤에 온다. */
    private fun resting(): DeckView {
        val s = shown ?: return blank()
        val h = hosts[s.host] ?: return blank()
        val pages = layout(s).pages(s.mode, false)
        turnTo(s.memory, s.mode, pages)
        return DeckView(
            revision = 0, cause = "", hostId = null, app = s.card.copy(link = "keys", icon = h.iconOf(s.card.ref)),
            pending = false, pinned = pin != null && s.home == null, away = null, home = s.home, unregistered = null, blocked = false,
            modes = s.tabs.map { it.copy(open = true) }, modeId = s.mode, page = page, pages = pages,
            shape = layout(s).mode(s.mode).pages.getOrNull(page)?.shape,
            slots = compose(h, s, named(route.reason) ?: reason(if (route.target == null) "route_lost" else "observing")).slots(),
        )
    }

    private fun editing(d: Draft): DeckView {
        val mode = mode(d)
        val pages = d.layout.pages(mode, true)
        turnTo(d.key, mode, pages)
        return DeckView(
            revision = 0, cause = "", hostId = d.host, app = DeckApp(d.app, d.name, "keys", hosts[d.host]?.iconOf(d.app), palette(packOf(d))),
            pending = false, pinned = false, away = null, home = if (d.app == COMMON) Home(null) else null, unregistered = null, blocked = false,
            modes = tabs(d.pack), modeId = mode, page = page, pages = pages, slots = compose(d).slots(),
        )
    }

    private fun blank() = DeckView(0, "followed", null, null, pending = false, pinned = false, away = null, home = null, unregistered = null, blocked = false, modes = emptyList(), modeId = null, page = 0, pages = 1, slots = (1..12).map(Slot::empty))

    // ── 편집 ──

    private fun beginEdit() {
        val s = shown ?: return
        if (draft != null) return
        going?.stop(STOPPED)
        clearNotice(); arrive(null)
        modes[s.key] = s.mode
        draft = Draft(s.host, s.ref, s.name, s.pack, saved.profiles[s.key]?.cells ?: emptyMap(), fill(s.pack, s.host))
        mark(Part.LIBRARY); turned()
    }
    private inline fun edit(change: (Draft) -> Unit) { draft?.let { change(it); turned() } }
    private fun mode(d: Draft) = d.layout.mode(modes[d.key]).id
    private fun place(d: Draft, cell: Int) = if (cell in 1..12) Place(mode(d), page, cell) else null
    private fun endEdit() {
        // 고치던 모드가 그대로 보인다.
        draft?.let { d -> shown?.takeIf { it.key == d.key }?.let { modes[it.memory] = mode(d) } }
        stopRecording(); draft = null; mark(Part.LIBRARY); turned()
    }

    private fun commitEdit() {
        val d = draft ?: return
        if (d.dirty) {
            val old = saved.profiles[d.key] ?: Profile()
            val pack = packOf(d).takeIf { it != Packs.common.id && Packs.layout(it) === d.pack } ?: saved.apps[d.key]?.pack
            if (!commit(d.key, d.cells, d.summary(), if (d.app == COMMON) null else SavedApp(d.name.of(saved.prefs.lang), pack, device.wall()))) return
            notice(word("layoutSaved"), word("undo")) { commit(d.key, old.cells, word("saveUndone"), null) }
        }
        endEdit()
    }
    /** 배열이 바뀌거나 사라지면 거기서 시작한 연속 동작을 멈춘다. 없어진 키가 계속 일하면 멈출 곳도 없다. */
    private fun halt(keys: Collection<String>) { if (going?.key in keys) going?.stop(STOPPED) }
    private class Fresh(val key: String, val cells: Map<String, Cell>, val app: SavedApp?)
    private fun commit(key: String, cells: Map<String, Cell>, summary: Text, app: SavedApp?) = commit(saved, listOf(Fresh(key, cells, app)), summary)
    /** 새 판을 남긴다. base는 함께 바꿀 다른 설정까지 담은 것이다. 디스크에 닿지 않으면 아무것도 바꾸지 않는다. */
    private fun commit(base: Saved, fresh: List<Fresh>, summary: Text): Boolean {
        val at = device.wall()
        val next = fresh.fold(base) { s, f ->
            val p = (s.profiles[f.key] ?: Profile()).commit(f.cells, "v${device.random().take(10)}", at, summary)
            s.copy(profiles = s.profiles + (f.key to p), apps = if (f.app == null) s.apps else s.apps + (f.key to f.app))
        }
        if (!store.save(next)) { notice(Reason("storage_failed")); return false }
        halt(fresh.map { it.key } + (saved.profiles.keys - next.profiles.keys))
        saved = next; asked = true; mark(Part.DECK, Part.EDIT, Part.LIBRARY)
        for (host in fresh.mapTo(LinkedHashSet()) { it.key.substringBefore('|') }) hosts[host]?.keepKeys()
        return true
    }

    /** more는 놓으려는 단계다. 여는 단계와 그 앱의 동작이 한꺼번에 와도 알아본다. */
    private fun editActions(d: Draft, more: List<String> = emptyList()): List<ActionView> {
        val h = hosts.getValue(d.host)
        val c = compose(d); val mode = mode(d)
        // 떨어져서 조종하는 동작은 어느 배열에나 놓을 수 있다. 사용자가 앱에서 만든 것은 하나씩 나온다.
        fun all(p: Pack, of: (PackAction) -> Boolean) = p.actions.filterValues(of).flatMap { (name, a) -> if (a.list) h.state.live(p.id)?.list.orEmpty().map { "${p.id}.$name:${it.ref}" } else listOf("${p.id}.$name") }
        val pack = all(d.pack) { it.modes == null || mode in it.modes }
        val told = Packs.far.filter { h.state.live(it.id).let { l -> l != null && l.link != "none" } }
        val far = told.filter { it !== d.pack }.flatMap { p -> all(p, PackAction::far) }
        // 앱에 같은 이름의 동작이 있으면 그것만 보인다. 되돌리기가 목록에 두 번 나오지 않는다.
        val common = if (d.pack === Packs.common) emptyList() else Packs.common.actions.keys.filter { it !in d.pack.actions }.map { "common.$it" }
        val mine = h.state.mapOf(d.app.takeIf { it != COMMON })?.items?.keys?.filter { it.startsWith("user.") } ?: emptyList()
        val apps = h.state.apps.filter { it.state == "active" || Packs.offered(it, h.state.apps) }
        val open = apps.map { Compose.OPEN + it.ref } + apps.filter { a -> a.ref != d.app && told.any { it.id == a.pack } }.map { Compose.DECK + it.ref }
        return (pack + mine + common + far + agents.map { Agents.CELL + it } + open).map { id ->
            val k = c.describe(id); val why = c.refusal(id)
            // 켜고 끄는 동작은 연속 동작에서 어느 쪽인지 정해 놓는다. 그 둘은 아래에 따로 있다.
            val only = "key".takeIf { Agents.cell(id) || Compose.decks(id) || Packs.action(id)?.lit != null }
            ActionView(id, k.label, k.icon, k.tone, k.picture, c.legend(id), k.group, k.gesture, if (why == null) "ready" else "unsupported", why, only)
        } + stepActions(d, c, pack + far, more)
    }

    /** 연속 동작의 단계로만 쓰는 것. 켜고 끄는 동작의 두 쪽, 기다리기, 소리, 그리고 단계가 여는 앱의 동작이다. */
    private fun stepActions(d: Draft, c: Compose, here: List<String>, more: List<String>): List<ActionView> {
        val h = hosts.getValue(d.host); val r = h.state.audio
        val sides = here.filter { Packs.action(it)?.lit != null }.flatMap { id -> listOf(Steps.Act(id, true), Steps.Act(id, false)) }
        // 작업 폴더를 여는 단계도 앱을 여는 것이다.
        val opened = (d.cells.values.flatMap { it.steps.orEmpty() }.map { it.action } + more).distinct().mapNotNull(Steps::of).mapNotNull(Steps::move).mapNotNull { m -> h.state.apps.firstOrNull { if (m.ref != null) it.ref == m.ref else it.pack == m.pack && it.state == "active" } }
        val others = opened.filter { it.pack != null && it.pack != d.pack.id && Packs.layout(it.pack).id == it.pack }.distinctBy { it.pack }.flatMap { a ->
            Packs.layout(a.pack).actions.filterValues { !it.far && !it.list && it.lit == null }.keys.map { a to Steps.Act("${a.pack}.$it") }
        }
        val rest = Steps.WAITS.map(Steps::Wait) + listOf(Steps.Mic(true), Steps.Mic(false), Steps.Mute(true), Steps.Mute(false)) + r?.choices.orEmpty().map { it.name }.distinct().map(Steps::Output) + Steps.VOLUMES.map(Steps::Volume)
        fun view(deed: Steps.Deed, group: Text?, why: Reason?): ActionView {
            val k = c.known(deed); val legend = if (deed is Steps.Act) c.legend(deed.action) else if (deed is Steps.Wait) Legend.NONE else Legend.HOST
            return ActionView(deed.id, k.label, k.icon, k.tone, k.picture, legend, group ?: k.group, if (Steps.heavy(deed)) "hold" else "tap", if (why == null) "ready" else "unsupported", why, "step")
        }
        return sides.map { view(it, null, c.refusal(it.action)) } + others.map { (a, deed) -> view(deed, Text(a.name), c.views(listOf(Step(Compose.OPEN + a.ref), Step(deed.id)))[1].reason) }.filter { it.reason == null } + rest.map { view(it, null, null) }
    }

    private fun record(cell: Int, label: String) {
        val d = draft ?: return
        val p = place(d, cell) ?: return
        stopRecording()
        val h = hosts.getValue(d.host)
        // 컴퓨터가 먼저 시간이 다 됐다고 알려 준다. 그 말이 오지 않을 때를 위해 조금 더 기다렸다가 스스로 닫는다.
        val r = Taking(++recordings, d.host, p, tidy(label, Draft.LABEL).ifEmpty { word("shortcut").of(saved.prefs.lang) }, device.now() + Limits.RECORD + Limits.RESULT)
        recording = r
        unable(h)?.let(r::fail) ?: h.say(ToHost.Record(r.req, d.app.takeIf { it != COMMON }, r.label))
        mark(Part.EDIT, Part.DECK)
    }
    private fun stopRecording() { recording?.let { r -> if (r.live) hosts[r.host]?.say(ToHost.RecordCancel(r.req)) }; recording = null }
    private fun recorded(h: Host, m: FromHost.RecordState) {
        val r = recording?.takeIf { it.req == m.req && it.host == h.id && it.live } ?: return
        r.state = when (m.state) { "waiting" -> "waiting"; "saved" -> "done"; "denied" -> "denied"; else -> "failed" }
        r.legend = m.chord?.let { Chord.parse(it, h.state.os) }?.let { Legend("keys", it.legend) }
        r.reason = m.code?.let { reason(it, h.id) }
        // 기다리는 동안 다른 쪽으로 넘겼어도 처음 고른 칸에 넣는다.
        if (m.state == "saved" && m.action != null) edit { d -> d.assign(r.place, m.action); d.style(r.place, r.label, "key") }
        mark(Part.EDIT, Part.DECK)
    }

    // ── 보관함과 컴퓨터 ──

    /** 이 컴퓨터의 설정을 지금 바꿀 수 없는 이유. 보기만 하는 태블릿의 부탁은 컴퓨터가 답 없이 버리므로 보내기 전에 말해 준다. */
    private fun unable(h: Host): Reason? = if (!h.peer.isUp) reason("target_unreachable", h.id) else if (!h.control) reason("observe_only", h.id) else null

    private fun homeSlots(h: Host): List<HomeSlot> {
        if (draft != null || unable(h) != null) return emptyList()
        val l = layout(Packs.common, h.id, "${h.id}|$COMMON")
        return (5..12).map { n ->
            val at = Place("home", 0, n)
            val ref = l.at(at)?.action?.takeIf { Compose.opens(it) }?.removePrefix(Compose.OPEN)
            HomeSlot(n, ref, l.custom(at) || ref == null)
        }
    }

    // 두 자리가 미리 본 그대로인지 확인한다. 자동 배치의 순서만 바꾸고 손으로 만든 키는 건드리지 않는다.
    private fun placeApp(i: Intent.AppPlace) {
        val h = hosts[i.hostId] ?: return
        val slots = homeSlots(h)
        if (h.state.apps.none { it.ref == i.ref && it.state == "active" } || i.before == i.ref) return
        if (slots.none { it.cell == i.cell && !it.locked && it.ref == i.before } ||
            (slots.firstOrNull { it.ref == i.ref }?.cell ?: 0) != i.from || slots.any { it.ref == i.ref && it.locked }) {
            notice(Reason("choice_gone")); return
        }
        val old = saved.programs[h.id] ?: return
        val from = old.indexOfFirst { it.ref == i.ref }
        val to = old.indexOfFirst { it.ref == i.before }
        if (from < 0 || to < 0 || i.ref !in h.programs.orEmpty()) return
        val next = old.toMutableList().also { it[to] = old[from]; it[from] = old[to] }
        fun update(order: List<Program>): Boolean {
            val copy = saved.copy(programs = saved.programs + (h.id to order))
            if (!store.save(copy)) { notice(Reason("storage_failed")); return false }
            saved = copy; mark(Part.LIBRARY); turned()
            return true
        }
        if (update(next)) notice(word("homeSaved"), word("undo")) {
            if (saved.programs[h.id] == next && draft == null) update(old) else notice(Reason("choice_gone"))
        }
    }

    private fun setApp(host: String, ref: String, state: String) {
        val h = hosts[host] ?: return
        unable(h)?.let { notice(it); return }
        val a = h.state.apps.firstOrNull { it.ref == ref }
        h.pendingApp = a?.let { it to state }
        h.say(ToHost.AppSet(ref, state))
        if (state != "active" && pin?.host == host && pin?.ref == ref) pin = null
        if (a != null && state == "active" && "$host|$ref" !in saved.apps) { saved = saved.copy(apps = saved.apps + ("$host|$ref" to SavedApp(a.name, a.pack, device.wall()))); remember() }
    }
    /** 배열과 기록을 지운다. 컴퓨터에 닿을 때만 한다. 한쪽만 지워지면 앱이 되살아난 것처럼 보인다. */
    private fun purge(host: String, ref: String) {
        val h = hosts[host] ?: return
        unable(h)?.let { notice(it); return }
        h.say(ToHost.AppSet(ref, "available"))
        if (pin?.host == host && pin?.ref == ref) pin = null
        // 고치던 배열이면 편집도 닫는다. 그대로 두고 저장하면 지운 것이 되살아난다. 앞서 한 저장을 되돌리는 버튼도 마찬가지다.
        if (draft?.key == "$host|$ref") endEdit()
        if (notice?.action != null) clearNotice()
        halt(listOf("$host|$ref"))
        saved = saved.copy(profiles = saved.profiles - "$host|$ref", apps = saved.apps - "$host|$ref")
        remember(); h.keepKeys(); mark(Part.LIBRARY, Part.DECK, Part.EDIT)
    }

    private fun rename(host: String, name: String) {
        val h = hosts[host] ?: return
        val clean = tidy(name, NAME).ifEmpty { return }
        h.learn(emptyList(), h.record.copy(name = clean, renamed = true))
        mark(Part.HOSTS, Part.ROUTE, Part.DECK, Part.AUDIO)
    }

    private fun register(r: HostRecord) {
        val old = hosts[r.id]
        old?.peer?.stop()
        val h = Host(if (old == null) r.copy(mark = if (hosts.values.any { it.record.mark == 1 }) 2 else 1) else r.copy(mark = old.record.mark, name = if (old.record.renamed) old.record.name else r.name, renamed = old.record.renamed))
        hosts[r.id] = h
        old?.leave()
        if (old == null) saved = saved.copy(once = saved.once - r.id)
        remember(); configure()
        h.peer.quiet(!awake, device.now())
        h.peer.start(h.record, device.now())
        dirty.addAll(Part.entries)
    }

    private fun forget(host: String, now: Long) {
        val h = hosts[host] ?: return
        if (going?.h === h) { going?.stop(STOPPED); going = null }
        h.peer.stop()
        hosts.remove(host)
        h.leave()
        if (pin?.host == host) pin = null
        if (draft?.host == host) { draft = null; recording = null }
        if (shown?.host == host) shown = null
        if (libraryHost == host) libraryHost = null
        jobs.put(host, emptyList(), now); commands.forget(host)
        // 배열은 남긴다. 다시 등록하면 그대로 쓴다.
        val kept = saved.profiles.any { (key, p) -> key.startsWith("$host|") && p.cells.isNotEmpty() }
        saved = saved.copy(preferred = saved.preferred?.takeUnless { it == host }, agents = saved.agents - host, read = saved.read - host, once = if (kept) saved.once + (host to h.record.os) else saved.once)
        remember(); configure()
        dirty.addAll(Part.entries)
    }

    private fun configure() = route.configure(hosts.keys.toList(), device.now(), saved.preferred)

    private fun remember() { saved = saved.copy(hosts = hosts.values.map { it.record }); store.keep(saved) }

    // ── 가져오기 ──

    /** 파일을 골랐거나(null이면) 그만두었다. */
    private fun arrive(t: Transfer?) { if (t != null || incoming != null) { incoming = t; mark(Part.INCOMING); for (h in hosts.values) if (h.peer.isUp) h.askIcons() } }
    private fun shores() = hosts.values.map { Transfer.Shore(it.id, it.record.os, it.state.apps, unable(it)) }
    private fun layout(l: Transfer.Landing) = Layout(l.pack, l.cells, fill(l.pack, l.host))
    /** 놓으면 달라지는 칸 */
    private fun changes(l: Transfer.Landing) = layout(l.pack, l.host, l.key).differs(layout(l))

    private fun incomingView(t: Transfer): Incoming {
        val (landed, left) = t.land(shores()); val all = landed.map { it to changes(it) }
        return Incoming(
            all.filter { (_, places) -> places.isNotEmpty() }.map { (l, places) -> item(l, places) }, all.count { (_, places) -> places.isEmpty() },
            left.map { (a, why) -> Incoming.Left(if (a.pack == Packs.common.id) Packs.common.name else Text(a.name), a.os, why) }, Incoming.Look.of(saved.prefs, t.prefs ?: saved.prefs),
        )
    }
    private fun item(l: Transfer.Landing, places: List<Place>): Incoming.Item {
        val h = hosts.getValue(l.host); val ref = l.app?.ref; val next = layout(l); val name = if (l.app == null) Packs.common.name else Text(l.app.name)
        val keys = places.groupBy { it.mode to it.page }.flatMap { (sheet, cells) ->
            val c = Compose(h.state, h.state.mapOf(ref), name, l.app?.pack, next, sheet.first, sheet.second, editing = true, lang = saved.prefs.lang, picture = h::iconOf, view = h::viewOf, own = ref)
            c.slots().filter { s -> s.actionId != null && cells.any { it.cell == s.cell } }.map { s ->
                // 컴퓨터가 아직 모르는 단축키의 이름은 파일에 적힌 것이다.
                val label = l.entry.shortcuts.takeIf { next.at(Place(sheet.first, sheet.second, s.cell))?.label == null }?.firstOrNull { it.action == s.actionId }?.label
                Incoming.Key(label?.let(::Text) ?: s.label, s.icon, s.tone, s.picture)
            }
        }
        val mine = saved.profiles[l.key]?.cells.orEmpty()
        return Incoming.Item(
            l.key, l.host, name, ref?.let(h::iconOf), if (l.app == null) Packs.common.palette else palette(l.app.pack), places.size, keys.take(Incoming.KEYS), places.any { it.toString() in mine }, l.app?.state == "available",
            l.shortcuts.filterNot { knows(h, it) }.map { Incoming.Shortcut(it.label, Legend("keys", Chord.parse(it.chord, h.state.os)!!.legend)) },
        )
    }
    /** 이미 승인한 단축키인가. 이번에 그 앱의 표를 받지 못했으면 앞서 배열에 놓아 본 것인지로 짐작한다. */
    private fun knows(h: Host, s: Transfer.Shortcut) = (h.state.maps.values.firstNotNullOfOrNull { it.items[s.action]?.chord } ?: saved.keys["${h.id}|${s.action}"]?.chord) == s.chord

    /** 고른 배열과 설정을 넣는다. 고르는 사이에 넣을 수 없게 된 것은 넣지 않고 그렇다고 말한다. */
    private fun merge(chosen: Set<String>, look: Boolean) {
        val t = incoming ?: return
        val places = t.land(shores()).first.filter { it.key in chosen && changes(it).isNotEmpty() }
        val before = saved; val prefs = if (look) before.prefs.look(t.prefs ?: before.prefs) else before.prefs
        // 넣을 것이 하나도 남지 않았으면 아무것도 바꾸지 않는다. 까닭은 창에 이미 보인다.
        if (places.isEmpty() && prefs == before.prefs) return mark(Part.INCOMING)
        val keys = places.flatMap { l -> l.shortcuts.map { "${l.host}|${it.action}" to SavedKey(it.chord, it.label) } }.toMap()
        if (!commit(saved.copy(prefs = prefs, keys = keys + saved.keys), places.map { Fresh(it.key, it.cells, it.app?.let { a -> SavedApp(a.name, a.pack, device.wall()) }) }, word("layoutImported"))) return
        val added = places.filter { it.app?.state == "available" }
        for (l in added) hosts.getValue(l.host).say(ToHost.AppSet(l.app!!.ref, "active"))
        for (l in places) if (l.shortcuts.isNotEmpty())
            hosts.getValue(l.host).say(ToHost.ShortcutPropose(l.shortcuts.map { ToHost.ShortcutPropose.Item(it.action, l.app?.pack ?: l.entry.pack, l.app?.ref, it.chord, it.label) }))
        arrive(null); mark(Part.PREFS)
        val n = places.size; val lost = chosen.size - n
        val result = when {
            n == 0 -> word("importSettings")
            prefs != before.prefs -> word(if (n == 1) "importBothOne" else "importBothMany", "n" to n)
            else -> word(if (n == 1) "importedOne" else "importMany", "n" to n)
        }
        val summary = if (lost == 0) result else word(if (lost == 1) "lostOne" else "lostMany", "n" to lost, "result" to result)
        notice(summary, word("undo")) {
            // 전에 없던 배열은 남기지 않고, 있던 것은 앞의 모습으로 한 판을 더 남긴다.
            val (old, new) = places.map { it.key }.partition { it in before.profiles }
            val keys = places.mapTo(HashSet()) { it.key }; val apps = saved.apps - keys + before.apps.filterKeys { it in keys }
            val back = saved.copy(prefs = saved.prefs.back(before.prefs, prefs), profiles = saved.profiles - new.toSet(), apps = apps)
            if (commit(back, old.map { Fresh(it, before.profiles.getValue(it).cells, null) }, word("importUndone"))) {
                for (l in added) hosts[l.host]?.say(ToHost.AppSet(l.app!!.ref, "available"))
                mark(Part.PREFS)
            }
        }
    }

    private fun preference(key: String, value: JsonElement): Prefs? {
        val p = saved.prefs; val v = value as? JsonPrimitive
        return when (key) {
            "lang" -> v?.contentOrNull?.takeIf { it in Prefs.LANGS }?.let { p.copy(lang = it) }
            "keyLayout" -> v?.contentOrNull?.takeIf { it in Prefs.KEY_LAYOUTS }?.let { p.copy(keyLayout = it) }
            "railView" -> v?.contentOrNull?.takeIf { it in Prefs.RAILS }?.let { p.copy(railView = it) }
            "skin" -> v?.contentOrNull?.takeIf { it in Prefs.SKINS }?.let { p.copy(skin = it, theme = "preset") }
            "theme" -> v?.contentOrNull?.takeIf { it in Prefs.THEMES }?.let { p.copy(theme = it) }
            "dock" -> v?.takeUnless { it.isString }?.booleanOrNull?.let { p.copy(dock = it) }
            "legends" -> v?.booleanOrNull?.let { p.copy(legends = it) }
            "textScale" -> v?.doubleOrNull?.takeIf { it in Prefs.SCALES }?.let { p.copy(textScale = it) }
            "motion" -> v?.contentOrNull?.takeIf { it in Prefs.MOTIONS }?.let { p.copy(motion = it) }
            "haptics" -> v?.booleanOrNull?.let { p.copy(haptics = it) }
            "clickSound" -> v?.booleanOrNull?.let { p.copy(clickSound = it) }
            "dimAfterMin" -> v?.intOrNull?.takeIf { it in Prefs.DIMS }?.let { p.copy(dimAfterMin = it) }
            else -> null
        }
    }

    // ── 알림과 이유 ──

    private fun notice(r: Reason, stay: Boolean = false) = notice(Reasons.short(named(r)!!, device.meta.product), null, stay, work = null)
    /** stay면 사용자가 닫을 때까지 둔다. */
    private fun notice(text: Text, button: Text?, stay: Boolean = false, good: Boolean = button != null, work: (() -> Unit)?) {
        val id = "n${++notices}"
        val ttl = if (stay) 0L else if (button == null) 6000L else 10_000L
        notice = Notice(id, text, button?.let { NoticeAction(id, it) }, if (good) "info" else "warn", ttl)
        noticeUntil = if (stay) null else device.now() + ttl; undo = work; mark(Part.NOTICE)
    }
    private fun clearNotice() { notice = null; noticeUntil = null; undo = null; mark(Part.NOTICE) }

    private fun reason(code: String, host: String? = shown?.host) = Reason(code, buildMap {
        host?.let(hosts::get)?.let { put("host", it.record.name) }
        shown?.app?.let { put("app", it.name) }
    }.ifEmpty { null })
    /** 판정기와 절차는 컴퓨터를 id로만 안다. 화면에 나갈 때 이름으로 바꾼다. */
    private fun named(r: Reason?): Reason? = r?.copy(params = r.params?.mapValues { (k, v) -> if (k == "host") hosts[v]?.record?.name ?: v else v })

    /** 등록이 해제됐거나 버전이 맞지 않는 컴퓨터는 기다려도 풀리지 않는다. 그 이유를 먼저 보여 준다. 잠든다고 말하고 떠난 컴퓨터는 깨우면 된다고 알린다. */
    private fun routeReason(r: RouteView): Reason? {
        if (r.target == null) hosts.values.firstOrNull { it.refusal != null && (r.expected == null || r.expected == it.id) }?.let { return reason(it.refusal!!, it.id) }
        val away = r.reason?.code == "target_unreachable" || r.reason?.code == "other_unreachable"
        return if (away && hosts[r.expected]?.asleep == true) reason("host_asleep", r.expected) else named(r.reason)
    }

    // ── 내보내기 ──

    private fun mark(vararg parts: Part) { dirty.addAll(parts) }

    private fun flush(now: Long) {
        val view = route.view(now)
        // 흐르는 시간은 화면이 스스로 센다. 기준이 되는 시각이 달라졌을 때만 새 상태로 본다.
        val key = view.copy(elapsedMs = if (view.target != null) 0 else now - view.elapsedMs)
        if (key != routeKey) {
            if (view.target != routeKey?.target) { settleAt = null; focusAt = now; if (view.target != null && view.target != pin?.host) pin = null; if (view.target != null && view.target != opened?.host) opened = null }
            if (view.target != routeKey?.target) mark(Part.AGENTS)
            if (switching != null && (view.target != routeKey?.target || view.epoch != routeKey?.epoch)) clearSwitch()
            routeKey = key
            mark(Part.ROUTE, Part.DECK, Part.AUDIO, Part.LIBRARY)
        }
        for (h in hosts.values) if (h.link != h.shownLink) { h.shownLink = h.link; mark(Part.HOSTS) }
        for (h in hosts.values) if (h.peer.isUp) {
            val prefs = saved.prefs.takeIf { h.control }
            val want = ToHost.Want(awake, false, prefs?.skin, prefs?.dark(device.meta.dark))
            if (want != h.want) { h.want = want; h.say(want) }
        }
        val search = awake && (onboarding.looking || hosts.values.any { !it.peer.isUp && it.refusal == null })
        if (search != searching) { searching = search; device.search(search) }

        if (Part.DECK in dirty) {
            val next = if (switching != null) deck.copy(pending = true) else buildDeck()
            if (next.copy(revision = deck.revision, cause = deck.cause) != deck) deck = next.copy(revision = deck.revision + 1, cause = if (asked) "asked" else "followed")
            if (going != null) mark(Part.RUN)
        }
        // 컴퓨터가 이어지거나 끊기고 앱의 목록이 바뀌면 넣을 수 있는 것도 달라진다.
        if (incoming != null && (Part.HOSTS in dirty || Part.LIBRARY in dirty || Part.PREFS in dirty || Part.EDIT in dirty)) mark(Part.INCOMING)
        asked = false
        watching?.shoot(deck.slots, now)
        saved.prefs.let { if (it != told) { told = it; device.prefs(it) } }
        hosts.values.any { it.peer.isUp }.let { if (it != linked) { linked = it; device.linked(it) } }
        if (!attached) { dirty.clear(); lazyAt = null; return }

        val late = due(lazyAt, now)
        if (late) lazyAt = null
        val fields = ArrayList<String>()
        for (part in dirty.toList()) {
            if (part.lazy && !late) { if (lazyAt == null) lazyAt = now + LAZY; continue }
            dirty -= part
            section(part, view, now, fields)
        }
        if (fields.isNotEmpty()) device.show(fields.joinToString(",", "{\"m\":\"state\",\"patch\":{", "}}"))
    }

    private fun section(part: Part, view: RouteView, now: Long, out: MutableList<String>) {
        fun <T> put(serializer: KSerializer<T>, value: T) {
            if (part in last && last[part] == value) return
            last[part] = value
            out += "\"${part.name.lowercase()}\":${json.encodeToString(serializer, value)}"
        }
        when (part) {
            Part.META -> put(Meta.serializer(), device.meta)
            Part.PREFS -> put(Prefs.serializer(), saved.prefs)
            Part.HOSTS -> put(ListSerializer(HostView.serializer()), hosts.values.map { h ->
                val r = h.record
                HostView(r.id, r.name, r.os, r.form, r.mark, h.link, h.control && h.peer.isUp, r.version, when (h.refusal) { "update_host" -> "host"; "update_tablet" -> "tablet"; else -> "none" })
            })
            Part.ROUTE -> put(RouteView.serializer(), view.copy(reason = routeReason(view)))
            Part.DECK -> put(DeckView.serializer(), deck)
            // 남은 시간은 화면이 스스로 센다. 끝나는 때가 달라졌을 때만 다시 보낸다.
            Part.RUN -> { val v = runView(now); val key = v?.copy(leftMs = going?.run?.until); if (part !in last || key != runKey) { runKey = key; put(RunView.serializer().nullable, v) } }
            Part.AGENTS -> put(ListSerializer(AgentUsage.serializer()), usage(now))
            Part.AUDIO -> put(AudioView.serializer(), Sound.view(target()?.state, hosts.values.filter { it.peer.isUp }.map { it.state }, named(route.reason)))
            Part.MONITOR -> put(Monitor.serializer(), Monitor(
                hosts.values.mapNotNull { h -> h.load.view(now)?.let { h.id to it } }.toMap(),
                hosts.values.flatMap { h -> h.nodes.map { RemoteNode("${h.id}/${it.id}", it.name, it.state, it.storage, it.detail, it.ageMs?.plus(now - h.nodesAt)) } }.distinctBy { it.name },
            ))
            Part.JOBS -> put(ListSerializer(JobView.serializer()), jobs.view(now) { hosts[it]?.peer?.isUp == true })
            Part.LIBRARY -> put(Library.serializer(), library())
            Part.EDIT -> put(EditView.serializer(), editView())
            Part.INCOMING -> put(Incoming.serializer().nullable, incoming?.let(::incomingView))
            Part.SETUP -> put(Setup.serializer(), Setup(onboarding.pairingView().let { it.copy(reason = named(it.reason)) }))
            Part.LOG -> put(ListSerializer(LogEntry.serializer()), commands.entriesView)
            Part.NOTICE -> put(Notice.serializer().nullable, notice)
        }
    }

    private fun runView(now: Long): RunView? = going?.let { g ->
        // 응답이 늦어 배열이 흐려진 동안에도 키는 그 자리에 있다.
        val r = g.run; val here = shown?.let { draft == null && g.on(it) } == true
        RunView(
            g.name, g.h.id, g.slot.label, g.slot.icon, g.slot.tone, g.slot.picture, g.place.cell.takeIf { here }, g.slot.steps!!, r.at,
            if (r.live) "running" else if (r.at == g.slot.steps.size) "done" else "stopped", r.reason, r.until?.let { (it - now).coerceAtLeast(0) },
        )
    }

    private fun library(): Library {
        val h = (libraryHost ?: shown?.host)?.let(hosts::get) ?: hosts.values.firstOrNull() ?: return Library(null, null, emptyList())
        fun view(ref: String, name: String, pack: String?, state: String, running: Boolean, link: String?): LibraryApp {
            val p = pack?.let(Packs.all::get); val key = "${h.id}|$ref"
            return LibraryApp(ref, name, h.iconOf(ref), state, running, p?.support ?: "template", link.takeIf { p?.support == "linked" }, saved.profiles[key]?.customKeys ?: 0, appLayout(key, pack).modes.size, saved.apps[key]?.at)
        }
        val here = h.state.apps.map { view(it.ref, it.name, it.pack, it.state, it.running, it.link) }
        // 컴퓨터에서 지웠거나 아직 목록을 받지 못한 앱의 배열도 찾을 수 있어야 한다.
        val known = here.mapTo(HashSet()) { it.ref }
        val kept = saved.apps.filterKeys { it.startsWith("${h.id}|") }.mapKeys { it.key.substringAfter('|') }.filterKeys { it !in known }.map { (ref, a) -> view(ref, a.name, a.pack, "excluded", false, null) }
        val dock = target()?.takeIf { it.canFocus && it.control }?.let { pc ->
            val apps = pc.state.apps.filter { it.running && it.state == "active" }
                .map { DockApp(it.ref, it.name, pc.iconOf(it.ref)) }
            AppDock(pc.id, pc.state.focus?.app?.ref, apps)
        }
        return Library(h.id, h.state.focus?.app?.ref, here + kept, homeSlots(h), dock)
    }

    private fun starters(d: Draft, actions: List<ActionView>): List<Starter> {
        if (d.app == COMMON || d.pack !== Packs.common || mode(d) != "edit" || page != 0) return emptyList()
        val usable = actions.filter { it.state == "ready" && it.only != "step" }.mapTo(HashSet()) { it.id }
        fun starter(id: String, second: String, fourth: String): Starter? {
            val changes = listOf(2 to second, 4 to fourth, 11 to "capture").mapNotNull { (n, action) ->
                val p = Place("edit", 0, n)
                val key = "common.$action"
                if (key !in usable || d.layout.custom(p) || d.layout.at(p)?.action == key) null else Starter.Change(n, key)
            }
            return if (changes.any { it.cell != 11 }) Starter(id, changes) else null
        }
        return listOfNotNull(starter("documents", "clipboard", "open"), starter("compare", "left", "right"))
    }

    private fun editView(): EditView {
        val d = draft
        val p = (d?.key ?: shown?.key)?.let { saved.profiles[it] }
        val actions = if (d != null) editActions(d) else emptyList()
        return EditView(
            active = d != null, canUndo = d?.canUndo ?: false, canRedo = d?.canRedo ?: false, dirty = d?.dirty ?: false,
            // 되돌리면 옛것과 내용이 같은 배열이 여럿일 수 있다. 지금 것은 가장 나중 하나다.
            versions = p?.versions.orEmpty().let { all -> val now = all.indexOfFirst { it.cells == (d?.cells ?: p?.cells) }; all.mapIndexed { i, v -> VersionView(v.id, v.at, v.summary, i == now) } },
            actions = actions, starters = if (d != null) starters(d, actions) else emptyList(),
            recording = recording?.let { Recording(it.place.cell, it.host, it.state, it.legend, it.reason) },
        )
    }

    /** 화면이 부를 주소를 돌려준다. 내용이 같으면 주소도 같다. 둘 곳이 없으면 주소도 주지 않는다. 열리지 않는 주소를 받은 화면은 앞의 그림까지 잃는다. */
    private fun picture(kind: String, data: String, type: String): String? {
        val bytes = try { java.util.Base64.getDecoder().decode(data) } catch (_: IllegalArgumentException) { return null }
        val name = "$kind/${Proof.hash(bytes).take(20)}.$type"
        if (!pictures.containsKey(name) && pictures.size >= PICTURES) return null
        pictures[name] = bytes
        return name
    }
    private fun retire(name: String) {
        retired += name
        while (retired.size > SPENT) retired.removeFirst().let { old -> if (old !in retired && hosts.values.none { it.uses(old) }) pictures -= old }
    }
    /** 장면 그림을 받아 볼 컴퓨터. 배열이 화면에 보이는 동안만이다. */
    private val watching: Host? get() = if (attached && awake) deck.hostId?.let(hosts::get)?.takeIf { it.peer.isUp } else null

    @Serializable private data class Finished(val ref: Int, val result: String, val reason: Reason?) { @Suppress("unused") val m = "result" }

    companion object {
        /** 기본 덱의 이름. 앞에 앱이 없거나 전용 배열이 없을 때 쓴다. */
        const val COMMON = "*"
        /** 기본 덱이 뜬 까닭: 앞에 앱이 없거나 사용자가 펼쳤다, 전용 배열이 없는 앱이 앞에 있다. 팩의 link가 이 이름으로 처음 보일 모드를 정한다. */
        private const val NOTHING = "none"
        private const val ANOTHER = "app"
        /** 교정을 다시 알려 준 뒤의 답을 가려내는 확인 요청의 이름 */
        private const val PARTS = 100
        private const val NAME = 24
        private const val QUIET = 120L
        private const val LAZY = 150L
        private const val SPENT = 6
        private const val PICTURES = 2000
        private const val REPEAT = 400L
        /** 끝난 연속 동작의 결과를 보이는 시간 */
        private const val LINGER = 1600L
        private const val BOUNCE = 600L
        private const val STOPPED = "run_stopped"
        private const val NEVER = Long.MIN_VALUE / 2
        private const val DAY = 86_400_000L
        private fun due(at: Long?, now: Long) = at != null && now >= at
    }
}
