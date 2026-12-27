package deck.host

import deck.core.BadMessage
import deck.core.FromHost
import deck.core.Limits
import deck.core.ToHost
import deck.core.json
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.io.File
import kotlin.test.Test
import kotlin.test.assertEquals

/** 바깥에서 온 글은 세 언어가 똑같이 받거나 버린다. */
class JsonVectorTest {
    @Test fun `읽을 수 있는 글과 없는 글`() {
        val file = json.parseToJsonElement(File(System.getProperty("contract"), "vectors/json.json").readText()).jsonObject
        for (c in file.getValue("cases").jsonArray.map { it.jsonObject }) {
            val name = c.getValue("name").jsonPrimitive.content; val want = c.getValue("ok").jsonPrimitive.boolean
            val text = c["text"]?.jsonPrimitive?.content ?: (c.getValue("nest").jsonPrimitive.int - 1).let { n -> "{\"t\":\"beat\",\"x\":" + "[".repeat(n) + (if (c.getValue("empty").jsonPrimitive.boolean) "" else "1") + "]".repeat(n) + "}" }
            fun <T> read(f: () -> T): T? = try { f() } catch (_: BadMessage) { null }
            assertEquals(if (want) ToHost.Beat else null, read { HostWire.read(text, Limits.MESSAGE_BYTES) }, "컴퓨터: $name"); assertEquals(if (want) FromHost.Beat else null, read { FromHost.read(text) }, "태블릿: $name")
        }
    }
}
