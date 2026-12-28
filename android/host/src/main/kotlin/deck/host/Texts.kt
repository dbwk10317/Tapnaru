package deck.host

import deck.core.Text
import deck.core.json
import kotlinx.serialization.Serializable

/** 컴퓨터 쪽에서 만드는 문구. contract/host-text.json */
internal object Texts {
    @Serializable private class Table(val format: Int, val anywhere: Text, val unknown: Text, val actions: Map<String, Text>, val log: Map<String, Text>)
    private val table = json.decodeFromString(Table.serializer(), Texts::class.java.classLoader!!.getResource("host-text.json")!!.readText())

    val anywhere get() = table.anywhere
    fun action(id: String) = table.actions[id] ?: table.unknown
    fun log(what: String, name: String?) = table.log[what]?.let { t -> Text(t.ko.replace("{name}", name ?: ""), t.en.replace("{name}", name ?: ""), t.extra?.mapValues { it.value.replace("{name}", name ?: "") }) } ?: table.unknown
}
