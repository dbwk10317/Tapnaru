package deck.host

import deck.core.*
import kotlinx.serialization.json.*
import org.junit.jupiter.api.io.TempDir
import java.io.File
import kotlin.test.*

/** 연속 동작. 한 단계의 답을 받은 뒤에만 다음 단계로 가고, 뜻하지 않은 일이 생기면 그 자리에서 끝낸다. */
class SequenceTest {
    @TempDir lateinit var dir: File
    private fun ready(seed: Int = 1) = World(seed, dir).ready()

    private val resolve = "open:windows:resolve"
    private fun World.steps(cell: Int, vararg ids: String) = ui("edit.steps", "cell" to cell, "steps" to JsonArray(ids.map(::JsonPrimitive)))
    /** 지금 배열의 칸에 연속 동작을 놓는다. */
    private fun World.make(cell: Int, vararg ids: String, label: String? = null) {
        ui("edit.begin"); steps(cell, *ids); if (label != null) ui("edit.style", "cell" to cell, "label" to label); ui("edit.commit"); run(200)
        assertEquals(ids.toList(), assertNotNull(slot(cell).steps, "${cell}번 칸에 놓이지 않았다").map { it.id }); ui("notice.close", "id" to screen.notice!!.id)
    }
    private fun World.slot(cell: Int) = screen.deck.slots[cell - 1]
    private fun World.add(name: String) { ui("app.add", "hostId" to "host-desk", "ref" to "windows:$name"); run(200) }
    /** 화면에 보인 차례 */
    private fun World.watch() = ArrayList<Pair<Int, String>>().also { seen -> screen.changed = { if ("run" in it) screen.run?.let { r -> seen += r.step to r.state } } }
    private fun World.over(limit: Long = 90_000) = assertNotNull(wait(limit) { screen.run?.state != "running" }, "${screen.run}")
    private fun World.stopped(ref: Int, code: String, result: String = "failed", limit: Long = 90_000) {
        assertNotNull(wait(limit) { screen.run?.state == "stopped" }, "${screen.run} ${actions()}")
        assertEquals(code, screen.run!!.reason?.code); val r = result(ref, 0); assertEquals(result to code, r.result to r.reason?.code)
    }

    @Test fun `계획서의 보기대로 앱을 열고 폴더를 열고 소리를 확인하고 돌아온다`() {
        val w = ready(); w.add("resolve"); w.bare(); w.make(12, resolve, "common.folder", "host.output:Shared Speaker", "common.last", label = "편집 시작")
        assertEquals(listOf("ready", "tap", "sequence", "편집 시작"), w.slot(12).let { listOf(it.state, it.gesture, it.icon, it.label.ko) }); assertEquals(listOf("DaVinci Resolve 열기", "작업 폴더", "출력 장치 확인 · Shared Speaker", "이전 창"), w.slot(12).steps!!.map { it.label.ko })
        val seen = w.watch(); val home = w.screen.deck.app!!.ref; val ref = w.press(12); w.run(1); assertEquals(12, w.screen.run!!.cell); assertEquals("편집 시작", w.screen.run!!.label.ko)
        assertNotNull(w.wait(3000) { w.screen.deck.app!!.ref != home }); assertNull(w.screen.run!!.cell, "배열이 바뀌면 누른 키가 화면에 없다"); assertEquals("running", w.screen.run!!.state)
        w.over(); assertEquals(listOf("host.open", "common.folder", "common.last"), w.actions()); assertEquals("windows:resolve", w.desk.sim.front!!.ref); assertEquals("done", w.result(ref).result)
        assertEquals(listOf(0 to "running", 1 to "running", 2 to "running", 3 to "running", 4 to "done"), seen.distinct()); assertEquals(4, w.screen.run!!.step); assertNull(w.screen.run!!.reason)
        // 앱이 앞에 와서 자리를 잡은 뒤에야 다음 것을 보낸다.
        for ((a, b) in w.desk.sim.executed.zipWithNext()) assertTrue(b.at - a.at >= Run.SETTLE, "${b.action} ${b.at - a.at}")
        w.run(1500); assertNotNull(w.screen.run); w.run(200); assertNull(w.screen.run); assertNull(w.screen.notice)
        assertEquals(listOf("편집 시작 · 이전 창", "편집 시작 · 작업 폴더", "편집 시작 · DaVinci Resolve 열기"), w.screen.log.take(3).map { it.label.ko }); assertTrue(w.screen.log.take(3).all { it.result == "done" })
    }

    @Test fun `기다리기 단계는 남은 시간을 보이고 그만큼 쉰다`() {
        val w = ready(); w.make(10, "blender.frame", "wait:2000", "blender.move"); val ref = w.press(10); assertNotNull(w.wait(1000) { w.screen.run!!.step == 1 }); val from = w.now
        assertTrue(w.screen.run!!.leftMs!! in 1900..2000, "${w.screen.run}"); assertEquals(listOf("선택 항목 보기", "2초 기다리기", "이동"), w.screen.run!!.steps.map { it.label.ko }); assertEquals("timer", w.screen.run!!.steps[1].icon)
        w.run(1000); assertEquals(1, w.actions().size); w.screen.clear(); w.ui("ready"); assertTrue(w.screen.run!!.leftMs!! in 900..1000, "화면이 새로 떠도 남은 시간이 맞다")
        w.over(); assertEquals(listOf("blender.frame", "blender.move"), w.actions()); assertTrue(w.desk.sim.executed.last().at - from >= 2000); assertEquals("done", w.result(ref).result); assertNull(w.screen.run!!.leftMs)
        // 기다리는 동안 상태가 바뀌어도 시간은 다시 세지 않는다.
        w.run(3000); w.press(10); w.wait(1000) { w.screen.run?.step == 1 }; val at = w.now; repeat(6) { w.run(300); w.desk.change { volume += 1 } }; w.over(); assertTrue(w.now - at in 1900..2600, "${w.now - at}")
    }

