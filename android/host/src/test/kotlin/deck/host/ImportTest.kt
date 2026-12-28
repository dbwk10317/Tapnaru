package deck.host

import deck.core.*
import kotlinx.serialization.json.*
import org.junit.jupiter.api.io.TempDir
import java.io.File
import kotlin.test.*

/** 내보낸 배열을 다시 가져온다. 무엇이 달라지는지 먼저 보이고, 고른 것만 넣고, 넣은 것은 되돌릴 수 있다. */
class ImportTest {
    @TempDir lateinit var dir: File
    private fun ready(seed: Int = 1) = World(seed, dir).ready()

    private val blender = "host-desk|windows:blender"; private val chrome = "host-desk|windows:chrome"; private val home = "host-desk|*"
    private fun World.saved() = store.load().saved
    private fun World.cells(key: String) = saved().profiles[key]?.cells.orEmpty()
    private fun World.edit(work: () -> Unit) { ui("edit.begin"); work(); ui("edit.commit"); run(200) }
    private fun World.clear() = edit { ui("edit.reset") }
    private fun World.assign(cell: Int, action: String?) = ui("edit.assign", "cell" to cell, "actionId" to action)
    private fun World.file(): String { ui("export"); return exported.last() }
    private fun World.look(file: String): Incoming { engine.imported(file); run(200); return assertNotNull(screen.incoming) }
    private fun World.apply(ids: List<String>, prefs: Boolean) { ui("import.apply", "layouts" to JsonArray(ids.map(::JsonPrimitive)), "prefs" to prefs); run(200) }
    private fun World.undo() { ui("notice.action", "id" to screen.notice!!.action!!.id); run(200) }
    private fun text(t: Transfer) = json.encodeToString(Transfer.serializer(), t)

    /** 배열 셋(Blender, 기본 덱, Chrome)과 설정을 고쳐 내보낸 뒤, 처음으로 되돌리고 Chrome은 보관함에서 지운다. */
    private fun World.moved(): String {
        edit { assign(2, "blender.join"); ui("edit.style", "cell" to 2, "label" to "모으기"); assign(4, null); ui("edit.record", "cell" to 5, "label" to "합치기"); run(100); desk.host!!.recorded("Ctrl+J"); run(100) }
        bare(); edit { ui("edit.swap", "a" to 1, "b" to 12) }
        desk.change { open(app("chrome")) }; run(400); edit { assign(9, "common.save") }
        for ((k, v) in listOf("textScale" to 1.3, "theme" to "dark", "lang" to "en")) ui("pref", "key" to k, "value" to v)
        val file = file()
        for ((k, v) in listOf("textScale" to 1.0, "theme" to "auto", "lang" to "ko")) ui("pref", "key" to k, "value" to v)
        for (name in listOf("chrome", "blender")) { ui("app.purge", "hostId" to "host-desk", "ref" to "windows:$name"); run(200) }
        ui("app.add", "hostId" to "host-desk", "ref" to "windows:blender"); bare(); clear(); desk.change { open(app("blender")) }; run(400)
        assertTrue(listOf(blender, chrome, home).all { cells(it).isEmpty() }); assertEquals("available", screen.library.apps.first { it.ref == "windows:chrome" }.state)
        return file
    }

