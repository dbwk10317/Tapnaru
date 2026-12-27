package deck.core

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.jsonObject

/** contract/reasons.json의 문구. 화면은 스스로 읽으므로 여기서는 알림 문장을 만들 때만 쓴다. */
object Reasons {
    @Serializable private data class Entry(val short: Text, val long: Text?)
    private val codes = Resources.json("reasons.json").jsonObject.getValue("codes").jsonObject.mapValues { json.decodeFromJsonElement(Entry.serializer(), it.value) }

    fun known(code: String) = code in codes
    fun short(r: Reason, product: String): Text {
        val t = (codes[r.code] ?: codes.getValue("unknown")).short
        fun fill(s: String) = (r.params.orEmpty() + ("product" to product)).entries.fold(s) { acc, (k, v) -> acc.replace("{$k}", v) }
        return Text(fill(t.ko), fill(t.en))
    }
}

object Icons {
    private val names = Resources.json("icons.json").jsonObject.getValue("icons").jsonObject.keys
    fun known(name: String) = name in names
}
