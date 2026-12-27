package deck.core

import org.junit.jupiter.api.io.TempDir
import java.io.File
import java.util.concurrent.Executor
import kotlin.test.*

class StoreTest {
    @TempDir lateinit var dir: File
    private val main get() = File(dir, "deck.json")
    private val previous get() = File(dir, "deck.prev.json")
    private fun saved(name: String) = Saved(
        hosts = listOf(HostRecord("host-desk", name, "windows", "desktop", 1, "k".repeat(43), listOf("192.168.0.10:47611"))),
        preferred = "host-desk", prefs = Prefs(theme = "dark"), apps = mapOf("host-desk|windows:blender" to SavedApp("Blender", "blender", 5)),
    )

    @Test fun `처음 켜면 비어 있고 되돌렸다고 하지 않는다`() { val l = Store(dir).load(); assertEquals(Saved(), l.saved); assertFalse(l.recovered) }
    @Test fun `정한 것이 없을 때만 기기가 고른 첫 설정을 쓴다`() {
        val first = Prefs(lang = "en"); assertEquals(Saved(prefs = first), Store(dir, first).load().saved)
        assertTrue(Store(dir, first).save(saved("하나"))); assertEquals(saved("하나"), Store(dir, first).load().saved)
    }

    @Test fun `저장한 것을 그대로 읽는다`() {
        assertTrue(Store(dir).save(saved("하나"))); assertTrue(Store(dir).save(saved("둘")))
        val l = Store(dir).load(); assertEquals(saved("둘"), l.saved); assertFalse(l.recovered)
        assertFalse(File(dir, "deck.new.json").exists())
    }

    @Test fun `어디에서 잘려도 앞의 정상 파일로 되돌린다`() {
        val store = Store(dir); store.save(saved("하나")).let(::assertTrue); store.save(saved("둘")).let(::assertTrue)
        val whole = main.readBytes(); val good = previous.readBytes()
        for (n in 0 until whole.size step 7) {
            main.writeBytes(whole.copyOf(n)); previous.writeBytes(good)
            val l = Store(dir).load(); assertEquals(saved("하나"), l.saved, "$n 바이트"); assertTrue(l.recovered)
        }
        // 되돌린 뒤 저장하면 망가진 파일이 정상 사본을 덮지 않는다.
        assertTrue(store.save(saved("셋"))); assertEquals(saved("셋"), Store(dir).load().saved)
        main.writeText("{"); assertEquals(saved("하나"), Store(dir).load().saved)
    }

    @Test fun `둘 다 망가지면 비우고 시작하되 원본을 옆에 남긴다`() {
        dir.mkdirs(); main.writeText("망가짐"); previous.writeText("{\"format\":1,\"hosts\":3}")
        val l = Store(dir).load(); assertEquals(Saved(), l.saved); assertTrue(l.recovered); assertEquals("망가짐", File(dir, "deck.damaged.json").readText())
    }

    @Test fun `새 버전이 쓴 파일을 아는 척하지 않는다`() {
        dir.mkdirs(); main.writeText(json.encodeToString(Saved.serializer(), saved("미래").copy(format = 2)))
        val l = Store(dir).load(); assertEquals(Saved(), l.saved); assertTrue(l.recovered); assertTrue(File(dir, "deck.damaged.json").exists())
    }

    @Test fun `모르는 칸은 넘기고 빠진 칸은 기본값으로 읽는다`() {
        dir.mkdirs(); main.writeText("{\"format\":1,\"later\":{\"a\":[1]},\"cal\":\"k123\"}")
        val l = Store(dir).load(); assertEquals(Saved(), l.saved); assertFalse(l.recovered)
    }

    @Test fun `쓰지 못하면 거짓을 돌려주고 앞의 것을 지킨다`() {
        val store = Store(dir); assertTrue(store.save(saved("하나")))
        assertTrue(File(dir, "deck.new.json").mkdirs())                       // 새 파일을 만들 수 없다.
        assertFalse(store.save(saved("둘"))); assertEquals(saved("하나"), Store(dir).load().saved)
        val blocked = File(dir, "file"); blocked.writeText("x"); assertFalse(Store(blocked).save(saved("셋"))); assertEquals("x", blocked.readText())
    }

