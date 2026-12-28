package deck.host

import deck.core.*
import kotlinx.serialization.json.*
import org.junit.jupiter.api.io.TempDir
import java.io.File
import java.lang.reflect.InvocationTargetException
import kotlin.test.*

/**
 * 시나리오 시험을 모두 다시 돌리며 오간 말과 화면 상태를 빠짐없이 듣는다.
 *
 * 하나하나가 deck-ui.ts의 설명 글이 정한 규칙을 지키는지 여기서 보고, 생김새가 다른 것마다 하나씩 contract/vectors/messages.json에 남긴다.
 * TypeScript 시험(tests/types.test.ts)이 그 파일을 규약의 형식에 대조한다. 새로운 생김새가 나오면 이 시험이 실패한다. 그때는 -Dtraces=write로 다시 만든다.
 */
class MessagesTest {
    @TempDir lateinit var dir: File
    private val contract = File(System.getProperty("contract"))
    private val file = File(contract, "vectors/messages.json")

    /** 가리키는 값이 정해져 있는 이름. 나머지 글자열은 내용이 달라도 같은 생김새다. */
    private val named = ("t m state phase link os form role hub keyboard screen lock kind via code result gesture cause support linkState step tone unit lead lang theme motion outdated basis speaker control network view window only").split(' ').toSet()
    private val numbered = setOf("textScale", "dimAfterMin", "mark", "leg", "pages")
    /** 이름이 자료인 객체 */
    private val keyed = setOf("items", "params", "hosts")

    private fun shape(e: JsonElement, at: String, out: MutableSet<String>) {
        val name = at.substringAfterLast('.').substringBefore('[').substringBefore('<')
        when (e) {
            is JsonObject -> if (name in keyed) { out += "$at{${if (e.isEmpty()) "" else "*"}}"; e.values.forEach { shape(it, "$at.*", out) } } else {
                val here = (e["t"] ?: e["m"] ?: e["kind"])?.let { "$at<${it.jsonPrimitive.content}>" } ?: at
                out += "$here{${e.keys.sorted().joinToString(",")}}"
                e.forEach { (k, v) -> shape(v, "$here.$k", out) }
            }
            is JsonArray -> { if (e.isEmpty()) out += "$at[]"; e.forEach { shape(it, "$at[]", out) } }
            is JsonNull -> out += "$at=null"
            is JsonPrimitive -> out += "$at=" + if (e.isString) (if (name in named && !digits(e.content)) e.content else "글자") else if (e.booleanOrNull != null || name in numbered) e.content else "수"
        }
    }

    /** 견주는 여섯 자리는 때마다 다르다. */
    private fun digits(code: String) = code.length == 6 && code.all(Char::isDigit)

    private class Kind { val seen = HashSet<String>(); val kept = ArrayList<JsonElement>() }
    private val kinds = listOf("host", "tablet", "screen", "window").associateWith { Kind() }
    private val wrong = LinkedHashSet<String>()
    private var count = 0

    /** 화면 상태는 구획마다 따로 본다. 구획은 서로 독립이다. */
    @Synchronized private fun hear(kind: String, e: JsonObject) {
        count++
        if (kind == "screen" && e["patch"] is JsonObject) { for ((k, v) in e.getValue("patch").jsonObject) { rules(k, v)?.let { if (wrong.size < 20) wrong += "$k: $it" }; keep(kind, JsonObject(mapOf("m" to e.getValue("m"), "patch" to JsonObject(mapOf(k to v))))) } }
        else keep(kind, e)
    }
    private fun keep(kind: String, e: JsonObject) {
        // 끊는 인사의 이유는 화면에 나오지 않는다.
        if (e.text("t") != "bye") reasons(e, "$kind ${e.text("t") ?: e.obj("patch")?.keys ?: e.keys}", shown = kind == "screen" || kind == "window")
        val s = HashSet<String>(); shape(e, "", s); val k = kinds.getValue(kind)
        if (k.seen.addAll(s)) k.kept += e
    }

