@file:OptIn(kotlinx.serialization.ExperimentalSerializationApi::class)

package deck.core

import kotlinx.serialization.EncodeDefault
import kotlinx.serialization.EncodeDefault.Mode.NEVER
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement

// contract/deck-ui.ts의 상태와 의도. 이름과 값은 그 파일이 기준이다. 뜻은 그쪽 주석을 본다.
// 값이 없으면 null을 적는다. 그쪽에 ?가 붙었거나 그 갈래에 없는 필드만 뺀다(NEVER).

@Serializable data class Text(val ko: String, val en: String, @EncodeDefault(NEVER) val extra: Map<String, String>? = null) {
    fun of(lang: String): String = when (lang) { "ko" -> ko; "en" -> en; else -> extra?.get(lang)?.ifBlank { en } ?: en }
    constructor(both: String) : this(both, both)
}
@Serializable data class Reason(val code: String, @EncodeDefault(NEVER) val params: Map<String, String>? = null)

@Serializable data class Meta(val product: String, val version: String, val mode: String, val device: String, val hasVibrator: Boolean, val insets: Insets, val explore: Boolean = false, val dark: Boolean = false)
@Serializable data class Insets(val top: Float = 0f, val right: Float = 0f, val bottom: Float = 0f, val left: Float = 0f)

@Serializable data class Prefs(
    val lang: String = "ko",
    val theme: String = "preset",
    val legends: Boolean = false,
    val textScale: Double = 1.0,
    val motion: String = "system",
    val haptics: Boolean = true,
    val clickSound: Boolean = false,
    val dimAfterMin: Int = 0,
    val skin: String = "space",
    val railView: String = "auto",
    val keyLayout: String = "auto",
    val dock: Boolean = true,
) {
    val appearance: String get() = if (theme != "preset") theme else if (Presentation.skins[skin] == true) "dark" else "light"
    fun dark(system: Boolean) = when (appearance) { "auto" -> system; else -> appearance == "dark" }

    /** 모르는 값은 기본값으로 바꾼다. 다른 판이나 바깥에서 온 설정에 쓴다. */
    fun sane(): Prefs {
        val d = Prefs()
        return copy(
            keyLayout = keyLayout.takeIf { it in KEY_LAYOUTS } ?: d.keyLayout,
            railView = railView.takeIf { it in RAILS } ?: d.railView,
            skin = when (skin) {
                "glass" -> "space"
                "frost" -> "silver"
                "solid" -> if (theme == "light") "silver" else "space"
                else -> skin.takeIf { it in SKINS } ?: d.skin
            },
            lang = lang.takeIf { it in LANGS } ?: d.lang, theme = theme.takeIf { it in THEMES } ?: d.theme,
            textScale = textScale.takeIf { it in SCALES } ?: d.textScale, motion = motion.takeIf { it in MOTIONS } ?: d.motion, dimAfterMin = dimAfterMin.takeIf { it in DIMS } ?: d.dimAfterMin,
        )
    }
    /** 언어 말고는 모두 next의 것 */
    fun look(next: Prefs) = next.copy(lang = lang)
    /** from에서 to로 바꾼 것을 되돌린다. 그 뒤에 따로 바꾼 값은 그대로 둔다. */
    fun back(from: Prefs, to: Prefs): Prefs {
        fun <T> of(get: (Prefs) -> T) = get(if (get(this) == get(to)) from else this)
        return Prefs(lang, of { it.theme }, of { it.legends }, of { it.textScale }, of { it.motion }, of { it.haptics }, of { it.clickSound }, of { it.dimAfterMin }, of { it.skin }, of { it.railView }, of { it.keyLayout }, of { it.dock })
    }
    companion object {
        val LANGS = Presentation.languages
        val SKINS = Presentation.skins.keys
        val THEMES = setOf("preset", "auto", "light", "dark")
        val SCALES = setOf(1.0, 1.15, 1.3, 1.5)
        val MOTIONS = setOf("system", "reduced")
        val KEY_LAYOUTS = setOf("auto", "grid")
        val RAILS = setOf("auto", "performance", "tools")
        val DIMS = setOf(0, 5, 15, 30)
    }
}

@Serializable data class HostView(
    val id: String, val name: String, val os: String, val form: String, val mark: Int,
    val link: String, val control: Boolean, val version: String?, val outdated: String,
)

@Serializable enum class Phase {
    @SerialName("unpaired") UNPAIRED, @SerialName("observing") OBSERVING, @SerialName("controlling") CONTROLLING, @SerialName("delayed") DELAYED,
    @SerialName("switching") SWITCHING, @SerialName("waiting") WAITING,
}
@Serializable data class RouteView(
    val phase: Phase, val epoch: Int, val target: String?, val expected: String?, val from: String?, val reason: Reason?, val elapsedMs: Long,
)

