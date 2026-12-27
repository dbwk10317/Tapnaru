package deck.core

/**
 * 장면 키에 보이는 그림의 차례. 컴퓨터에 한 장씩 부탁하고, 답을 받은 뒤에 다음 것을 부탁한다. 화면에 보이는 장면만 부탁한다.
 * 그림이 없는 장면은 바로, 막 나가기 시작한 장면은 전환이 끝난 뒤에, 나가고 있거나 다음에 나갈 장면은 자주 새로 찍는다.
 * 숨어 있는 장면을 찍으면 앱이 그 안의 것을 잠깐 깨운다. 보일 때만 켜지게 해 둔 웹캠은 그때마다 불이 들어온다. 그래서 이어진 뒤 두 번까지만 찍는다.
 * 숨은 장면을 고치려면 화면에 올려야 하므로 그 뒤의 모습은 나가거나 미리 볼 때 찍은 것으로 넉넉하다.
 */
class Shots {
    data class Scene(val pack: String, val ref: String)
    /** name은 화면이 부를 이름, at은 마지막으로 찍어 본 때, count는 turn번째로 이어진 뒤에 찍어 본 횟수. 찍지 못했어도 앞서 찍은 그림은 남긴다. */
    private class Taken(val name: String?, val at: Long, val turn: Int, val count: Int)
    private val taken = LinkedHashMap<Scene, Taken>()
    private var asked: Scene? = null
    private var askedAt = 0L
    private var turn = 0
    private var leftAt = NEVER
    /** 나가고 있는 장면과 그렇게 된 때 */
    private var air: Scene? = null
    private var airAt = NEVER

    var wakeAt: Long? = null; private set
    fun name(scene: Scene): String? = taken[scene]?.name
    /** 지금 이 장면의 그림을 기다리고 있는가. 부탁하지 않았거나 너무 늦게 온 것은 열어 보지 않는다. */
    fun awaits(scene: Scene) = scene == asked
    fun uses(name: String) = taken.values.any { it.name == name }
    val names: List<String> get() = taken.values.mapNotNull { it.name }

    fun down(now: Long) { leftAt = now }
    /** 컴퓨터와 새로 이어졌다. 앞의 연결에 부탁한 것은 오지 않는다. 오래 떨어져 있었으면 그사이에 장면을 고쳤을 수 있다. */
    fun up(now: Long) { asked = null; if (now - leftAt > SELDOM) turn++ }
    /** 앱이 다시 켜졌거나 다시 이어졌다. */
    fun again() { turn++ }

    /** 지금 부탁할 장면. 기다릴 일만 있으면 null이고 [wakeAt]에 다시 물을 때가 남는다. on은 나가고 있는 장면, next는 다음에 나갈 장면이다. */
    fun next(shown: List<Scene>, on: Scene?, next: Scene?, now: Long): Scene? {
        // 처음 알게 된 장면은 전환을 마친 지 오래다.
        if (on != air) { airAt = if (air == null) NEVER else now; air = on }
        asked?.let { if (now - askedAt < Limits.RESULT) { wakeAt = askedAt + Limits.RESULT; return null }; got(it, null, now) }
        fun due(s: Scene): Long {
            val t = taken[s] ?: return NEVER
            return when {
                s == on -> if (t.at < airAt + SETTLED) airAt + SETTLED else t.at + OFTEN
                s == next -> t.at + OFTEN
                t.turn == turn && t.count > 1 -> FAR
                else -> t.at + if (t.name == null) OFTEN else SELDOM
            }
        }
        val first = shown.minByOrNull(::due)
        wakeAt = first?.let(::due)?.takeIf { it < FAR }
        if (first == null || due(first) > now) return null
        asked = first; askedAt = now; wakeAt = now + Limits.RESULT
        return first
    }

    /** 부탁한 그림이 왔다. 찍을 수 없었으면 name이 null이다. 더는 쓰지 않는 그림의 이름을 돌려준다. */
    fun got(scene: Scene, name: String?, now: Long): List<String> {
        if (scene != asked) return emptyList()
        asked = null
        val old = taken.remove(scene); val before = old?.name
        taken[scene] = Taken(name ?: before, now, turn, if (old?.turn == turn) old.count + 1 else 1)
        val gone = ArrayList<String>()
        if (name != null && before != null) gone += before
        // 목록에 담기는 만큼은 모두 지닌다. 몇 번 찍었는지도 여기에 적혀 있어, 덜 지니면 쪽을 넘길 때마다 숨은 장면을 처음부터 다시 찍는다.
        while (taken.size > LiveLimits.LIST) taken.remove(taken.keys.first())?.name?.let(gone::add)
        return gone.filterNot(::uses)
    }

    private companion object {
        const val NEVER = Long.MIN_VALUE / 2
        const val FAR = Long.MAX_VALUE / 2
        const val SETTLED = 1500L
        const val OFTEN = 15_000L
        const val SELDOM = 300_000L
    }
}
