package deck.host

import deck.core.Args
import deck.core.AudioReport
import deck.core.Chord
import deck.core.Focus
import deck.core.FromHost
import deck.core.Input
import deck.core.Limits
import deck.core.MapItem
import deck.core.Os
import deck.core.PackAction
import deck.core.Packs
import deck.core.ToHost
import kotlinx.serialization.Serializable

/** 사용자가 이 컴퓨터의 키보드로 기록했거나 승인한 단축키. ref가 null이면 어느 앱에서나 쓴다. */
@Serializable data class UserKey(val ref: String?, val chord: String, val label: String)

/**
 * 이 컴퓨터에서 앱 하나에 쓰는 동작표. 태블릿에 보내는 map과 실행 직전의 검사가 같은 값을 쓴다.
 * 화면에 보인 단축키와 실제로 보내는 단축키가 달라질 수 없다.
 */
class Keymap(val os: Os) {
    val user = LinkedHashMap<String, UserKey>()
    /** 앱의 키 설정에서 읽은 값. 동작 → 단축키. 값이 null이면 사용자가 그 단축키를 지웠다. */
    val changed = HashMap<String, String?>()
    /** 이 컴퓨터가 아직 허용하지 않아 할 수 없는 일(PackAction.host). 허용을 따로 받아야 하는 맥에만 있다. */
    val barred = HashSet<String>()
    /** 다른 프로그램이 전역 단축키로 먼저 가져가는 조합. 눌러도 앞에 있는 앱에 닿지 않고 그 프로그램이 움직인다. 알아낼 길이 있는 Windows에만 있다. */
    val taken = HashSet<String>()

    fun items(app: Focus.App?, linked: Boolean): Map<String, MapItem> {
        val own = app?.pack?.takeIf { app.state == "active" }?.let(Packs.all::get)
        val out = LinkedHashMap<String, MapItem>()
        // 떨어져서 조종하는 동작은 표에 없다. 앞에 있는 앱과 상관없고 지금 모습은 live가 알려 준다.
        for (p in listOfNotNull(own, Packs.common).distinct()) for ((name, a) in p.actions) if (!a.far) "${p.id}.$name".let { out[it] = item(it, app?.pack, linked && p === own)!! }
        for ((id, k) in user) if (k.ref == null || app?.state == "active" && k.ref == app.ref) out[id] = own(k)
        return out
    }
    /** 기록한 뒤에 규칙이 바뀌어 이제는 보내면 안 되는 조합일 수도 있다. */
    private fun own(k: UserKey) = if (Chord.parse(k.chord, os)?.blocked == false) MapItem(k.chord, "keys", label = k.label) else MapItem(null, "none", "unsupported_os", k.label)

    /** 문자 단축키로 보내거나 앱 안에서 실행하는 동작인가. 그러면 글자 칸과 한글 상태를 정확히 알아야 한다. */
    fun typing(id: String, pack: String?, linked: Boolean) = Packs.action(id)?.command != true && item(id, pack, linked)?.let(::typing) ?: false
    fun typing(i: MapItem) = i.via == "link" || i.via == "keys" && Chord.parse(i.chord!!, os)?.typing == true

    /** 이 동작을 pack의 앱에서 지금 어떤 방법으로 실행하는가. 모르는 동작이거나 표에 없는 동작이면 null */
    fun item(id: String, pack: String?, linked: Boolean): MapItem? {
        user[id]?.let { return own(it) }
        val a = Packs.action(id)?.takeUnless { it.far } ?: return null
        if (a.os != null && a.os != os.id) return MapItem(null, "none", "unsupported_os")
        a.host?.let { return if (it in barred) MapItem(null, "none", "permission_denied") else MapItem(null, "host") }
        if (Packs.absent(id, pack)) return MapItem(null, "none", "not_in_app")
        // 앱에서 바꿔 둔 단축키라도 읽을 수 없거나 보내면 안 되는 조합이면 없는 것으로 본다.
        val chord = (if (id in changed) changed[id] else Packs.chord(id, pack, os))?.takeIf { Chord.parse(it, os)?.blocked == false }
        return when {
            a.link && linked -> MapItem(chord, "link")
            // 사용자가 직접 기록한 단축키는 막지 않는다. 그 프로그램을 부리려고 만든 것일 수 있다.
            chord != null -> if (chord in taken) MapItem(chord, "none", "chord_taken") else MapItem(chord, "keys")
            else -> MapItem(null, "none", if (a.link) "link_needed" else "unsupported_os")
        }
    }
}