    @Test fun `켜고 끄는 단계는 정한 쪽으로만 가고 이미 그러면 넘어간다`() {
        val w = ready(); w.desk.change { obs() }; w.run(500); val scene = w.desk.sim.live.list[1].ref
        w.make(10, "obs.scene:$scene", "obs.record=on", "host.mic=off", "host.mute=on", "host.volume:30", label = "시작")
        assertEquals(listOf("게임", "녹화 시작", "마이크 끄기", "음소거", "음량 30%"), w.slot(10).steps!!.map { it.label.ko })
        fun sent() = w.desk.sim.executed.map { "${it.action} ${it.value}" }.also { w.desk.sim.executed.clear() }
        w.sent(w.press(10).also { w.over() }); assertEquals(listOf("obs.scene true", "obs.record true", "host.mic false", "host.mute true", "host.volume 30"), sent()); assertEquals(scene, w.desk.sim.live.now)
        // 한 번 더 눌러도 거꾸로 되지 않는다. 소리는 이미 그러므로 보낼 것이 없다.
        w.run(2000); w.sent(w.press(10).also { w.over() }); assertEquals(listOf("obs.scene true", "obs.record true"), sent()); assertEquals(true, w.desk.sim.live.items["record"]?.on); assertEquals(listOf(false, true, 30), w.desk.sim.run { listOf(micLive, muted, volume) })
        // 스튜디오 모드여도 장면은 바로 나간다. 화면의 키가 지금 무엇을 보이든 단계의 이름은 그대로다.
        w.desk.change { live = live.copy(next = live.list[0].ref, now = live.list[2].ref) }; w.run(2000); assertEquals("녹화 시작", w.slot(10).steps!![1].label.ko); w.sent(w.press(10).also { w.over() }); assertEquals("obs.scene true", sent()[0]); assertEquals(scene, w.desk.sim.live.now)
        w.ui("edit.begin"); w.steps(10, "obs.record=off", "host.mic=on", "host.mute=off"); w.ui("edit.commit"); w.run(2000); assertEquals("hold", w.slot(10).gesture, "녹화를 끄는 단계가 있으면 길게 눌러야 한다")
        w.refused(w.press(10), "unknown"); assertEquals(emptyList(), sent()); w.sent(w.press(10, "hold").also { w.over() }); assertEquals(listOf("obs.record false", "host.mic true", "host.mute false"), sent())
    }

    @Test fun `하는 중에 다시 누르면 멈추고 남은 단계는 하지 않는다`() {
        val w = ready(); w.make(10, "blender.frame", "wait:3000", "blender.move"); val old = w.slot(10).token; val first = w.press(10); w.run(100)
        // 하는 중의 키는 다른 뜻이다. 배열을 새로 받기 전에 눌린 것은 시작도 멈춤도 아니다.
        assertNotEquals(old, w.slot(10).token); val ref = 900; w.ui("press", "ref" to ref, "cell" to 10, "token" to old, "gesture" to "tap"); assertEquals("settling", w.result(ref).reason?.code); assertEquals("running", w.screen.run!!.state)
        w.refused(w.press(10), null); w.run(300); assertEquals("running", w.screen.run!!.state, "손이 튄 것은 멈춤이 아니다")
        w.run(300); val stop = w.press(10); w.stopped(first, "run_stopped", "cancelled", 0); assertEquals("cancelled" to null, w.result(stop).let { it.result to it.reason }); assertEquals(1, w.screen.run!!.step); assertNull(w.screen.notice, "사용자가 멈춘 것을 알릴 까닭이 없다")
        w.run(6000); assertEquals(listOf("blender.frame"), w.actions()); assertNull(w.screen.run)
        // 끝난 것을 보이는 동안에도 다시 시작할 수 있다. run.stop도 같은 일을 하고, 하는 것이 없으면 아무 일도 없다.
        val again = w.press(10); w.run(800); w.ui("run.stop"); w.stopped(again, "run_stopped", "cancelled", 0); w.run(100); val more = w.press(10); assertEquals("running", w.screen.run!!.state); w.over(); w.sent(more); w.ui("run.stop"); w.run(3000); w.ui("run.stop")
        assertEquals(listOf("blender.frame", "blender.frame", "blender.frame", "blender.move"), w.actions())
    }

    @Test fun `한 번에 하나만 하고, 사이에 끼는 다른 키가 하던 것을 멈춘다`() {
        val w = ready(); w.make(10, "blender.frame", "wait:3000", "blender.move"); w.make(11, "common.capture", "wait:1000", "common.lock")
        val one = w.press(10); w.run(700); w.refused(w.press(11, w.slot(11).gesture), "run_busy"); assertEquals("running", w.screen.run!!.state)
        // 앞의 창과 상관없는 일은 끼어드는 것이 아니다.
        w.sent(w.tap("blender.scale").also { w.stopped(one, "run_key", limit = 0) }); assertEquals(listOf("blender.frame", "blender.scale"), w.actions()); assertEquals("‘선택 항목 보기 외 2개’ 2단계에서 멈췄습니다\n다른 키를 눌렀습니다", w.screen.notice!!.text.ko)
        w.run(5000); assertEquals(2, w.actions().size); val two = w.press(10); w.run(300); w.ui("volume", "token" to w.screen.audio.token, "value" to 55, "final" to true); w.run(100); w.ui("capture"); w.over(); w.sent(two); assertEquals(listOf("host.volume", "common.capture", "blender.move"), w.actions().takeLast(3))
        // 컴퓨터에 부탁하는 일은 배열의 키로 눌러도 끼어드는 것이 아니다.
        w.ui("edit.begin"); w.ui("edit.assign", "cell" to 9, "actionId" to "common.next"); w.ui("edit.commit"); w.run(200); assertEquals("common.next", w.slot(9).actionId); val three = w.press(10); w.run(700); w.sent(w.press(9)); assertEquals("running", w.screen.run!!.state); w.over(); w.sent(three); assertEquals(listOf("blender.frame", "common.next", "blender.move"), w.actions().takeLast(3))
    }

