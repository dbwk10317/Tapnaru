package deck.host

import deck.core.AudioReport
import deck.core.Focus
import deck.core.FromHost
import deck.core.Input
import deck.core.Os
import deck.core.ToHost
import deck.core.json
import deck.core.wire
import kotlinx.serialization.json.*
import kotlin.test.Test
import kotlin.test.assertEquals

class GateVectorTest {
    @Test fun `공통 벡터`() {
        val file = vector("gate")
        for (case in file.getValue("cases").jsonArray.map { it.jsonObject }) {
            var s: JsonElement = file.getValue("base")
            case["set"]?.jsonObject?.forEach { (path, v) -> s = set(s, path.split('.'), v) }
            val o = s.jsonObject
            val map = Keymap(Os.of(o.getValue("os").jsonPrimitive.content)).apply {
                o.getValue("user").jsonObject.forEach { (id, k) -> user[id] = UserKey(k.jsonObject.getValue("ref").jsonPrimitive.contentOrNull, k.jsonObject.getValue("chord").jsonPrimitive.content, id) }
            }
            o.getValue("changed").jsonObject.forEach { (id, chord) -> map.changed[id] = chord.jsonPrimitive.contentOrNull }
            val a = JsonObject(case.getValue("action").jsonObject + mapOf("id" to JsonPrimitive(1), "epoch" to JsonPrimitive(1), "nonce" to JsonPrimitive("n1")))
            val input = o.getValue("input").jsonObject
            val now = Now(
                focus = json.decodeFromJsonElement(Focus.serializer(), withName(o.getValue("focus").jsonObject)),
                input = json.decodeFromJsonElement(Input.serializer(), input),
                held = input.getValue("held").jsonArray.map { it.jsonPrimitive.content },
                apps = o.getValue("apps").jsonObject.mapValues { it.value.jsonPrimitive.content },
                audio = audio(o), recent = o.getValue("recent").jsonPrimitive.int,
                lives = o.getValue("lives").jsonObject.mapValues { (pack, v) -> wire.decodeFromJsonElement(FromHost.Live.serializer(), JsonObject(v.jsonObject + ("pack" to JsonPrimitive(pack)))) },
            )
            val lease = o.getValue("lease").jsonPrimitive.content.takeIf { it != "ok" }
            val name = case.getValue("name").jsonPrimitive.content
            val got = Gate(map).judge(json.decodeFromJsonElement(ToHost.Action.serializer(), a), lease, now)
            val want = case.getValue("is").jsonPrimitive.content
            if (want == "ok") {
                assertEquals<Any?>(listOf(case.getValue("via").jsonPrimitive.content, case["chord"]?.jsonPrimitive?.content), (got as? Verdict.Run)?.let { listOf(it.via, it.chord?.text) } ?: got, name)
            } else assertEquals<Verdict>(Verdict.No(want, case["key"]?.jsonPrimitive?.content), got, name)
        }
    }

    private fun withName(focus: JsonObject) = JsonObject(focus + ("app" to focus.getValue("app").let { if (it is JsonNull) it else JsonObject(it.jsonObject + ("name" to JsonPrimitive("앱"))) }))
    private fun audio(o: JsonObject): AudioReport {
        fun part(name: String, more: Map<String, JsonElement>) = (o.getValue(name) as? JsonObject)?.let { JsonObject(it + more) } ?: JsonNull
        return json.decodeFromJsonElement(AudioReport.serializer(), buildJsonObject {
            put("output", part("output", mapOf("name" to JsonPrimitive("스피커"), "kind" to JsonPrimitive("speaker"), "shared" to JsonPrimitive(true), "volume" to JsonPrimitive(50), "muted" to JsonPrimitive(false))))
            put("mic", part("mic", mapOf("name" to JsonPrimitive("마이크"), "live" to JsonPrimitive(true))))
            put("speaker", "none"); put("choices", JsonArray(emptyList())); put("switchable", false)
        })
    }
    private fun set(o: JsonElement, path: List<String>, value: JsonElement): JsonElement =
        if (path.isEmpty()) value else JsonObject(o.jsonObject + (path.first() to set(o.jsonObject.getValue(path.first()), path.drop(1), value)))
}
