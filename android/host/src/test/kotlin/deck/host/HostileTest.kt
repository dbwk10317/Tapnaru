package deck.host

import deck.core.*
import kotlinx.serialization.json.*
import org.junit.jupiter.api.io.TempDir
import java.io.File
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicLong
import kotlin.random.Random
import kotlin.test.Test
import kotlin.test.assertTrue

/**
 * 형식은 알지만 값이 엉망인 상대. 무슨 말을 들어도 오류로 멈추지 않고, 정상인 연결로 바뀌면 다시 일한다.
 * TLS와 신원 확인이 막아 주는 일이지만, 다른 판의 프로그램이나 우리 쪽 실수도 같은 모습으로 나타난다.
 */
class HostileTest {
    @TempDir lateinit var dir: File
    private val bent = AtomicLong()

    /** 글자 하나를 바꾸는 것이 아니라 값의 뜻을 바꾼다. 형식 검사만 지나고 뒤에서 터지는 값을 찾는다. */
    private class Bender(private val r: Random) {
        fun text(text: String): String {
            var e = json.parseToJsonElement(text)
            repeat(r.nextInt(1, 4)) { e = bend(e) }
            return e.toString()
        }
        fun bend(e: JsonElement): JsonElement = when {
            e is JsonObject && e.isNotEmpty() && r.nextInt(12) != 0 -> {
                val k = e.keys.random(r)
                when (r.nextInt(12)) { 0 -> JsonObject(e - k); 1 -> JsonObject(e + (WORDS.random(r) to e.getValue(k))); else -> JsonObject(e + (k to bend(e.getValue(k)))) }
            }
            e is JsonArray && e.isNotEmpty() && r.nextInt(8) != 0 -> {
                val i = r.nextInt(e.size)
                JsonArray(when (r.nextInt(6)) { 0 -> e - e[i]; 1 -> e + e[i]; 2 -> e.reversed(); else -> e.toMutableList().also { it[i] = bend(it[i]) } })
            }
            // 대개는 같은 종류의 다른 값으로 바꾼다. 그래야 형식 검사를 지난다.
            e is JsonPrimitive && e.isString && r.nextInt(5) != 0 -> JsonPrimitive(when (r.nextInt(6)) { 0 -> ""; 1 -> "가".repeat(r.nextInt(1, 3000)); 2 -> e.content.reversed(); 3 -> e.content + "\u202E\n"; else -> WORDS.random(r) })
            e is JsonPrimitive && e.booleanOrNull != null && r.nextInt(5) != 0 -> JsonPrimitive(!e.boolean)
            e is JsonPrimitive && e.doubleOrNull != null && r.nextInt(5) != 0 -> JsonPrimitive(when (r.nextInt(8)) { 0 -> 0; 1 -> -1; 2 -> Int.MAX_VALUE; 3 -> Int.MIN_VALUE; 4 -> Long.MAX_VALUE; 5 -> Long.MIN_VALUE; else -> e.content.toDouble().toLong() + r.nextInt(-3, 4) } as Number)
            else -> listOf(JsonNull, JsonPrimitive(0), JsonPrimitive(""), JsonPrimitive(true), JsonObject(emptyMap()), JsonArray(emptyList()), JsonPrimitive(1e300), JsonPrimitive("x")).random(r)
        }
        private companion object {
            val WORDS = ("auto single manual hub keyboard none present absent unknown on_path off_path ready locked asleep keys link host on off lost active excluded blocked available control observe " +
                "waiting saved denied failed sent done cancelled lease_expired hub_left released replaced unpaired pending here speaker headphones blender.move blender.render common.save host.volume user.abc user. open:x * " +
                "obs obs.record obs.scene obs.scene:sc0 obs.none deck:windows:obs64 link_off app_closed working choice_gone observing live shot sc0 scene record next " +
                "Ctrl+Z Alt+F4 Shift Ctrl+ OBJECT EDIT_MESH object mesh object/0/1 object/9/99 windows:blender windows:notes host-desk host-mac0 repeat hold tap double obsidian system ko deck.1 0 -1 full t cal rev items").split(' ') + listOf("|", "/", ".", "\u0000", "a b")
        }
    }