    @Test fun `앞의 창에 매인 연속 동작은 창이 바뀌면 다른 키다`() {
        val w = ready(); w.make(9, "common.next", "wait:500", "blender.move"); w.make(10, "blender.frame", "blender.move"); w.make(11, "common.capture", "common.next"); w.make(12, "open:windows:chrome", "common.capture")
        fun tokens() = (9..12).map { w.slot(it).token }
        val old = tokens(); w.desk.change { open(app("chrome")) }; w.run(400); w.desk.change { open(app("blender")) }; w.run(400); val new = tokens()
        // 손가락이 닿은 뒤에 창이 바뀌었으면 누른 사람은 앞의 창을 보고 있었다. 무엇이 앞에 있든 같은 일을 하는 것은 그대로 눌린다.
        assertEquals(listOf(false, false, true, true), old.zip(new) { a, b -> a == b })
        w.ui("press", "ref" to 901, "cell" to 10, "token" to old[1], "gesture" to "tap"); assertEquals("settling", w.result(901, 0).reason?.code); w.run(500); assertEquals(emptyList(), w.actions())
        w.ui("press", "ref" to 902, "cell" to 11, "token" to old[2], "gesture" to "tap"); w.over(); w.sent(902); assertEquals(listOf("common.capture", "common.next"), w.actions())
    }

    @Test fun `앞의 앱이 바뀌면 다음 키를 보내지 않는다`() {
        val w = ready(); w.make(10, "blender.frame", "wait:3000", "blender.move"); val ref = w.press(10); w.run(700)
        // 창이 잠깐 스친 것은 괜찮다.
        w.desk.change { open(app("notes")) }; w.run(150); w.desk.change { open(app("blender")) }; w.run(400); assertEquals("running", w.screen.run!!.state)
        w.desk.change { open(app("chrome")) }; w.stopped(ref, "run_window", limit = 1000); assertEquals(listOf("blender.frame"), w.actions()); w.desk.change { open(app("blender")) }; w.run(6000); assertEquals(1, w.actions().size)
        // 남은 것이 앞의 창과 상관없으면 무엇이 앞에 있든 끝까지 한다.
        w.make(11, "blender.frame", "wait:2000", "common.capture"); val next = w.press(11); w.run(700); w.desk.change { open(app("chrome")) }; w.over(); w.sent(next); assertEquals("common.capture", w.actions().last())
        // 모드가 바뀐 것은 앱이 바뀐 것이 아니다. 그 모드에서 할 수 없는 동작이면 할 수 있을 때까지 기다리다가 멈춘다.
        w.desk.change { open(app("blender")) }; w.run(500); val last = w.press(10); w.run(700); w.desk.change { front!!.mode = "EDIT_MESH" }; w.over(); w.sent(last)
    }

    @Test fun `여는 앱이 늦게 떠도 기다리고, 끝내 뜨지 않으면 까닭을 말한다`() {
        val w = ready(); w.add("resolve"); w.make(10, resolve, "resolve.marker"); w.desk.change { stuck = true }; val ref = w.press(10); w.run(9000)
        assertEquals("running" to "run_opening", w.screen.run!!.let { it.state to it.reason?.code }); assertEquals("DaVinci Resolve", w.screen.run!!.reason!!.params!!["app"]); w.run(11_000); assertEquals("running", w.screen.run!!.state, "처음 켜는 앱은 오래 걸린다"); assertEquals(1, w.actions().size)
        w.desk.change { open(app("resolve")) }; w.over(Run.LINK + 4000); w.sent(ref); assertEquals(listOf("host.open", "resolve.marker"), w.actions()); assertEquals("windows:resolve", w.desk.sim.executed.last().app)
        // 이미 켜진 앱은 그만큼 기다리지 않는다.
        w.desk.change { open(app("blender")) }; w.run(2500); val at = w.now; w.stopped(w.press(10), "run_late", limit = 20_000); assertTrue(w.now - at in 10_000..11_000, "${w.now - at}"); assertEquals("‘DaVinci Resolve 외 1개’ 1단계에서 멈췄습니다\nDaVinci Resolve 창으로 전환하지 못했습니다", w.screen.notice!!.text.ko); assertEquals(3, w.actions().size)
        // 켜는 동안 다른 창을 보고 있어도 그 창에 치지 않는다.
        w.desk.change { windows.removeIf { it.ref == "windows:resolve" } }; w.run(2000); w.stopped(w.press(10).also { w.run(500); w.desk.change { open(app("chrome")) } }, "run_late", limit = 70_000); assertEquals(4, w.actions().size)
    }