@Serializable data class DeckView(
    val revision: Int, val cause: String, val hostId: String?, val app: DeckApp?, val pending: Boolean, val pinned: Boolean,
    val away: Away?, val home: Home?, val unregistered: Unregistered?, val blocked: Boolean, val modes: List<ModeTab>, val modeId: String?,
    val page: Int, val pages: Int, val slots: List<Slot>,
    @EncodeDefault(NEVER) val shape: String? = null,
)
@Serializable data class DeckApp(val ref: String, val name: Text, val link: String, val icon: String?, val palette: String?, val pack: String? = null)
@Serializable data class Away(val name: String, val canReturn: Boolean)
@Serializable data class Home(val back: String?)
@Serializable data class Unregistered(val appRef: String, val name: String)
@Serializable data class ModeTab(val id: String, val label: Text, val open: Boolean)
@Serializable data class Slot(
    val cell: Int, val token: String, val meaning: String, val actionId: String?, val label: Text, val icon: String, val tone: Int, val picture: String?, val view: String?, val legend: Legend,
    val emphasis: Boolean, val lit: String?, val gesture: String, val hold: Hold?, val double: Double?, val state: String, val reason: Reason?,
    @EncodeDefault(NEVER) val steps: List<StepView>? = null, @EncodeDefault(NEVER) val own: Own? = null,
) {
    @Serializable data class Own(@EncodeDefault(NEVER) val label: Text? = null, @EncodeDefault(NEVER) val icon: String? = null)
    @Serializable data class Hold(val kind: String, @EncodeDefault(NEVER) val action: String? = null, @EncodeDefault(NEVER) val label: Text? = null)
    @Serializable data class Double(val action: String, val label: Text)
    companion object { fun empty(cell: Int) = Slot(cell, "$cell|empty", "empty", null, Text(""), "", 0, null, null, Legend.NONE, false, null, "tap", null, null, "empty", null) }
}
@Serializable data class Legend(val kind: String, @EncodeDefault(NEVER) val keys: List<String>? = null) {
    companion object { val NONE = Legend("none"); val HOST = Legend("host"); val LINKED = Legend("linked") }
}

@Serializable data class StepView(val id: String, val label: Text, val icon: String, val tone: Int, val picture: String?, val view: String?, val legend: Legend, val reason: Reason?)
@Serializable data class RunView(
    val id: String, val hostId: String, val label: Text, val icon: String, val tone: Int, val picture: String?, val cell: Int?, val steps: List<StepView>,
    val step: Int, val state: String, val reason: Reason?, val leftMs: Long?,
)

@Serializable data class AudioView(val hostId: String?, val token: String, val output: Output, val mics: List<Mic>,
    val mixer: List<AudioReport.Channel>? = null, val spotify: AudioReport.Player? = null,
) {
    @Serializable data class Output(
        val state: String, val reason: Reason?, val name: String?, val kind: String, val shared: Boolean, val volume: Int?, val muted: Boolean?,
        val canVolume: Boolean, val canMute: Boolean, val choices: List<Choice>, val switchable: Boolean,
    )
    @Serializable data class Choice(val ref: String, val name: String, val kind: String, val current: Boolean)
    @Serializable data class Mic(val hostId: String, val token: String, val name: String?, val live: Boolean?, val controllable: Boolean, val reason: Reason?)
}

@Serializable data class Monitor(val hosts: Map<String, HostMetrics>, val nodes: List<RemoteNode>)
@Serializable data class LoadHistory(val cpu: List<Int?>, val gpu: List<Int?>)
@Serializable data class HostMetrics(
    val ageMs: Long?, val lead: String, val cpu: Int?, val gpu: Int?, val ramUsed: Double?, val ramTotal: Double?, val vramUsed: Double?, val vramTotal: Double?,
    val temp: Int?, val diskUsed: Int?, val history: LoadHistory,
)
@Serializable data class RemoteNode(val id: String, val name: String, val state: String, val storageUsed: Int?, val detail: Text?, val ageMs: Long?)
@Serializable data class AgentUsage(val id: String, val name: String, val ageMs: Long?, val limits: List<Agent.Limit>, val hostId: String? = null)
@Serializable data class JobView(
    val id: String, val hostId: String, val app: String, val kind: String, val state: String, val done: Int?, val total: Int?, val unit: String,
    val elapsedMs: Long?, val etaMs: Long?, val ageMs: Long,
)