    @Test fun `가져오기 전에 무엇이 달라지는지 보이고 아무것도 바꾸지 않는다`() {
        val w = ready(); val file = w.moved(); val before = w.saved(); val sent = ArrayList<String>(); w.said = { _, t -> if ("\"t\":\"app.set\"" in t || "\"t\":\"shortcut.propose\"" in t) sent += t }
        val seen = w.look(file); val (b, h, c) = listOf(blender, home, chrome).map { id -> seen.layouts.first { it.id == id } }
        assertEquals(3, seen.layouts.size); assertEquals(0, seen.same); assertEquals(emptyList(), seen.left)
        // 비게 되는 칸은 세기만 하고 그리지 않는다. 컴퓨터가 아직 모르는 단축키도 이름을 안다.
        assertEquals(listOf("모으기", "합치기"), b.keys.map { it.label.ko }); assertEquals(3, b.changed); assertEquals(2, h.changed); assertEquals(listOf("저장"), c.keys.map { it.label.ko })
        assertEquals(listOf("Blender", "Chrome"), listOf(b, c).map { it.name.ko }); assertEquals(Packs.common.name, h.name); assertNull(h.icon); assertNotNull(b.icon); assertEquals(setOf("host-desk"), seen.layouts.map { it.hostId }.toSet())
        assertEquals(listOf(false, false, true), listOf(b, h, c).map { it.adds }); assertTrue(seen.layouts.none { it.replaces }); assertEquals(Packs.all.getValue("blender").palette, b.palette)
        assertEquals(listOf("합치기" to listOf("Ctrl", "J")), b.shortcuts.map { it.label to it.legend.keys }); assertTrue(h.shortcuts.isEmpty() && c.shortcuts.isEmpty())
        assertEquals(Incoming.Look(theme = "dark", textScale = 1.3), seen.prefs, "언어는 가져오지 않는다")
        assertEquals(before, w.saved()); assertEquals(emptyList(), sent); w.ui("import.cancel"); w.run(200); assertNull(w.screen.incoming); assertEquals(before, w.saved()); assertEquals(emptyList(), sent)
        w.apply(seen.layouts.map { it.id }, true); assertEquals(before, w.saved(), "그만둔 뒤에 온 말은 듣지 않는다")
    }

    @Test fun `고른 것만 넣고, 추가하지 않은 앱은 함께 추가하고, 되돌리면 모두 앞의 모습이 된다`() {
        val w = ready(); val file = w.moved(); val before = w.saved()
        w.look(file); w.apply(listOf(blender), false); assertNull(w.screen.incoming)
        assertEquals("키 배치 1개를 가져왔습니다", w.screen.notice!!.text.ko); assertEquals(3, w.cells(blender).size); assertTrue(w.cells(home).isEmpty() && w.cells(chrome).isEmpty()); assertEquals(before.prefs, w.saved().prefs)
        assertEquals("모으기", w.screen.deck.slots[1].label.ko); assertEquals("not_approved", w.screen.deck.slots[4].reason?.code); assertEquals(listOf("Ctrl+J"), w.desk.host!!.proposals.values.map { it.chord })
        w.undo(); assertTrue(w.cells(blender).isEmpty()); assertEquals("회전", w.screen.deck.slots[1].label.ko)
        // 이미 넣어 본 단축키는 새것이라고 하지 않는다. 컴퓨터에서 승인하지 않았으면 키가 그렇게 말한다.
        val again = w.look(file); assertEquals(3, again.layouts.size); w.apply(again.layouts.map { it.id }, true)
        assertEquals(Text("키 배치 3개와 설정을 가져왔습니다", "Imported 3 layouts and settings"), w.screen.notice!!.text); assertEquals(1.3 to "dark", w.screen.prefs.let { it.textScale to it.theme }); assertEquals("ko", w.screen.prefs.lang); assertEquals("active", w.desk.saved.apps["windows:chrome"]); assertTrue(chrome in w.saved().apps)
        w.desk.change { open(app("chrome")) }; w.run(400); assertEquals("common.save" to "ready", w.screen.deck.slots[8].let { it.actionId to it.state })
        // 되돌리기 전에 따로 바꾼 설정은 그대로 둔다.
        w.ui("pref", "key" to "haptics", "value" to false); w.ui("pref", "key" to "theme", "value" to "light"); w.undo()
        assertEquals(Triple(1.0, "light", false), w.screen.prefs.let { Triple(it.textScale, it.theme, it.haptics) }); assertTrue(listOf(blender, chrome, home).all { w.cells(it).isEmpty() })
        assertNull(w.desk.saved.apps["windows:chrome"]); assertFalse(chrome in w.saved().profiles); assertFalse(chrome in w.saved().apps); assertEquals("available", w.screen.library.apps.first { it.ref == "windows:chrome" }.state)
        assertEquals(before.apps[blender]?.name, w.saved().apps[blender]?.name)
    }

