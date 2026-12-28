package deck.host

import deck.core.Args
import deck.core.AudioReport
import deck.core.FromHost
import deck.core.HostCard
import deck.core.Input
import deck.core.Metrics
import deck.core.Packs
import deck.core.ToHost
import kotlin.random.Random

/**
 * 흉내 낸 컴퓨터. 키를 실제로 누르지 않고 무엇이, 언제, 어떤 창에서 실행됐는지 적는다.
 * 물리적인 허브의 자리는 [hub], 운영체제가 알아챈 상태는 [devices]다. 둘 사이의 시차는 부르는 쪽이 만든다.
 */
class SimPc(val id: String, val os: String, val name: String, private val clock: () -> Long, private val rng: Random) : Machine {
    /** owner는 이 대화상자가 딸린 창 */
    class Window(val ref: String, val name: String, val pack: String?, var link: String = "none", var mode: String? = null, private val owner: Window? = null) { val root: Window get() = owner?.root ?: this }
    data class Executed(
        val at: Long, val id: Int, val action: String, val via: String, val chord: String?, val value: Any?,
        val app: String?, val mode: String?, val text: Boolean, val lock: String?, val hub: Boolean, val args: Args? = null, val window: Window? = null,
    )

    // 물리
    var hub = false
    /** 운영체제가 본 허브 */
    var seenHub = false
    var receiver = true
    /** 연결 상태 */
    var addresses = listOf("192.168.0.${if (os == "windows") 10 else 20}:47611")

    // 화면
    val windows = ArrayList<Window>()
    var front: Window? = null
    var text = false; var ime = false; var lock: String? = null; var held = emptyList<String>()
    var screenState = "ready"
    var installed: List<Seen> = listOf(
        Seen("$os:blender", "Blender", "blender", false, link = "wait"), Seen("$os:chrome", "Chrome", "chrome", true), Seen("$os:notes", "Notes", null, true),
        Seen("$os:resolve", "DaVinci Resolve", "resolve", false, link = "wait"),
        if (os == "windows") Seen("$os:explorer", "파일 탐색기", "files", true) else Seen("$os:finder", "Finder", "files", true),
    )

    // 소리. 공유 스피커가 오가면 기본 출력과 별칭이 바뀐다.
    var volume = 40; var muted = false; var micLive = true
    /** 허브가 와도 스피커는 아직 나타나지 않는다. */
    var speakerLate = false
    var desktopSpeaker = false
    /** 정해진 기본 출력이 없다. 고를 수 있는 컴퓨터(macOS)에서는 다른 것을 고르면 그것으로 소리가 난다. */
    var silent = false; var switchable = false
    private var outputGen = 1L
    private var hadSpeaker = false
    /** 사용자가 컴퓨터에 달린 소리 장치를 골랐다. */
    private var builtIn = false
    /** 이어폰을 꽂아 두었다. 고를 수 있는 것이 하나 더 있을 뿐, 소리가 저절로 옮겨 가지는 않는다. */
    var headset = false
    fun pick(ref: String) { silent = false; builtIn = ref == "i"; outputGen++ }

    /** 떨어져서 조종하는 앱(OBS)의 지금 모습. 처음에는 연동을 켜지 않았다. */
    var live = FromHost.Live("obs", "none", "link_off", emptyMap(), emptyList(), null, null)
    /** 장면의 모습. null이면 찍을 수 없다. */
    var scenery: (String) -> String? = { JPEG }
    /** 앱의 그림 */
    var artwork: (String) -> String? = { ref -> PIXEL.takeIf { !ref.endsWith("notes") } }

    val executed = ArrayList<Executed>()
    var asked: Ask? = null; private set
    /** 실행한 뒤 상태가 달라졌음을 알린다(운영체제의 알림을 흉내 낸다). */
    var touched: () -> Unit = {}
    /** 실행하는 바로 그 순간을 지켜본다. */
    var spied: (Executed) -> Unit = {}
    /** 다음 실행에서 운영체제가 입력을 막는다. */
    var refuse = false
    /** 앱을 켜라고 해도 창이 뜨지 않는다. */
    var stuck = false

