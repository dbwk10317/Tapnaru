package deck.core

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonPrimitive

// contract/protocol.ts의 메시지. 이름과 값은 그 파일이 기준이다. 뜻은 그쪽 주석을 본다.

object Limits {
    const val MESSAGE_BYTES = 65536
    const val LEASE = 900L
    const val EPOCHS = 1_000_000_000
    const val RENEW = 250L
    const val MARGIN = 100L
    const val BEAT = 1000L
    const val SILENT = 3000L
    const val PAIR = 120_000L
    const val CONFIRM = 20_000L
    const val RECORD = 20_000L
    const val RESULT = 3000L
    const val ACTIONS_PER_SECOND = 40
    const val RESULTS = 64
    const val SHORTCUTS = 200

    // 컴퓨터 쪽
    const val HELLO_BYTES = 4096
    const val HELLO = 5000L
    const val STRANGERS = 8
    const val SPEAKER = 8000L
    const val SETTLE = 700L
    const val CAL = 900_000L
    const val WINDOWS = 32
}
/** 떨어져서 조종하는 앱의 모습(규약의 LIVE_LIMITS). 장면의 수, 이름의 길이, 그림의 크기(base64 글자 수)와 찍는 법 */
object LiveLimits {
    const val LIST = 100
    const val NAME = 48
    const val SHOT = 45_000
    /** 아무것도 비치지 않은 그림의 크기. 이보다 크지 않으면 보여 줄 것이 없다. */
    const val BLANK = 4400
    const val SHOT_HEIGHT = 288
    const val SHOT_QUALITY = 60
}

@Serializable data class HostCard(val id: String, val name: String, val os: String, val form: String, val version: String)

/** 형식에 맞지 않는 메시지. 받은 쪽은 그 연결을 끊는다. */
class BadMessage(message: String, cause: Throwable? = null) : Exception(message, cause)

@Serializable sealed interface FromHost {
    @Serializable @SerialName("challenge") data class Challenge(val v: List<Int>, val host: String, val nonce: String) : FromHost
    @Serializable @SerialName("reject") data class Reject(val code: String) : FromHost
    @Serializable @SerialName("pair.commit") data class PairCommit(val commit: String) : FromHost
    @Serializable @SerialName("pair.reveal") data class PairReveal(val nonce: String) : FromHost
    @Serializable @SerialName("paired") data object Paired : FromHost
    @Serializable @SerialName("welcome") data class Welcome(val session: String, val role: String, val epoch: Int, val host: HostCard, val addresses: List<String>, val features: List<String>) : FromHost
    @Serializable @SerialName("context") data class Context(
        val seq: Long, val full: Boolean, val probe: String? = null, val usb: Usb? = null, val screen: String? = null, val paused: Boolean? = null,
        val focus: Focus? = null, val input: Input? = null, val audio: AudioReport? = null,
    ) : FromHost
    @Serializable @SerialName("map") data class ActionMap(val ref: String?, val rev: Int, val items: Map<String, MapItem>) : FromHost
    @Serializable @SerialName("info") data class Info(val metrics: Metrics? = null, val jobs: List<Job>? = null, val nodes: List<Node>? = null, val agents: List<Agent>? = null) : FromHost
    @Serializable @SerialName("apps") data class Apps(val rev: Int, val part: Int, val parts: Int, val items: List<App>) : FromHost
    @Serializable @SerialName("icon") data class Icon(val ref: String, val png: String?) : FromHost
    @Serializable @SerialName("live") data class Live(
        val pack: String, val link: String, val code: String?, val items: Map<String, Item>, val list: List<Choice>, val now: String?, val next: String?,
    ) : FromHost {
        @Serializable data class Item(val on: Boolean?, val code: String?)
        @Serializable data class Choice(val ref: String, val name: String)
    }
    @Serializable @SerialName("shot") data class Shot(val pack: String, val ref: String, val jpg: String?) : FromHost
    @Serializable @SerialName("lease.confirm") data class LeaseConfirm(val epoch: Int, val key: String, val ms: Long) : FromHost
    @Serializable @SerialName("lease.challenge") data class LeaseChallenge(val epoch: Int, val nonce: String) : FromHost
    @Serializable @SerialName("lease.refused") data class LeaseRefused(val epoch: Int, val code: String) : FromHost
    @Serializable @SerialName("lease.ended") data class LeaseEnded(val epoch: Int, val code: String) : FromHost
    @Serializable @SerialName("result") data class ActionResult(val id: Int, val state: String, val code: String?, val key: String? = null, val us: Long? = null) : FromHost
    @Serializable @SerialName("record.state") data class RecordState(val req: Int, val state: String, val chord: String?, val action: String?, val code: String?) : FromHost
    @Serializable @SerialName("cal.report") data class CalReport(
        val run: String, val leg: Int, val settled: Boolean, val gained: CalCount, val lost: CalCount,
        val hub: Boolean?, val keyboard: Boolean?, val speaker: Boolean?, val tablet: Boolean?,
    ) : FromHost
    @Serializable @SerialName("activity") data object Activity : FromHost
    @Serializable @SerialName("beat") data object Beat : FromHost
    @Serializable @SerialName("bye") data class Bye(val code: String) : FromHost