    @Test fun `이름을 바꾸다가 꺼져도 다 써 둔 새 파일을 쓴다`() {
        val store = Store(dir); assertTrue(store.save(saved("하나"))); assertTrue(store.save(saved("둘")))
        // 앞의 것을 옆으로 옮기고 새것의 이름을 바꾸기 직전
        val next = File(dir, "deck.new.json"); assertTrue(main.renameTo(next)); assertTrue(previous.exists())
        Store(dir).load().let { assertEquals(saved("둘"), it.saved); assertFalse(it.recovered) }
        // 새것이 덜 쓰였으면 앞의 것을 쓴다.
        next.writeText("{"); Store(dir).load().let { assertEquals(saved("하나"), it.saved); assertTrue(it.recovered) }
        // 정상 파일이 있으면 쓰다 만 것은 보지 않는다.
        assertTrue(store.save(saved("셋"))); next.writeText(json.encodeToString(Saved.serializer(), saved("넷"))); assertEquals(saved("셋"), Store(dir).load().saved)
    }

    @Test fun `맡긴 것은 뒤에서 쓰고 가장 새것만 쓴다`() {
        val work = ArrayDeque<Runnable>(); var failed = 0
        val store = Store(dir, later = Executor { work += it }).also { it.failed = { failed++ } }
        store.keep(saved("하나")); store.keep(saved("둘")); assertFalse(main.exists(), "부른 쪽을 붙잡지 않는다")
        while (work.isNotEmpty()) work.removeFirst().run()
        assertEquals(saved("둘"), Store(dir).load().saved); assertFalse(previous.exists(), "한 번만 썼다")
        // 기다려서 쓴 것이 더 새것이다. 뒤늦게 옛것으로 덮지 않는다.
        store.keep(saved("셋")); assertTrue(store.save(saved("넷"))); while (work.isNotEmpty()) work.removeFirst().run(); assertEquals(saved("넷"), Store(dir).load().saved)
        // 아직 쓰지 않은 것도 읽을 때는 빠뜨리지 않는다.
        store.keep(saved("다섯")); assertEquals(saved("다섯"), store.load().saved); while (work.isNotEmpty()) work.removeFirst().run(); assertEquals(saved("다섯"), Store(dir).load().saved)
        // 쓰지 못하면 알리고, 다음에 저장할 때 함께 쓴다.
        val blocked = File(dir, "deck.new.json").also { assertTrue(it.mkdirs()) }
        store.keep(saved("여섯")); assertFalse(store.save(saved("일곱"))); while (work.isNotEmpty()) work.removeFirst().run(); assertEquals(1, failed); assertEquals(saved("다섯"), Store(dir).load().saved)
        assertTrue(blocked.delete()); assertEquals(saved("여섯"), store.load().saved, "저장하지 못한 편집은 버리고 맡긴 것은 남는다")
    }

    @Test fun `맡은 것을 쓰지 못하는 동안에도 마지막 내용을 잃지 않는다`() {
        val store = Store(dir); assertTrue(store.save(saved("하나"))); val blocked = File(dir, "deck.new.json"); assertTrue(blocked.mkdirs())
        store.keep(saved("둘")); assertEquals(saved("둘"), store.load().saved, "디스크에 있는 것은 옛것이다"); assertEquals(saved("하나"), Store(dir).load().saved)
        assertTrue(blocked.delete()); assertEquals(saved("둘"), store.load().saved); assertEquals(saved("둘"), Store(dir).load().saved, "쓸 수 있게 되면 쓴다")
    }

    @Test fun `망가진 파일을 옆에 남기지 못해도 켜진다`() {
        dir.mkdirs(); main.writeText("망가짐"); File(dir, "deck.damaged.json/x").mkdirs()
        val l = Store(dir).load(); assertEquals(Saved(), l.saved); assertTrue(l.recovered)
    }

    @Test fun `손으로 고쳤거나 어긋난 값은 버리고 나머지는 살린다`() {
        val good = saved("책상")
        fun load(s: Saved): Store.Loaded { dir.mkdirs(); main.writeText(json.encodeToString(Saved.serializer(), s)); return Store(dir).load() }
        val host = good.hosts.single()
        assertEquals(listOf("192.168.0.10:47611"), load(good.copy(hosts = listOf(host.copy(addresses = listOf("8.8.8.8:443", "192.168.0.10:47611", "x"))))).saved.hosts.single().addresses)
        assertEquals(null, load(good.copy(preferred = "줄\n바꿈")).saved.preferred)
        // 등록을 해제한 컴퓨터의 기록. 다시 등록한 것과 모르는 운영체제는 남기지 않는다.
        assertEquals(mapOf("gone" to "macos"), load(good.copy(once = mapOf("gone" to "macos", "x y" to "macos", "odd" to "linux", "host-desk" to "windows"))).saved.once)
        // 같은 컴퓨터가 두 번 있거나 셋이 넘어도 켜진다.
        val many = load(good.copy(hosts = List(5) { host })).saved.hosts; assertEquals(1, many.size)
        assertFalse(load(good).recovered)
    }