    /** 지금 창보다 먼저 앞에 있던 창 */
    private var earlier: Window? = null
    fun open(w: Window): Window { if (w !in windows) windows += w; if (w !== front) earlier = front; front = w; return w }
    private fun open(ref: String): Boolean { val app = installed.firstOrNull { it.ref == ref } ?: return false; open(windows.firstOrNull { it.ref == ref } ?: Window(ref, app.name, app.pack)); touched(); return true }
    /** OBS를 깔고 연동을 켠다. running이 아니면 꺼져 있다. */
    fun obs(vararg scenes: String = arrayOf("대기 화면", "게임", "카메라"), running: Boolean = true) {
        installed = installed.filter { it.pack != "obs" } + Seen(if (os == "windows") "windows:obs64" else "macos:obs-studio", "OBS Studio", "obs", running, link = if (running) "on" else "wait")
        val list = scenes.map { FromHost.Live.Choice("scene-" + it.hashCode().toUInt(), it) }
        live = live.copy(link = if (running) "on" else "lost", code = if (running) null else "app_closed", list = list, now = list.firstOrNull()?.ref.takeIf { running }, next = null, items = if (running) TOGGLES.associateWith { FromHost.Live.Item(false, null) } else emptyMap())
        settleObs()
    }
    /** 지금 할 수 없는 까닭을 다시 셈한다. 진짜 컴퓨터에서는 연동이 알려 준다. */
    private fun settleObs() {
        if (live.link != "on") return
        val was = live.items; fun on(name: String) = was[name]?.on == true
        val codes = mapOf(
            "pause" to "not_recording".takeIf { !on("record") }, "chapter" to if (!on("record")) "not_recording" else "record_paused".takeIf { on("pause") },
            "replaySave" to if (on("pause")) "record_paused" else "replay_off".takeIf { !on("replay") }, "transition" to "studio_off".takeIf { live.next == null },
        )
        live = live.copy(items = was + codes.mapValues { (name, code) -> FromHost.Live.Item(was[name]?.on, code) })
    }
    private fun runObs(name: String, args: Args) {
        val on = args.on == true
        live = when (name) {
            "scene" -> if (!on) live.copy(next = args.ref) else live.copy(now = args.ref, next = if (live.next == null) null else live.now)
            "transition" -> live.copy(now = live.next, next = live.now)
            "studio" -> live.copy(next = if (on) live.now else null)
            else -> live
        }
        if (name in TOGGLES) live = live.copy(items = live.items + (name to FromHost.Live.Item(on, null)) + if (name == "record") mapOf("pause" to FromHost.Live.Item(false, null)) else emptyMap())
        settleObs()
    }

    override val card = HostCard(id, name, os, if (os == "windows") "desktop" else "laptop", "1.0.0")
    override fun now() = clock()
    override fun wall() = 1_750_000_000_000 + clock()
    override fun lang() = "ko"
    override fun network() = "ready"
    override fun random(): String = buildString { repeat(24) { append(ALPHABET[rng.nextInt(ALPHABET.length)]) } }
    override fun addresses() = addresses
    override fun features() = listOf("host.focus")

    override fun devices(): List<UsbNode> = OWN + if (!seenHub) emptyList() else SHARED.filter { receiver || "keyboard" !in it.kinds }
    override fun screen() = screenState
    override fun front(): Front? = front?.takeIf { screenState == "ready" }?.let { Front(it, it.ref, it.name, it.pack, it.link, it.mode, it.root) }
    override fun input(exact: Boolean) = Input(text, ime, lock)
    override fun held() = held

    override fun audio(): Heard {
        val speaker = desktopSpeaker || seenHub && !speakerLate
        if (speaker != hadSpeaker) { hadSpeaker = speaker; outputGen++; builtIn = false }
        val output = if (silent) null else if (speaker && !builtIn) AudioReport.Output("s", outputGen, "Shared Speaker", "speaker", false, volume, muted, canVolume = true, canMute = true)
        else AudioReport.Output("i", outputGen, "Built-in", if (os == "windows") "display" else "speaker", false, volume, muted, canVolume = os != "windows", canMute = true)
        val node = SPEAKER.takeIf { speaker }
        return Heard(AudioReport(output, "none", listOf(AudioReport.Choice("i", "Built-in", "speaker")) + (if (speaker) listOf(AudioReport.Choice("s", "Shared Speaker", "speaker")) else emptyList()) + if (headset) listOf(AudioReport.Choice("h", "Headset", "headphones")) else emptyList(), switchable, AudioReport.Mic("m", 1, "Mic", micLive, true)), node, setOfNotNull(node))
    }
    override fun apps() = installed.map { s -> val open = windows.filter { it.ref == s.ref }; Seen(s.ref, s.name, s.pack, s.running || open.isNotEmpty(), s.icon, if (open.any { it.link == "on" }) "on" else s.link) }
    override fun icon(ref: String) = artwork(ref)
    override fun shot(pack: String, ref: String, done: (String?) -> Unit) = done(scenery(ref))
    override fun metrics() = Metrics(rng.nextInt(100), null, listOf(8.0, 32.0), null, null, 50)