    @Test fun `고쳐 둔 배열이 바뀔 때는 그렇게 말하고, 앞의 것은 저장 기록에 남는다`() {
        val w = ready(); w.edit { w.assign(2, "blender.join") }; val file = w.file()
        w.edit { w.assign(2, "blender.add"); w.assign(3, "blender.frame") }; val mine = w.cells(blender)
        val item = w.look(file).layouts.single(); assertTrue(item.replaces); assertEquals(2, item.changed); assertEquals(listOf("합치기", "크기 조절"), item.keys.map { it.label.ko })
        w.apply(listOf(item.id), true); assertEquals("blender.join", w.screen.deck.slots[1].actionId); assertTrue(w.saved().profiles.getValue(blender).versions.any { it.cells == mine })
        w.undo(); assertEquals(mine, w.cells(blender)); assertEquals("blender.add", w.screen.deck.slots[1].actionId)
        // 사용자가 손댄 칸은 그대로이고 기본 칸만 달라지면 덮어쓰는 것이 아니다.
        w.clear(); w.edit { w.assign(2, "blender.join"); w.assign(3, "blender.frame") }; val more = w.file(); w.clear(); w.edit { w.assign(2, "blender.join") }
        w.look(more).layouts.single().let { assertFalse(it.replaces); assertEquals(1, it.changed) }; w.ui("import.cancel")
        // 같은 파일이면 넣을 것이 없다. 이름만 다른 컴퓨터의 것도 놓일 모습이 같으면 같다.
        val same = w.look(w.file()); assertEquals(1, same.same); assertEquals(emptyList(), same.layouts); assertEquals(Incoming.Look(), same.prefs)
        val old = w.saved(); w.apply(listOf(blender), true); assertEquals(old, w.saved()); assertNotNull(w.screen.incoming)
    }

    @Test fun `장면의 이름만 바뀐 배열은 달라진 것이 없다`() {
        val w = ready(); w.desk.change { obs() }; w.run(500); val scene = w.desk.sim.live.list[1]
        w.edit { w.assign(9, "obs.scene:${scene.ref}"); w.ui("edit.steps", "cell" to 10, "steps" to JsonArray(listOf("obs.scene:${scene.ref}", "common.capture").map(::JsonPrimitive))) }; val file = w.file(); assertTrue(scene.name in file)
        // OBS에서 이름을 바꾸고 같은 장면을 다시 골랐다. 앱이 알려 주는 이름은 배열이 정한 것이 아니다.
        val name = "이름을 바꾼 장면"; w.desk.change { live = live.copy(list = live.list.map { if (it.ref == scene.ref) it.copy(name = name) else it }) }; w.run(500)
        w.edit { w.assign(9, null); w.assign(10, null) }; w.edit { w.assign(9, "obs.scene:${scene.ref}"); w.ui("edit.steps", "cell" to 10, "steps" to JsonArray(listOf("obs.scene:${scene.ref}", "common.capture").map(::JsonPrimitive))) }
        val mine = w.cells(blender); assertEquals(listOf(name, name), mine.values.mapNotNull { it.name ?: it.steps?.first()?.name })
        w.look(file).let { assertEquals(1, it.same); assertEquals(emptyList(), it.layouts) }; w.ui("import.cancel"); assertEquals(mine, w.cells(blender))
        // 다른 장면이면 달라진 것이다.
        w.edit { w.assign(9, "obs.scene:${w.desk.sim.live.list[0].ref}") }; assertEquals(1, w.look(file).layouts.single().changed)
    }