    /** 화면에서 올 수 있는 뜻을 아무렇게나 고른다. 칸과 이름은 범위를 벗어나기도 한다. */
    private fun World.poke(r: Random) {
        val host = listOf("host-desk", "host-mac0", "nobody").random(r); val ref = listOf("windows:blender", "macos:chrome", "windows:notes", "").random(r); val cell = r.nextInt(-1, 15)
        val some = screen.deck.slots.random(r)
        when (r.nextInt(22)) {
            in 0..6 -> { val _ = press(r.nextInt(12) + 1, listOf("tap", "hold", "double", "repeat", "?").random(r)) }
            7 -> ui("page", "page" to r.nextInt(-2, 5)); 8 -> ui("mode", "id" to listOf("mesh", "object", "").random(r)); 9 -> ui("pin", "on" to r.nextBoolean()); 10 -> ui("pin.return")
            11 -> ui("volume", "token" to screen.audio.token, "value" to listOf(-5, 50, 1e9).random(r), "final" to r.nextBoolean())
            12 -> { ui("edit.begin"); ui("edit.assign", "cell" to cell, "actionId" to some.actionId); ui("edit.gesture", "cell" to cell, "hold" to "repeat", "double" to some.actionId); ui("edit.swap", "a" to cell, "b" to 3); ui("edit.style", "cell" to cell, "label" to "\u202E", "icon" to "x") }
            13 -> ui(listOf("edit.commit", "edit.discard", "edit.undo", "edit.reset").random(r)); 14 -> ui("edit.record", "cell" to cell, "label" to "가")
            15 -> ui(listOf("app.add", "app.exclude", "app.block", "app.purge").random(r), "hostId" to host, "ref" to ref); 16 -> ui("route.pick", "hostId" to host); 17 -> ui(listOf("route.refresh", "route.release", "route.cancel").random(r))
            18 -> ui("export"); 19 -> ui("library.host", "hostId" to host); 20 -> ui("cal.open"); 21 -> screen.notice?.let { ui("notice.action", "id" to it.id) }
        }
    }

    private fun swarm(seeds: IntRange, one: (Int) -> Unit) {
        val pool = Executors.newFixedThreadPool((Runtime.getRuntime().availableProcessors() / 2).coerceAtLeast(2))
        val failures = seeds.map { seed -> pool.submit<String?> { try { one(seed); null } catch (e: Throwable) { "씨앗 $seed: $e\n    ${e.stackTrace.filter { "deck." in it.className }.take(8).joinToString("\n    ")}" } } }.mapNotNull { it.get() }
        pool.shutdown()
        assertTrue(failures.isEmpty(), "실패 ${failures.size}건\n" + failures.distinctBy { it.substringAfter("\n") }.take(12).joinToString("\n"))
    }

    /** 새로 이어지면 정상으로 돌아온다. 엉뚱한 말 때문에 스스로 멈춘 연결은 사용자가 다시 찾기를 누른다. */
    private fun World.heals(seed: Int, may: Set<String> = emptySet()) {
        bend = null; run(3000)
        for (p in pcs) p.links.toList().forEach { it.cut() }
        ui("edit.discard"); ui("pin", "on" to false); ui("route.refresh")
        val at = desk
        if (wait(5000) { screen.hosts.any { it.id == at.sim.id && it.link == "up" } } != null) switch(at)
        val back = wait(12_000) { screen.route.target == at.sim.id && screen.deck.hostId == at.sim.id }
        if (back == null && screen.route.reason?.code !in may) error("돌아오지 못했다: ${screen.route} ${screen.hosts}")
        check(screen.deck.slots.size == 12) { "씨앗 $seed" }
    }

    private fun mayhem(up: Boolean, seeds: IntRange, may: Set<String> = emptySet()) = swarm(seeds) { seed ->
        val w = World(seed, File(dir, "$up$seed")).ready(); val r = Random(seed * 31); val bender = Bender(r)
        if (seed % 2 == 0) for (p in w.pcs) { p.change { obs() }; w.run(100); w.ui("app.add", "hostId" to p.sim.id, "ref" to p.sim.installed.last().ref) }
        for (p in w.pcs) p.sim.spied = { e ->
            val holding = p.host!!.lease("tablet-0001")?.holding
            check(holding == "single") { "자격 없이 실행했다: $holding ${e.action}" }
            e.chord?.let { c -> check(Chord.parse(c, Os.of(p.sim.os))?.blocked == false) { "막아야 할 조합 $c" } }
        }
        w.bend = { text, toHost ->
            // 인사가 늘 깨지면 이어지지도 못한다. 인사는 가끔만 바꾼다.
            val greeting = listOf("\"challenge\"", "\"hello\"", "\"welcome\"").any { it in text.take(24) }
            if (toHost != up || r.nextInt(if (greeting) 25 else 5) != 0) text else { bent.incrementAndGet(); bender.text(text) }
        }
        repeat(120) {
            when (r.nextInt(14)) {
                12 -> w.pcs.random(r).let { p -> p.change { installed.firstOrNull { it.pack == "obs" }?.let { open(SimPc.Window(it.ref, it.name, "obs")) } } }
                13 -> w.pcs.random(r).let { p -> p.change { if (installed.any { it.pack == "obs" }) obs(*List(r.nextInt(6)) { "장면 $it" }.toTypedArray(), running = r.nextInt(5) != 0) } }
                0 -> w.switch(if (w.target === w.desk) w.mac else w.desk)
                1 -> w.pcs.random(r).let { p -> p.change { val name = listOf("blender", "chrome", "notes").random(r); open(SimPc.Window("$os:$name", name, name.takeIf { it != "notes" }, if (r.nextBoolean()) "on" else "none", "OBJECT")) } }
                2 -> w.pcs.random(r).let { p -> p.change { volume = r.nextInt(100) } }
                3 -> w.pcs.random(r).links.toList().forEach { it.cut() }
                4 -> w.pcs.random(r).let { p -> if (p.sim.asked is Ask.Confirm) p.press(true) else if (p.sim.asked is Ask.Record) p.run { val _ = p.host!!.recorded("Ctrl+J") } }
                else -> w.poke(r)
            }
            w.run(r.nextLong(0, 700))
        }
        w.run(200)
        w.heals(seed, may)
    }