@Serializable data class DockApp(val ref: String, val name: String, val icon: String?)
@Serializable data class AppDock(val hostId: String, val foreground: String?, val apps: List<DockApp>)
@Serializable data class Library(val hostId: String?, val foreground: String?, val apps: List<LibraryApp>, val home: List<HomeSlot> = emptyList(), val dock: AppDock? = null)
@Serializable data class HomeSlot(val cell: Int, val ref: String?, val locked: Boolean)
@Serializable data class Starter(val id: String, val changes: List<Change>) {
    @Serializable data class Change(val cell: Int, val action: String)
}
@Serializable data class LibraryApp(
    val ref: String, val name: String, val icon: String?, val state: String, val running: Boolean, val support: String, val linkState: String?,
    val customKeys: Int, val modes: Int, val savedAt: Long?,
)

@Serializable data class EditView(
    val active: Boolean, val canUndo: Boolean, val canRedo: Boolean, val dirty: Boolean, val versions: List<VersionView>, val actions: List<ActionView>, val recording: Recording?, val starters: List<Starter> = emptyList(),
)
@Serializable data class VersionView(val id: String, val at: Long, val summary: Text, val current: Boolean)
@Serializable data class ActionView(val id: String, val label: Text, val icon: String, val tone: Int, val picture: String?, val legend: Legend, val group: Text, val gesture: String, val state: String, val reason: Reason?, @EncodeDefault(NEVER) val only: String? = null)
@Serializable data class Recording(val cell: Int, val hostId: String, val state: String, val legend: Legend?, val reason: Reason?)

/** 가져오려고 고른 파일 */
@Serializable data class Incoming(val layouts: List<Item>, val same: Int, val left: List<Left>, val prefs: Look) {
    @Serializable data class Item(
        val id: String, val hostId: String, val name: Text, val icon: String?, val palette: String?, val changed: Int, val keys: List<Key>,
        val replaces: Boolean, val adds: Boolean, val shortcuts: List<Shortcut>,
    )
    @Serializable data class Key(val label: Text, val icon: String, val tone: Int, val picture: String?)
    @Serializable data class Shortcut(val label: String, val legend: Legend)
    @Serializable data class Left(val name: Text, val os: String, val reason: Reason)
    /** 달라지는 설정만 적는다. */
    @Serializable data class Look(
        @EncodeDefault(NEVER) val theme: String? = null, @EncodeDefault(NEVER) val legends: Boolean? = null, @EncodeDefault(NEVER) val textScale: Double? = null, @EncodeDefault(NEVER) val motion: String? = null,
        @EncodeDefault(NEVER) val haptics: Boolean? = null, @EncodeDefault(NEVER) val clickSound: Boolean? = null, @EncodeDefault(NEVER) val dimAfterMin: Int? = null,
        @EncodeDefault(NEVER) val skin: String? = null, @EncodeDefault(NEVER) val railView: String? = null,
        @EncodeDefault(NEVER) val keyLayout: String? = null, @EncodeDefault(NEVER) val dock: Boolean? = null,
    ) {
        companion object {
            fun of(now: Prefs, next: Prefs): Look {
                fun <T> new(get: (Prefs) -> T) = get(next).takeIf { it != get(now) }
                return Look(new { it.theme }, new { it.legends }, new { it.textScale }, new { it.motion }, new { it.haptics }, new { it.clickSound }, new { it.dimAfterMin }, new { it.skin }, new { it.railView }, new { it.keyLayout }, new { it.dock })
            }
        }
    }
    companion object { const val KEYS = 12 }
}

@Serializable data class Setup(val pairing: PairingView)
@Serializable data class PairingView(
    val step: String, val nearby: List<Nearby>, val hostId: String?, val hostName: String?, val hostOs: String?, val code: String?, val accepted: Boolean, val reason: Reason?,
)
@Serializable data class Nearby(val key: String, val name: String, val os: String)
@Serializable data class LogEntry(val id: String, val at: Long, val hostId: String, val app: String?, val label: Text, val result: String, val reason: Reason?)
@Serializable data class Notice(val id: String, val text: Text, val action: NoticeAction?, val tone: String, val ttlMs: Long)
@Serializable data class NoticeAction(val id: String, val label: Text)

// ── 의도 ──