    @Test fun `넣을 수 없는 배열은 까닭과 함께 남는다`() {
        val w = ready(); val cells = mapOf("object/0/2" to Cell("blender.join")); val plain = mapOf("home/0/1" to Cell("common.capture"))
        fun entry(os: String, pack: String?, name: String, ref: String?, from: String? = null) = Transfer.Entry(os, pack, name, if (pack == "common") plain else cells, ref = ref, from = from)
        fun left(vararg e: Transfer.Entry): List<Pair<String, String>> { val s = w.look(text(Transfer(apps = e.toList()))); w.ui("import.cancel"); return s.left.map { "${it.os}/${it.name.ko}" to it.reason.code } }
        val win = entry("windows", "blender", "Blender", "windows:blender"); val mac = entry("macos", "blender", "Blender", "macos:blender"); val none = entry("windows", "affinity", "Affinity", "windows:affinity"); val base = entry("windows", "common", "", null)
        assertEquals(listOf("windows/Affinity" to "import_app"), left(win, mac, none))
        // 한 자리에 둘이 오면 하나만 넣는다. 제 컴퓨터의 것이 이긴다.
        val own = w.look(text(Transfer(apps = listOf(base, base.copy(cells = mapOf("home/0/1" to Cell("common.lock")), from = Transfer.mark("host-desk"))))))
        assertEquals("화면 잠금", own.layouts.single().keys.single().label.ko); assertEquals("${Packs.common.name.ko} import_taken", own.left.single().let { "${it.name.ko} ${it.reason.code}" })
        // 보는 동안 컴퓨터가 끊기면 곧바로 달라지고, 돌아오면 다시 넣을 수 있다.
        w.look(text(Transfer(apps = listOf(win, mac)))); assertEquals(2, w.screen.incoming!!.layouts.size); w.mac.online = false; w.mac.links.toList().forEach { it.cut() }; w.run(300)
        assertEquals(listOf("windows:blender"), w.screen.incoming!!.layouts.map { it.id.substringAfter('|') }); assertEquals("target_unreachable" to "MacBook", w.screen.incoming!!.left.single().reason.let { it.code to it.params?.get("host") })
        // 화면이 옛것을 보고 고른 순간이면 넣을 수 있는 것만 넣고 그렇다고 말한다.
        w.apply(listOf(blender, "host-mac0|macos:blender"), true); assertEquals(Text("키 배치 1개를 가져왔습니다\n키 배치 1개를 가져오지 못했습니다", "Imported 1 layout\n1 layout couldn’t be imported"), w.screen.notice!!.text); assertTrue(w.cells("host-mac0|macos:blender").isEmpty()); assertEquals("blender.join", w.screen.deck.slots[1].actionId)
        w.look(text(Transfer(apps = listOf(mac), prefs = Prefs(theme = "dark")))); w.apply(listOf("host-mac0|macos:blender"), true); assertEquals("설정을 가져왔습니다\n키 배치 1개를 가져오지 못했습니다", w.screen.notice!!.text.ko); assertEquals("dark", w.screen.prefs.theme)
        w.mac.online = true; assertNotNull(w.wait(20_000) { w.screen.hosts.all { it.link == "up" } }); w.run(300)
        w.look(text(Transfer(apps = listOf(mac)))); assertEquals(1, w.screen.incoming!!.layouts.size); w.mac.run { w.mac.host!!.role("tablet-0001", "observe") }; w.run(1500)
        assertEquals("observe_only", assertNotNull(w.screen.incoming).left.single().reason.code); assertEquals(emptyList(), w.screen.incoming!!.layouts); w.ui("import.cancel")
        w.ui("host.forget", "hostId" to "host-mac0"); w.run(300); assertEquals("macos/Blender" to "import_os", left(mac).single()); assertEquals("import_os", left(mac.copy(from = Transfer.mark("host-mac0"))).single().second)
    }

    @Test fun `등록을 해제한 컴퓨터의 배열도 내보내고, 새 컴퓨터에서 이어 쓴다`() {
        val w = ready(); w.edit { w.assign(2, "blender.join") }; w.ui("host.forget", "hostId" to "host-desk"); w.run(300); assertEquals(mapOf("host-desk" to "windows"), w.saved().once)
        val file = w.file(); assertEquals(listOf("windows" to "blender"), Transfer.read(file)!!.apps.map { it.os to it.pack }); assertFalse("host-desk" in file)
        // 다시 등록하면 남아 있던 배열을 그대로 쓴다. 적어 둔 것도 지운다.
        w.pair(w.desk); w.run(300); assertEquals(emptyMap(), w.saved().once); assertEquals("blender.join", w.cells(blender)["object/0/2"]?.action)
        assertEquals(1, w.look(file).same); w.ui("import.cancel")
        // 배열을 고친 적이 없는 컴퓨터는 적어 두지 않는다.
        w.ui("host.forget", "hostId" to "host-mac0"); w.run(100); assertEquals(emptyMap(), w.saved().once)
    }