    @Test fun `막 켠 앱은 연동이 이어지고 첫 화면이 걷힐 때까지 더 기다린다`() {
        val w = ready(); w.add("resolve"); w.bare(); w.make(11, "open:windows:blender", "blender.move"); w.make(12, resolve, "resolve.marker", "resolve.undo")
        fun told(link: String?, pack: String = "blender") = w.desk.change { installed = installed.map { if (it.pack == pack) Seen(it.ref, it.name, it.pack, false, link = link) else it } }
        fun close(link: String?, pack: String = "blender") { told(link, pack); w.desk.change { windows.clear(); front = null }; w.run(2500); w.desk.sim.executed.clear() }
        fun gap() = w.desk.sim.executed.let { it[1].at - it[0].at }
        // 창이 떴다고 연동까지 이어진 것은 아니다. 이어지면 모드를 알고 앱 안에서 실행한다.
        close("wait"); val at = w.now; val a = w.press(11); w.run(4000); assertEquals(listOf("host.open"), w.actions()); assertEquals("running" to "run_linking", w.screen.run!!.let { it.state to it.reason?.code }); w.desk.change { front!!.link = "on"; front!!.mode = "OBJECT" }; w.over(); w.sent(a); assertEquals(listOf("host", "link"), w.desk.sim.executed.map { it.via }); assertTrue(w.now - at < 5000)
        // 끝내 이어지지 않으면 키로 보낸다. 기다리는 사이에 컴퓨터가 이어질 수 없다고 하면 그때 보낸다.
        close("wait"); val b = w.press(11); w.over(Run.LINK + 5000); w.sent(b); assertEquals(listOf("host", "keys"), w.desk.sim.executed.map { it.via }); assertTrue(gap() in Run.LINK..Run.LINK + 1000, "${gap()}")
        close("wait"); val d = w.press(11); w.run(9000); assertEquals(1, w.actions().size); told("off"); w.over(1000); w.sent(d); assertTrue(gap() in 9000..10_000, "${gap()}")
        // 꺼 두었거나 설치하지 않은 연동은 기다리지 않는다.
        for (link in listOf("off", "setup", null)) { close(link); val e = w.press(11); w.over(); w.sent(e); assertTrue(gap() in Run.FRESH..Run.FRESH + 1000, "$link ${gap()}") }
        // 떠 있던 앱은 창이 앞에 왔다고 곧 이어질 까닭이 없으므로 기다리지 않는다.
        close("wait"); w.desk.change { open(app("blender")); front = null }; w.run(1500); val g = w.press(11); w.over(); w.sent(g); assertEquals(listOf("host", "keys"), w.desk.sim.executed.map { it.via }); assertTrue(gap() in Run.SETTLE..Run.FRESH, "${gap()}")
        // 시작 창이 떠 있는 동안에는 기다린다. 한 번 보낸 뒤에는 켜져 있던 앱과 같다.
        close("off", "resolve"); val c = w.press(12); w.run(1000); w.desk.change { lock = "dialog_open" }; w.run(20_000); assertEquals("running" to "dialog_open", w.screen.run!!.let { it.state to it.reason?.code }); assertEquals(1, w.actions().size)
        w.desk.change { lock = null }; assertNotNull(w.wait(1000) { w.actions().size == 2 }); w.desk.change { lock = "dialog_open" }; val from = w.now; w.stopped(c, "dialog_open"); assertTrue(w.now - from in Run.PATIENCE - 100..Run.PATIENCE + 500, "${w.now - from}"); assertEquals(listOf("host.open", "resolve.marker"), w.actions())
    }

    @Test fun `켜진 앱이 프로젝트를 묻고 있으면 고를 때까지 기다린다`() {
        val w = ready(); w.add("resolve"); w.bare(); w.make(12, resolve, "resolve.pColor", "resolve.marker"); fun front(link: String, page: String?) = w.desk.change { front!!.link = link; front!!.mode = page }
        fun close() { w.desk.change { windows.clear(); front = null }; w.run(2500); w.desk.sim.executed.clear() }
        // 로고가 떠 있다가 연동이 이어지고, 프로젝트 관리자가 떠 있는 동안에는 페이지가 없다. 사용자가 프로젝트를 고르면 이어서 한다.
        close(); val a = w.press(12); w.run(4000); assertEquals(listOf("host.open"), w.actions()); front("on", null); w.run(40_000)
        assertEquals("running" to "no_project", w.screen.run!!.let { it.state to it.reason?.code }); assertEquals(listOf("host.open"), w.actions())
        front("on", "edit"); w.over(); w.sent(a); assertEquals(listOf("host.open", "resolve.pColor", "resolve.marker"), w.actions())
        // 끝내 고르지 않으면 까닭을 말하고 멈춘다. 켜 둔 지 오래된 앱이면 그만큼 기다리지 않는다.
        close(); val b = w.press(12); w.run(3000); front("on", null); w.stopped(b, "no_project", limit = 70_000); assertEquals(1, w.actions().size)
        w.ui("home", "on" to true); w.run(300); val from = w.now; w.stopped(w.press(12), "no_project", limit = 20_000); assertTrue(w.now - from < 9000, "${w.now - from}"); assertEquals(2, w.actions().size)
        // 그동안 이 앱의 키는 잠겨 있고, 어느 앱에서나 쓰는 키와 창과 상관없는 키는 열려 있다. 페이지를 알게 되면 풀린다.
        w.ui("home", "on" to true); w.ui("mode", "id" to "edit"); w.run(600); assertNull(w.screen.slot("common.copy").reason); assertEquals("ready", w.slot(12).state.also { w.ui("mode", "id" to "home") })
        w.ui("home", "on" to false); w.run(600); assertEquals("no_project", w.slot(1).reason?.code); assertEquals("locked", w.slot(1).state); assertEquals("DaVinci Resolve", w.slot(1).reason!!.params!!["app"])
        front("on", "edit"); w.run(600); assertEquals("ready", w.slot(1).state)
        // 사용자가 직접 기록한 키는 막지 않는다. 프로젝트 관리자에서 쓰려는 것일 수도 있다.
        w.ui("edit.begin"); w.ui("edit.record", "cell" to 5, "label" to "내 키"); w.run(100); w.desk.host!!.recorded("Ctrl+J"); w.run(100); w.ui("edit.commit"); w.run(300)
        front("on", null); w.run(600); assertEquals("no_project" to null, w.slot(1).reason?.code to w.slot(5).reason?.code); w.sent(w.press(5)); assertEquals("Ctrl+J", w.desk.sim.executed.last().chord)
        // 모드를 하나로 말하지 못하는 때가 있는 앱은 그것으로 잠그지 않는다.
        w.desk.change { open(app("blender")).let { it.link = "on"; it.mode = null } }; w.run(600); assertNull(w.screen.slot("blender.frame").reason)
    }