/** 실행 직전에 새로 읽은 이 컴퓨터의 상태 */
class Now(
    val focus: Focus, val input: Input,
    /** 키보드에서 지금 눌려 있는 수정 키 */
    val held: List<String> = emptyList(),
    /** 보관함의 앱 → 상태 */
    val apps: Map<String, String> = emptyMap(),
    val audio: AudioReport? = null,
    /** 최근 1초 동안 받은 명령 수 */
    val recent: Int = 0,
    /** 떨어져서 조종하는 앱의 팩 → 지금 모습 */
    val lives: Map<String, FromHost.Live> = emptyMap(),
    val spotifyRef: String = "windows:spotify",
)

sealed interface Verdict {
    /** via의 방법으로 실행한다. */
    data class Run(val via: String, val chord: Chord? = null) : Verdict
    /** key는 눌려 있어서 막은 수정 키 */
    data class No(val code: String, val key: String? = null) : Verdict
}

/**
 * 명령을 실행하기 직전의 마지막 검사. 태블릿이 이미 같은 조건을 봤어도 여기서 처음부터 다시 본다.
 * 하나라도 다르면 실행하지 않는다. contract/vectors/gate.json이 기준이다.
 */
class Gate(private val keymap: Keymap) {
    /** lease는 자격 검사의 결과. null이면 유효하다. */
    fun judge(a: ToHost.Action, lease: String?, now: Now): Verdict {
        if (lease != null) return Verdict.No(lease)
        if (now.recent >= Limits.ACTIONS_PER_SECOND) return Verdict.No("rate_limited")
        if (a.action.startsWith("host.")) return host(a.action, a.args, now)

        val known = Packs.action(a.action)?.takeIf { ':' !in a.action }
        if (known?.far == true) return far(known, a.action, a.args ?: Args(), now)
        val mine = keymap.user[a.action]
        if (known == null && !a.action.startsWith("user.")) return Verdict.No("update_host")
        if (known == null && mine == null) return Verdict.No("not_approved")
        val scope = known?.scope ?: if (mine!!.ref == null) "foreground" else "app"
        val focus = now.focus
        val app = focus.app

        if (scope != "host") {
            if (app == null || a.focus != focus.epoch) return Verdict.No("focus_changed")
            if (app.state == "blocked") return Verdict.No("app_blocked")
            if (scope == "app") {
                if (if (known != null) app.pack != a.action.substringBefore('.') else mine!!.ref != app.ref) return Verdict.No("focus_changed")
                if (app.state != "active") return Verdict.No("not_approved")
            }
            if (a.map != focus.map) return Verdict.No("keys_changed")
            // 열린 프로젝트가 없으면 받은 키를 버리는 앱이다. 사용자가 기록한 키는 바로 그 창에서 쓰려는 것일 수 있어 막지 않는다.
            if (known != null && scope == "app" && focus.link == "on" && focus.mode == null && Packs.all[app.pack]?.blank == true) return Verdict.No("no_project")
            if (known?.modes != null) when (focus.link) {
                "on" -> if (a.mode != focus.modeEpoch || mode(app.pack, focus.mode) !in known.modes!!) return Verdict.No("mode_changed")
                "lost" -> return Verdict.No("link_lost")
            }
        }

        val item = keymap.item(a.action, app?.pack, linked = focus.link == "on" && scope == "app")!!
        // 연동이 있어야만 하는 동작이다. 끊긴 것은 곧 돌아온다. 새로 깔라고 하지 않는다.
        item.code?.let { return Verdict.No(if (it == "link_needed" && focus.link == "lost") "link_lost" else it) }
        if (item.via == "host" && scope == "host") return Verdict.Run("host")

        now.input.lock?.let { return Verdict.No(it) }
        if (item.via == "host") return Verdict.Run("host")
        // 앱 안에서 실행해도 열려 있던 글자 칸은 쓰던 글자를 잃을 수 있다. 한글 상태와 눌린 수정 키는 상관없다.
        if (item.via == "link") return if (now.input.text) Verdict.No("text_input") else Verdict.Run("link")
        val chord = Chord.parse(item.chord!!, keymap.os) ?: return Verdict.No("unsupported_os")
        if (now.input.text && chord.typing && known?.command != true) return Verdict.No("text_input")
        if (now.input.ime && chord.composing && known?.command != true) return Verdict.No("ime_active")
        now.held.firstOrNull()?.let { return Verdict.No("modifiers_held", it) }
        return Verdict.Run("keys", chord)
    }