    @Test fun `모르는 컴퓨터의 배열은 새로 등록한 컴퓨터에 넣고, 아직 쓰지 않는 앱도 함께 추가한다`() {
        val w = ready(); val cells = mapOf("home/0/3" to Cell("common.capture"))
        val file = text(Transfer(apps = listOf(
            Transfer.Entry("windows", "common", "", cells, from = "0".repeat(12)),
            Transfer.Entry("windows", "resolve", "DaVinci Resolve", mapOf("${Packs.layout("resolve").modes[0].id}/0/1" to Cell("resolve.marker", "표시")), ref = "windows:resolve", from = "0".repeat(12)),
        ), prefs = Prefs(lang = "en", legends = true)))
        val seen = w.look(file); val resolve = seen.layouts.first { it.id == "host-desk|windows:resolve" }; assertTrue(resolve.adds); assertEquals(listOf("표시"), resolve.keys.map { it.label.ko }); assertNotNull(resolve.icon, "쓰지 않던 앱의 그림도 받아 온다")
        w.apply(seen.layouts.map { it.id }, true); assertEquals("active", w.desk.saved.apps["windows:resolve"]); assertEquals(true to "ko", w.screen.prefs.let { it.legends to it.lang })
        w.desk.change { open(app("resolve")) }; w.run(400); assertEquals("표시", w.screen.deck.slots[0].label.ko); w.bare(); assertEquals("common.capture", w.screen.deck.slots[2].actionId)
        // 제외하거나 막아 둔 앱은 배열만 넣고 그대로 둔다.
        w.ui("app.block", "hostId" to "host-desk", "ref" to "windows:resolve"); w.run(200)
        val other = w.look(file.replace("표시", "다른 이름")).layouts.single(); assertFalse(other.adds); w.apply(listOf(other.id), false); assertEquals("blocked", w.desk.saved.apps["windows:resolve"]); assertEquals("다른 이름", w.cells("host-desk|windows:resolve").values.single().label)
    }

    @Test fun `편집과 가져오기는 서로 섞이지 않는다`() {
        val w = ready(); val file = w.moved(); w.ui("edit.begin"); w.assign(1, "blender.join"); w.engine.imported(file); w.run(200); assertNull(w.screen.incoming); assertTrue(w.screen.edit.active)
        w.ui("edit.discard"); w.look(file); w.ui("edit.begin"); w.run(200); assertNull(w.screen.incoming); assertTrue(w.screen.edit.active); w.ui("edit.discard")
        // 읽을 수 없는 파일을 고르면 보던 미리보기는 그대로 둔다. 고르지 않으면 아무 일도 없다.
        w.look(file); w.engine.imported("{}"); w.run(200); assertNotNull(w.screen.incoming); assertEquals("warn", w.screen.notice!!.tone); w.engine.imported(null); w.run(200); assertNotNull(w.screen.incoming)
        // 화면이 새로 떠도 보던 것이 다시 온다. 앱이 다시 켜지면 없던 일이다.
        w.screen.clear(); w.ui("ready"); assertEquals(3, w.screen.incoming!!.layouts.size); w.relaunch(); w.run(3000); assertNull(w.screen.incoming); assertTrue(w.cells(blender).isEmpty())
    }

