package deck.core

import kotlinx.serialization.Serializable

/** 연속 동작의 한 단계. name은 [Cell.name]과 같다. */
@Serializable data class Step(val action: String, val name: String? = null)

/**
 * 연속 동작. 칸 하나가 정해 둔 일을 차례대로 한다.
 * 컴퓨터는 연속 동작을 모른다. 태블릿이 한 단계씩 보통 명령으로 보내고, 컴퓨터는 그때마다 처음부터 검사한다.
 */
object Steps {
    /** 연속 동작이 놓인 칸의 동작 이름 */
    const val RUN = "deck.steps"
    const val MOST = 10
    /** 고를 수 있는 기다림(ms) */
    val WAITS = listOf(500L, 1000, 2000, 3000, 5000, 10_000, 20_000, 30_000, 60_000)
    val VOLUMES = (0..100 step 10).toList()
    private const val WAIT = "wait:"
    private const val MIC = "host.mic"
    private const val MUTE = "host.mute"
    private const val VOLUME = "host.volume:"
    private const val OUTPUT = "host.output:"

    /** 단계 하나가 하는 일. [id]는 화면과 저장 파일이 쓰는 이름이다. */
    sealed interface Deed { val id: String }
    /** 칸에도 놓을 수 있는 동작. 켜고 끄는 동작은 어느 쪽인지 정해 둔다. 지금 상태를 뒤집지 않으므로 언제 눌러도 같은 일이 된다. */
    data class Act(val action: String, val on: Boolean? = null) : Deed { override val id get() = if (on == null || Packs.choice(action) != null) action else side(action, on) }
    data class Wait(val ms: Long) : Deed { override val id get() = "$WAIT$ms" }
    data class Mic(val on: Boolean) : Deed { override val id get() = side(MIC, on) }
    data class Mute(val on: Boolean) : Deed { override val id get() = side(MUTE, on) }
    data class Volume(val value: Int) : Deed { override val id get() = "$VOLUME$value" }
    /** 소리가 나갈 장치. 장치의 별칭은 컴퓨터의 프로그램이 다시 켜지면 달라지므로 이름으로 찾는다. */
    data class Output(val device: String) : Deed { override val id get() = "$OUTPUT$device" }

    private fun side(id: String, on: Boolean) = if (on) "$id=on" else "$id=off"

    /** 모르는 이름이면 null */
    fun of(id: String): Deed? {
        val base = id.substringBefore('='); val on = when (id.removePrefix(base)) { "" -> null; "=on" -> true; "=off" -> false; else -> if (id.startsWith(OUTPUT)) null else return null }
        return when {
            id.startsWith(WAIT) -> id.removePrefix(WAIT).toLongOrNull()?.takeIf { it in WAITS }?.let(::Wait)
            id.startsWith(VOLUME) -> id.removePrefix(VOLUME).toIntOrNull()?.takeIf { it in VOLUMES }?.let(::Volume)
            id.startsWith(OUTPUT) -> id.removePrefix(OUTPUT).takeIf { it.isNotBlank() && it.length <= DEVICE }?.let(::Output)
            base == MIC -> on?.let(::Mic)
            base == MUTE -> on?.let(::Mute)
            Compose.opens(id) || Transfer.user(id) -> Act(id)
            else -> {
                val a = Packs.action(base) ?: return null
                // 장면은 언제나 바로 내보낸다. 켜고 끄는 동작은 어느 쪽인지 적혀 있어야 한다.
                if (a.list) Packs.choice(base)?.takeIf { on == null && Proof.plain(it) }?.let { Act(base, true) } else Act(base, on).takeIf { (a.lit != null) == (on != null) }
            }
        }
    }

    fun target(a: Act): Target = when {
        Compose.opens(a.action) -> Target("host.open", Args(ref = a.action.removePrefix(Compose.OPEN)), "host")
        Packs.owner(a.action) != null -> Target(a.action.substringBefore(':'), a.on?.let { Args(ref = Packs.choice(a.action), on = it) }, "host")
        else -> Target(a.action, null, Packs.action(a.action)?.scope ?: "app")
    }
    /** 앞에 있는 창으로 가는 단계인가 */
    fun front(d: Deed) = d is Act && target(d).scope != "host"
    /** 길게 눌러야 시작하는 단계인가 */
    fun heavy(d: Deed) = d is Act && Packs.action(d.action).let { a -> (if (d.on == false) a?.lit?.gesture ?: a?.gesture else a?.gesture) == "hold" }

    /** 앞의 창을 바꾸는 단계가 데려올 앱. 어느 앱일지 모르면 둘 다 null이다. sure가 아니면 창이 그대로여도 잘못된 것이 아니다(캡처, 이모지). */
    class Move(val ref: String? = null, val pack: String? = null, val sure: Boolean = true)
    /** 다른 창이 앞에 오라고 하는 것들. 그대로면 다음 키가 엉뚱한 창으로 간다. */
    private val SURE = setOf("common.last", "common.minimize", "common.spaceLeft", "common.spaceRight")
    fun move(d: Deed): Move? = if (d !is Act) null else when {
        Compose.opens(d.action) -> Move(ref = d.action.removePrefix(Compose.OPEN))
        d.action == "common.folder" -> Move(pack = "files")
        d.action in SURE -> Move()
        else -> Packs.action(d.action)?.takeIf { it.scope == "host" && !it.far && it.group != "media" }?.let { Move(sure = false) }
    }

    /** 앞의 창으로 가는 단계가 그때 앞에 있기를 바라는 앱. ref가 null이면 무엇이든 앞에 있는 앱이다. ok가 아니면 그 앱을 여는 단계가 빠졌다. */
    class Need(val ref: String?, val ok: Boolean = true)
    /** own은 이 배열의 앱이다. 기본 덱이면 null */
    fun needs(deeds: List<Deed>, own: String?, apps: List<App>): List<Need?> {
        fun pack(ref: String?) = apps.firstOrNull { it.ref == ref }?.pack
        // 지금까지의 단계로 보아 앞에 있을 앱. 모르면 null
        var here = own
        return deeds.map { d ->
            val need = if (!front(d)) null else {
                val id = (d as Act).action; val a = Packs.action(id)
                when {
                    a != null && a.scope != "app" || a == null && own == null -> Need(here)
                    // 앱의 동작은 그 앱이 앞에 있어야 한다. 어느 앱이 앞에 올지 모르는 뒤에는 이 배열의 앱으로 돌아왔다고 보고, 할 때 다시 확인한다.
                    a == null -> Need(own, here == null || here == own)
                    else -> id.substringBefore('.').let { p -> val ref = here ?: own; Need(ref, ref != null && (pack(ref) ?: p.takeIf { ref == own }) == p) }
                }
            }
            move(d)?.let { m -> here = m.ref ?: m.pack?.let { p -> apps.firstOrNull { it.pack == p }?.ref } }
            need
        }
    }
    private const val DEVICE = 120
}
