package deck.host

import deck.core.Agent
import deck.core.wire
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.nullable
import kotlinx.serialization.json.*
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse

class UsageVectorTest {
    @Test fun `공통 벡터`() {
        val file = vector("agents"); val now = file.getValue("now").jsonPrimitive.long; val list = ListSerializer(Agent.serializer())
        for (case in file.getValue("cases").jsonArray.map { it.jsonObject }) {
            val name = case.getValue("name").jsonPrimitive.content
            val got = Usage.read(case["text"]?.jsonPrimitive?.content ?: case.getValue("in").toString(), now)
            assertEquals(wire.decodeFromJsonElement(list.nullable, case.getValue("want")), got, name)
            assertFalse("example" in "$got" || "Some One" in "$got", name)
        }
    }
}
