package deck.core

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.int
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

enum class Os(val id: String, val modifiers: List<String>) {
    WINDOWS("windows", listOf("Ctrl", "Alt", "Shift")),
    MACOS("macos", listOf("Ctrl", "Opt", "Shift", "Cmd"));

    companion object { fun of(id: String) = entries.firstOrNull { it.id == id } ?: WINDOWS }
}

/** 단축키 하나. 표기 규칙은 contract/pack.ts와 같고 contract/vectors/chords.json으로 확인한다. */
data class Chord(val mods: List<String>, val key: String, val os: Os) {
    /** 글자를 입력하는 칸에서 문서를 바꾸거나 커서를 옮길 수 있다. */
    val typing: Boolean get() {
        val command = if (os == Os.WINDOWS) "Ctrl" in mods || "Alt" in mods || key == "Insert" && "Shift" in mods else "Cmd" in mods || "Ctrl" in mods && key !in (if ("Opt" in mods) WORDS else EDITING)
        return !command && key != "Esc" && !FUNCTION.matches(key)
    }
    /** 한글 입력 상태에서 입력기가 가로챈다. */
    val composing: Boolean get() = typing && key.length == 1 && key[0] in 'A'..'Z'
    /** 운영체제가 쓰거나 되돌릴 수 없어 보내지 않는 조합 */
    val blocked: Boolean get() = Keys.blocked(this)
    val legend: List<String> get() = mods.map { Keys.label(it, os) } + Keys.label(key, os)
    val text: String get() = (mods + key).joinToString("+")

    companion object {
        private val FUNCTION = Regex("F\\d+")
        private val MOVING = setOf("Enter", "Backspace", "Delete", "Up", "Down", "Left", "Right", "Home", "End", "PageUp", "PageDown")
        /** Ctrl과 함께 눌렀을 때 맥의 글자 칸이 스스로 쓰는 키. 줄 편집과 탭, 줄바꿈이다. */
        private val EDITING = MOVING + "ABDEFHIJKLMNOPTUVWY".map(Char::toString)
        /** Opt까지 누르면 낱말을 건너는 B와 F만 남는다. */
        private val WORDS = MOVING + setOf("B", "F")

        fun parse(text: String, os: Os): Chord? {
            val parts = text.split('+')
            val mods = parts.dropLast(1)
            var last = -1
            for (m in mods) {
                val at = os.modifiers.indexOf(m)
                if (at <= last) return null
                last = at
            }
            return if (Keys.exists(parts.last(), os)) Chord(mods, parts.last(), os) else null
        }
    }
}

object Keys {
    private class Key(val windows: String, val macos: String?)

    private val table = Resources.json("keys.json").jsonObject
    private val keys = table.getValue("keys").jsonObject.mapValues { (_, v) ->
        val k = v as JsonArray
        Key(k[4].jsonPrimitive.content, if (k[3] is JsonNull || k[3].jsonPrimitive.intOrNull == null) null else k[5].jsonPrimitive.content)
    }
    private val modifiers = Os.entries.associateWith { os ->
        table.getValue("modifiers").jsonObject.getValue(os.id).jsonObject.mapValues { (_, v) -> v.jsonArray.last().jsonPrimitive.content }
    }

    private val blocked = table.getValue("blocked").jsonObject.filterKeys { it != "note" }.mapValues { (_, v) -> v.jsonArray.mapTo(HashSet()) { it.jsonPrimitive.content } }

    fun blocked(c: Chord) = c.key in blocked.getValue("keys") || c.text in blocked.getValue(c.os.id)
    fun exists(key: String, os: Os) = keys[key]?.let { os == Os.WINDOWS || it.macos != null } ?: false
    /** 모르는 이름이면 그대로 */
    fun label(key: String, os: Os): String =
        modifiers.getValue(os)[key] ?: keys[key]?.let { if (os == Os.WINDOWS) it.windows else it.macos ?: it.windows } ?: key

    init { check(table.getValue("format").jsonPrimitive.int == 1) }
}