    companion object {
        private val known = setOf(
            "challenge", "reject", "pair.commit", "pair.reveal", "paired", "welcome", "context", "map", "info", "live", "apps", "icon", "shot",
            "lease.confirm", "lease.challenge", "lease.refused", "lease.ended", "result", "record.state", "cal.report", "activity", "beat", "bye",
        )

        /** 모르는 종류면 null. 형식이 다르면 [BadMessage]. */
        fun read(text: String): FromHost? {
            if (over(text, Limits.MESSAGE_BYTES)) throw BadMessage("너무 큰 메시지")
            if (!sound(text)) throw BadMessage("읽을 수 없음")
            try {
                val o = json.parseToJsonElement(text) as? JsonObject ?: throw BadMessage("객체가 아님")
                val t = o["t"]?.jsonPrimitive?.content ?: throw BadMessage("종류가 없음")
                if (t !in known) return null
                return wire.decodeFromJsonElement(serializer(), o)
            } catch (e: IllegalArgumentException) {
                throw BadMessage("읽을 수 없음", e)
            }
        }
    }
}

@Serializable data class Usb(val cal: String?, val gen: Long, val hub: String, val keyboard: String)
@Serializable data class Focus(val epoch: Long, val window: Long, val app: App?, val link: String, val mode: String?, val modeEpoch: Long, val map: Int) {
    @Serializable data class App(val ref: String, val name: String, val pack: String?, val state: String)
}
@Serializable data class Input(val text: Boolean, val ime: Boolean, val lock: String?)
@Serializable data class MapItem(val chord: String?, val via: String, val code: String? = null, val label: String? = null)
@Serializable data class AudioReport(val output: Output?, val speaker: String, val choices: List<Choice>, val switchable: Boolean, val mic: Mic?,
    val mixer: List<Channel>? = null, val spotify: Player? = null,
) {
    @Serializable data class Channel(val ref: String, val name: String, val volume: Int, val muted: Boolean)
    @Serializable data class Player(val gen: Long, val title: String, val artist: String, val playing: Boolean, val previous: Boolean, val toggle: Boolean, val next: Boolean, val elapsedSec: Int? = null, val durationSec: Int? = null)
    @Serializable data class Output(
        val ref: String, val gen: Long, val name: String, val kind: String, val shared: Boolean, val volume: Int?, val muted: Boolean?, val canVolume: Boolean, val canMute: Boolean,
    )
    @Serializable data class Choice(val ref: String, val name: String, val kind: String)
    @Serializable data class Mic(val ref: String, val gen: Long, val name: String, val live: Boolean?, val canMute: Boolean)
}
@Serializable data class Metrics(val cpu: Int?, val gpu: Int?, val ram: List<Double>?, val vram: List<Double>?, val temp: Int?, val disk: Int?)
@Serializable data class Job(
    val id: String, val app: String, val kind: String, val state: String, val done: Int?, val total: Int?, val unit: String, val elapsedMs: Long?, val ageMs: Long,
)
@Serializable data class Node(val id: String, val name: String, val state: String, val storage: Int?, val detail: Text?, val ageMs: Long?)
@Serializable data class App(val ref: String, val name: String, val pack: String?, val icon: Boolean, val state: String, val running: Boolean, val link: String?)
@Serializable data class CalCount(val hub: Int, val keyboard: Int, val mouse: Int, val speaker: Int, val other: Int)