    private val texts = json.parseToJsonElement(File(contract, "reasons.json").readText()).jsonObject.getValue("codes").jsonObject
    /** 보여 줄 수 있는 이유인가. 문구의 빈자리를 모두 채울 수 있어야 한다. */
    private fun reasons(e: JsonElement, at: String, shown: Boolean) {
        if (e is JsonArray) return e.forEach { reasons(it, at, shown) }
        if (e !is JsonObject) return
        val code = (e["code"] as? JsonPrimitive)?.takeIf { it !is JsonNull && it.isString }?.content
        if (code != null && !digits(code)) {
            val entry = texts[code]?.jsonObject
            if (entry == null) wrong += "$at: 모르는 이유 $code"
            // 컴퓨터는 이유의 이름만 보낸다. 빈자리는 태블릿이 화면에 낼 때 채운다.
            else if (shown && e.keys.all { it == "code" || it == "params" }) {
                val have = (e["params"] as? JsonObject)?.filterValues { it.jsonPrimitive.content.isNotBlank() }?.keys.orEmpty() + "product"
                val need = Regex("\\{(\\w+)\\}").findAll(entry.toString()).map { it.groupValues[1] }.toSet()
                if (!have.containsAll(need)) wrong += "$at: ${code}의 ${need - have} 자리를 채울 수 없다"
            }
        }
        e.values.forEach { reasons(it, at, shown) }
    }

    // ── deck-ui.ts의 설명 글이 정한 것 ──

    private fun JsonObject.text(k: String) = (get(k) as? JsonPrimitive)?.contentOrNull
    private fun JsonObject.obj(k: String) = get(k) as? JsonObject
    private fun JsonObject.list(k: String) = getValue(k).jsonArray.map { it.jsonObject }
    private fun JsonObject.num(k: String) = getValue(k).jsonPrimitive.int
    private fun none(e: JsonElement?) = e == null || e is JsonNull
    private fun said(text: JsonObject?) = text != null && !text.text("ko").isNullOrBlank() && !text.text("en").isNullOrBlank()
    /** 연속 동작의 단계. 키에 놓인 것과 하고 있는 것이 같은 모양이다. */
    private fun steps(of: JsonObject): String? = of.list("steps").let { l ->
        if (l.size !in 1..Steps.MOST) "단계의 수 ${l.size}" else l.firstOrNull { Steps.of(it.text("id")!!) == null || !Icons.known(it.text("icon")!!) || !said(it.obj("label")) }?.let { "없는 단계 $it" }
    }

