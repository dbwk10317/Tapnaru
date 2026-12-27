package deck.host

import deck.core.CalCount
import deck.core.FromHost
import deck.core.Usb
import deck.core.json
import kotlinx.serialization.json.*
import kotlin.test.Test
import kotlin.test.assertEquals

class UsbVectorTest {
    private val file = vector("usb")
    private val nodes = file.getValue("nodes").jsonObject.mapValues { json.decodeFromJsonElement(UsbNode.serializer(), it.value) }
    private val groups = file.getValue("groups").jsonObject.mapValues { it.value.names() }
    private fun JsonElement.names() = jsonArray.map { it.jsonPrimitive.content }
    private fun tree(names: List<String>) = names.flatMap { groups[it] ?: listOf(it) }.map(nodes::getValue)

    private fun boundary(o: JsonObject): Boundary {
        val only = o.getValue("only").names()
        fun device(name: String) = nodes.getValue(name).let { Boundary.Device(it.id, it.product, name in only) }
        return Boundary(o.getValue("cal").jsonPrimitive.content, o.getValue("basis").jsonPrimitive.content, o.getValue("hub").jsonPrimitive.contentOrNull?.let(::device),
            o.getValue("keyboards").names().map(::device), o.getValue("speakers").names().map(::device))
    }

    @Test fun `공통 벡터`() {
        for (case in file.getValue("cases").jsonArray.map { it.jsonObject }) {
            var reported: FromHost.CalReport? = null
            var stored: Boundary? = null
            val saved = case.getValue("saved").jsonPrimitive.contentOrNull?.let { boundary(file.getValue("boundaries").jsonObject.getValue(it).jsonObject) }
            val watch = UsbWatch(saved, { reported = it }, { stored = it })
            var run = ""
            case.getValue("steps").jsonArray.map { it.jsonObject }.forEachIndexed { n, s ->
                val at = s.getValue("at").jsonPrimitive.long
                val where = "${case.getValue("name").jsonPrimitive.content} · ${n + 1}번째(${at}ms)"
                reported = null; stored = null
                val target = s["run"]?.jsonPrimitive?.content ?: run
                val before = watch.usb
                val told = when {
                    "seen" in s -> watch.seen(tree(s.getValue("seen").names()), at, s["again"]?.names().orEmpty().mapTo(HashSet()) { nodes.getValue(it).id })
                    "begin" in s -> { run = s.getValue("begin").jsonPrimitive.content; watch.begin(run, at); false }
                    "mark" in s -> { watch.mark(target, s.getValue("mark").jsonPrimitive.int, at); false }
                    "end" in s -> s.getValue("end").jsonPrimitive.contentOrNull.let { watch.end(target, it != null, it ?: "hub") }
                    else -> { watch.tick(at); false }
                }
                assertEquals(before != watch.usb, told, "$where 돌려준 값")
                s["changed"]?.let { assertEquals(it.jsonPrimitive.boolean, told, "$where changed") }
                s["usb"]?.let { want -> val got = json.encodeToJsonElement(Usb.serializer(), watch.usb).jsonObject; same(want.jsonObject, got, where) }
                s["speaker"]?.let { assertEquals(it.jsonPrimitive.booleanOrNull, watch.speaker, "$where speaker") }
                s["wake"]?.let { assertEquals(it.jsonPrimitive.longOrNull, watch.wakeAt, "$where wake") }
                s["report"]?.let { report(it, reported, where) }
                s["boundary"]?.let { want ->
                    if (want is JsonNull) assertEquals(null, stored, "$where boundary") else {
                        val b = checkNotNull(stored) { "$where 저장하지 않았다" }
                        val o = want.jsonObject
                        o["cal"]?.let { assertEquals(it.jsonPrimitive.content, b.cal, where) }
                        o["basis"]?.let { assertEquals(it.jsonPrimitive.content, b.basis, where) }
                        o["hub"]?.let { assertEquals(it.jsonPrimitive.contentOrNull?.let { h -> nodes.getValue(h).id }, b.hub?.id, "$where hub") }
                        o["keyboards"]?.let { assertEquals(it.names().map { k -> nodes.getValue(k).id }, b.keyboards.map { k -> k.id }, "$where keyboards") }
                        o["speakers"]?.let { assertEquals(it.names().map { k -> nodes.getValue(k).id }, b.speakers.map { k -> k.id }, "$where speakers") }
                        o["only"]?.let { assertEquals(it.names().map { k -> nodes.getValue(k).id }.toSet(), (listOfNotNull(b.hub) + b.keyboards + b.speakers).filter { d -> d.only }.map { d -> d.id }.toSet(), "$where only") }
                    }
                }
            }
        }
    }

    private fun same(want: JsonObject, got: JsonObject, where: String) = want.forEach { (k, v) -> assertEquals(v, got[k] ?: JsonNull, "$where $k") }

    private fun report(want: JsonElement, got: FromHost.CalReport?, where: String) {
        if (want is JsonPrimitive) return assertEquals(null, got, "$where 보내지 않아야 한다")
        val r = checkNotNull(got) { "$where 보고가 없다" }
        fun CalCount.list() = listOf(hub, keyboard, mouse, speaker, other)
        for ((k, v) in want.jsonObject) when (k) {
            "leg" -> assertEquals(v.jsonPrimitive.int, r.leg, "$where leg")
            "settled" -> assertEquals(v.jsonPrimitive.boolean, r.settled, "$where settled")
            "gained" -> assertEquals(v.jsonArray.map { it.jsonPrimitive.int }, r.gained.list(), "$where gained")
            "lost" -> assertEquals(v.jsonArray.map { it.jsonPrimitive.int }, r.lost.list(), "$where lost")
            "moves" -> assertEquals((v as? JsonArray)?.names(), if (r.hub == null) null else listOf("hub" to r.hub, "keyboard" to r.keyboard, "speaker" to r.speaker, "tablet" to r.tablet).filter { it.second == true }.map { it.first }, "$where moves")
            else -> error("모르는 항목 $k")
        }
    }
}
