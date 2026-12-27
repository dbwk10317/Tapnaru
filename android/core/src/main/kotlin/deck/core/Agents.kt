package deck.core

import kotlinx.serialization.Serializable

/** 사용량을 보일 수 있는 코딩 에이전트. contract/agents.json에 적힌 차례가 화면의 차례다. */
object Agents {
    @Serializable private class Table(val agents: List<One>)
    @Serializable class One(val id: String, val name: String)

    /** 사용량이 놓이는 칸의 동작 이름은 이렇게 시작한다. */
    const val CELL = "agent:"
    val all: List<One> = json.decodeFromJsonElement(Table.serializer(), Resources.json("agents.json")).agents
    private val names = all.associate { CELL + it.id to Text(it.name) }

    fun cell(action: String?) = action != null && action.startsWith(CELL)
    /** 이만큼 한 번도 읽지 못한 컴퓨터에서는 더 읽을 수 없는 것으로 본다. 벽시계로 센다. */
    const val GONE = 7 * 86_400_000L
    /** 아는 에이전트의 칸이면 그 이름 */
    fun name(action: String): Text? = names[action]
}

/** 컴퓨터가 알려 준 한 에이전트의 사용량. 시각은 모두 보낸 순간부터 센다. */
@Serializable data class Agent(val id: String, val ageMs: Long?, val limits: List<Limit>) {
    @Serializable data class Limit(val minutes: Int, val model: String?, val used: Int, val leftMs: Long?)

    /** ms가 흐른 뒤의 값. 다시 찰 때가 지난 한도는 새 값이 올 때까지 쓰지 않은 것으로 본다. */
    fun after(ms: Long) = copy(ageMs = ageMs?.plus(ms), limits = limits.map { l -> if (l.leftMs == null) l else if (l.leftMs > ms) l.copy(leftMs = l.leftMs - ms) else l.copy(used = 0, leftMs = null) })

    /** 바깥에서 온 값을 화면과 약속한 범위 안으로 맞춘다. */
    internal fun sane() = if (ageMs == null) copy(limits = emptyList()) else copy(ageMs = ageMs.coerceIn(0, LONGEST), limits = limits.filter { it.minutes > 0 }.take(MANY).map { l ->
        l.copy(model = l.model?.let { tidy(it, 24) }?.ifEmpty { null }, used = l.used.coerceIn(0, 100), leftMs = l.leftMs?.coerceAtMost(LONGEST))
    })
    companion object {
        /** 이만큼 지난 값은 지난 값이다. 화면도 그렇게 보인다. */
        const val STALE = 1_800_000L
        /** 제어하는 컴퓨터의 값이 다른 컴퓨터의 값보다 이만큼 넘게 묵었으면 새로운 쪽을 보인다. 이보다 가까우면 두 계정 사이를 오가지 않는다. */
        const val BEHIND = 900_000L
        private const val LONGEST = 400 * 86_400_000L
        private const val MANY = 8
    }
}