    @Test fun `연속 동작은 단계를 모두 알 때만 남고 아니면 칸이 통째로 빈다`() {
        fun cell(vararg ids: String) = Cell(Steps.RUN, steps = ids.map(::Step))
        fun sane(c: Cell) = Layout.sane(Packs.common, mapOf("home/0/1" to c)).getValue("home/0/1")
        val whole = cell("open:windows:blender", "common.copy", "obs.record=on", "obs.scene:abc", "wait:3000", "host.mic=off", "host.mute=on", "host.volume:30", "host.output:스피커 (USB)", "user.key-0001"); assertEquals(whole, sane(whole))
        // 빠진 채로 나머지를 하면 다른 일이 된다.
        for (bad in listOf("common.nothing", "obs.record", "obs.record=maybe", "common.copy=on", "obs.scene:a b", "obs.scene", "obs.scene:abc=on", "wait:1", "wait:-500", "host.volume:55", "host.volume:x", "host.mic", "host.output:", "host.output:" + "가".repeat(121), "deck.steps", "deck.add", "deck:windows:obs64", "agent:claude", "user.", "", "open")) assertEquals(Cell(null), sane(cell("common.copy", bad)), bad)
        assertEquals(Cell(null), sane(cell())); assertEquals(Cell(null), sane(Cell(Steps.RUN))); assertEquals(10, sane(cell(*Array(10) { "wait:500" })).steps!!.size); assertEquals(Cell(null), sane(cell(*Array(11) { "wait:500" })))
        // 연속 동작에는 다른 누르기를 얹지 않고, 연속 동작이 아닌 칸에는 단계가 남지 않는다. 장면이 아닌 단계의 이름은 버린다.
        assertEquals(Cell(Steps.RUN, label = "이름", icon = "star", steps = listOf(Step("common.copy"))), sane(Cell(Steps.RUN, "이름", "star", "repeat", "common.copy", "엉뚱", listOf(Step("common.copy", "엉뚱")))))
        assertEquals(Cell("common.copy"), sane(Cell("common.copy", steps = listOf(Step("common.paste"))))); assertEquals(listOf(Step("obs.scene:abc", "게임")), sane(Cell(Steps.RUN, steps = listOf(Step("obs.scene:abc", " 게임\n")))).steps)
        // 다시 읽어도 같다.
        assertEquals(whole, json.decodeFromString(Cell.serializer(), json.encodeToString(Cell.serializer(), whole)))
    }

    @Test fun `두 배열을 견주면 다르게 하는 칸만 나온다`() {
        fun layout(vararg cells: kotlin.Pair<String, Cell>) = Layout(Packs.all.getValue("blender"), mapOf(*cells))
        val none = layout(); val first = none.at(Place("object", 0, 1))!!
        assertEquals(emptyList(), none.differs(layout("object/0/1" to first))); assertEquals(listOf("object/0/1"), none.differs(layout("object/0/1" to Cell(null))).map { "$it" })
        assertEquals(listOf("object/0/2", "mesh/1/3"), layout("mesh/1/3" to Cell("common.copy", "이름")).differs(layout("object/0/2" to Cell("common.copy"))).map { "$it" }.filter { it == "object/0/2" || it == "mesh/1/3" }.sortedDescending())
        // 비운 칸과 처음부터 빈 칸은 같다. 장면의 이름만 다른 것도 같다.
        fun scene(name: String) = "other/1/1" to Cell(Steps.RUN, steps = listOf(Step("obs.scene:abc", name)))
        assertEquals(emptyList(), none.differs(layout("other/1/12" to Cell(null)))); assertEquals(emptyList(), layout(scene("하나")).differs(layout(scene("둘"))))
        assertEquals(1, layout("other/1/1" to Cell(Steps.RUN, steps = listOf(Step("wait:500")))).differs(layout("other/1/1" to Cell(Steps.RUN, steps = listOf(Step("wait:1000"))))).size)
    }
}
