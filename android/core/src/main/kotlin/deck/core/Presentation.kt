package deck.core

import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/** 같은 목록으로 기기의 언어 선택, 설정 검증, 가져오기, 컴퓨터의 창 색을 맞춘다. */
object Presentation {
    private val source = Resources.json("presentation.json").jsonObject
    val languages = source.getValue("languages").jsonObject.keys
    val skins = source.getValue("skins").jsonObject.mapValues { it.value.jsonObject.getValue("dark").jsonPrimitive.boolean }

    fun paper(id: String, dark: Boolean): String = source.getValue("skins").jsonObject.getValue(id).jsonObject
        .getValue("paper").jsonObject.getValue(if (dark) "dark" else "light").jsonPrimitive.content

    fun language(tag: String): String = languages.firstOrNull { it.equals(tag, ignoreCase = true) }
        ?: tag.substringBefore('-').lowercase().takeIf { it in languages } ?: "en"
}

private val words by lazy { json.decodeFromString<Map<String, Text>>(Resources.text("ui-text.json")) }
// Android의 정규식 엔진은 닫는 중괄호도 이스케이프해야 한다.
private val token = Regex("""\{(\w+)\}""")

/** 외부에서 온 이름에 또 다른 치환 문구가 있어도 그대로 표시한다. */
internal fun Text.fill(values: Map<String, Any>): Text {
    if (values.isEmpty()) return this
    fun inLanguage(lang: String) = token.replace(of(lang)) { match ->
        when (val v = values[match.groupValues[1]]) {
            null -> match.value
            is Text -> v.of(lang)
            else -> v.toString()
        }
    }
    return Text(inLanguage("ko"), inLanguage("en"), extra?.mapValues { inLanguage(it.key) })
}

internal fun word(id: String, vararg args: Pair<String, Any>): Text =
    words.getValue(id).let { if (args.isEmpty()) it else it.fill(args.toMap()) }
