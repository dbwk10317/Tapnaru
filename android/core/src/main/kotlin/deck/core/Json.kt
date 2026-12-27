package deck.core

import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement

/** 규약과 화면이 함께 쓰는 JSON 설정. 모르는 필드는 무시하고, null은 빠뜨리지 않고 적는다. */
@OptIn(ExperimentalSerializationApi::class)
val json = Json {
    ignoreUnknownKeys = true
    encodeDefaults = true
    explicitNulls = true
    classDiscriminator = "t"
    isLenient = false
    decodeEnumsCaseInsensitive = false
}

/**
 * 화면에 그대로 나가는 이름. 제어 문자와 글의 방향을 뒤집는 문자를 빼고 UTF-16으로 [max]자까지. 이모지를 반으로 자르지 않는다.
 * 컴퓨터 쪽도 같은 규칙을 쓴다.
 */
fun tidy(text: String, max: Int): String {
    val t = text.filter { !it.isISOControl() && it !in '\u202A'..'\u202E' && it !in '\u2066'..'\u2069' }.trim()
    return if (t.length <= max) t else t.take(if (t[max - 1].isHighSurrogate()) max - 1 else max).trim()
}

/**
 * 바깥에서 온 글을 읽어도 되는가. 엄격한 JSON(RFC 8259)이고 깊이가 64를 넘지 않으며, 짝이 없는 대리 문자나 64비트 실수에 담기지 않는 수가 없다.
 * kotlinx는 따옴표 없는 글이나 01 같은 수도 읽는다. 세 언어가 같은 글만 받도록 읽기 전에 훑는다. 사례는 contract/vectors/json.json에 있다.
 */
fun sound(text: String): Boolean = try { Scan(text).whole() } catch (_: StringIndexOutOfBoundsException) { false }

private class Scan(private val text: String) {
    private var i = 0
    fun whole(): Boolean { if (!value(1)) return false; space(); return i == text.length }
    private fun space() { while (i < text.length && (text[i] == ' ' || text[i] == '\n' || text[i] == '\r' || text[i] == '\t')) i++ }
    private fun take(c: Char) = if (i < text.length && text[i] == c) { i++; true } else false
    private fun word(w: String) = text.startsWith(w, i).also { if (it) i += w.length }

    private fun value(depth: Int): Boolean {
        space()
        return when (text[i]) {
            '{' -> depth <= DEEPEST && group('}') { space(); string() && run { space(); take(':') } && value(depth + 1) }
            '[' -> depth <= DEEPEST && group(']') { value(depth + 1) }
            '"' -> string()
            't' -> word("true"); 'f' -> word("false"); 'n' -> word("null")
            else -> number()
        }
    }
    private inline fun group(end: Char, one: () -> Boolean): Boolean {
        i++; space(); if (take(end)) return true
        do { if (!one()) return false; space() } while (take(','))
        return take(end)
    }
    private fun string(): Boolean {
        if (!take('"')) return false
        while (true) {
            val c = text[i++]
            when {
                c == '"' -> return true
                c < ' ' || c.isLowSurrogate() -> return false
                c.isHighSurrogate() -> if (!text[i++].isLowSurrogate()) return false
                c == '\\' -> when (text[i++]) {
                    '"', '\\', '/', 'b', 'f', 'n', 'r', 't' -> Unit
                    'u' -> { val u = hex(); if (u < 0 || u in 0xDC00..0xDFFF || u in 0xD800..0xDBFF && !(take('\\') && take('u') && hex() in 0xDC00..0xDFFF)) return false }
                    else -> return false
                }
            }
        }
    }
    /** 16진수 네 자. 아니면 -1 */
    private fun hex(): Int { var u = 0; repeat(4) { val d = Character.digit(text[i], 16); if (d < 0 || text[i] > 'f') return -1; u = u * 16 + d; i++ }; return u }
    private fun digits(): Boolean { val from = i; while (i < text.length && text[i] in '0'..'9') i++; return i > from }
    private fun number(): Boolean {
        val from = i; val _ = take('-'); val zero = i
        if (!digits() || text[zero] == '0' && i > zero + 1 || take('.') && !digits()) return false
        val long = i - from > 300
        if (take('e') || take('E')) { if (!take('+')) { val _ = take('-') }; if (!digits()) return false } else if (!long) return true
        return text.substring(from, i).toDouble().isFinite()
    }
    private companion object { const val DEEPEST = 64 }
}

/** UTF-8로 적으면 [limit]바이트를 넘는가. 대개는 글자 수만 보고 안다. */
fun over(text: String, limit: Int): Boolean = when {
    text.length > limit -> true
    text.length * 3L <= limit -> false
    else -> text.fold(0) { n, c -> n + if (c.code < 0x80) 1 else if (c.code < 0x800 || c.isSurrogate()) 2 else 3 } > limit
}

internal object Resources {
    fun text(path: String): String =
        checkNotNull(Resources::class.java.classLoader!!.getResourceAsStream(path)) { "없는 자료: $path" }.use { it.readBytes().toString(Charsets.UTF_8) }
    fun json(path: String): JsonElement = json.parseToJsonElement(text(path))
}