    @Test fun `연속 동작의 단계에 든 앱과 단축키도 함께 옮긴다`() {
        val w = ready(); val steps = listOf("open:windows:resolve", "common.last", "wait:1000")
        w.ui("app.add", "hostId" to "host-desk", "ref" to "windows:resolve"); w.run(200)
        w.edit { w.ui("edit.record", "cell" to 5, "label" to "합치기"); w.run(100); w.desk.host!!.recorded("Ctrl+J"); w.run(100); val own = w.screen.deck.slots[4].actionId!!; w.ui("edit.steps", "cell" to 6, "steps" to JsonArray((listOf(own) + steps).map(::JsonPrimitive))); w.assign(5, "blender.join") }
        val file = w.file(); assertEquals(listOf("Ctrl+J"), Transfer.read(file)!!.apps.first { it.pack == "blender" }.shortcuts.map { it.chord }); val made = w.cells(blender); w.clear()
        val item = w.look(file).layouts.single(); assertEquals(listOf("합치기", "합치기 외 3개"), item.keys.map { it.label.ko }); w.apply(listOf(item.id), false); assertEquals(made, w.cells(blender))
        // 그 앱이 없는 컴퓨터에서는 키가 잠기고 까닭을 말한다. 단계를 빼고 나머지만 하지 않는다.
        val away = file.replace("windows:resolve", "windows:nowhere").replace(Regex("\"from\":\"[^\"]*\""), "\"from\":null"); w.clear(); w.bring(away)
        assertEquals("app_absent", w.screen.deck.slots[5].reason?.code); w.refused(w.press(5 + 1, w.screen.deck.slots[5].gesture), "app_absent")
        // 이름은 배열에 적혀 있다. 컴퓨터가 모르는 것이라고 물음표로 보이지 않는다.
        assertEquals(listOf("합치기", "DaVinci Resolve 열기", "이전 창", "1초 기다리기"), w.screen.deck.slots[5].steps!!.map { it.label.ko })
    }

    @Test fun `가져온 배열의 연속 동작은 가져오기를 되돌리면 멈춘다`() {
        val w = ready(); w.edit { w.ui("edit.steps", "cell" to 10, "steps" to JsonArray(listOf("blender.frame", "wait:3000", "blender.move").map(::JsonPrimitive))) }; val file = w.file()
        // 이 기기에 없던 배열이라 되돌리면 통째로 사라진다.
        w.ui("app.purge", "hostId" to "host-desk", "ref" to "windows:blender"); w.run(200); w.ui("app.add", "hostId" to "host-desk", "ref" to "windows:blender"); w.run(200); assertFalse(blender in w.saved().profiles)
        w.apply(w.look(file).layouts.map { it.id }, false); assertEquals("deck.steps", w.screen.deck.slots[9].actionId); val undo = w.screen.notice!!.action!!.id
        val ref = w.press(10); w.run(700); assertEquals("running", w.screen.run?.state); w.ui("notice.action", "id" to undo); w.run(100); assertFalse(blender in w.saved().profiles)
        assertEquals("stopped" to "run_stopped", w.screen.run?.let { it.state to it.reason?.code }); assertEquals("cancelled", w.result(ref, 0).result); w.run(5000); assertEquals(listOf("blender.frame"), w.actions(w.desk))
    }

    @Test fun `어떤 글이 와도 읽을 수 없다고만 하고 하던 일은 그대로다`() {
        val w = ready(); val ok = text(Transfer(apps = listOf(Transfer.Entry("windows", "blender", "Blender", mapOf("object/0/2" to Cell("blender.join", "모으기")), ref = "windows:blender"))))
        val half = "\\uD800"; val bad = listOf(
            "", " ", "[1,2,3]", "123", "\"text\"", "null", "true", "{}", "{\"kind\":[]}", "{\"kind\":\"deck-profile\",\"format\":[]}", "{\"kind\":\"deck-profile\",\"format\":{}}", "{\"kind\":\"deck-profile\",\"format\":\"x\"}", "{\"kind\":\"deck-profile\",\"format\":1}",
            "{\"kind\":\"deck-profile\",\"format\":1,\"apps\":{}}", "{\"kind\":\"deck-profile\",\"format\":1,\"apps\":[null]}", "[".repeat(100_000), "{\"a\":".repeat(5000), ok.dropLast(1), ok + "x", ok.replace("모으기", half), ok.replace("모으기", "\uD800"), ok.replace("모으기", "\uDC00 가"),
        )
        for (t in bad) { w.engine.imported(t); w.run(50); val n = assertNotNull(w.screen.notice, t.take(60)); assertEquals("warn" to "읽을 수 없는 파일입니다", n.tone to n.text.ko, t.take(60)); assertNull(w.screen.incoming, t.take(60)); w.ui("notice.close", "id" to n.id) }
        for (t in listOf("{\"kind\":\"deck-profile\",\"format\":2}", "{\"format\":9,\"kind\":\"deck-profile\",\"apps\":7}")) { w.engine.imported(t); w.run(50); assertEquals("import_newer", Transfer.newer(t).let { if (it) "import_newer" else "" }); assertEquals("warn", w.screen.notice!!.tone); assertNull(w.screen.incoming); w.ui("notice.close", "id" to w.screen.notice!!.id) }
        assertTrue(w.target === w.desk); w.sent(w.tap("blender.move"))
    }