    private fun rules(part: String, v: JsonElement): String? {
        fun must(ok: Boolean, why: () -> String): String? = if (ok) null else why()
        return when (part) {
            "hosts" -> v.jsonArray.map { it.jsonObject }.let { l -> must(l.size <= 2 && l.map { it.num("mark") }.toSet().size == l.size && l.map { it.text("id") }.toSet().size == l.size) { "컴퓨터 $l" } }
            "route" -> v.jsonObject.let { r ->
                val phase = r.text("phase")!!
                must((r.text("target") != null) == (phase == "controlling")) { "$phase 대상 ${r.text("target")}" }
                    ?: must(phase != "waiting" || !none(r["reason"])) { "$phase 이유가 없다" }
                    ?: must(r.num("elapsedMs") >= 0) { "시간 $r" }
            }
            "deck" -> v.jsonObject.let { d ->
                val slots = d.list("slots"); val modes = d.list("modes")
                must(slots.map { it.num("cell") } == (1..12).toList()) { "칸 순서" }
                    ?: must(slots.count { it.text("emphasis") == "true" } <= 1) { "강조가 여럿" }
                    ?: must(modes.size != 1 && modes.map { it.text("id") }.toSet().size == modes.size) { "모드 $modes" }
                    ?: must(d.num("pages") in 1..3 && d.num("page") in 0 until d.num("pages")) { "쪽 ${d["page"]}/${d["pages"]}" }
                    ?: must(d.text("modeId") == null || modes.isEmpty() || modes.any { it.text("id") == d.text("modeId") }) { "없는 모드 ${d["modeId"]}" }
                    ?: slots.firstNotNullOfOrNull { s ->
                        val state = s.text("state")!!; val legend = s.obj("legend")!!
                        must((s.text("actionId") == null) == (state == "empty")) { "빈 칸 $s" }
                            ?: must((state == "ready" || state == "empty") == none(s["reason"])) { "$state 이유 $s" }
                            ?: must(s.text("gesture") != "hold" || none(s["hold"]) && none(s["double"])) { "길게 누르는 키의 보조 동작 $s" }
                            ?: must(state == "empty" || Icons.known(s.text("icon")!!)) { "없는 기호 $s" }
                            ?: must(legend.text("kind") != "keys" || legend.getValue("keys").jsonArray.isNotEmpty()) { "빈 단축키 $s" }
                            ?: must(state == "empty" || said(s.obj("label"))) { "이름 없는 키 $s" }
                            ?: must((s.text("actionId") == Steps.RUN) == (s["steps"] != null)) { "단계가 없는 연속 동작 $s" }
                            ?: if (s["steps"] != null) steps(s) else null
                    }
            }
            "run" -> if (none(v)) null else v.jsonObject.let { r ->
                val most = r.getValue("steps").jsonArray.size; val step = r.num("step")
                must(when (r.text("state")) { "running" -> step in 0 until most; "done" -> step == most && none(r["reason"]); else -> step in 0 until most && !none(r["reason"]) }) { "하던 단계 $r" }
                    ?: must(none(r["cell"]) || r.num("cell") in 1..12) { "없는 칸 $r" }
                    ?: must(none(r["leftMs"]) || r.text("state") == "running" && r.num("leftMs") >= 0 && r.list("steps")[step].text("id")!!.startsWith("wait:")) { "남은 시간 $r" }
                    ?: must(Icons.known(r.text("icon")!!) && said(r.obj("label"))) { "이름 없는 연속 동작 $r" }
                    ?: steps(r)
            }
            "incoming" -> if (none(v)) null else v.jsonObject.let { i ->
                val l = i.list("layouts")
                must(l.map { it.text("id") }.toSet().size == l.size) { "같은 이름의 배열 $i" }
                    ?: must(l.all { it.num("changed") >= 1 && it.list("keys").size <= minOf(12, it.num("changed")) }) { "달라진 것이 없는 배열 $i" }
                    ?: must(l.all { a -> said(a.obj("name")) && a.list("keys").all { Icons.known(it.text("icon")!!) && said(it.obj("label")) } }) { "이름 없는 것 $i" }
                    ?: must(i.list("left").all { !none(it["reason"]) && said(it.obj("name")) }) { "까닭 없이 남은 배열 $i" }
                    ?: must(i.num("same") >= 0 && "lang" !in i.obj("prefs")!!) { "설정 $i" }
            }
            "audio" -> v.jsonObject.let { a ->
                val o = a.getValue("output").jsonObject; val state = o.text("state")!!
                must((state == "ready") || !none(o["reason"])) { "$state 이유가 없다" }
                    ?: must(none(o["volume"]) || o.num("volume") in 0..100) { "음량 $o" }
                    ?: must(a.list("mics").all { m -> m.text("controllable") != "true" || m.text("hostId") == a.text("hostId") }) { "다른 컴퓨터의 마이크" }
            }
            "monitor" -> v.jsonObject.let { m -> must(m.obj("hosts")!!.values.all { it.jsonObject.getValue("history").jsonObject.let { h ->
                h.keys == setOf("cpu", "gpu") && h.values.all { samples -> samples.jsonArray.size == 60 }
            } }) { "지난 값이 너무 많다" } }
            "log" -> must(v.jsonArray.size <= 50 && v.jsonArray.map { it.jsonObject.text("id") }.toSet().size == v.jsonArray.size) { "기록 ${v.jsonArray.size}" }
            "edit" -> v.jsonObject.let { e ->
                must(e.list("versions").size <= 10 && e.list("versions").count { it.text("current") == "true" } <= 1) { "지난 배열 ${e["versions"]}" }
                    ?: must(e.list("actions").all { Icons.known(it.text("icon")!!) && (it.text("state") == "ready" || !none(it["reason"])) }) { "동작 목록" }
                    ?: must(e.obj("recording")?.let { r -> r.text("state") !in setOf("denied", "failed") || !none(r["reason"]) } != false) { "기록 ${e["recording"]}" }
            }
            "setup" -> v.jsonObject.let { s ->
                val p = s.obj("pairing")!!
                must((p.text("step") == "compare") == (p.text("code") != null) && (p.text("step") != "failed" || !none(p["reason"]))) { "등록 $p" }
                    ?: must(s.keys == setOf("pairing")) { "등록 화면에 알 수 없는 단계 $s" }
            }
            "library" -> v.jsonObject.let { l -> must(l.list("apps").let { a -> a.map { it.text("ref") }.toSet().size == a.size && a.all { it.text("support") == "linked" || it.text("linkState") == null } }) { "보관함 $l" } }
            else -> null
        }
    }