    /** 켜 두면 실행한 결과를 바로 알리지 않고 [late]에 모은다. */
    var slow = false
    val late = ArrayList<() -> Unit>()

    override fun execute(how: Verdict.Run, a: ToHost.Action, done: (Done) -> Unit) { val r = run(how, a); if (slow) late += { done(r) } else done(r) }
    private fun run(how: Verdict.Run, a: ToHost.Action): Done {
        val w = front; val last = earlier?.takeIf { it in windows }
        if (a.action == "common.last" && last == null) return Done("cancelled", "no_window")
        executed += Executed(clock(), a.id, a.action, how.via, how.chord?.text, a.args?.value ?: a.args?.on ?: a.args?.ref, w?.ref, w?.mode, text, lock, seenHub, a.args, w?.root)
        spied(executed.last())
        if (refuse) { refuse = false; return Done("failed", "send_blocked") }
        when (a.action) {
            "host.volume" -> { volume = a.args!!.value!!; touched() }
            "host.mute" -> { muted = a.args!!.on!!; touched() }
            "host.mic" -> { micLive = a.args!!.on!!; touched() }
            "host.output" -> { pick(a.args!!.ref!!); touched() }
            "host.focus" -> {
                val ref = a.args!!.ref!!
                if (apps().none { it.ref == ref && it.running }) return Done("cancelled", "app_closed")
                if (stuck || !open(ref)) return Done("failed", "app_refused")
            }
            "host.open" -> {
                if (stuck) return Done(if (installed.any { it.ref == a.args!!.ref }) "sent" else "failed", null)
                if (!open(a.args!!.ref!!)) return Done("failed", "app_refused")
            }
            "common.folder" -> installed.firstOrNull { it.pack == "files" }?.let { open(it.ref) }
            "common.last" -> { open(last!!); touched() }
            "obs.record", "obs.pause", "obs.stream", "obs.replay", "obs.virtualCamera", "obs.studio", "obs.muteSound", "obs.muteMic", "obs.hideCamera", "obs.scene", "obs.transition" -> { runObs(a.action.removePrefix("obs."), a.args ?: Args()); touched() }
            // 연동이 있는 앱은 모드를 실제로 바꾼다.
            "blender.editMode" -> if (how.via == "link") { w!!.mode = if (w.mode == "EDIT_MESH") "OBJECT" else "EDIT_MESH"; touched() }
        }
        return Done(if (how.via == "keys") "sent" else "done")
    }
    override fun ask(what: Ask?) { asked = what }

    companion object {
        private const val ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
        private const val PIXEL = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        /** 점 하나짜리 JPEG */
        const val JPEG = "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wAALCAABAAEBAREA/8QAFAABAAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AVN//2Q=="
        private val TOGGLES = listOf("studio", "record", "pause", "stream", "replay", "virtualCamera", "muteSound", "muteMic", "hideCamera")
        private const val SPEAKER = "1-4.2.2:SP"
        /** 공유 키보드와 이 컴퓨터만의 키보드 */
        const val KEYBOARD = "1-4.2.1:KB"
        const val OWN_KEYBOARD = "1-9:IK"
        private val OWN = listOf(UsbNode(OWN_KEYBOARD, null, "IK", setOf("keyboard")), UsbNode("1-7:CM", null, "CM", emptySet()))
        private val SHARED = listOf(
            UsbNode("1-4:HA", null, "HA", setOf("hub")), UsbNode("1-4.2:HB", "1-4:HA", "HB", setOf("hub")),
            UsbNode(KEYBOARD, "1-4.2:HB", "KB", setOf("keyboard", "mouse")), UsbNode(SPEAKER, "1-4.2:HB", "SP", setOf("speaker")), UsbNode("1-4.2.3:TB", "1-4.2:HB", "TB", setOf("tablet")),
        )
        init { check("blender.editMode".let { Packs.action(it) } != null) }
    }
}