    @Test fun `가져온 배열이 여는 앱은 아직 추가하지 않았어도 누를 수 있고, 처음 열 때 추가한다`() {
        val w = ready(); val resolve = "windows:resolve"; val notes = "windows:notes"
        fun states() = listOf(resolve, notes).map { ref -> w.screen.library.apps.first { it.ref == ref }.state }
        // 배열이 준비되지 않은 앱을 여는 키와, 단계가 앱을 여는 연속 동작
        val file = text(Transfer(apps = listOf(Transfer.Entry("windows", "common", "", mapOf(
            "home/0/1" to Cell("open:$notes"), "home/0/2" to Cell(Steps.RUN, "편집 시작", steps = listOf(Step("open:$resolve"), Step("wait:500"), Step("resolve.marker"))),
        ), from = "0".repeat(12)))))
        w.bring(file); w.bare(); assertEquals(listOf("available", "available"), states(), "넣은 것만으로는 추가하지 않는다"); assertEquals(listOf("ready", "ready"), w.screen.deck.slots.take(2).map { it.state })
        w.sent(w.press(1)); w.run(600); assertEquals(listOf("available", "active"), states()); assertEquals(notes, w.desk.sim.front!!.ref)
        w.bare(); w.sent(w.press(2).also { assertNotNull(w.wait(Run.LINK + 5000) { w.screen.run?.state == "done" || w.screen.run?.state == "stopped" }) }); assertEquals(listOf("active", "active"), states()); assertEquals("resolve.marker" to resolve, w.desk.sim.executed.last().let { it.action to it.app })
    }

    @Test fun `앱을 여는 키는 그 앱을 열 수 없으면 까닭을 말한다`() {
        val w = ready(); val notes = "windows:notes"; w.ui("app.add", "hostId" to "host-desk", "ref" to notes); w.run(200); w.edit { w.assign(2, "open:$notes") }
        fun key() = w.screen.deck.slots[1].let { Triple(it.label.ko, it.state, it.reason?.code) }
        val name = key().first; assertEquals("ready", key().second)
        // 전용 배열을 꺼 두었어도 앱은 열 수 있다. 아무것도 보내지 않기로 한 앱은 열지 않는다. 다시 지우면 처음 누를 때 추가한다.
        for ((t, want) in listOf("app.exclude" to null, "app.block" to "app_blocked", "app.purge" to null)) { w.ui(t, "hostId" to "host-desk", "ref" to notes); w.run(200); assertEquals(Triple(name, if (want == null) "ready" else "locked", want), key(), t) }
        // 앱을 지워도 키에는 이름이 남는다.
        val all = w.desk.sim.installed; w.desk.change { installed = installed.filter { it.ref != notes } }; w.run(300); assertEquals(Triple(name, "unsupported", "app_absent"), key()); w.refused(w.press(2), "app_absent")
        w.desk.change { installed = all }; w.run(300); w.sent(w.press(2)); w.run(300); assertEquals("active", w.screen.library.apps.first { it.ref == notes }.state)
    }
}
