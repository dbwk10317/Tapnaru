package deck.host

import deck.core.Agent
import deck.core.json
import deck.core.sound
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull

/**
 * 이 컴퓨터의 Orca가 아는 코딩 에이전트의 사용량. 'orca account list --json'이 적은 글에서 한도의 숫자와 시각만 꺼낸다.
 * 그 글에는 계정의 이름과 주소도 들어 있다. 읽지 않고, 보내지 않고, 어디에도 남기지 않는다.
 */
object Usage {
    @Serializable private class Table(val agents: List<Who>, val limits: List<Limit>)
    @Serializable private class Who(val id: String, val from: List<String>)
    @Serializable private class Limit(val from: String, val model: String?)
    private val table = json.decodeFromString(Table.serializer(), Usage::class.java.classLoader!!.getResource("agents.json")!!.readText())

    /** 읽을 수 없는 글이면 null. now는 달력의 시각(epoch ms) */
    fun read(text: String, now: Long): List<Agent>? {
        if (!sound(text)) return null
        val root = json.parseToJsonElement(text)
        val all = root["result"]["rateLimits"] as? JsonObject ?: return null
        return table.agents.mapNotNull { who ->
            // 쓰지 않거나 로그인하지 않은 서비스는 없는 것과 같다.
            val told = who.from.mapNotNull { all[it] as? JsonObject }.filter { it.word("status") != "unavailable" }.map { it to limits(it, now) }
            val (from, limits) = told.firstOrNull { (o, l) -> o.word("status") == "ok" && l.isNotEmpty() } ?: told.firstOrNull { (_, l) -> l.isNotEmpty() }
                ?: return@mapNotNull if (told.isEmpty()) null else Agent(who.id, null, emptyList())
            Agent(who.id, from.readAt()?.let { (now - it).coerceAtLeast(0) }, limits)
        }
    }

    /** 서비스에서 값을 마지막으로 받은 때. 모르면 얼마나 묵은 값인지 말할 수 없으므로 그 값도 쓰지 않는다. */
    private fun JsonObject.readAt() = number("updatedAt")?.toLong()?.takeIf { it > 0 }

    private fun limits(o: JsonObject, now: Long) = if (o.readAt() == null) emptyList() else table.limits.mapNotNull { limit ->
        val w = o[limit.from] as? JsonObject ?: return@mapNotNull null
        val minutes = w.number("windowMinutes")?.toLong()?.takeIf { it in 1..YEAR } ?: return@mapNotNull null
        val used = w.number("usedPercent") ?: return@mapNotNull null
        val left = w.number("resetsAt")?.takeIf { it > 0 }?.let { it.toLong() - now }
        // 반올림하지 않는다. 100은 막혔다는 뜻이다.
        if (left != null && left <= 0) Agent.Limit(minutes.toInt(), limit.model, 0, null) else Agent.Limit(minutes.toInt(), limit.model, used.coerceIn(0.0, 100.0).toInt(), left)
    }

    private operator fun JsonElement?.get(name: String) = (this as? JsonObject)?.get(name)
    private fun JsonObject.word(name: String) = (get(name) as? JsonPrimitive)?.contentOrNull
    /** 시각으로도 비율로도 말이 되지 않는 수는 없는 것으로 본다. */
    private fun JsonObject.number(name: String) = (get(name) as? JsonPrimitive)?.takeIf { it !is JsonNull && !it.isString }?.doubleOrNull?.takeIf { it >= -SANE && it <= SANE }
    private const val SANE = 1e15
    private const val YEAR = 527_040L
}