    @Test fun `창이 바뀌는 단계 뒤에는 새 창이 자리를 잡아야 다음 키를 보낸다`() {
        val w = ready(); w.make(10, "common.folder", "files.newFolder", "common.last", "blender.move"); w.desk.sim.spied = { e -> if (e.via == "keys") assertEquals(if (e.action == "blender.move") "windows:blender" else "windows:explorer", e.app, e.action) }
        val ref = w.press(10); w.over(); assertEquals("sent", w.result(ref).result, "키로 보낸 것은 보냈다고만 한다"); assertEquals(4, w.actions().size); assertEquals("windows:blender", w.desk.sim.front!!.ref)
        // 바뀌어야 할 창이 그대로면 엉뚱한 창에 치지 않고 멈춘다.
        w.make(11, "common.last", "common.copy"); w.desk.change { windows.clear(); val b = open(SimPc.Window("windows:blender", "Blender", "blender", "on", "OBJECT")); windows.removeIf { it !== b } }; w.run(600)
        val n = w.actions().size; w.stopped(w.press(11), "no_window", "cancelled", 9000); assertEquals(n, w.actions().size); assertEquals(1, w.screen.log.count { it.label.ko == "이전 창 외 1개 · 이전 창" }, "다시 해 본 것은 한 줄로 남는다")
        // 했다고는 하는데 앞의 창이 그대로다. 옮겨 갈 화면이 없었던 것이다.
        w.desk.sim.spied = {}; w.make(12, "common.spaceRight", "common.copy"); val at = w.now; w.stopped(w.press(12), "run_same", limit = 9000); assertTrue(w.now - at in Run.CHANGE..Run.CHANGE + 500, "${w.now - at}"); assertEquals(n + 1, w.actions().size)
        w.run(2000); val next = w.press(12); w.run(700); w.desk.change { open(app("chrome")) }; w.over(); assertEquals("sent", w.result(next).result); assertEquals("common.copy" to "windows:chrome", w.desk.sim.executed.last().let { it.action to it.app })
        // 뒤에 앞의 창으로 보낼 것이 없으면 그대로여도 된다.
        w.desk.change { open(app("blender")) }; w.run(1000); w.make(12, "common.spaceRight", "common.capture"); w.sent(w.press(12).also { w.over() })
    }

    @Test fun `캡처처럼 창이 잠깐 바뀌거나 그대로인 단계 뒤에도 이어진다`() {
        val w = ready(); val snip = SimPc.Window("windows:snip", "캡처 도구", null); fun apps() = w.desk.sim.executed.map { "${it.action} ${it.app}" }.also { w.desk.sim.executed.clear() }
        w.make(10, "common.capture", "wait:3000", "common.paste"); val a = w.press(10); w.run(200); w.desk.change { open(snip) }; w.run(1800); assertEquals("running", w.screen.run!!.state, "캡처 화면이 앞에 와 있는 것은 뜻밖의 일이 아니다"); w.desk.change { open(app("blender")) }
        w.over(); assertEquals("sent", w.result(a).result); assertEquals(listOf("common.capture windows:blender", "common.paste windows:blender"), apps())
        // 맥은 캡처해도 앞의 앱이 그대로다.
        w.run(2000); w.press(10).also { w.over() }; assertEquals(2, apps().size)
        // 이 앱의 동작이 남았으면 앱이 돌아올 때까지 기다린다. 돌아오지 않으면 다른 앱에 치지 않고 멈춘다.
        w.make(11, "common.capture", "wait:1000", "blender.move"); val b = w.press(11); w.run(200); w.desk.change { open(snip) }; w.run(4000); assertEquals("running" to "away", w.screen.run!!.let { it.state to it.reason?.code }); w.desk.change { open(app("blender")) }; w.over(); w.sent(b); assertEquals(2, apps().size)
        w.run(2000); val c = w.press(11); w.run(200); w.desk.change { open(snip) }; w.stopped(c, "away"); assertEquals(1, apps().size); w.desk.change { open(app("blender")) }; w.run(500)
        // 창이 바뀌었으면 자리를 잡은 뒤에 보낸다. 고른 창이 정해진 뒤에 바뀌면 멈춘다.
        w.make(12, "common.windows", "wait:1000", "common.copy", "wait:1000", "common.paste"); val d = w.press(12); w.run(900); w.desk.change { open(app("chrome")) }; w.over(); assertEquals("sent", w.result(d).result); assertEquals(listOf("common.copy windows:chrome", "common.paste windows:chrome"), apps().drop(1))
        // 기다리기가 끝날 때 마침 창이 바뀌었다. 새 창이 자리를 잡은 뒤에 보낸다.
        w.desk.change { open(app("blender")) }; w.run(2500); w.press(12); assertNotNull(w.wait(4000) { w.screen.run!!.step == 1 }); w.run(950); val turned = w.now; w.desk.change { open(app("chrome")) }; assertNotNull(w.wait(2000) { w.actions().size == 2 }); assertTrue(w.now - turned >= Run.SETTLE, "${w.now - turned}"); w.over(); assertEquals(3, apps().size)
        w.desk.change { open(app("blender")) }; w.run(2500); val e = w.press(12); w.run(900); w.desk.change { open(app("chrome")) }; assertNotNull(w.wait(4000) { w.actions().size == 2 }); w.desk.change { open(app("notes")) }; w.stopped(e, "run_window"); assertEquals(2, apps().size)
    }

    @Test fun `컴퓨터가 하지 않았다고 하면 다시 해 보고, 실패했거나 모르면 거기서 멈춘다`() {
        val w = ready(); w.make(10, "blender.frame", "blender.move"); val sent = ArrayList<String>(); w.said = { _, t -> if ("\"t\":\"action\"" in t) sent += Regex("\"action\":\"([^\"]*)\"").find(t)!!.groupValues[1] }
        // 글자 칸에 있으면 나올 때까지 기다린다. 기다리는 동안 보내지 않는다.
        w.desk.change { text = true }; w.run(100); assertEquals("text_input", w.slot(10).reason?.code); w.desk.change { text = false }; w.run(100); val ref = w.press(10); assertNotNull(w.wait(1000) { w.screen.run!!.step == 1 }, "${w.screen.run} ${w.actions()} ${w.screen.log.take(3)}"); w.desk.change { text = true }; w.run(1500); assertEquals("running" to "text_input", w.screen.run!!.let { it.state to it.reason?.code }); assertEquals(1, w.actions().size)
        w.desk.change { text = false }; w.over(); w.sent(ref); assertEquals(listOf("blender.frame", "blender.move"), w.actions())
        // 화면이 아는 것보다 컴퓨터가 앞서 있어 거절당하면 새로 안 뒤에 다시 보낸다.
        w.make(10, "common.copy", "blender.move"); w.run(2000); sent.clear(); w.desk.sim.executed.clear(); w.desk.sim.held = listOf("Shift"); val held = w.press(10); w.run(700); assertTrue(sent.size >= 2 && sent.all { it == "common.copy" }, "$sent"); assertEquals(0, w.actions().size); w.desk.sim.held = emptyList(); w.over(); w.sent(held); assertEquals(listOf("common.copy", "blender.move"), w.actions())
        w.run(2000); w.desk.sim.held = listOf("Shift"); w.stopped(w.press(10), "modifiers_held", "cancelled", 6000); assertEquals(2, w.actions().size); w.desk.sim.held = emptyList()
        // 운영체제가 막았다.
        w.make(10, "blender.frame", "blender.move"); w.run(2000); w.desk.sim.refuse = true; w.stopped(w.press(10), "send_blocked"); assertEquals(3, w.actions().size)
        // 답이 없으면 실행됐는지 모른다. 다시 보내지 않는다.
        w.run(2000); sent.clear(); w.desk.sim.slow = true; w.stopped(w.press(10), "no_answer", "unknown", 5000); assertEquals(listOf("blender.frame"), sent); w.desk.sim.late.forEach { it() }; w.desk.sim.slow = false; w.run(3000); assertEquals(1, sent.size)
    }