    // ── 듣기 ──

    /** 시험 하나의 시나리오를 그대로 다시 돌린다. */
    private fun replay(type: Class<*>) {
        for (m in type.declaredMethods.filter { it.isAnnotationPresent(Test::class.java) }.sortedBy { it.name }) {
            val it = type.getDeclaredConstructor().newInstance()
            type.declaredFields.firstOrNull { f -> f.isAnnotationPresent(TempDir::class.java) }?.let { f -> f.isAccessible = true; f.set(it, File(dir, "${type.simpleName}-${m.name.hashCode()}").also { d -> val _ = d.mkdirs() }) }
            m.isAccessible = true
            try { m.invoke(it) } catch (e: InvocationTargetException) { throw AssertionError("${type.simpleName} ${m.name}", e.targetException) }
        }
    }

    @Test fun `오간 말과 화면 상태는 모두 규약 안에 있다`() {
        World.ear = { kind, text -> hear(kind, json.parseToJsonElement(text).jsonObject) }
        try { for (t in listOf(EngineTest::class.java, SequenceTest::class.java, ImportTest::class.java)) replay(t); EngineFuzzTest().also { it.dir = File(dir, "fuzz") }.swarm(1..60) } finally { World.ear = null }
        // 1.0 태블릿에서 오던 네 메시지도 새 호스트가 읽고 안전하게 무시할 수 있어야 한다.
        // 실제 1.1 태블릿은 보내지 않으므로 호환성 표본을 명시한다.
        for (legacy in listOf<ToHost>(ToHost.Probe("status"), ToHost.CalBegin("old"),
            ToHost.CalMark("old", 1), ToHost.CalEnd("old", false, "hub"))) {
            hear("tablet", json.encodeToJsonElement(ToHost.serializer(), legacy).jsonObject)
        }
        // 컴퓨터 창의 상태와 드문 답은 기준 구현의 기록에 있다. QR은 네이티브 쪽이 그린다.
        val host = json.parseToJsonElement(File(contract, "vectors/host.json").readText()).jsonObject; val maps = host.getValue("maps").jsonObject
        for (run in host.getValue("runs").jsonArray.map { it.jsonObject }) {
            fun window(p: JsonObject) = p.forEach { (k, v) -> hear("window", JsonObject(mapOf(k to if (k != "pairing") v else JsonObject(v.jsonObject - "link" + ("qr" to if (none(v.jsonObject["link"])) JsonNull else JsonObject(mapOf("size" to JsonPrimitive(21), "cells" to JsonPrimitive("1")))))))) }
            window(run.getValue("ui").jsonObject)
            for (s in run.getValue("steps").jsonArray.map { it.jsonObject }) {
                s.obj("ui")?.let(::window)
                for (m in s["out"]?.jsonArray.orEmpty().mapNotNull { it.jsonObject.obj("m") }) hear("host", if (m.text("t") == "map") JsonObject(m + ("items" to maps.getValue(m.text("items")!!))) else m)
            }
        }
        assertEquals(emptyList(), wrong.toList(), "규약과 어긋난 상태")

        if (System.getProperty("traces") == "write") file.writeText(buildString {
            append("{\"note\":\"시험에서 실제로 오간 말과 화면 상태. 생김새마다 하나. MessagesTest.kt가 만든다. 손으로 고치지 않는다.\"")
            for ((name, k) in kinds) append(",\n\"$name\":[\n").append(k.kept.joinToString(",\n")).append("\n]")
            append("}\n")
        })
        val known = json.parseToJsonElement(file.readText()).jsonObject
        println("오간 말과 상태 ${count}개 · 남긴 것 ${kinds.map { "${it.key} ${known.getValue(it.key).jsonArray.size}" }} · ${file.length() / 1024} KiB")
        for ((name, k) in kinds) {
            val had = HashSet<String>().also { s -> known.getValue(name).jsonArray.forEach { shape(it, "", s) } }
            assertEquals(emptyList(), (k.seen - had).sorted().take(20), "$name: 처음 보는 생김새. -Dtraces=write로 다시 만든다")
        }
    }
}