@Serializable sealed interface Intent {
    @Serializable @SerialName("ready") data object Ready : Intent
    @Serializable @SerialName("drawn") data object Drawn : Intent
    @Serializable @SerialName("press") data class Press(val ref: Int, val cell: Int, val token: String, val gesture: String) : Intent
    @Serializable @SerialName("run.stop") data object RunStop : Intent
    @Serializable @SerialName("mode") data class Mode(val id: String) : Intent
    @Serializable @SerialName("page") data class Page(val page: Int) : Intent
    @Serializable @SerialName("home") data class Home(val on: Boolean) : Intent
    @Serializable @SerialName("pin") data class Pin(val on: Boolean) : Intent
    @Serializable @SerialName("pin.return") data object PinReturn : Intent
    @Serializable @SerialName("route.pick") data class RoutePick(val hostId: String) : Intent
    @Serializable @SerialName("route.refresh") data object RouteRefresh : Intent
    @Serializable @SerialName("channel.volume") data class ChannelVolume(val token: String, val ref: String, val value: Int) : Intent
    @Serializable @SerialName("channel.mute") data class ChannelMute(val token: String, val ref: String, val on: Boolean) : Intent
    @Serializable @SerialName("spotify") data class Spotify(val token: String, val gen: Long, val command: String, val on: Boolean? = null) : Intent
    @Serializable @SerialName("volume") data class Volume(val token: String, val value: Double, val final: Boolean) : Intent
    @Serializable @SerialName("mute") data class Mute(val token: String, val on: Boolean) : Intent
    @Serializable @SerialName("mic") data class Mic(val token: String, val live: Boolean) : Intent
    @Serializable @SerialName("output") data class Output(val token: String, val ref: String) : Intent
    @Serializable @SerialName("output.settings") data object OutputSettings : Intent
    @Serializable @SerialName("capture") data object Capture : Intent
    @Serializable @SerialName("library.host") data class LibraryHost(val hostId: String) : Intent
    @Serializable @SerialName("app.focus") data class AppFocus(val hostId: String, val epoch: Int, val ref: String) : Intent
    @Serializable @SerialName("app.open") data class AppOpen(val hostId: String, val ref: String) : Intent
    @Serializable @SerialName("app.place") data class AppPlace(val hostId: String, val ref: String, val cell: Int, val before: String, val from: Int) : Intent
    @Serializable @SerialName("app.add") data class AppAdd(val hostId: String, val ref: String) : Intent
    @Serializable @SerialName("app.exclude") data class AppExclude(val hostId: String, val ref: String) : Intent
    @Serializable @SerialName("app.block") data class AppBlock(val hostId: String, val ref: String) : Intent
    @Serializable @SerialName("app.restore") data class AppRestore(val hostId: String, val ref: String) : Intent
    @Serializable @SerialName("app.purge") data class AppPurge(val hostId: String, val ref: String) : Intent
    @Serializable @SerialName("edit.begin") data object EditBegin : Intent
    @Serializable @SerialName("edit.commit") data object EditCommit : Intent
    @Serializable @SerialName("edit.discard") data object EditDiscard : Intent
    @Serializable @SerialName("edit.starter") data class EditStarter(val starter: Starter) : Intent
    @Serializable @SerialName("edit.undo") data object EditUndo : Intent
    @Serializable @SerialName("edit.redo") data object EditRedo : Intent
    @Serializable @SerialName("edit.swap") data class EditSwap(val a: Int, val b: Int) : Intent
    @Serializable @SerialName("edit.assign") data class EditAssign(val cell: Int, val actionId: String?) : Intent
    @Serializable @SerialName("edit.steps") data class EditSteps(val cell: Int, val steps: List<String>) : Intent
    @Serializable @SerialName("edit.style") data class EditStyle(val cell: Int, val label: String? = null, val icon: String? = null) : Intent
    @Serializable @SerialName("edit.gesture") data class EditGesture(val cell: Int, val hold: String, val double: String?) : Intent
    @Serializable @SerialName("edit.record") data class EditRecord(val cell: Int, val label: String) : Intent
    @Serializable @SerialName("edit.record.cancel") data object EditRecordCancel : Intent
    @Serializable @SerialName("edit.reset") data object EditReset : Intent
    @Serializable @SerialName("edit.restore") data class EditRestore(val version: String) : Intent
    @Serializable @SerialName("pref") data class Pref(val key: String, val value: JsonElement) : Intent
    @Serializable @SerialName("host.rename") data class HostRename(val hostId: String, val name: String) : Intent
    @Serializable @SerialName("host.forget") data class HostForget(val hostId: String) : Intent
    @Serializable @SerialName("export") data object Export : Intent
    @Serializable @SerialName("import") data object Import : Intent
    @Serializable @SerialName("import.apply") data class ImportApply(val layouts: List<String>, val prefs: Boolean) : Intent
    @Serializable @SerialName("import.cancel") data object ImportCancel : Intent
    @Serializable @SerialName("pair.open") data object PairOpen : Intent
    @Serializable @SerialName("pair.scan") data object PairScan : Intent
    @Serializable @SerialName("pair.nearby") data class PairNearby(val key: String) : Intent
    @Serializable @SerialName("pair.accept") data object PairAccept : Intent
    @Serializable @SerialName("pair.cancel") data object PairCancel : Intent
    @Serializable @SerialName("notice.action") data class NoticeAct(val id: String) : Intent
    @Serializable @SerialName("notice.close") data class NoticeClose(val id: String) : Intent
    @Serializable @SerialName("feel") data class Feel(val kind: String) : Intent
}