    @Test fun `제어하던 컴퓨터가 떠나면 멈추고 돌아와도 이어지지 않는다`() {
        val w = ready(); w.make(10, "blender.frame", "wait:5000", "blender.move"); val ref = w.press(10); w.run(700); w.switch(w.mac); assertNotNull(w.wait(1000) { w.screen.run!!.state == "stopped" }); assertEquals("failed", w.result(ref).result); assertNotNull(w.wait(6000) { w.target === w.mac }); w.run(1000); w.switch(w.desk); assertNotNull(w.wait(6000) { w.target === w.desk }); w.run(6000)
        assertEquals(listOf("blender.frame"), w.actions()); assertEquals(emptyList(), w.actions(w.mac)); assertNull(w.screen.run)
        // 연결이 잠깐 늦은 것은 기다린다. 오래 늦으면 멈춘다.
        val slow = w.press(10); w.run(700); w.stalledUntil = w.now + 1500; w.over(); w.sent(slow); w.run(2000); val n = w.actions().size
        val late = w.press(10); w.run(700); w.desk.online = false; w.desk.links.toList().forEach { it.vanish() }; assertNotNull(w.wait(12_000) { w.screen.run!!.state == "stopped" }); assertEquals("failed", w.result(late).result); w.desk.online = true; assertNotNull(w.wait(20_000) { w.target === w.desk }); w.run(6000); assertEquals(n + 1, w.actions().size)
    }

    @Test fun `화면이 꺼지거나 편집을 시작하거나 앱이 다시 켜지면 끝난다`() {
        val w = ready(); w.make(10, "blender.frame", "wait:5000", "blender.move")
        val a = w.press(10); w.run(700); w.engine.visible(false); w.stopped(a, "released", limit = 100); w.engine.visible(true); w.run(8000); assertEquals(1, w.actions().size)
        val b = w.press(10); w.run(700); w.ui("edit.begin"); w.stopped(b, "run_stopped", "cancelled", 100); assertNull(w.screen.run!!.cell); w.ui("edit.discard"); w.run(6000); assertEquals(2, w.actions().size)
        w.press(10); w.run(700); w.relaunch(); assertNotNull(w.wait(5000) { w.target === w.desk }); w.run(6000); assertNull(w.screen.run); assertEquals(3, w.actions().size)
        val c = w.press(10); w.run(700); w.ui("host.forget", "hostId" to "host-desk"); assertEquals("cancelled", w.result(c).result); assertNull(w.screen.run); w.run(6000); assertEquals(4, w.actions().size)
    }

    @Test fun `단계는 고를 수 있는 것만 열 개까지 받고 되돌릴 수 있다`() {
        val w = ready(); w.desk.change { obs() }; w.run(400); w.ui("edit.begin"); val was = w.slot(10).actionId; fun now() = w.slot(10).steps?.map { it.id }
        w.steps(10, "blender.frame", "nothing"); assertNull(now()); w.steps(10, *Array(11) { "wait:500" }); assertNull(now()); assertEquals(was, w.slot(10).actionId)
        // 켜고 끄는 동작은 어느 쪽인지 정해야 하고, 화면에만 있는 것은 단계가 되지 않는다. 단계만 되는 것은 칸에 놓이지 않는다.
        for (bad in listOf("obs.record", "deck:windows:obs64", "agent:claude", "deck.steps", "deck.add", "wait:7", "host.volume:55", "host.mic")) { w.steps(10, bad); assertNull(now(), bad) }
        for (bad in listOf("obs.record=on", "wait:500", "host.mic=on", "deck.steps")) { w.ui("edit.assign", "cell" to 10, "actionId" to bad); assertEquals(was, w.slot(10).actionId, bad) }
        w.steps(10, *Array(10) { "wait:500" }); assertEquals(10, now()!!.size); assertEquals("0.5초 기다리기 외 9개", w.slot(10).label.ko)
        w.steps(10, "blender.frame"); assertEquals("선택 항목 보기", w.slot(10).label.ko); w.ui("edit.style", "cell" to 10, "label" to "내 이름", "icon" to "star"); w.steps(10, "blender.frame", "blender.move"); assertEquals(listOf("내 이름", "star"), w.slot(10).let { listOf(it.label.ko, it.icon) }); assertEquals(Slot.Own(Text("내 이름"), "star"), w.slot(10).own)
        w.ui("edit.gesture", "cell" to 10, "hold" to "repeat", "double" to "blender.move"); assertNull(w.slot(10).hold); assertNull(w.slot(10).double)
        w.ui("edit.undo"); assertEquals(listOf("blender.frame"), now()); w.ui("edit.redo"); assertEquals(2, now()!!.size); w.ui("edit.swap", "a" to 10, "b" to 1); assertNull(now()); assertEquals(2, w.slot(1).steps!!.size); w.ui("edit.swap", "a" to 10, "b" to 1)
        w.steps(10); assertEquals("empty", w.slot(10).state); w.ui("edit.undo"); w.ui("edit.assign", "cell" to 10, "actionId" to "blender.add"); assertNull(w.slot(10).steps); w.ui("edit.commit"); w.run(200); assertEquals("blender.add" to "ready", w.slot(10).let { it.actionId to it.state })
    }