    @Test fun `태블릿은 엉망인 컴퓨터의 말에 멈추지 않는다`() { mayhem(false, 1..120); println("엉망인 컴퓨터의 말 ${bent.get()}개") }
    @Test fun `컴퓨터는 엉망인 태블릿의 말에 멈추지 않는다`() { mayhem(true, 1..120); println("엉망인 태블릿의 말 ${bent.get()}개") }

    @Test fun `손으로 고친 설정으로도 켜지고 일한다`() {
        val booted = AtomicLong()
        swarm(1..60) { seed ->
            val folder = File(dir, "s$seed"); val w = World(seed, folder).ready(); val r = Random(seed); val bender = Bender(r)
            w.pcs.forEach { p -> p.change { obs() } }; w.run(200)
            w.ui("edit.begin"); w.ui("edit.assign", "cell" to 2, "actionId" to "common.save"); w.ui("edit.assign", "cell" to 3, "actionId" to w.screen.edit.actions.first { it.id.startsWith("obs.scene:") }.id); w.ui("edit.assign", "cell" to 4, "actionId" to w.screen.edit.actions.first { it.id.startsWith("open:") }.id)
            w.ui("edit.gesture", "cell" to 4, "hold" to "obs.muteMic", "double" to null); w.ui("edit.record", "cell" to 5, "label" to "합치기"); w.run(100); val _ = w.desk.host!!.recorded("Ctrl+J"); w.run(100); w.ui("edit.commit")
            w.ui("pref", "key" to "theme", "value" to "dark"); w.run(200)
            val tablet = File(folder, "deck.json").readText(); val computers = w.pcs.associateWith { json.encodeToString(HostSaved.serializer(), it.saved) }
            repeat(12) {
                fun <T> bend(text: String, read: (String) -> T): T { while (true) { val t = try { read(bender.text(text)) } catch (_: IllegalArgumentException) { continue }; return t } }
                w.pcs.forEach { it.stop() }; w.run(50)
                File(folder, "deck.json").writeText(bend(tablet) { val _ = json.decodeFromString(Saved.serializer(), it); it })
                for ((p, text) in computers) { p.saved = bend(text) { json.decodeFromString(HostSaved.serializer(), it) }; p.start() }
                w.relaunch(); booted.incrementAndGet()
                repeat(25) { w.poke(r); w.run(r.nextLong(0, 200)) }
                w.ui("edit.discard")
            }
            // 제대로 된 설정으로 돌아가면 그대로 쓴다.
            w.pcs.forEach { it.stop() }; w.run(50); File(folder, "deck.json").writeText(tablet); for ((p, text) in computers) { p.saved = json.decodeFromString(HostSaved.serializer(), text); p.start() }
            w.relaunch(); checkNotNull(w.wait(9000) { w.screen.route.target != null }) { "${w.screen.route}" }
        }
        println("고친 설정으로 켠 횟수 ${booted.get()}")
    }

    @Test fun `화면에서 온 엉뚱한 뜻에 멈추지 않는다`() = swarm(1..24) { seed ->
        val w = World(seed, File(dir, "u$seed")).ready(); val r = Random(seed); val bender = Bender(r)
        val intents = listOf(
            """{"t":"press","ref":1,"cell":3,"token":"x","gesture":"tap"}""", """{"t":"page","page":1}""", """{"t":"edit.begin"}""", """{"t":"edit.swap","a":1,"b":2}""", """{"t":"edit.assign","cell":1,"actionId":"common.save"}""", """{"t":"edit.assign","cell":2,"actionId":"obs.scene:sc0"}""", """{"t":"edit.gesture","cell":3,"hold":"deck:windows:obs64","double":"obs.record"}""",
            """{"t":"edit.style","cell":1,"label":"가","icon":"key"}""", """{"t":"edit.gesture","cell":1,"hold":"repeat","double":"common.save"}""", """{"t":"edit.commit"}""", """{"t":"edit.restore","version":"v"}""", """{"t":"volume","token":"x","value":40,"final":true}""",
            """{"t":"pref","key":"textScale","value":1.15}""", """{"t":"pref","key":"theme","value":"light"}""", """{"t":"host.rename","hostId":"host-desk","name":"책상"}""", """{"t":"app.add","hostId":"host-desk","ref":"windows:notes"}""", """{"t":"route.pick","hostId":"host-desk"}""", """{"t":"ready"}""",
        )
        repeat(4000) { w.screen.results.clear(); w.raw(bender.text(intents.random(r))); if (r.nextInt(8) == 0) w.run(r.nextLong(0, 40)) }
        w.ui("edit.discard"); w.heals(seed)
    }
}