    private fun mode(pack: String?, state: String?) = Packs.all[pack]?.modes?.firstOrNull { state != null && state in it.link }?.id ?: ""

    /**
     * 떨어져서 조종하는 동작. 그 앱이 앞에 있는지, 글자를 쓰는 중인지, 어떤 키가 눌려 있는지는 상관없다. 그 앱의 연동이 알려 준 모습만 본다.
     * 뒤집으라는 말은 받지 않는다. 바라는 상태가 적혀 있어야 한다.
     */
    private fun far(known: PackAction, id: String, args: Args, now: Now): Verdict {
        val live = now.lives[id.substringBefore('.')]
        if (live == null || live.link == "none") return Verdict.No(live?.code ?: "link_off")
        if (live.link != "on") return Verdict.No(live.code ?: "link_lost")
        val item = live.items[id.substringAfter('.')]
        // 고르는 것에 붙은 까닭은 지금 내보낼 수 없다는 뜻이다. 다음에 내보내려고 올려 두는 것은 된다.
        item?.code?.takeIf { !known.list || args.on != false }?.let { return Verdict.No(it) }
        if ((known.list || known.lit != null) && args.on == null || known.list && args.ref == null) return Verdict.No("update_host")
        if (known.lit != null && item?.on == null) return Verdict.No("observing")
        if (known.list) {
            if (live.list.none { it.ref == args.ref }) return Verdict.No("choice_gone")
            // 다음에 내보내려고 올려 두는 자리는 그런 방식일 때만 있다.
            if (args.on == false && live.next == null) return Verdict.No("mode_changed")
        }
        return Verdict.Run("link")
    }

    private fun host(name: String, args: Args?, now: Now): Verdict {
        val a = args ?: Args()
        fun audio(ok: Boolean, code: String) = if (ok) Verdict.Run("audio") else Verdict.No(code)
        val o = now.audio?.output?.takeIf { it.ref == a.ref && it.gen == a.gen }
        return when (name) {
            "host.app.volume", "host.app.mute" -> {
                if (if (name == "host.app.volume") a.value !in 0..100 else a.on == null) Verdict.No("update_host")
                else audio(a.gen != null && now.audio?.output?.gen == a.gen && now.audio?.mixer?.any { it.ref == a.ref } == true, "endpoint_changed")
            }
            "host.spotify.previous", "host.spotify.play", "host.spotify.next" -> {
                val p = now.audio?.spotify
                audio(p != null && now.apps[now.spotifyRef] == "active" && p.gen == a.gen && when (name) {
                    "host.spotify.previous" -> p.previous
                    "host.spotify.next" -> p.next
                    else -> p.toggle && a.on != null
                }, "choice_gone")
            }
            "host.volume" -> if (a.value !in 0..100) Verdict.No("update_host") else if (o == null) Verdict.No("endpoint_changed") else audio(o.canVolume, "output_no_volume")
            "host.mute" -> if (a.on == null) Verdict.No("update_host") else if (o == null) Verdict.No("endpoint_changed") else audio(o.canMute, "output_no_volume")
            "host.mic" -> {
                val m = now.audio?.mic?.takeIf { it.ref == a.ref && it.gen == a.gen }
                if (a.on == null) Verdict.No("update_host") else if (m == null) Verdict.No("endpoint_changed") else audio(m.canMute, "mic_unreadable")
            }
            "host.output" -> if (now.audio?.switchable != true) Verdict.No("output_switch_unsupported") else audio(now.audio.choices.any { it.ref == a.ref }, "endpoint_changed")
            "host.output.open" -> Verdict.Run("host")
            "host.focus" -> if (now.apps[a.ref] == "active") Verdict.Run("host") else Verdict.No("not_approved")
            "host.open" -> if (now.apps[a.ref].let { it == "active" || it == "excluded" }) Verdict.Run("host") else Verdict.No("not_approved")
            else -> Verdict.No("update_host")
        }
    }
}