    @Test fun `단계가 여는 앱의 동작을 고를 수 있고, 여는 단계가 없으면 까닭을 말한다`() {
        val w = ready(); w.add("resolve"); w.ui("edit.begin"); fun offer(id: String) = w.screen.edit.actions.firstOrNull { it.id == id }
        assertNull(offer("resolve.marker")); w.steps(10, resolve); val marker = assertNotNull(offer("resolve.marker")); assertEquals("step" to "DaVinci Resolve", marker.only to marker.group.ko); assertNull(offer("blender.move")!!.only)
        w.steps(10, resolve, "resolve.marker"); assertEquals("ready", w.slot(10).state); w.steps(10, "resolve.marker", resolve); assertEquals("unsupported" to "step_order", w.slot(10).let { it.state to it.reason?.code }); assertEquals(listOf("step_order", null), w.slot(10).steps!!.map { it.reason?.code }); assertEquals("DaVinci Resolve", w.slot(10).reason!!.params!!["app"])
        w.ui("edit.commit"); w.run(200); w.refused(w.press(10), "step_order"); w.ui("edit.begin"); w.steps(10, resolve, "resolve.marker", "wait:500"); w.ui("edit.commit"); w.run(200)
        // 앱을 지우면 키가 잠긴다. 놓아 둔 단계는 남아 있어 다시 깔면 그대로 쓴다.
        val gone = w.desk.sim.installed; w.desk.change { installed = installed.filter { it.ref != "windows:resolve" } }; w.run(300); assertEquals("app_absent" to "DaVinci Resolve 외 2개", w.slot(10).let { it.reason?.code to it.label.ko }); w.refused(w.press(10), "app_absent")
        w.ui("edit.begin"); w.steps(10, resolve, "resolve.marker"); assertEquals(2, w.slot(10).steps!!.size, "이미 있던 단계는 지금 고를 수 없어도 남길 수 있다"); w.ui("edit.discard"); w.desk.change { installed = gone }; w.run(300); assertEquals("ready", w.slot(10).state)
    }

    @Test fun `첫 단계를 지금 할 수 없으면 시작하지 않는다`() {
        val w = ready(); w.make(10, "wait:500", "blender.move"); w.desk.change { text = true }; w.run(100); assertEquals("locked" to "text_input", w.slot(10).let { it.state to it.reason?.code }); w.refused(w.press(10), "text_input"); assertNull(w.screen.run); w.desk.change { text = false }; w.run(100)
        // 소리를 확인하는 단계가 맞지 않으면 기다렸다가 멈춘다. 뒤의 단계는 하지 않는다.
        w.bare(); w.make(11, "host.output:Built-in", "common.capture"); val at = w.now; w.stopped(w.press(11), "output_other", "cancelled", 9000); assertTrue(w.now - at >= Run.PATIENCE); assertEquals(emptyList(), w.actions())
        w.desk.change { switchable = true }; w.run(2000); w.sent(w.press(11).also { w.over() }); assertEquals(listOf("host.output", "common.capture"), w.actions())
    }

    @Test fun `처음 여는 앱이면 쓰기로 하고 연다`() {
        // 배열에 놓은 뒤에 보관함에서 지운 앱이다.
        val w = ready(); w.bare(); val chrome = "windows:chrome"; fun state() = w.screen.library.apps.first { it.ref == chrome }.state
        w.make(12, "common.capture", "open:$chrome", "common.next"); w.ui("app.purge", "hostId" to "host-desk", "ref" to chrome); w.run(200); assertEquals("available", state()); assertNull(w.desk.saved.apps[chrome])
        w.sent(w.press(12).also { w.over() }); assertEquals(listOf("common.capture", "host.open", "common.next"), w.actions()); w.run(200); assertEquals("active", state()); assertEquals("active", w.desk.saved.apps[chrome])
        // 사용자가 쓰지 않기로 한 앱은 열기만 한다. 단계로 열든 키로 열든 다시 쓰기로 하지 않는다.
        w.bare(); w.ui("edit.begin"); w.ui("edit.assign", "cell" to 11, "actionId" to "open:$chrome"); w.ui("edit.commit"); w.ui("app.exclude", "hostId" to "host-desk", "ref" to chrome); w.run(2500)
        for (cell in listOf(12, 11)) { w.desk.sim.executed.clear(); val ref = w.press(cell); w.run(2500); assertTrue("host.open" in w.actions(), "$cell ${w.result(ref, 0)}"); assertEquals("excluded", state()); assertEquals("excluded", w.desk.saved.apps[chrome]); w.bare() }
    }

    @Test fun `창을 옮기는 단계가 끝나면 그 창에 매인다`() {
        val w = ready(); w.make(10, "common.last", "wait:2000", "common.copy"); fun from(name: String) { w.desk.change { open(app(name)); open(app("blender")) }; w.run(2500); w.desk.sim.executed.clear() }
        // 돌아간 창이 자리를 잡았으면 어디에 칠지 정해진 것이다. 그 뒤에 끼어든 창에는 치지 않는다.
        from("chrome"); val a = w.press(10); assertNotNull(w.wait(3000) { w.screen.run!!.step == 1 }); assertEquals("windows:chrome", w.desk.sim.front!!.ref); w.run(500); w.desk.change { open(app("notes")) }; w.stopped(a, "run_window", limit = 1000); w.run(3000); assertEquals(listOf("common.last"), w.actions())
        // 잠깐 스친 것은 괜찮고, 그대로면 끝까지 한다.
        from("chrome"); val b = w.press(10); assertNotNull(w.wait(3000) { w.screen.run!!.step == 1 }); w.desk.change { open(app("notes")) }; w.run(150); w.desk.change { open(app("chrome")) }; w.over(); assertEquals("sent", w.result(b).result); assertEquals("common.copy" to "windows:chrome", w.desk.sim.executed.last().let { it.action to it.app })
    }

