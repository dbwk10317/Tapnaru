package deck.host

import deck.core.FromHost
import deck.core.json
import kotlinx.serialization.json.*
import java.io.File
import kotlin.test.Test
import kotlin.test.assertEquals

internal fun vector(name: String): JsonObject = json.parseToJsonElement(File(System.getProperty("contract"), "vectors/$name.json").readText()).jsonObject

class LeaseVectorTest {
    @Test fun `공통 벡터`() {
        val file = vector("lease")
        for (scenario in file.getValue("scenarios").jsonArray.map { it.jsonObject }) {
            val name = scenario.getValue("name").jsonPrimitive.content
            var env = file.getValue("defaults").jsonObject
            val sent = ArrayList<List<Any>>()
            var n = 0
            val lease = HostLease({ "n${++n}" }, { "J" }) { m ->
                sent += when (m) {
                    is FromHost.LeaseChallenge -> listOf("challenge", m.epoch, m.nonce)
                    is FromHost.LeaseRefused -> listOf("refused", m.epoch, m.code)
                    is FromHost.LeaseEnded -> listOf("ended", m.epoch, m.code)
                    is FromHost.LeaseConfirm -> listOf("confirm", m.epoch, m.key)
                    else -> error("$m")
                }
            }
            lease.update(env.toEnv())
            for (step in scenario.getValue("steps").jsonArray.map { it.jsonObject }) {
                val at = step.getValue("at").jsonPrimitive.long
                sent.clear()
                step["env"]?.let { env = JsonObject(env + it.jsonObject); lease.update(env.toEnv()) }
                step["request"]?.jsonArray?.let { lease.request(it[0].jsonPrimitive.int, it[1].jsonPrimitive.content, at) }
                step["answer"]?.jsonArray?.let { lease.answer(it[0].jsonPrimitive.int, it[1].jsonPrimitive.content, at) }
                step["release"]?.let { lease.release(it.jsonPrimitive.int) }
                step["confirm"]?.let { lease.confirm(it.jsonPrimitive.boolean, at) }
                step["tick"]?.let { lease.tick(at) }
                step["check"]?.jsonArray?.let {
                    assertEquals(step.getValue("is").jsonPrimitive.content, lease.check(it[0].jsonPrimitive.int, it[1].jsonPrimitive.content, at) ?: "ok", "$name @$at")
                }
                val want = step["out"]?.jsonArray?.map { o -> o.jsonArray.map { v -> v.jsonPrimitive.intOrNull ?: v.jsonPrimitive.content } } ?: emptyList()
                assertEquals<Any>(want, sent, "$name @$at")
            }
        }
    }

    private fun JsonObject.toEnv() = HostEnv(
        paused = getValue("paused").jsonPrimitive.boolean, screen = getValue("screen").jsonPrimitive.content, cal = getValue("cal").jsonPrimitive.contentOrNull,
        basis = getValue("basis").jsonPrimitive.content, hub = getValue("hub").jsonPrimitive.content, keyboard = getValue("keyboard").jsonPrimitive.content,
        gen = getValue("gen").jsonPrimitive.long,
    )
}