@Serializable sealed interface ToHost {
    @Serializable @SerialName("hello") data class Hello(val v: List<Int>, val tablet: String, val name: String, val app: String, val proof: String) : ToHost
    @Serializable @SerialName("pair") data class Pair(val v: List<Int>, val tablet: String, val name: String, val app: String, val key: String, val token: String?, val proof: String) : ToHost
    @Serializable @SerialName("pair.nonce") data class PairNonce(val nonce: String) : ToHost
    @Serializable @SerialName("pair.accept") data object PairAccept : ToHost
    @Serializable @SerialName("resync") data object Resync : ToHost
    @Serializable @SerialName("probe") data class Probe(val id: String) : ToHost
    @Serializable @SerialName("want") data class Want(val metrics: Boolean, val activity: Boolean, val skin: String? = null, val dark: Boolean? = null) : ToHost
    @Serializable @SerialName("beat") data object Beat : ToHost
    @Serializable @SerialName("lease.request") data class LeaseRequest(val epoch: Int, val basis: String) : ToHost
    @Serializable @SerialName("lease.answer") data class LeaseAnswer(val epoch: Int, val nonce: String) : ToHost
    @Serializable @SerialName("lease.release") data class LeaseRelease(val epoch: Int) : ToHost
    @Serializable @SerialName("action") data class Action(
        val id: Int, val epoch: Int, val nonce: String, val action: String, val focus: Long? = null, val mode: Long? = null, val map: Int? = null, val args: Args? = null,
    ) : ToHost
    @Serializable @SerialName("app.set") data class AppSet(val ref: String, val state: String) : ToHost
    @Serializable @SerialName("icon.get") data class IconGet(val ref: String) : ToHost
    @Serializable @SerialName("shot.get") data class ShotGet(val pack: String, val ref: String) : ToHost
    @Serializable @SerialName("record") data class Record(val req: Int, val ref: String?, val label: String) : ToHost
    @Serializable @SerialName("record.cancel") data class RecordCancel(val req: Int) : ToHost
    @Serializable @SerialName("shortcut.propose") data class ShortcutPropose(val items: List<Item>) : ToHost {
        @Serializable data class Item(val action: String, val pack: String?, val ref: String?, val chord: String, val label: String)
    }
    @Serializable @SerialName("cal.begin") data class CalBegin(val run: String) : ToHost
    @Serializable @SerialName("cal.mark") data class CalMark(val run: String, val leg: Int) : ToHost
    @Serializable @SerialName("cal.end") data class CalEnd(val run: String, val accept: Boolean, val basis: String) : ToHost

    companion object { fun write(m: ToHost): String = wire.encodeToString(serializer(), m) }
}
@Serializable data class Args(val ref: String? = null, val gen: Long? = null, val value: Int? = null, val on: Boolean? = null)

/** 통신에서는 값이 null인 필드를 적지 않는다. 받을 때는 적었든 빠졌든 같게 읽는다. */
@OptIn(kotlinx.serialization.ExperimentalSerializationApi::class)
val wire = kotlinx.serialization.json.Json(json) { explicitNulls = false }