    @Test fun `같은 앱의 다른 창으로 옮겨 가면 멈추고, 앱이 띄운 창이면 이어 간다`() {
        val w = ready(); w.make(10, "blender.frame", "wait:3000", "blender.move"); w.make(11, "common.last", "wait:2000", "common.copy")
        val main = w.desk.sim.front!!; fun window(owner: SimPc.Window? = null) = SimPc.Window("windows:blender", "Blender", "blender", "on", "OBJECT", owner)
        val second = window()
        /** 두 창을 한 번씩 거쳐 처음 창에서 시작한다. */
        fun home() { w.desk.change { lock = null; open(second) }; w.run(400); w.desk.change { open(main) }; w.run(2500); w.desk.sim.executed.clear() }
        fun start(cell: Int = 10): Int { home(); val ref = w.press(cell); assertNotNull(w.wait(3000) { w.screen.run?.step == 1 }); return ref }
        fun World.ended(ref: Int) { over(); sent(ref); assertEquals(2, actions().size) }
        // 전부터 있던 창이다. 사용자가 옮겨 간 것이므로 치지 않는다.
        val a = start(); w.run(900); w.desk.change { open(second) }; w.stopped(a, "run_window", limit = 1000); w.run(4000); assertEquals(1, w.actions().size)
        // 잠깐 스친 것과, 그 창에 딸린 대화상자와, 새로 뜬 창은 괜찮다.
        val b = start(); w.run(900); w.desk.change { open(second) }; w.run(150); w.desk.change { open(main) }; w.ended(b)
        val c = start(); w.run(900); w.desk.change { open(window(main)) }; w.ended(c); val d = start(); w.run(900); w.desk.change { open(window()) }; w.ended(d)
        // 전부터 있던 창에 딸린 대화상자는 그 창과 같다.
        val j = start(); w.run(900); w.desk.change { open(window(second)) }; w.stopped(j, "run_window", limit = 1000); assertEquals(1, w.actions().size)
        // 우리 키에 답해 앱이 다른 창을 불러왔다. 그 창이 컴퓨터의 답보다 먼저 와도 마찬가지다.
        val e = start(); w.run(300); w.desk.change { open(second) }; w.ended(e)
        home(); w.desk.sim.slow = true; val k = w.press(10); w.run(200); w.desk.change { open(second) }; w.run(800); assertEquals(0, w.screen.run!!.step); w.desk.sim.late.forEach { it() }; w.desk.sim.late.clear(); w.desk.sim.slow = false; w.ended(k)
        // 대화상자가 떠 있으면 어느 창의 것인지 몰라도 기다린다. 닫히면 이어 간다.
        val f = start(); w.run(900); w.desk.change { open(second); lock = "dialog_open" }; w.run(3000); assertEquals("running" to "dialog_open", w.screen.run!!.let { it.state to it.reason?.code }); w.desk.change { lock = null; open(main) }; w.ended(f)
        val g = start(); w.run(900); w.desk.change { open(second); lock = "dialog_open" }; w.run(1000); w.desk.change { lock = null }; w.stopped(g, "run_window", limit = 1000); assertEquals(1, w.actions().size)
        // 창을 옮기는 단계 뒤에는 옮겨 간 창에 매인다.
        val h = start(11); assertSame(second, w.desk.sim.front); w.desk.change { open(main) }; w.stopped(h, "run_window", limit = 1500); val i = start(11); w.ended(i); assertSame(second, w.desk.sim.front)
    }

    @Test fun `도는 동안 그 배열을 지우거나 되돌리면 멈춘다`() {
        val w = ready(); w.make(10, "blender.frame", "wait:3000", "blender.move")
        // 저장을 되돌려 그 키가 사라진다.
        w.ui("edit.begin"); w.ui("edit.assign", "cell" to 11, "actionId" to "blender.join"); w.ui("edit.commit"); w.run(200); val undo = w.screen.notice!!.action!!.id
        val a = w.press(10); w.run(700); w.ui("notice.action", "id" to undo); w.stopped(a, "run_stopped", "cancelled", 100); w.run(5000); assertEquals(listOf("blender.frame"), w.actions())
        val b = w.press(10); w.run(700); w.ui("app.purge", "hostId" to "host-desk", "ref" to "windows:blender"); w.stopped(b, "run_stopped", "cancelled", 100); w.run(5000); assertEquals(2, w.actions().size)
    }

    @Test fun `도는 동안 다른 배열이 바뀌어도 이어 간다`() {
        val w = ready(); w.ui("home", "on" to true); w.run(200); w.make(12, "wait:3000", "common.capture"); w.ui("home", "on" to false); w.run(200)
        w.ui("edit.begin"); w.ui("edit.assign", "cell" to 11, "actionId" to "blender.join"); w.ui("edit.commit"); w.run(200); val undo = w.screen.notice!!.action!!.id
        // 기본 덱에서 연속 동작을 돌리면서, 떠 있는 알림으로 Blender 배열을 되돌린다.
        w.ui("home", "on" to true); w.run(100); val a = w.press(12); w.run(700); w.ui("notice.action", "id" to undo); w.run(100); assertEquals("running", w.screen.run?.state); w.over(); w.sent(a); assertEquals(listOf("common.capture"), w.actions())
        w.ui("home", "on" to false); w.run(200); assertNotEquals("blender.join", w.slot(11).actionId, "되돌려졌다")
    }

    @Test fun `기본 덱에 놓인 앱은 처음 쓰는 앱이라도 여는 단계로 고를 수 있다`() {
        val w = ready(); w.bare(); val resolve = "windows:resolve"; assertEquals("available", w.screen.library.apps.first { it.ref == resolve }.state); assertTrue(w.screen.deck.slots.any { it.actionId == "open:$resolve" && it.state == "ready" })
        w.make(12, "open:$resolve", "wait:500", "common.capture"); w.sent(w.press(12).also { w.over() }); w.run(200); assertEquals("active", w.desk.saved.apps[resolve]); assertEquals(listOf("host.open", "common.capture"), w.actions())
    }
}
