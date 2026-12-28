package deck.host

import deck.core.*
import kotlinx.serialization.json.*
import org.junit.jupiter.api.io.TempDir
import java.io.File
import kotlin.test.*

/** 계획서가 약속한 행동을 하나씩. 태블릿 엔진과 컴퓨터 기준 구현을 가상 네트워크로 이어 화면에 보이는 것과 실제 실행을 함께 본다. */
class EngineTest {
    @TempDir lateinit var dir: File
    private fun world(seed: Int = 1) = World(seed, dir)
    private fun ready(seed: Int = 1) = world(seed).ready()

    @Test fun `독은 다른 보관함과 무관하게 현재 PC의 실행 중인 등록 앱만 제어한다`() {
        val w = ready()
        val route = w.screen.route
        fun focus(ref: String, epoch: Int = route.epoch) = w.ui("app.focus", "hostId" to route.target, "epoch" to epoch, "ref" to "windows:$ref")
        w.ui("library.host", "hostId" to w.mac.sim.id)
        w.run(100)
        assertEquals(w.mac.sim.id, w.screen.library.hostId)
        val dock = assertNotNull(w.screen.library.dock)
        assertEquals(route.target, dock.hostId)
        assertEquals(setOf("windows:chrome", "windows:blender", "windows:explorer"), dock.apps.map { it.ref }.toSet())
        assertEquals("windows:blender", dock.foreground)
        assertEquals("blender", w.screen.deck.app?.pack)
        focus("chrome", route.epoch - 1); focus("notes"); focus("resolve"); w.run(300)
        assertTrue(w.actions().isEmpty())
        w.ui("pin", "on" to true); focus("chrome"); focus("chrome"); w.run(800)
        assertEquals(listOf("host.focus"), w.actions())
        assertEquals("windows:chrome", w.desk.sim.front?.ref)
        assertEquals("windows:chrome", w.screen.library.dock?.foreground)
        assertEquals("windows:chrome", w.screen.deck.app?.ref)
        w.ui("home", "on" to true); focus("chrome"); w.run(150)
        assertNull(w.screen.deck.home)
        assertEquals(1, w.actions().size)
        w.ui("pref", "key" to "dock", "value" to false); focus("blender"); w.run(300)
        assertFalse(w.screen.prefs.dock)
        assertEquals(1, w.actions().size)
        w.ui("pref", "key" to "dock", "value" to true)
        w.desk.change { screenState = "locked" }; w.run(1000)
        assertNull(w.screen.library.dock); focus("blender"); w.run(300)
        assertEquals(1, w.actions().size)
    }

    @Test fun `독에 보이던 창이 닫혔어도 다시 실행하지 않는다`() {
        val w = ready()
        val route = w.screen.route
        w.ui("app.focus", "hostId" to route.target, "epoch" to route.epoch, "ref" to "windows:chrome")
        w.desk.change { installed = installed.map { if (it.ref == "windows:chrome") Seen(it.ref, it.name, it.pack, false) else it } }
        w.run(1100)
        assertEquals("windows:blender", w.desk.sim.front?.ref)
        assertFalse(w.screen.deck.pending)
        assertTrue(w.desk.sim.windows.none { it.ref == "windows:chrome" })
        assertEquals("app_closed", w.screen.log.first().reason?.code)
        assertEquals("Chrome", w.screen.log.first().app)
        assertEquals("Chrome", w.screen.log.first().reason?.params?.get("app"))
        assertTrue(w.screen.notice!!.text.ko.contains("Chrome"))
    }

    @Test fun `독은 응답만 오고 새 창 정보가 늦으면 이전 키를 잠그고 한 번만 전환한다`() {
        val w = ready()
        val route = w.screen.route
        w.bend = { text, up -> if (!up && "\"t\":\"context\"" in text) """{"t":"later"}""" else text }
        w.ui("app.focus", "hostId" to route.target, "epoch" to route.epoch, "ref" to "windows:chrome")
        w.run(500)
        assertEquals("windows:chrome", w.desk.sim.front?.ref)
        assertTrue(w.screen.deck.pending)
        w.press(1); w.run(150)
        assertEquals(listOf("host.focus"), w.actions())
        w.run(1600)
        assertFalse(w.screen.deck.pending)
        assertTrue(w.screen.notice!!.text.en.contains("Chrome"))
        assertEquals(listOf("host.focus"), w.actions())
    }

    // ── 제어권과 배열 ──

    @Test fun `등록부터 첫 명령까지`() {
        val w = ready()
        assertEquals("host-desk", w.screen.route.target); assertEquals(Phase.CONTROLLING, w.screen.route.phase)
        assertEquals("ready", w.screen.slot("blender.move").state)
        w.sent(w.tap("blender.move"))
        assertEquals(listOf("blender.move"), w.actions()); assertTrue(w.actions(w.mac).isEmpty())
        w.run(200); assertEquals("done", w.screen.log.first().result); assertEquals("이동", w.screen.log.first().label.ko)
    }

    @Test fun `컴퓨터를 고르면 즉시 잠기고 새 컴퓨터의 배열이 뜬다`() {
        val w = ready()
        val left = w.now
        w.switch(w.mac)
        val dark = assertNotNull(w.wait(1000) { w.screen.route.target == null })
        assertTrue(dark < 250, "고른 뒤 잠기기까지 $dark ms")
        assertNull(w.screen.deck.hostId); assertTrue(w.screen.deck.slots.none { it.state == "ready" })
        assertEquals("Blender", w.screen.deck.app!!.name.ko, "배열은 자리에 남는다")
        assertNotNull(w.wait(3000) { w.screen.route.target == "host-mac0" && w.screen.deck.hostId == "host-mac0" })
        assertTrue(w.now - left < 700, "전환 전체 ${w.now - left} ms")
        assertEquals("MacBook", w.screen.hosts.first { it.id == w.screen.route.target }.name)
        w.sent(w.tap("blender.move")); assertEquals(1, w.mac.sim.executed.size); assertEquals(0, w.desk.sim.executed.size)
    }

    @Test fun `앱을 바꾸면 이름과 배열이 한 번에 바뀐다`() {
        val w = ready()
        val seen = ArrayList<DeckView>()
        w.screen.changed = { if ("deck" in it) seen += w.screen.deck }
        w.desk.change { open(app("chrome")) }
        w.run(400)
        assertEquals(1, seen.size, "배열은 한 번만 바뀐다"); assertEquals("Chrome", seen[0].app!!.name.ko); assertEquals("followed", seen[0].cause)
        assertTrue(seen[0].slots.any { it.actionId?.startsWith("chrome.") == true })
    }

    @Test fun `창을 잇달아 바꾸면 조용해진 뒤 한 번만 그리고 그동안은 잠근다`() {
        val w = ready()
        val seen = ArrayList<DeckView>()
        w.screen.changed = { if ("deck" in it) seen += w.screen.deck }
        for (name in listOf("chrome", "blender", "chrome", "blender", "chrome")) { w.desk.change { open(app(name)) }; w.run(30) }
        val cell = 1; w.refused(w.press(cell), "settling")
        w.run(400)
        assertEquals("Chrome", w.screen.deck.app!!.name.ko); assertFalse(w.screen.deck.pending)
        assertTrue(seen.count { !it.pending } <= 2, "완성된 배열이 ${seen.count { !it.pending }}번 바뀌었다")
        assertTrue(w.actions().isEmpty())
    }

    @Test fun `누른 뒤 도착하기 전에 창이 바뀌면 컴퓨터가 거절한다`() {
        val w = ready()
        w.desk.sim.open(w.desk.sim.app("chrome"))               // 알림은 아직 가지 않았다.
        w.refused(w.tap("blender.move"), "focus_changed"); assertTrue(w.actions().isEmpty())
    }

    @Test fun `옛 배열을 보고 누른 것은 새 배열의 같은 자리로 가지 않는다`() {
        val w = ready()
        val old = w.screen.slot("blender.move")
        w.desk.change { open(app("chrome")) }; w.run(300)
        w.ui("press", "ref" to 900, "cell" to old.cell, "token" to old.token, "gesture" to "tap")
        w.refused(900, "settling"); assertTrue(w.actions().isEmpty())
    }

    @Test fun `등록하지 않은 앱은 공통 배열을 쓰고 이름을 알려 준다`() {
        val w = ready()
        w.desk.change { open(app("notes")) }; w.run(300)
        val d = w.screen.deck
        assertEquals("Notes", d.app!!.name.ko); assertEquals("windows:notes", d.unregistered!!.appRef)
        assertTrue(d.slots.filter { it.state != "empty" }.all { it.actionId!!.startsWith("common.") })
        w.sent(w.tap("common.save")); assertEquals("Ctrl+S", w.desk.sim.executed.single().chord)
        w.ui("app.add", "hostId" to "host-desk", "ref" to "windows:notes"); w.run(300)
        assertNull(w.screen.deck.unregistered); assertEquals("active", w.screen.library.apps.first { it.name == "Notes" }.state)
    }

    // ── 기본 덱 ──

    /** 화면에 놓인 앱 키의 앱. 권유하는 키는 +로 적는다. */
    private val World.launch get() = screen.deck.slots.mapNotNull { s -> s.actionId?.let { if (it == Compose.ADD) "+" else if (it.startsWith(Compose.OPEN)) it.substringAfterLast(':') else null } }
    private fun World.home(on: Boolean) { ui("home", "on" to on); run(50) }

    @Test fun `앞에 앱이 없으면 기본 덱의 홈이 뜨고 준비된 앱이 놓여 있다`() {
        val w = ready(); w.run(1000); w.bare()
        val d = w.screen.deck
        assertEquals(Engine.COMMON, d.app!!.ref); assertEquals("silver", d.app!!.palette); assertEquals(Home(null), d.home); assertEquals("home", d.modeId); assertEquals(listOf("home", "window", "edit"), d.modes.map { it.id })
        assertEquals(listOf("blender", "resolve", "chrome", "+"), w.launch, "쓰기로 한 앱과, 깔려 있고 배열이 준비된 앱. 파일 관리자와 모르는 앱은 저절로 놓지 않는다")
        assertTrue(d.slots.filter { it.actionId?.startsWith(Compose.OPEN) == true }.all { it.state == "ready" && it.picture != null && it.legend.kind == "host" })
        assertEquals(SPARE, w.top, "사용량을 읽을 컴퓨터가 없으면 그 자리에 다른 키가 온다")
        assertEquals(listOf("common.desktop", "common.previous", "common.play", "common.next"),
            d.slots.takeLast(4).map { it.actionId }, "남은 자리에 바탕 화면과 재생 키가 놓인다")
        w.ui("mode", "id" to "edit"); w.run(50); assertEquals("no_window", w.screen.slot("common.copy").reason?.code); w.refused(w.tap("common.copy"), "no_window"); assertTrue(w.actions().isEmpty())
        w.ui("mode", "id" to "home"); w.run(50); w.sent(w.tap("open:windows:chrome")); w.run(400)
        assertEquals("Chrome", w.screen.deck.app!!.name.ko); assertNull(w.screen.deck.home, "연 앱을 따라간다")
    }

    @Test fun `보관함의 아홉 번째 앱도 바로 열고 홈 교체를 되돌린다`() {
        val w = ready()
        val id = "host-desk"
        w.bare()
        w.desk.change { for (i in 1..6) installed += Seen("windows:extra$i", "Extra$i", null, false) }
        w.run(350)
        for (i in 1..6) { w.ui("app.add", "hostId" to id, "ref" to "windows:extra$i"); w.run(200) }
        val last = "windows:extra6"
        assertFalse("extra6" in w.launch)
        fun put(cell: Int, before: String) {
            w.ui("app.place", "hostId" to id, "ref" to last, "cell" to cell, "before" to before, "from" to 0)
            w.run(100)
        }
        val original = w.launch
        put(5, "windows:chrome")
        assertEquals(original, w.launch, "미리 본 것과 다른 앱은 교체하지 않는다")
        put(5, "windows:blender")
        assertEquals(listOf("extra6") + original.drop(1), w.launch)
        w.ui("notice.action", "id" to w.screen.notice!!.id); w.run(300)
        assertEquals(original, w.launch)
        w.ui("edit.begin"); w.ui("edit.assign", "cell" to 5, "actionId" to "common.find"); w.ui("edit.commit"); w.run(200)
        assertTrue(w.screen.library.home.first().locked)
        put(5, "windows:blender")
        assertEquals("common.find", w.screen.deck.slots[4].actionId)
        w.ui("app.open", "hostId" to "host-mac", "ref" to last); w.run(300)
        assertEquals(Engine.COMMON, w.screen.deck.app!!.ref)
        w.ui("app.open", "hostId" to id, "ref" to last); w.run(500)
        assertEquals(last, w.screen.deck.app!!.ref)
    }

    @Test fun `추천 키는 직접 고친 칸을 지키며 한 번에 되돌린다`() {
        val w = ready()
        w.ui("app.add", "hostId" to "host-desk", "ref" to "windows:notes"); w.run(300)
        w.desk.change { open(app("notes")) }; w.run(400)
        w.ui("edit.begin")
        w.ui("edit.assign", "cell" to 2, "actionId" to "common.copy")
        val before = w.screen.deck.slots.map { it.actionId }
        val candidate = w.screen.edit.starters.first { it.id == "compare" }
        assertEquals(listOf(4, 11), candidate.changes.map { it.cell })
        fun apply(s: Starter) = w.ui("edit.starter", "starter" to Json.encodeToJsonElement(Starter.serializer(), s))
        apply(candidate.copy(changes = listOf(Starter.Change(4, "common.lock"))))
        assertEquals(before, w.screen.deck.slots.map { it.actionId })
        apply(candidate)
        assertEquals("common.right", w.screen.deck.slots[3].actionId)
        assertEquals("common.copy", w.screen.deck.slots[1].actionId)
        w.ui("edit.undo")
        assertEquals(before, w.screen.deck.slots.map { it.actionId })
        w.ui("edit.discard")
        assertEquals("common.emoji", w.screen.deck.slots[1].actionId)
    }

    // ── 에이전트의 사용량 ──

    private val World.top get() = screen.deck.slots.take(4).map { it.actionId }
    private fun agent(id: String, used: Int = 45, left: Long? = 9_000_000, age: Long? = 60_000) = Agent(id, age, if (age == null) emptyList() else listOf(Agent.Limit(300, null, used, left), Agent.Limit(10_080, null, 6, 400_000_000)))
    private fun World.usage(pc: World.Pc, vararg agents: Agent) { pc.run { pc.host!!.usage(agents.toList()) }; run(100) }
    private fun World.used(id: String) = screen.agents.first { it.id == id }.limits.first().used

    @Test fun `에이전트의 사용량은 읽은 컴퓨터가 있을 때 기본 덱에 놓이고 제어권이 없어도 보인다`() {
        val w = ready(); w.bare(); assertEquals(SPARE, w.top); assertTrue(w.screen.agents.isEmpty())
        w.usage(w.desk, agent("gemini", used = 80), agent("claude"), Agent("codex", null, emptyList()), Agent("nobody", 0, emptyList()))
        assertEquals(TRIO, w.top); assertEquals(listOf("claude", "codex", "gemini"), w.screen.agents.map { it.id }, "보내 온 차례가 아니라 정한 차례다. 모르는 이름은 버린다")
        assertEquals(listOf(45, 6), w.screen.agents[0].limits.map { it.used }); assertEquals(listOf(9_000_000L, 400_000_000L), w.screen.agents[0].limits.map { it.leftMs }); assertNull(w.screen.agents[1].ageMs, "쓰고 있지만 아직 읽지 못했다")
        fun cells() = w.screen.deck.slots.take(3)
        val first = cells()
        assertTrue(first.all { it.state == "ready" && it.icon == "usage" && it.tone == 0 && it.gesture == "tap" && it.hold == null && it.double == null && it.legend == Legend.NONE && !it.emphasis }); assertEquals(listOf("Claude", "Codex", "Gemini"), first.map { it.label.ko })
        w.refused(w.press(1), null); assertTrue(w.actions().isEmpty()); assertTrue(w.screen.jobs.isEmpty())
        // 글자를 쓰고 있거나 화면이 잠겨 다른 키가 모두 꺼져도 이 칸은 그대로다.
        w.desk.change { text = true; lock = "elevated_window" }; w.run(300); assertEquals(first, cells())
        w.desk.change { screenState = "locked" }; w.run(1500); assertNull(w.screen.route.target); assertTrue(w.screen.deck.slots.drop(3).none { it.state == "ready" }); assertEquals(first, cells()); w.refused(w.press(2), null)
        assertTrue(w.desk.sim.executed.isEmpty() && w.mac.sim.executed.isEmpty())
    }

    @Test fun `사용량은 지금 쓰는 컴퓨터의 값을 보이고 낡았으면 가장 새로운 값을 보인다`() {
        val w = ready(); w.bare(); val old = Agent.STALE + 60_000
        w.usage(w.mac, agent("claude", used = 30, age = 1000)); assertEquals(30, w.used("claude"), "하나만 읽었으면 어디서나 그것을 보인다")
        assertEquals("host-mac0", w.screen.agents.single().hostId, "다른 컴퓨터의 값을 이 앱의 사용량으로 보이지 않게 출처도 전달한다")
        w.usage(w.desk, agent("claude", used = 45, age = 200_000)); assertEquals(45, w.used("claude"))
        assertEquals("host-desk", w.screen.agents.single().hostId)
        w.switch(w.mac); assertNotNull(w.wait(5000) { w.screen.route.target == "host-mac0" }); w.run(100); assertEquals(30, w.used("claude"))
        w.usage(w.mac, agent("claude", used = 31, age = old)); assertEquals(45, w.used("claude")); w.usage(w.desk, agent("claude", used = 46, age = old * 2)); assertEquals(31, w.used("claude"), "모두 낡았으면 덜 낡은 것")
        w.usage(w.mac, Agent("claude", null, emptyList())); assertEquals(46, w.used("claude")); assertTrue(w.screen.agents.single().ageMs!! >= old * 2)
        // 다시 찰 때가 지났으면 새 값을 받기 전에도 쓴 것이 없다고 본다.
        w.usage(w.mac, agent("claude", used = 100, left = 3000)); assertEquals(100, w.used("claude")); w.run(3500); w.switch(w.desk); assertNotNull(w.wait(5000) { w.screen.route.target == "host-desk" }); w.run(100)
        assertEquals(0, w.used("claude")); assertNull(w.screen.agents.single().limits.first().leftMs); assertEquals(6, w.screen.agents.single().limits.last().used)
    }

    @Test fun `끊긴 컴퓨터의 묵은 값이나 많이 뒤처진 값 대신 이어진 컴퓨터의 새 값을 보인다`() {
        val w = ready(); w.bare(); val near = Agent.BEHIND - 60_000
        // 두 컴퓨터의 계정이 다를 수 있으므로 조금 더 새롭다고 해서 다른 쪽으로 옮겨 가지 않는다.
        w.usage(w.desk, agent("claude", used = 12, age = near)); w.usage(w.mac, agent("claude", used = 88, age = 0)); assertEquals(12, w.used("claude"))
        w.usage(w.desk, agent("claude", used = 13, age = Agent.BEHIND + 1000)); assertEquals(88, w.used("claude"), "많이 뒤처졌다")
        w.usage(w.desk, agent("claude", used = 14, age = near)); assertEquals(14, w.used("claude"))
        // 제어하던 컴퓨터가 꺼졌다. 화면은 그 컴퓨터를 보이지만 사용량은 살아 있는 쪽의 것이다.
        w.desk.stop(); assertNotNull(w.wait(5000) { w.screen.hosts.first { it.id == "host-desk" }.link != "up" }); w.run(200); assertNull(w.screen.route.target); assertEquals(88, w.used("claude"))
        w.mac.stop(); w.run(5000); assertEquals(88, w.used("claude"), "모두 끊겼으면 가장 새로운 값")
    }

    @Test fun `이름만 듣고 값을 읽은 적이 없는 사용량은 읽은 날로 적지 않는다`() {
        val w = ready(); w.bare(); val blank = arrayOf("claude", "codex", "gemini").map { Agent(it, null, emptyList()) }.toTypedArray(); fun read() = w.store.load().saved.read
        w.usage(w.desk, *blank); assertTrue(read().isEmpty()); assertEquals(SPARE, w.top, "읽은 적이 없는 값을 보이려고 자리를 비우지 않는다")
        w.usage(w.desk, blank[0], agent("codex"), blank[2]); assertEquals(setOf("host-desk"), read().keys); assertEquals(TRIO, w.top); val day = read().getValue("host-desk")
        w.calendar += 86_400_000L; w.usage(w.desk, *blank); assertEquals(day, read()["host-desk"]); w.usage(w.desk, agent("claude"), blank[1], blank[2]); assertEquals(day + 1, read()["host-desk"])
    }

    @Test fun `한 주 동안 한 번도 읽지 못한 사용량의 자리는 다른 키가 맡고 다시 읽으면 돌아온다`() {
        val w = ready(); w.bare(); val day = 86_400_000L; fun again() { w.relaunch(); assertNotNull(w.wait(5000) { w.screen.route.target == "host-desk" }); w.run(300) }
        w.usage(w.desk, agent("claude"), agent("codex"), agent("gemini")); assertEquals(TRIO, w.top); w.desk.stop(); w.desk.start(); w.run(1500)
        w.calendar += 6 * day; again(); assertEquals(TRIO, w.top); assertTrue(w.screen.agents.all { it.ageMs == null })
        // 이름만 알고 값은 읽지 못했으면 읽은 것이 아니다.
        w.usage(w.desk, Agent("claude", null, emptyList()), Agent("codex", null, emptyList()), Agent("gemini", null, emptyList())); w.calendar += 2 * day; again(); assertEquals(SPARE, w.top); assertTrue(w.screen.agents.isEmpty())
        w.usage(w.desk, Agent("claude", null, emptyList()), Agent("codex", null, emptyList()), Agent("gemini", null, emptyList())); assertEquals(SPARE, w.top)
        w.usage(w.desk, agent("claude"), agent("codex"), agent("gemini")); assertEquals(TRIO, w.top); val day0 = w.store.load().saved.read.getValue("host-desk")
        w.calendar += day; w.usage(w.desk, agent("claude"), agent("codex"), agent("gemini")); assertEquals(day0 + 1, w.store.load().saved.read["host-desk"]); assertEquals(TRIO, w.top)
        w.usage(w.desk); assertEquals(SPARE, w.top); assertTrue(w.store.load().saved.let { it.read.isEmpty() && it.agents.isEmpty() })
    }

    @Test fun `사용량의 자리는 껐다 켜도 그대로이고 읽을 컴퓨터가 없어지면 다른 키로 돌아온다`() {
        val w = ready(); w.bare(); w.usage(w.desk, agent("claude"), agent("codex"), agent("gemini")); w.usage(w.mac, agent("claude")); assertEquals(TRIO, w.top)
        // 컴퓨터가 막 켜져 아직 아무것도 읽지 못했다.
        w.desk.stop(); w.mac.stop(); w.run(50); w.desk.start(); w.mac.start(); w.relaunch(); assertNotNull(w.wait(5000) { w.screen.route.target == "host-desk" }); w.run(500)
        assertEquals(TRIO, w.top); assertEquals(listOf("claude", "codex", "gemini").map { AgentUsage(it, w.screen.deck.slots.first { s -> s.actionId == "agent:$it" }.label.ko, null, emptyList()) }, w.screen.agents)
        w.usage(w.desk, agent("claude", used = 12)); assertEquals(listOf("agent:claude", "common.search", "common.lock", "common.windows"), w.top); assertEquals(12, w.used("claude"))
        // 새로 붙은 태블릿에도 아는 값을 바로 준다. 그 사이 흐른 만큼 묵은 값이다.
        w.run(5000); w.relaunch(); assertNotNull(w.wait(5000) { w.screen.route.target == "host-desk" && w.screen.agents.firstOrNull()?.ageMs != null }); w.run(300); assertTrue(w.screen.agents.single().ageMs!! in 65_000..70_000, "${w.screen.agents}")
        w.usage(w.desk); assertEquals("agent:claude", w.top[0], "다른 컴퓨터에서 읽은 적이 있다"); w.ui("host.forget", "hostId" to "host-mac0"); w.run(300); assertEquals(SPARE, w.top); assertTrue(w.screen.agents.isEmpty())
    }

    @Test fun `사용량 칸은 옮기고 지울 수 있지만 다른 누르기나 이름을 얹을 수는 없다`() {
        val w = ready(); w.bare(); w.usage(w.desk, agent("claude"), agent("codex"), agent("gemini")); w.ui("edit.begin")
        assertEquals(TRIO, w.top); assertEquals(listOf("Claude", "Codex", "Gemini"), w.screen.edit.actions.filter { it.group.ko == "AI 도구" }.map { it.label.ko }); assertTrue(w.screen.edit.actions.filter { it.group.ko == "AI 도구" }.all { it.state == "ready" })
        w.ui("edit.swap", "a" to 1, "b" to 12); w.ui("edit.assign", "cell" to 2, "actionId" to null); w.ui("edit.assign", "cell" to 9, "actionId" to "agent:nobody"); w.ui("edit.assign", "cell" to 11, "actionId" to null); w.ui("edit.assign", "cell" to 3, "actionId" to "common.copy"); w.ui("edit.assign", "cell" to 10, "actionId" to "agent:gemini")
        w.ui("edit.gesture", "cell" to 12, "hold" to "common.copy", "double" to "common.paste"); w.ui("edit.gesture", "cell" to 3, "hold" to "agent:claude", "double" to "agent:codex"); w.ui("edit.style", "cell" to 12, "label" to "다른 이름", "icon" to "star")
        w.ui("edit.commit"); w.run(300); val d = w.screen.deck.slots
        assertEquals(listOf("agent:claude", "agent:gemini", "common.copy", null, "common.desktop", null), listOf(12, 10, 3, 2, 9, 11).map { d[it - 1].actionId }); assertEquals(listOf("Claude", "usage"), d[11].let { listOf(it.label.ko, it.icon) })
        assertTrue(listOf(12, 3).all { d[it - 1].hold == null && d[it - 1].double == null }); w.refused(w.press(12), null)
        // 앱의 배열에도 놓을 수 있고, 내보냈다가 가져와도 남는다.
        w.desk.change { open(app("chrome")) }; w.run(300); w.ui("edit.begin"); w.ui("edit.assign", "cell" to 9, "actionId" to "agent:claude"); w.ui("edit.commit"); w.run(200); assertEquals("agent:claude" to "ready", w.screen.deck.slots[8].let { it.actionId to it.state })
        w.ui("export"); w.ui("edit.begin"); w.ui("edit.reset"); w.ui("edit.commit"); w.run(200); assertEquals("common.undo", w.screen.deck.slots[8].actionId)
        w.bring(w.exported.single()); assertEquals("agent:claude", w.screen.deck.slots[8].actionId)
        w.usage(w.desk); assertEquals("agent:claude" to "ready", w.screen.deck.slots[8].let { it.actionId to it.state }, "직접 놓은 칸은 읽을 수 없어도 그 자리에 있다")
    }

    @Test fun `화면이 켜진 태블릿이 있을 때만 사용량을 읽는다`() {
        val w = ready(); assertTrue(w.pcs.all { it.host!!.measuring })
        w.engine.visible(false); w.run(500); assertTrue(w.pcs.none { it.host!!.measuring }); w.engine.visible(true); w.run(1000); assertTrue(w.pcs.all { it.host!!.measuring })
        var sent = 0; w.heard = { _, text -> if ("\"agents\"" in text) sent++ }
        w.usage(w.desk); assertEquals(1, sent); w.usage(w.desk); assertEquals(1, sent, "없다는 말은 한 번만 한다")
        w.pcs.forEach { it.stop() }; w.run(100); w.desk.start(); assertFalse(w.desk.host!!.measuring)
    }

    // ── 펼치는 모드와 함께 놓이는 동작 ──

    @Test fun `연동 중에도 펼칠 수 있는 모드는 앱의 상태가 바뀌거나 다시 누르면 접힌다`() {
        val w = ready(); w.ui("app.add", "hostId" to "host-desk", "ref" to "windows:resolve"); w.run(300)
        w.desk.change { open(SimPc.Window("windows:resolve", "DaVinci Resolve", "resolve", "on", "edit")) }; w.run(400)
        fun mode() = w.screen.deck.modeId
        fun open(id: String) = w.screen.deck.modes.first { it.id == id }.open
        assertEquals("edit", mode()); assertEquals(listOf(false, false, true), listOf("edit", "color", "pages").map(::open), "지금 상태를 보이는 탭과 앱이 정하는 탭은 누를 것이 없다")
        w.ui("mode", "id" to "color"); w.run(50); assertEquals("edit", mode())
        w.ui("mode", "id" to "pages"); w.run(50); assertEquals("pages", mode()); assertTrue(open("edit"), "돌아가는 탭은 누를 수 있다"); assertFalse(open("color")); assertTrue(w.screen.deck.slots.filter { it.state != "empty" }.all { it.state == "ready" })
        w.ui("mode", "id" to "pages"); w.run(50); assertEquals("edit", mode(), "다시 누르면 접힌다")
        w.ui("mode", "id" to "pages"); w.ui("mode", "id" to "edit"); w.run(50); assertEquals("edit", mode())
        // 다른 화면으로 가면 그 화면의 배열이 나온다.
        w.ui("mode", "id" to "pages"); w.sent(w.tap("resolve.pColor")); assertEquals("Shift+6", w.desk.sim.executed.last().chord); w.desk.change { front!!.mode = "color" }; w.run(300); assertEquals("color", mode())
        // 이미 그 화면이면 앱은 아무 말도 하지 않는다. 누른 것만으로 접는다.
        w.ui("mode", "id" to "pages"); w.run(50); w.sent(w.tap("resolve.pColor")); w.run(300); assertEquals("color", mode())
        // 연동이 없으면 고른 모드에 머문다.
        w.desk.change { front!!.link = "none"; front!!.mode = null }; w.run(300); assertTrue(listOf("edit", "color", "pages").all(::open)); w.ui("mode", "id" to "pages"); w.sent(w.tap("resolve.pEdit")); w.run(300); assertEquals("pages", mode())
    }

    @Test fun `놓을 때 함께 오는 길게 누르기는 짝이 되는 동작을 하고 편집에서 바꿀 수 있다`() {
        val w = ready(); val frame = w.screen.slot("blender.frame"); assertEquals("secondary" to "blender.frameAll", frame.hold?.let { it.kind to it.action })
        w.sent(w.tap("blender.frame", "hold")); w.sent(w.tap("blender.frame")); assertEquals(listOf("blender.frameAll", "blender.frame"), w.actions())
        // 새로 놓아도 짝이 함께 오고, 없애거나 다른 것으로 바꾸면 그대로 남는다.
        w.ui("edit.begin"); w.ui("edit.assign", "cell" to 1, "actionId" to "blender.top"); assertEquals("blender.bottom", w.screen.deck.slots[0].hold?.action)
        w.ui("edit.gesture", "cell" to 1, "hold" to "blender.camera", "double" to null); w.ui("edit.gesture", "cell" to frame.cell, "hold" to "none", "double" to null); w.ui("edit.commit"); w.run(200)
        assertEquals("blender.camera", w.screen.slot("blender.top").hold?.action); assertNull(w.screen.slot("blender.frame").hold); w.refused(w.tap("blender.frame", "hold"), "unknown"); w.sent(w.tap("blender.top", "hold")); assertEquals("blender.camera", w.actions().last())
        // 짝은 그 자리에서 할 수 있을 때만 실행된다.
        w.desk.change { lock = "dialog_open" }; w.run(300); w.refused(w.tap("blender.top", "hold"), "dialog_open")
    }

    @Test fun `기본 덱에서 처음 여는 앱은 쓰기로 하고 열며 되돌릴 수 있다`() {
        val w = ready(); w.bare()
        fun state() = w.screen.library.apps.first { it.name == "DaVinci Resolve" }.state
        w.ui("library.host", "hostId" to "host-desk"); w.run(300); assertEquals("available", state())
        w.sent(w.tap("open:windows:resolve")); w.run(500)
        assertEquals("active", state()); assertEquals("DaVinci Resolve", w.screen.deck.app!!.name.ko); assertTrue(w.screen.deck.slots.any { it.actionId?.startsWith("resolve.") == true })
        w.ui("notice.action", "id" to w.screen.notice!!.id); w.run(400); assertEquals("available", state()); assertEquals("windows:resolve", w.screen.deck.unregistered?.appRef)
    }

    @Test fun `프로그램을 더하는 키는 컴퓨터로 가지 않고 편집할 때는 빈 칸이다`() {
        val w = ready(); w.bare()
        w.refused(w.tap(Compose.ADD), null); assertTrue(w.actions().isEmpty()); assertTrue(w.screen.jobs.isEmpty())
        val cell = w.screen.slot(Compose.ADD).cell; val blender = w.screen.slot("open:windows:blender").cell
        w.ui("edit.begin"); assertEquals("empty", w.screen.deck.slots[cell - 1].state); assertEquals(Home(null), w.screen.deck.home); assertTrue(w.screen.edit.actions.none { it.id == Compose.ADD })
        w.ui("edit.swap", "a" to blender, "b" to cell); w.ui("edit.commit"); w.run(300)
        assertEquals("home", w.screen.deck.modeId); assertEquals("open:windows:blender", w.screen.deck.slots[cell - 1].actionId); assertEquals("empty", w.screen.deck.slots[blender - 1].state)
        w.ui("edit.begin"); w.ui("edit.reset"); w.ui("edit.commit"); w.run(300); assertEquals(listOf("blender", "resolve", "chrome", "+"), w.launch)
    }

    @Test fun `프로그램의 자리는 앱이 늘거나 태블릿을 껐다 켜도 그대로다`() {
        val w = ready(); w.bare(); val before = w.launch.dropLast(1)
        w.desk.change { installed = listOf(Seen("windows:affinity", "Affinity", "affinity", false), Seen("windows:vscode", "VS Code", "vscode", false)) + installed }
        w.ui("app.add", "hostId" to "host-desk", "ref" to "windows:notes"); w.run(300)
        assertEquals(before + listOf("affinity", "vscode", "notes", "+"), w.launch, "새 앱은 뒤에 붙는다")
        w.relaunch(); assertNotNull(w.wait(5000) { w.screen.route.target == "host-desk" }); w.run(500)
        assertEquals(before + listOf("affinity", "vscode", "notes", "+"), w.launch)
        w.ui("app.exclude", "hostId" to "host-desk", "ref" to "windows:resolve"); w.run(300); assertFalse("resolve" in w.launch)
        w.ui("app.restore", "hostId" to "host-desk", "ref" to "windows:resolve"); w.run(300); assertEquals(before, w.launch.take(3), "다시 쓰면 제자리로 온다")
        w.switch(w.mac); assertNotNull(w.wait(5000) { w.screen.route.target == "host-mac0" }); w.mac.change { front = null }; w.run(300); assertEquals(listOf("blender", "resolve", "chrome", "+"), w.launch, "컴퓨터마다 따로다")
    }

    @Test fun `같은 프로그램은 두 컴퓨터에서 같은 자리에 있다`() {
        fun app(os: String, pack: String?, state: String = "available") = App("$os:${pack ?: state}", pack ?: "?", pack, icon = false, state = state, running = false, link = null)
        fun of(os: String, vararg packs: String) = packs.map { app(os, it) }
        fun List<Program>.packs() = map { it.pack ?: it.ref.substringAfter(':') }
        val first = Packs.order(emptyList(), of("windows", "chrome", "blender", "files", "vscode", "resolve", "hwp") + app("windows", null, "active"))
        assertEquals(listOf("blender", "resolve", "chrome", "vscode", "active"), first.packs(), "배열이 없는 앱은 쓰기로 했을 때만 놓인다")
        val second = Packs.order(emptyList(), of("macos", "safari", "finalcut", "chrome", "affinity", "blender", "resolve"), first)
        assertEquals(listOf("blender", "resolve", "chrome", "affinity", "finalcut", "safari"), second.packs(), "저쪽에만 있는 앱의 자리에는 이쪽에만 있는 앱이 온다")
        assertEquals(second, Packs.order(second, of("macos", "chrome"), first), "정한 차례는 그대로다")
        assertEquals(listOf("chrome"), Packs.order(emptyList(), of("macos", "chrome"), first).packs(), "채울 앱이 없으면 당겨 앉는다")
        assertEquals(listOf("blender", "affinity"), Packs.order(Packs.order(emptyList(), of("macos", "blender")), of("macos", "affinity", "blender")).packs(), "새 앱은 뒤에 붙는다")
    }

    @Test fun `같은 배열을 쓰는 앱이 여럿이면 으뜸 하나만 저절로 놓인다`() {
        val w = ready(); w.desk.change { installed = listOf(Seen("windows:whale", "Whale", "chrome", false), Seen("windows:msedge", "Microsoft Edge", "chrome", true)) + installed }; w.bare()
        assertEquals(listOf("blender", "resolve", "chrome", "+"), w.launch)
        w.ui("app.add", "hostId" to "host-desk", "ref" to "windows:msedge"); w.run(300); assertEquals(listOf("blender", "resolve", "chrome", "msedge", "+"), w.launch, "쓰기로 하면 놓인다")
        w.ui("app.exclude", "hostId" to "host-desk", "ref" to "windows:chrome"); w.run(300); assertEquals(listOf("blender", "resolve", "msedge", "+"), w.launch.filter { it != "chrome" })
        w.ui("app.purge", "hostId" to "host-desk", "ref" to "windows:msedge"); w.run(300); assertTrue("msedge" in w.launch, "으뜸을 쓰지 않기로 했으면 다음 것이 놓인다")
    }

    @Test fun `같은 배열을 쓰는 앱의 으뜸이 바뀌어도 뒤에 있는 프로그램의 자리는 밀리지 않는다`() {
        val w = ready(); fun of(ref: String, name: String, pack: String?) = Seen("windows:$ref", name, pack, false)
        val edge = of("msedge", "Microsoft Edge", "chrome"); val chrome = of("chrome", "Chrome", "chrome"); val code = of("vscode", "VS Code", "vscode"); val whale = of("whale", "Whale", "chrome")
        w.desk.change { installed = installed.filter { it.ref != "windows:chrome" } + edge + code }; w.bare(); fun now(vararg want: String) { w.run(300); assertEquals(want.toList() + "+", w.launch) }
        now("blender", "resolve", "msedge", "vscode")
        repeat(2) { w.desk.change { installed = installed + chrome }; now("blender", "resolve", "chrome", "vscode"); w.desk.change { installed = installed - chrome }; now("blender", "resolve", "msedge", "vscode") }
        w.relaunch(); assertNotNull(w.wait(5000) { w.screen.route.target == "host-desk" }); now("blender", "resolve", "msedge", "vscode")
        // 쓰기로 한 앱은 물러나지 않는다. 으뜸은 제 자리를 따로 얻고, 그 뒤로는 저마다 제자리를 지킨다.
        w.ui("app.add", "hostId" to "host-desk", "ref" to "windows:msedge"); w.run(200); w.desk.change { installed = installed + chrome + whale }; now("blender", "resolve", "msedge", "vscode", "chrome")
        w.desk.change { installed = installed - chrome }; now("blender", "resolve", "msedge", "vscode"); w.desk.change { installed = installed + chrome }; now("blender", "resolve", "msedge", "vscode", "chrome")
        w.ui("app.exclude", "hostId" to "host-desk", "ref" to "windows:msedge"); now("blender", "resolve", "vscode", "chrome"); w.ui("app.restore", "hostId" to "host-desk", "ref" to "windows:msedge"); now("blender", "resolve", "msedge", "vscode", "chrome")
        // 저마다 골라 놓는 앱(배열이 없는 팩)은 지워진 다른 앱의 자리에 들어서지 않는다.
        val cmd = of("cmd", "명령 프롬프트", "console"); val git = of("mintty", "Git Bash", "console"); fun add(a: Seen) { w.desk.change { installed = installed + a }; w.run(200); w.ui("app.add", "hostId" to "host-desk", "ref" to a.ref) }
        add(git); now("blender", "resolve", "msedge", "vscode", "chrome", "mintty"); w.desk.change { installed = installed - git }; add(cmd); now("blender", "resolve", "msedge", "vscode", "chrome", "cmd")
        w.desk.change { installed = installed + git }; now("blender", "resolve", "msedge", "vscode", "chrome", "mintty", "cmd")
    }

    @Test fun `목록을 받기 전에는 프로그램 자리를 비워 두고 권유하지 않는다`() {
        val w = ready(); w.bare()
        val seen = ArrayList<DeckView>(); w.relaunch(); w.screen.changed = { if ("deck" in it) seen += w.screen.deck }
        assertNotNull(w.wait(5000) { w.screen.route.target == "host-desk" && w.launch.isNotEmpty() })
        assertTrue(seen.none { d -> d.slots.any { it.actionId == Compose.ADD } && d.slots.none { it.actionId?.startsWith(Compose.OPEN) == true } })
    }

    @Test fun `쓰던 앱 위에 기본 덱을 펼치고 그 앱으로 돌아온다`() {
        val w = ready(); w.home(true)
        val d = w.screen.deck; assertEquals(Home("Blender"), d.home); assertEquals(Engine.COMMON, d.app!!.ref); assertEquals("home", d.modeId); assertNull(d.away); assertNull(d.unregistered)
        w.ui("mode", "id" to "edit"); w.run(50); w.sent(w.tap("common.copy")); assertEquals("windows:blender", w.desk.sim.executed.last().app, "펼쳐 두어도 키는 앞에 있는 앱으로 간다")
        w.home(false); assertNull(w.screen.deck.home); assertEquals("Blender", w.screen.deck.app!!.name.ko); assertEquals("linked", w.screen.deck.app!!.link)
        w.home(true); assertEquals("home", w.screen.deck.modeId, "펼칠 때는 언제나 홈부터 보인다")
        w.sent(w.tap("open:windows:chrome")); w.run(400); assertEquals("Chrome", w.screen.deck.app!!.name.ko); assertNull(w.screen.deck.home)
        w.desk.change { open(app("blender")) }; w.run(400); assertNull(w.screen.deck.home, "앱이 바뀌면 펼친 것은 끝난다")
        w.home(true); w.switch(w.mac); assertNotNull(w.wait(5000) { w.screen.route.target == "host-mac0" && !w.screen.deck.pending }); w.run(300); assertNull(w.screen.deck.home, "다른 컴퓨터로 넘어가면 끝난다")
        w.switch(w.desk); assertNotNull(w.wait(5000) { w.screen.route.target == "host-desk" && !w.screen.deck.pending }); w.run(300); assertNull(w.screen.deck.home)
    }

    @Test fun `기본 덱이 저절로 떠 있을 때는 펼칠 것도 접을 것도 없다`() {
        val w = ready(); w.bare(); val before = w.screen.deck
        w.home(true); w.home(false); assertEquals(before.modeId, w.screen.deck.modeId); assertEquals(Home(null), w.screen.deck.home)
        w.desk.change { open(app("notes")) }; w.run(300); assertEquals(Home(null), w.screen.deck.home); assertEquals("edit", w.screen.deck.modeId); assertEquals("windows:notes", w.screen.deck.unregistered?.appRef)
        w.home(true); assertEquals("edit", w.screen.deck.modeId)
    }

    @Test fun `기본 덱에서 고른 모드는 앞의 앱이 바뀔 때까지만 이어진다`() {
        val w = ready(); w.bare(); w.ui("mode", "id" to "window"); w.run(50); w.desk.change { volume = 41 }; w.run(300); assertEquals("window", w.screen.deck.modeId)
        w.desk.change { open(app("notes")) }; w.run(300); assertEquals("edit", w.screen.deck.modeId); w.ui("mode", "id" to "window"); w.run(50)
        w.desk.change { open(app("notes")) }; w.run(300); assertEquals("window", w.screen.deck.modeId, "같은 앱의 다른 창")
        w.bare(); assertEquals("home", w.screen.deck.modeId); w.desk.change { open(app("notes")) }; w.run(300); assertEquals("edit", w.screen.deck.modeId)
    }

    @Test fun `아무것도 보내지 않기로 한 앱이 앞이면 앱을 고르는 홈이 먼저 보인다`() {
        val w = ready(); w.desk.change { open(app("notes")) }; w.ui("app.block", "hostId" to "host-desk", "ref" to "windows:notes"); w.run(300)
        val d = w.screen.deck; assertTrue(d.blocked); assertEquals("home", d.modeId); w.sent(w.tap("open:windows:chrome")); w.run(400); assertEquals("Chrome", w.screen.deck.app!!.name.ko)
    }

    @Test fun `공통 동작의 조합이 다른 앱에서는 그 앱의 조합이 보이고 그대로 나간다`() {
        val w = ready(); w.desk.change { installed += Seen("windows:hwp", "한글", "hwp", false) }
        w.desk.change { open(app("hwp")) }; w.run(300)
        fun redo() { assertEquals(listOf("Ctrl", "Shift", "Z"), w.screen.slot("common.redo").legend.keys); w.sent(w.tap("common.redo")); assertEquals("Ctrl+Shift+Z", w.desk.sim.executed.last().chord) }
        assertEquals("windows:hwp", w.screen.deck.unregistered?.appRef); assertEquals("edit", w.screen.deck.modeId); redo()
        w.ui("app.add", "hostId" to "host-desk", "ref" to "windows:hwp"); w.run(300); assertNull(w.screen.deck.unregistered); assertEquals("한글", w.screen.deck.app!!.name.ko); assertEquals("edit", w.screen.deck.modeId); redo()
        w.ui("edit.begin"); assertEquals(listOf("Ctrl", "Shift", "Z"), w.screen.edit.actions.first { it.id == "common.redo" }.legend.keys); w.ui("edit.discard")
        w.desk.change { open(app("notes")) }; w.run(300); assertEquals(listOf("Ctrl", "Y"), w.screen.slot("common.redo").legend.keys); w.bare(); assertFalse("hwp" in w.launch && w.launch.indexOf("hwp") < 3)
    }

    @Test fun `목록에서는 모르던 앱도 창의 종류로 알아보면 그 단축키를 쓴다`() {
        val w = ready(); w.desk.change { installed += Seen("windows:slack", "Slack", null, false); open(SimPc.Window("windows:slack", "Slack", "chromium")) }; w.run(300)
        fun copy() { assertEquals(listOf("Ctrl", "Insert"), w.screen.slot("common.copy").legend.keys); w.sent(w.tap("common.copy")); assertEquals("Ctrl+Insert", w.desk.sim.executed.last().chord) }
        assertEquals("windows:slack", w.screen.deck.unregistered?.appRef); assertEquals("edit", w.screen.deck.modeId); copy()
        w.ui("app.add", "hostId" to "host-desk", "ref" to "windows:slack"); w.run(300); assertNull(w.screen.deck.unregistered); copy()
        w.desk.change { text = true }; w.run(200); w.sent(w.tap("common.paste")); assertEquals("Shift+Insert", w.desk.sim.executed.last().chord, "글자를 쓰는 중에도 붙여넣는다")
    }

    @Test fun `앱에 같은 이름의 동작이 있으면 공통 동작은 고르는 목록에 다시 나오지 않는다`() {
        val w = ready(); w.ui("edit.begin"); val ids = w.screen.edit.actions.map { it.id }
        assertTrue("blender.undo" in ids && "common.copy" in ids); assertFalse("common.undo" in ids || "common.save" in ids)
    }

    @Test fun `고정한 앱이 있어도 기본 덱을 펼치고 돌아온다`() {
        val w = ready(); w.ui("pin", "on" to true); w.desk.change { open(app("chrome")) }; w.run(300)
        assertEquals("Blender", w.screen.deck.app!!.name.ko); assertTrue(w.screen.deck.pinned)
        w.home(true); assertEquals("Blender", w.screen.deck.home?.back, "돌아갈 곳은 고정한 앱이다"); assertFalse(w.screen.deck.pinned)
        w.ui("pin", "on" to true); w.run(50); w.home(false)
        assertEquals("Blender", w.screen.deck.app!!.name.ko); assertTrue(w.screen.deck.pinned); assertEquals("Chrome", w.screen.deck.away?.name)
    }

    @Test fun `파일 관리자는 등록하지 않아도 제 배열을 쓴다`() {
        val w = ready()
        for ((pc, name) in listOf(w.desk to "explorer", w.mac to "finder")) {
            if (w.target !== pc) { w.switch(pc); assertNotNull(w.wait(5000) { w.screen.route.target == pc.sim.id }) }
            pc.change { open(app(name)) }; w.run(400)
            assertEquals("blue", w.screen.deck.app!!.palette); assertNull(w.screen.deck.home); assertNull(w.screen.deck.unregistered); w.sent(w.tap("files.back"))
            w.ui("app.exclude", "hostId" to pc.sim.id, "ref" to "${pc.sim.os}:$name"); w.run(300); assertEquals("edit", w.screen.deck.modeId, "빼면 기본 덱을 쓴다")
            w.ui("app.purge", "hostId" to pc.sim.id, "ref" to "${pc.sim.os}:$name"); w.run(300); assertTrue(w.screen.deck.slots.any { it.actionId == "files.back" }, "처음으로 되돌리면 다시 제 배열이다")
        }
    }

    @Test fun `한 운영체제에만 있는 동작은 다른 컴퓨터에서 쓸 수 없다고 보인다`() {
        for (id in Packs.all.values.flatMap { p -> p.actions.filterValues { it.os != null }.map { "${p.id}.${it.key}" } }) {
            val only = Packs.action(id)!!.os!!
            for (os in Os.entries) assertEquals(if (os.id == only) "host" else "none", Keymap(os).item(id, null, false)!!.via, "$id ${os.id}")
        }
    }

    @Test fun `글자를 입력하는 동안 문자 키만 잠긴다`() {
        val w = ready()
        w.desk.change { front!!.link = "none"; front!!.mode = null; text = true }; w.run(300)
        assertEquals("text_input", w.screen.slot("blender.move").reason?.code); assertEquals("ready", w.screen.slot("blender.undo").state)
        w.refused(w.tap("blender.move"), "text_input")
        w.sent(w.tap("blender.undo"))
        w.desk.change { text = false; ime = true }; w.run(300)
        assertEquals("ime_active", w.screen.slot("blender.move").reason?.code)
        w.desk.change { ime = false; lock = "elevated_window" }; w.run(300)
        assertEquals("elevated_window", w.screen.slot("blender.undo").reason?.code)
    }

    @Test fun `태블릿이 모르는 사이 글자 입력이 시작돼도 문자가 들어가지 않는다`() {
        val w = ready()
        w.desk.change { front!!.link = "none"; front!!.mode = null }; w.run(300)
        w.desk.sim.text = true
        w.refused(w.tap("blender.move"), "text_input"); assertTrue(w.actions().isEmpty())
        w.desk.change { text = false }; w.run(300); w.desk.sim.held = listOf("Shift")
        w.refused(w.tap("blender.move"), "modifiers_held")
    }

    @Test fun `연동이 알려 준 모드를 따라가고 끊기면 모드를 타는 키를 잠근다`() {
        val w = ready()
        assertEquals("object", w.screen.deck.modeId); assertEquals("linked", w.screen.deck.app!!.link)
        w.ui("page", "page" to 1); w.desk.change { front!!.mode = "SCULPT" }; w.run(300); assertEquals("sculpt" to 0, w.screen.deck.modeId to w.screen.deck.page, "모드가 바뀌면 첫 쪽부터 본다")
        w.desk.change { front!!.mode = "OBJECT" }; w.run(300); w.sent(w.tap("blender.editMode")); w.run(300)
        assertEquals("mesh", w.screen.deck.modeId); assertEquals("ready", w.screen.slot("blender.extrude").state)
        val old = w.screen.slot("blender.extrude")
        w.desk.sim.front!!.mode = "OBJECT"                        // 컴퓨터에서 Tab을 눌렀다. 알림이 가기 전이다.
        w.ui("press", "ref" to 901, "cell" to old.cell, "token" to old.token, "gesture" to "tap"); w.refused(901, "mode_changed")
        w.desk.change { front!!.link = "lost"; front!!.mode = null }; w.run(400)
        assertEquals("lost", w.screen.deck.app!!.link)
        assertEquals("link_lost", w.screen.deck.slots.first { it.actionId?.let(Packs::action)?.modes != null }.reason?.code)
        w.ui("mode", "id" to "mesh"); assertEquals("mesh", w.screen.deck.modeId, "연동이 없으면 손으로 넘긴다"); assertEquals("asked", w.screen.deck.cause)
    }

    @Test fun `연동 중에는 모드 탭이 표시일 뿐이다`() {
        val w = ready()
        w.ui("mode", "id" to "mesh"); w.run(50); assertEquals("object", w.screen.deck.modeId)
    }

    @Test fun `잠금과 절전과 멈춤의 이유를 보여 준다`() {
        val w = ready()
        w.desk.change { screenState = "locked" }; w.run(300)
        assertNull(w.screen.route.target); assertEquals("host_locked", w.screen.route.reason?.code); assertEquals("Windows", w.screen.route.reason?.params?.get("host"))
        w.desk.change { screenState = "ready" }; assertNotNull(w.wait(2000) { w.screen.route.target == "host-desk" })
        w.desk.run { w.desk.host!!.pause(true) }; w.run(300); assertEquals("host_paused", w.screen.route.reason?.code); assertNull(w.screen.route.target)
        w.desk.run { w.desk.host!!.pause(false) }; assertNotNull(w.wait(2000) { w.screen.route.target == "host-desk" })
    }

    // ── 누르는 방법 ──

    @Test fun `길게 눌러 반복할 때 앞의 답을 받기 전에는 쌓지 않는다`() {
        val w = ready()
        w.desk.change { open(app("chrome")) }; w.run(300); w.ui("page", "page" to 1); w.run(50)
        val slot = w.screen.deck.slots.first { it.hold?.kind == "repeat" && it.state == "ready" }
        w.delay = 60L..70L
        val refs = (1..20).map { w.press(slot.cell, "repeat").also { w.run(40) } }
        w.run(500)
        val sent = refs.count { w.screen.results.getValue(it).result == "sent" }
        assertEquals(sent, w.desk.sim.executed.size); assertTrue(sent in 5..10, "$sent")
        assertTrue(refs.filter { w.screen.results.getValue(it).result == "cancelled" }.all { w.screen.results.getValue(it).reason == null })
        val at = w.desk.sim.executed.last().at; assertTrue(at - w.now < 0)
        assertEquals(1, w.screen.log.count { it.label == slot.label }, "반복은 한 줄로 남는다")
    }

    @Test fun `앱을 열고 두 번 누르기와 길게 누르기는 정한 동작만 한다`() {
        val w = ready()
        w.ui("edit.begin")
        w.ui("edit.gesture", "cell" to w.screen.slot("blender.move").cell, "hold" to "none", "double" to "blender.rotate")
        w.ui("edit.commit"); w.run(100)
        val slot = w.screen.slot("blender.move"); assertNotNull(slot.double)
        w.sent(w.tap("blender.move", "double")); assertEquals("blender.rotate", w.desk.sim.executed.single().action)
        w.refused(w.tap("blender.rotate", "double"), "unknown"); w.refused(w.tap("blender.move", "hold"), "unknown")
        assertEquals(1, w.desk.sim.executed.size)
    }

    // ── 소리 ──

    @Test fun `음량은 마지막 값에서 멈춘다`() {
        val w = ready(); w.delay = 30L..35L
        val token = w.screen.audio.token
        for (v in 41..80) { w.ui("volume", "token" to token, "value" to v, "final" to (v == 80)); w.run(8) }
        w.run(600)
        assertEquals(80, w.desk.sim.volume); assertEquals(80, w.screen.audio.output.volume)
        assertTrue(w.desk.sim.executed.size in 3..12, "${w.desk.sim.executed.size}번 보냈다")
        assertEquals(1, w.screen.log.count { it.label.ko.startsWith("음량") }, "마지막 값만 기록한다")
    }

    @Test fun `출력 장치가 바뀌면 옛 손잡이로 새 장치를 움직이지 않는다`() {
        val w = ready()
        val token = w.screen.audio.token
        w.switch(w.mac); assertNotNull(w.wait(4000) { w.screen.audio.hostId == "host-mac0" })
        w.ui("volume", "token" to token, "value" to 100, "final" to true); w.ui("mute", "token" to token, "on" to true); w.run(300)
        assertEquals(40, w.mac.sim.volume); assertEquals(40, w.desk.sim.volume); assertFalse(w.mac.sim.muted)
        assertEquals("endpoint_changed", w.screen.log.first().reason?.code)
        assertEquals("speaker", w.screen.audio.output.kind); assertFalse(w.screen.audio.output.shared)
    }

    @Test fun `지금 쓰는 출력이 없어도 다른 출력을 고른다`() {
        val w = ready(); w.desk.change { switchable = true; silent = true }; w.run(100)
        val a = w.screen.audio; assertEquals("absent", a.output.state); assertTrue(a.output.switchable)
        w.ui("output", "token" to a.token, "ref" to "x"); w.run(200); assertEquals("endpoint_changed", w.screen.log.first().reason?.code); assertEquals(0, w.desk.sim.executed.size)
        w.ui("output", "token" to a.token, "ref" to a.output.choices.first { it.name == "Built-in" }.ref); w.run(200); assertEquals("ready", w.screen.audio.output.state); assertEquals(1, w.desk.sim.executed.size)
        // 그 사이 달라졌으면 앞에서 본 목록으로 고르지 않는다.
        w.ui("output", "token" to a.token, "ref" to "i"); w.run(200); assertEquals("endpoint_changed", w.screen.log.first().reason?.code); assertEquals(1, w.desk.sim.executed.size)
    }

    @Test fun `마이크는 제어 중인 컴퓨터의 것만 바꾼다`() {
        val w = ready()
        assertEquals(listOf("host-desk", "host-mac0"), w.screen.audio.mics.map { it.hostId })
        w.ui("mic", "token" to w.screen.audio.mics[1].token, "live" to false); w.run(200); assertTrue(w.mac.sim.micLive)
        w.ui("mic", "token" to w.screen.audio.mics[0].token, "live" to false); w.run(200); assertFalse(w.desk.sim.micLive)
        assertEquals(false, w.screen.audio.mics[0].live)
    }

    // ── 고정 ──

    @Test fun `고정하면 배열이 남고 다른 앱이 앞에 있는 동안 잠긴다`() {
        val w = ready()
        w.ui("pin", "on" to true); w.desk.change { open(app("chrome")) }; w.run(300)
        val d = w.screen.deck
        assertEquals("Blender", d.app!!.name.ko); assertEquals("Chrome", d.away!!.name); assertTrue(d.away!!.canReturn); assertTrue(d.pinned)
        assertEquals("away", w.screen.slot("blender.move").reason?.code); w.refused(w.tap("blender.move"), "away")
        // 앞의 앱과 상관없는 키는 그동안에도 듣는다.
        w.ui("pin", "on" to false); w.desk.change { open(app("blender")) }; w.run(300); w.ui("edit.begin"); w.ui("edit.assign", "cell" to 12, "actionId" to "common.next"); w.ui("edit.commit"); w.run(300)
        w.ui("pin", "on" to true); w.desk.change { open(app("chrome")) }; w.run(300); assertEquals("ready", w.screen.slot("common.next").state); assertEquals("away", w.screen.slot("blender.move").reason?.code)
        w.sent(w.tap("common.next")); assertEquals("common.next", w.desk.sim.executed.single().action); w.desk.sim.executed.clear()
        w.ui("pin.return"); assertNotNull(w.wait(1000) { w.screen.deck.away == null }); assertEquals("host.open", w.desk.sim.executed.single().action)
        w.switch(w.mac); assertNotNull(w.wait(4000) { w.screen.route.target == "host-mac0" }); w.run(200)
        assertFalse(w.screen.deck.pinned, "컴퓨터를 옮기면 고정이 풀린다")
        w.switch(w.desk); assertNotNull(w.wait(4000) { w.screen.route.target == "host-desk" }); w.run(200); assertFalse(w.screen.deck.pinned)
    }

    @Test fun `고정한 앱을 끄거나 차단하면 고정이 풀린다`() {
        val w = ready()
        w.ui("pin", "on" to true); w.desk.change { val c = app("chrome"); windows.removeAll { it.ref == "windows:blender" }; open(c) }; w.run(400)
        assertFalse(w.screen.deck.pinned); assertEquals("Chrome", w.screen.deck.app!!.name.ko)
        w.ui("pin", "on" to true); w.ui("app.block", "hostId" to "host-desk", "ref" to "windows:chrome"); w.run(400)
        assertFalse(w.screen.deck.pinned); assertTrue(w.screen.deck.blocked); assertTrue(w.screen.deck.slots.none { it.state == "ready" && it.legend.kind == "keys" })
    }

    // ── 편집 ──

    @Test fun `편집은 저장할 때까지 아무 데도 닿지 않고 저장하면 껐다 켜도 남는다`() {
        val w = ready()
        val move = w.screen.slot("blender.move").cell; val rotate = w.screen.slot("blender.rotate").cell
        w.ui("edit.begin"); assertTrue(w.screen.edit.active); assertEquals("host-desk", w.screen.deck.hostId)
        w.refused(w.press(move), "settling")
        w.ui("edit.swap", "a" to move, "b" to rotate); assertEquals(rotate, w.screen.slot("blender.move").cell); assertTrue(w.screen.edit.canUndo)
        w.ui("edit.undo"); assertEquals(move, w.screen.slot("blender.move").cell); w.ui("edit.redo"); assertEquals(rotate, w.screen.slot("blender.move").cell)
        w.ui("edit.assign", "cell" to 12, "actionId" to "common.copy"); w.ui("edit.style", "cell" to 12, "label" to "베끼기", "icon" to null)
        w.ui("edit.assign", "cell" to 11, "actionId" to "no.such"); assertNotEquals("no.such", w.screen.deck.slots[10].actionId)
        w.ui("edit.discard"); assertEquals(move, w.screen.slot("blender.move").cell); assertFalse(w.screen.edit.active)

        w.ui("edit.begin"); w.ui("edit.swap", "a" to move, "b" to rotate); w.ui("edit.assign", "cell" to 12, "actionId" to "common.copy"); w.ui("edit.style", "cell" to 12, "label" to "베끼기", "icon" to null); w.ui("edit.commit")
        assertEquals("키 배치를 저장했습니다", w.screen.notice!!.text.ko); w.run(50)
        w.relaunch(); assertNotNull(w.wait(4000) { w.screen.deck.hostId == "host-desk" }); w.run(300)
        assertEquals(rotate, w.screen.slot("blender.move").cell); assertEquals("베끼기", w.screen.deck.slots[11].label.ko)
        w.sent(w.press(12)); assertEquals("Ctrl+C", w.desk.sim.executed.last().chord)
        assertEquals(3, w.screen.library.apps.first { it.ref == "windows:blender" }.customKeys)
    }

    @Test fun `저장한 배열은 되돌릴 수 있고 지난 판을 다시 부를 수 있다`() {
        val w = ready()
        val move = w.screen.slot("blender.move").cell
        w.ui("edit.begin"); w.ui("edit.assign", "cell" to move, "actionId" to null); w.ui("edit.commit")
        assertEquals("empty", w.screen.deck.slots[move - 1].state)
        w.ui("notice.action", "id" to w.screen.notice!!.id); assertEquals("blender.move", w.screen.deck.slots[move - 1].actionId)
        w.ui("edit.begin"); val versions = w.screen.edit.versions; assertEquals(3, versions.size); assertTrue(versions[0].current)
        w.ui("edit.restore", "version" to versions[1].id); assertEquals("empty", w.screen.deck.slots[move - 1].state)
        w.ui("edit.reset"); assertEquals("blender.move", w.screen.deck.slots[move - 1].actionId); w.ui("edit.commit"); assertFalse(w.screen.edit.active)
    }

    @Test fun `편집하는 동안 컴퓨터가 떠나도 초안은 그대로다`() {
        val w = ready()
        w.ui("edit.begin"); w.ui("edit.assign", "cell" to 1, "actionId" to "common.copy")
        w.switch(w.mac); w.run(300)
        assertEquals("host-desk", w.screen.route.target, "편집 중 선택은 바뀌지 않는다")
        assertTrue(w.screen.edit.active); assertEquals("host-desk", w.screen.deck.hostId); assertEquals("common.copy", w.screen.deck.slots[0].actionId)
        w.desk.stop(); w.run(500); assertEquals("common.copy", w.screen.deck.slots[0].actionId)
        w.ui("edit.commit"); w.run(100); w.switch(w.mac)
        assertNotNull(w.wait(4000) { w.screen.deck.hostId == "host-mac0" })
        assertNotEquals("common.copy", w.screen.deck.slots[0].actionId, "다른 컴퓨터의 배열은 바뀌지 않는다")
        w.desk.start(); assertNotNull(w.wait(6000) { w.screen.hosts.any { it.id == "host-desk" && it.link == "up" } })
        w.switch(w.desk); assertNotNull(w.wait(6000) { w.screen.route.target == "host-desk" }); w.run(300); assertEquals("common.copy", w.screen.deck.slots[0].actionId)
    }

    @Test fun `단축키는 컴퓨터의 키보드로 기록한다`() {
        val w = ready()
        w.ui("edit.begin"); w.ui("edit.record", "cell" to 5, "label" to "합치기")
        assertNotNull(w.wait(1000) { w.desk.sim.asked is Ask.Record }); assertEquals(Ask.Record("Blender", "합치기"), w.desk.sim.asked)
        assertNotNull(w.wait(200) { w.screen.edit.recording!!.state == "waiting" })
        w.ui("page", "page" to 1)                                   // 기다리는 동안 다른 쪽을 봐도 처음 고른 칸에 들어간다.
        assertEquals("rec_os_combo", w.desk.host!!.recorded("Alt+F4")); assertEquals("rec_modifier_only", w.desk.host!!.recorded("Ctrl"))
        assertNull(w.desk.host!!.recorded("Ctrl+J")); assertNull(w.desk.sim.asked); w.run(200)
        w.ui("page", "page" to 0)
        val slot = w.screen.deck.slots[4]; assertEquals("합치기", slot.label.ko); assertEquals(listOf("Ctrl", "J"), slot.legend.keys); assertEquals("done", w.screen.edit.recording!!.state)
        w.ui("edit.commit"); w.run(100); w.sent(w.press(5)); assertEquals("Ctrl+J", w.desk.sim.executed.last().chord)
        // 다른 앱의 단축키 목록에는 나타나지 않는다.
        w.desk.change { open(app("chrome")) }; w.run(300); w.ui("edit.begin"); assertTrue(w.screen.edit.actions.none { it.id.startsWith("user.") }); w.ui("edit.discard")
    }

    @Test fun `기록을 취소하거나 시간이 지나거나 끊기면 이유가 남는다`() {
        val w = ready(); w.ui("edit.begin")
        w.ui("edit.record", "cell" to 5, "label" to "가"); w.run(100); w.desk.host!!.recordDenied(); w.run(100)
        assertEquals("denied", w.screen.edit.recording!!.state); assertEquals("rec_denied", w.screen.edit.recording!!.reason?.code)
        w.ui("edit.record", "cell" to 5, "label" to "나"); w.run(21_000); assertEquals("rec_timeout", w.screen.edit.recording!!.reason?.code); assertNull(w.desk.sim.asked)
        w.ui("edit.record", "cell" to 5, "label" to "다"); w.run(100); w.ui("edit.record.cancel"); w.run(100); assertNull(w.screen.edit.recording); assertNull(w.desk.sim.asked)
        w.ui("edit.record", "cell" to 5, "label" to "라"); w.run(100); w.desk.links.toList().forEach { it.cut() }; w.run(100); assertEquals("target_unreachable", w.screen.edit.recording!!.reason?.code); assertNull(w.desk.sim.asked)
        assertEquals("rec_timeout", w.desk.host!!.recorded("Ctrl+J"))
    }

    // ── 보관함 ──

    @Test fun `앱을 빼고 되돌리고 지운다`() {
        val w = ready()
        w.ui("edit.begin"); w.ui("edit.assign", "cell" to 1, "actionId" to "common.copy"); w.ui("edit.commit")
        w.ui("app.exclude", "hostId" to "host-desk", "ref" to "windows:blender"); w.run(300)
        assertTrue(w.screen.deck.slots.filter { it.state != "empty" }.all { it.actionId!!.startsWith("common.") }); assertNull(w.screen.deck.unregistered)
        w.ui("notice.action", "id" to w.screen.notice!!.id); w.run(300); assertEquals("common.copy", w.screen.deck.slots[0].actionId, "배열은 보관돼 있다")
        w.ui("app.purge", "hostId" to "host-desk", "ref" to "windows:blender"); w.run(300)
        assertEquals("windows:blender", w.screen.deck.unregistered?.appRef); assertEquals("available", w.screen.library.apps.first { it.ref == "windows:blender" }.state)
        w.ui("app.add", "hostId" to "host-desk", "ref" to "windows:blender"); w.run(300); assertNotEquals("common.copy", w.screen.deck.slots[0].actionId, "지운 배열은 돌아오지 않는다")
    }

    @Test fun `그림은 보이는 앱부터 넷씩, 나머지는 그 뒤에 하나씩 받는다`() {
        val w = world(); val rest = (1..30).map { "windows:rest$it" }; val open = (1..6).map { "windows:open$it" }
        w.desk.sim.installed = rest.map { Seen(it, "가 $it", null, false) } + Seen("windows:plain", "그림 없는 앱", null, false, icon = false) + open.map { Seen(it, "켜 둔 $it", null, true) } + w.desk.sim.installed
        w.desk.sim.artwork = { ref -> java.util.Base64.getEncoder().encodeToString("그림 $ref".toByteArray()) }
        val asked = ArrayList<String>(); val flying = HashSet<String>(); var most = 0; var drawn = 0
        fun ref(text: String, t: String) = json.parseToJsonElement(text).jsonObject.takeIf { it.getValue("t").jsonPrimitive.content == t }?.getValue("ref")?.jsonPrimitive?.content
        w.said = { p, text -> if (p === w.desk) ref(text, "icon.get")?.let { asked += it; flying += it; most = maxOf(most, flying.size); if (it in rest) assertEquals(setOf(it), flying, "나머지는 하나씩") } }
        w.taken = { p, text -> if (p === w.desk) ref(text, "icon")?.let { flying -= it } }
        w.screen.changed = { if ("library" in it) drawn++ }
        w.ready(); w.run(2000); w.ui("library.host", "hostId" to "host-desk"); val apps = w.screen.library.apps
        assertEquals(4, most, "보이는 앱은 넷씩"); assertEquals(asked.size, asked.toSet().size, "한 번 받은 그림은 다시 받지 않는다")
        val first = asked.indexOfFirst { it in rest }; assertEquals(rest, asked.drop(first), "나머지는 맨 뒤에 적힌 차례로"); assertTrue(asked.take(first).containsAll(open + "windows:blender" + "windows:resolve"), "$asked")
        for (a in apps) if (a.ref == "windows:plain") assertNull(a.icon) else { val icon = assertNotNull(a.icon, a.name); assertTrue(icon.startsWith("icon/")); assertNotNull(w.engine.picture(icon)) }
        assertTrue(drawn < 12, "그림 ${asked.size}장에 보관함을 ${drawn}번 다시 그렸다"); assertNull(w.engine.picture("icon/../deck.json"))
        // 끊겼다 이어지면 못 받은 것만 이어서 받고, 새로 켠 앱의 그림은 남은 것보다 먼저 받는다.
        asked.clear(); val late = (1..20).map { "windows:late$it" }; w.desk.change { installed = installed + late.map { Seen(it, "나중 $it", null, false) } }
        checkNotNull(w.wait(2000) { asked.size == 3 }); flying.clear(); w.desk.links.toList().forEach { it.cut() }; val before = asked.toList()
        w.desk.change { installed = installed + Seen("windows:now", "막 켠 앱", null, true) }; w.run(6000)
        val again = asked.drop(before.size); assertEquals("windows:now", again.first()); assertTrue(again.drop(1).all { it in late }); assertEquals((late + "windows:now").toSet(), asked.toSet()); assertTrue(asked.size <= late.size + 2, "$asked")
    }

    @Test fun `지웠다 다시 설치한 앱은 새 그림을 받고 옛 그림은 놓는다`() {
        val w = world()
        val apps = (1..10).map { Seen("windows:replace$it", "앱 $it", null, false) }
        val original = w.desk.sim.installed
        var version = 1
        w.desk.sim.artwork = { ref -> java.util.Base64.getEncoder().encodeToString("$version-$ref".toByteArray()) }
        w.desk.sim.installed = original + apps
        w.ready(); w.ui("library.host", "hostId" to "host-desk"); w.run(2000)
        fun icons() = w.screen.library.apps.filter { it.ref.startsWith("windows:replace") }.map { assertNotNull(it.icon) }
        val before = icons()
        assertEquals(10, before.size)
        w.desk.change { installed = original }; w.run(1000)
        assertTrue(icons().isEmpty())
        assertTrue(before.count { w.engine.picture(it) != null } <= 6)
        version++
        w.desk.change { installed = original + apps }; w.run(2000)
        assertEquals(10, icons().size)
        assertTrue(icons().none { it in before })
    }

    @Test fun `앱이 아주 많은 컴퓨터가 그림 자리를 다 차지하지 않는다`() {
        val w = world(); w.desk.sim.artwork = { ref -> java.util.Base64.getEncoder().encodeToString("그림 $ref".toByteArray()) }; w.mac.sim.artwork = w.desk.sim.artwork
        w.desk.sim.installed = w.desk.sim.installed + (1..1100).map { Seen("windows:many$it", "앱 $it", null, false) }
        w.ready(); w.run(20_000); val held = w.pictures().size; assertTrue(held in 1000..1020, "$held")
        w.ui("library.host", "hostId" to "host-desk"); w.run(300); assertNull(w.screen.library.apps.last { "many" in it.ref }.icon)
        w.desk.change { installed = installed + Seen("windows:paint", "Paint", null, true) }; w.run(1000); assertNotNull(w.screen.library.apps.first { it.name == "Paint" }.icon, "켠 앱의 그림은 언제나 받는다")
    }

    @Test fun `색은 앱과 하는 일을 따르고 앱을 여는 키에는 그 앱의 그림이 뜬다`() {
        val w = ready(); w.run(1000)
        fun tone(id: String) = w.screen.deck.slots.first { it.actionId == id }.tone
        assertEquals("amber", w.screen.deck.app?.palette); assertEquals(listOf(1, 2, 3, 0, 2), listOf("move", "add", "frame", "undo", "join").map { tone("blender.$it") })
        w.ui("edit.begin"); assertEquals("amber", w.screen.deck.app?.palette)
        assertTrue(w.screen.edit.actions.filter { it.id.startsWith("common.") }.all { it.tone == 0 }); assertEquals(3, w.screen.edit.actions.first { it.id == "blender.top" }.tone)
        val picture = assertNotNull(w.screen.edit.actions.first { it.id == "open:windows:blender" }.picture)
        w.ui("edit.assign", "cell" to 1, "actionId" to "common.copy"); w.ui("edit.assign", "cell" to 2, "actionId" to "open:windows:blender"); w.ui("edit.assign", "cell" to 3, "actionId" to "open:windows:blender")
        w.ui("edit.style", "cell" to 3, "label" to null, "icon" to "star"); w.ui("edit.commit")
        assertEquals(0, tone("common.copy"), "앱의 배열에 섞인 공통 동작은 은색이다")
        assertEquals(listOf(0 to picture, 0 to null), w.screen.deck.slots.subList(1, 3).map { it.tone to it.picture }, "기호를 직접 고른 키에는 그 기호를 그린다")
        w.desk.change { open(app("notes")) }; w.run(300)
        fun own() = w.screen.deck.slots.mapNotNull { it.actionId }.associateWith { Packs.action(it)!!.tone ?: Packs.group(it)!!.tone }
        val tones = own(); assertTrue(tones.values.toSet().size >= 3)
        assertNull(w.screen.deck.app?.palette, "모르는 앱의 색은 화면이 그림에서 고른다"); assertEquals(tones, tones.mapValues { tone(it.key) }, "기본 덱에서는 하는 일마다 색이 있다")
        w.desk.change { screenState = "locked" }; w.run(1500); assertNull(w.screen.route.target); assertEquals(tones, own().mapValues { tone(it.key) }, "잠겨도 색은 그대로다. 불은 화면이 끈다")
    }

    @Test fun `바꾼 이름과 기호는 언제든 동작이 정한 것으로 돌아간다`() {
        val w = ready(); w.run(1000)
        fun style(vararg to: Pair<String, Any?>): Slot { w.ui("edit.begin"); w.ui("edit.style", "cell" to 12, *to); w.ui("edit.commit"); return w.screen.deck.slots[11] }
        fun look(s: Slot) = listOf(s.label.ko, s.icon, s.picture)
        w.ui("edit.begin"); w.ui("edit.assign", "cell" to 12, "actionId" to "open:windows:blender"); w.ui("edit.commit"); val plain = w.screen.deck.slots[11]; assertNotNull(plain.picture)
        assertEquals(listOf("작업실", "star", null), look(style("label" to "작업실", "icon" to "star"))); assertEquals(listOf("작업실", "star", null), look(style("icon" to "no-such-icon")), "모르는 기호는 듣지 않는다")
        // 이름과 기호는 따로 돌아간다. 앱의 그림도 함께 돌아온다.
        assertEquals(listOf("작업실", plain.icon, plain.picture), look(style("icon" to ""))); assertEquals(look(plain), look(style("label" to ""))); assertEquals(plain.label, w.screen.deck.slots[11].label)
        // 앱을 뜻하는 기호를 직접 고른 것은 앱의 그림과 다르다.
        assertEquals(listOf(plain.label.ko, "app", null), look(style("icon" to "app"))); assertEquals(look(plain), look(style("icon" to "")))
        // 기본 배열의 칸이 처음 모습으로 돌아오면 바꾼 칸으로 세지 않는다.
        fun custom() = w.screen.library.apps.first { it.ref == "windows:blender" }.customKeys
        val n = custom(); val cell = w.screen.slot("blender.move").cell; w.ui("edit.begin"); w.ui("edit.style", "cell" to cell, "icon" to "star"); w.ui("edit.commit"); assertEquals(n + 1, custom())
        w.ui("edit.begin"); w.ui("edit.style", "cell" to cell, "icon" to ""); w.ui("edit.commit"); assertEquals(n, custom())
        // 장면을 고르는 키에는 장면의 모습이 돌아온다.
        w.obs(); w.desk.change { open(app("obs64")) }; w.run(600); val scene = w.screen.deck.slots.first { it.view != null }
        fun at() = w.screen.deck.slots[scene.cell - 1]
        w.ui("edit.begin"); w.ui("edit.style", "cell" to scene.cell, "icon" to "star"); w.ui("edit.commit"); assertEquals("star" to null, at().icon to at().view)
        w.ui("edit.begin"); w.ui("edit.style", "cell" to scene.cell, "icon" to ""); w.ui("edit.commit"); assertEquals(scene.icon, at().icon); assertNotNull(at().view)
        // 그 키가 본래 쓰는 기호라도 직접 고르면 고른 것이다. 화면이 되돌릴 수 있게, 고치는 동안에는 직접 정한 것을 따로 알린다.
        w.ui("edit.begin"); assertNull(at().own); w.ui("edit.style", "cell" to scene.cell, "icon" to scene.icon); assertEquals(Slot.Own(icon = scene.icon), at().own); assertNull(at().view)
        w.ui("edit.style", "cell" to scene.cell, "label" to "무대"); assertEquals(Slot.Own(Text("무대"), scene.icon), at().own)
        w.ui("edit.style", "cell" to scene.cell, "icon" to ""); assertEquals(Slot.Own(Text("무대")), at().own); assertNotNull(at().view)
        w.ui("edit.commit"); assertEquals("무대", at().label.ko); assertNull(at().own, "고치지 않을 때는 보내지 않는다")
    }

    @Test fun `앱 목록을 아직 받지 못했으면 없는 앱이라고 하지 않는다`() {
        val w = ready(); w.ui("edit.begin"); w.ui("edit.assign", "cell" to 12, "actionId" to "open:windows:chrome"); w.ui("edit.commit"); w.run(100); assertNull(w.screen.deck.slots[11].reason)
        // 다시 켠 태블릿에 목록만 늦게 온다.
        w.bend = { text, up -> if (!up && "\"t\":\"apps\"" in text) """{"t":"later"}""" else text }; w.relaunch(); assertNotNull(w.wait(4000) { w.screen.deck.slots[11].actionId == "open:windows:chrome" }); w.run(500)
        assertEquals("observing", w.screen.deck.slots[11].reason?.code); w.bend = null; w.desk.links.toList().forEach { it.cut() }; assertNotNull(w.wait(5000) { w.screen.deck.slots[11].state == "ready" })
    }

    // ── 떨어져서 조종하는 앱(OBS) ──

    /** OBS를 깔고 연동을 켠 뒤 그 앱을 쓰기로 한다. 앞에 부르지는 않는다. */
    private fun World.obs(vararg scenes: String = arrayOf("대기 화면", "게임", "카메라"), pc: World.Pc = desk): SimPc {
        pc.change { obs(*scenes) }; run(300); ui("app.add", "hostId" to pc.sim.id, "ref" to OBS); run(400)
        return pc.sim
    }
    private fun ref(scene: String) = "scene-" + scene.hashCode().toUInt()
    private fun scene(name: String) = "obs.scene:" + ref(name)
    /** 컴퓨터로 간 동작과 그때 적힌 값 */
    private fun World.wires(): ArrayList<Pair<String, Args?>> = ArrayList<Pair<String, Args?>>().also { list ->
        said = { _, text -> if ("\"t\":\"action\"" in text) (json.parseToJsonElement(text).jsonObject).let { a -> list += a.getValue("action").jsonPrimitive.content to a["args"]?.takeIf { it !is JsonNull }?.let { json.decodeFromJsonElement(Args.serializer(), it) } } }
    }
    private fun World.names() = screen.deck.slots.map { it.actionId?.substringAfter("obs.")?.substringBefore(':') }

    @Test fun `OBS 덱은 장면과 지금 상태를 보여 주고 바라는 상태를 적어 보낸다`() {
        val w = ready(); val sim = w.obs(); val wires = w.wires()
        w.desk.change { open(app("obs64")) }; w.run(400)
        val d = w.screen.deck; assertEquals("OBS Studio", d.app!!.name.ko); assertEquals("linked", d.app!!.link); assertEquals("live", d.modeId); assertEquals(listOf("live" to true, "setup" to true), d.modes.map { it.id to it.open })
        assertEquals(listOf("scene", "scene", "scene", "stream", "replay", "muteMic", "pause", "record", "chapter", "muteSound", "hideCamera", "replaySave"), w.names(), "장면이 셋이면 남은 자리에 다른 동작이 온다"); assertEquals(2, d.pages)
        assertEquals(listOf("대기 화면", "게임", "카메라"), d.slots.take(3).map { it.label.ko }); assertEquals(listOf("on", null, null), d.slots.take(3).map { it.lit }); assertTrue(d.slots.all { it.legend == Legend.LINKED })
        assertEquals("not_recording", w.screen.slot("obs.pause").reason?.code); assertEquals("locked", w.screen.slot("obs.pause").state)

        w.sent(w.tap(scene("게임"))); w.run(200); assertEquals("obs.scene" to Args(ref("게임"), on = true), wires.last()); assertEquals(listOf(null, "on", null), w.screen.deck.slots.take(3).map { it.lit })
        w.sent(w.tap(scene("게임"))); assertEquals(true, wires.last().second?.on, "나가고 있는 장면을 다시 눌러도 그 장면을 내보내라고 한다")
        fun record() = w.screen.slot("obs.record")
        assertEquals(listOf("녹화 시작", "record", "tap", null), record().let { listOf(it.label.ko, it.icon, it.gesture, it.lit) })
        val old = record(); w.sent(w.tap("obs.record")); w.run(200); assertEquals("obs.record" to Args(on = true), wires.last())
        assertEquals(listOf("녹화 중지", "stop", "hold", "on"), record().let { listOf(it.label.ko, it.icon, it.gesture, it.lit) }); assertEquals("ready", w.screen.slot("obs.pause").state)
        // 켜는 줄 알고 누른 것이 끄는 일이 되지 않는다. 끝낼 때는 길게 눌러야 한다.
        w.ui("press", "ref" to 900, "cell" to old.cell, "token" to old.token, "gesture" to "tap"); w.refused(900, "settling"); w.refused(w.tap("obs.record"), "unknown"); assertEquals(true, sim.live.items["record"]?.on)
        w.sent(w.tap("obs.pause")); w.run(200); assertEquals("녹화 재개", w.screen.slot("obs.pause").label.ko); assertEquals("record_paused", w.screen.slot("obs.chapter").reason?.code); w.sent(w.tap("obs.pause")); assertEquals("obs.pause" to Args(on = false), wires.last()); w.run(200)
        w.sent(w.tap("obs.record", "hold")); w.run(200); assertEquals("obs.record" to Args(on = false), wires.last()); assertEquals("녹화 시작", record().label.ko)
        w.sent(w.tap("obs.stream", "hold")); w.run(200); assertEquals("방송 중지", w.screen.slot("obs.stream").label.ko); assertEquals("hold", w.screen.slot("obs.stream").gesture)
        w.run(200); assertEquals(setOf("OBS Studio"), w.screen.log.filter { it.result == "done" }.map { it.app }.toSet()); assertTrue(w.screen.log.map { it.label.ko }.containsAll(listOf("게임", "녹화 시작", "녹화 중지", "녹화 일시 정지", "녹화 재개", "방송 시작")), "${w.screen.log.map { it.label.ko }}")
        assertEquals("OBS Studio", w.screen.log.first { it.result == "cancelled" }.app)
    }

    @Test fun `스튜디오 모드에서는 장면이 먼저 다음 자리에 오르고 한 번 더 누르면 나간다`() {
        val w = ready(); val sim = w.obs(); val wires = w.wires(); w.desk.change { open(app("obs64")) }; w.run(400)
        fun lit() = w.screen.deck.slots.take(3).map { it.lit }
        w.ui("page", "page" to 1); assertEquals(1, w.screen.deck.page); assertEquals("studio_off", w.screen.slot("obs.transition").reason?.code); w.sent(w.tap("obs.studio")); w.run(200); assertEquals("스튜디오 모드 끄기", w.screen.slot("obs.studio").label.ko); assertEquals("ready", w.screen.slot("obs.transition").state)
        w.ui("page", "page" to 0); assertEquals(listOf("on", null, null), lit(), "나가는 장면과 다음 장면이 같으면 나가는 것으로 보인다")
        w.sent(w.tap(scene("카메라"))); w.run(200); assertEquals(Args(ref("카메라"), on = false), wires.last().second); assertEquals(listOf("on", null, "next"), lit()); assertEquals(ref("대기 화면"), sim.live.now)
        w.sent(w.tap(scene("카메라"))); w.run(200); assertEquals(Args(ref("카메라"), on = true), wires.last().second); assertEquals(listOf("next", null, "on"), lit())
        w.ui("page", "page" to 1); w.sent(w.tap("obs.transition")); w.run(200); assertEquals("obs.transition" to null, wires.last()); assertEquals(ref("대기 화면"), sim.live.now)
        // 다음 자리에 올리려던 참에 스튜디오 모드가 꺼지면 내보내지 않는다.
        w.ui("page", "page" to 0); val game = w.screen.slot(scene("게임")); sim.live = sim.live.copy(next = null); w.desk.host!!.live(sim.live)
        w.ui("press", "ref" to 900, "cell" to game.cell, "token" to game.token, "gesture" to "tap"); w.refused(900, "mode_changed"); assertEquals(ref("대기 화면"), sim.live.now)
    }

    @Test fun `OBS 덱은 OBS가 뒤에 있어도 그대로 쓴다`() {
        val w = ready(); val sim = w.obs(); w.desk.change { open(app("obs64")) }; w.run(400); w.ui("pin", "on" to true)
        val before = w.screen.slot(scene("게임"))
        w.desk.change { open(app("chrome")); text = true; ime = true; held = listOf("Shift"); lock = "elevated_window" }; w.run(400)
        val d = w.screen.deck; assertEquals("OBS Studio", d.app!!.name.ko); assertTrue(d.pinned); assertNull(d.away); assertEquals(emptyList(), d.modes, "앱이 앞에 있어야 하는 모드로는 넘길 수 없다"); assertEquals("live", d.modeId)
        assertEquals(before.token, w.screen.slot(scene("게임")).token, "앞에 있는 창이 바뀌어도 같은 키다"); w.sent(w.tap(scene("게임"))); w.sent(w.tap("obs.record")); assertEquals(true, sim.live.items["record"]?.on); assertEquals("windows:chrome", sim.executed.last().app)
        // 창이 잇달아 바뀌는 동안에도 기다리지 않는다.
        w.run(300); for (name in listOf("chrome", "blender", "chrome", "blender")) { w.desk.change { open(app(name)) }; w.run(20) }; assertFalse(w.screen.deck.pending); w.sent(w.tap(scene("카메라")))
        w.ui("mode", "id" to "setup"); assertEquals("live", w.screen.deck.modeId)
        w.ui("pin", "on" to false); w.run(300); assertEquals("Blender", w.screen.deck.app!!.name.ko)
        w.desk.change { open(app("obs64")) }; w.run(400); w.ui("mode", "id" to "setup"); assertEquals("setup", w.screen.deck.modeId); w.ui("pin", "on" to true); w.desk.change { open(app("chrome")) }; w.run(400); assertEquals("live", w.screen.deck.modeId, "뒤로 가면 쓸 수 있는 모드가 펼쳐진다")
        w.desk.change { lock = null; text = false; ime = false; held = emptyList(); open(app("obs64")) }; w.run(400); w.ui("mode", "id" to "setup"); w.run(50); w.sent(w.tap("obs.fit")); assertEquals("Ctrl+F", sim.executed.last().chord)
    }

    @Test fun `앱을 여는 키를 길게 누르면 앱은 뒤에 두고 덱만 펼친다`() {
        val w = ready(); val sim = w.desk.sim; w.bare(); w.desk.change { obs() }; w.run(500)
        val key = w.screen.slot("open:$OBS"); assertEquals("deck:$OBS" to "덱만 보기", key.hold?.action to key.hold?.label?.ko); val ahead = sim.front; var cause: String? = null
        w.screen.changed = { if (cause == null && w.screen.deck.app?.ref == OBS) cause = w.screen.deck.cause }; w.refused(w.press(key.cell, "hold"), null); w.run(400); assertEquals("asked", cause)
        assertEquals("OBS Studio", w.screen.deck.app!!.name.ko); assertEquals("live", w.screen.deck.modeId); assertTrue(w.screen.deck.pinned); assertNull(w.screen.deck.away); assertSame(ahead, sim.front); assertTrue(w.actions().isEmpty())
        assertEquals("active", w.desk.host!!.saved.apps[OBS], "처음 고른 앱은 쓰기로 한다"); w.sent(w.tap(scene("게임"))); assertEquals(listOf("obs.scene"), w.actions())
        w.ui("pin", "on" to false); w.run(200); assertNotNull(w.screen.deck.home); w.sent(w.tap("open:$OBS")); w.run(400); assertEquals(OBS, sim.front?.ref); assertEquals("host.open", w.actions().last())
        // 뒤에서 조종할 수 없으면 덱만 펼칠 것도 없다.
        w.desk.change { front = null; windows.removeAll { it.ref == OBS }; obs(running = false) }; w.run(400); assertNull(w.screen.slot("open:$OBS").hold)
        w.desk.change { obs(); live = live.copy(link = "none", code = "link_off", items = emptyMap(), list = emptyList(), now = null) }; w.run(400); assertNull(w.screen.slot("open:$OBS").hold)
    }

    @Test fun `OBS의 키는 다른 앱의 배열에도 놓을 수 있다`() {
        val w = ready(); val sim = w.obs(); w.desk.change { open(app("chrome")) }; w.run(400); w.ui("edit.begin")
        fun choice(id: String) = w.screen.edit.actions.firstOrNull { it.id == id }
        assertEquals("OBS Studio", choice("obs.record")?.group?.ko); assertEquals(0, choice("obs.record")?.tone); assertEquals("게임", choice(scene("게임"))?.label?.ko); assertNotNull(choice("deck:$OBS")); assertEquals("OBS Studio 덱", choice("deck:$OBS")?.label?.ko)
        assertNull(choice("obs.scene")); assertNull(choice("obs.fit"), "키로 하는 동작은 그 앱의 배열에만 놓는다")
        w.ui("edit.assign", "cell" to 1, "actionId" to scene("게임")); w.ui("edit.assign", "cell" to 2, "actionId" to "obs.record"); w.ui("edit.assign", "cell" to 3, "actionId" to "deck:$OBS"); w.ui("edit.assign", "cell" to 4, "actionId" to "open:$OBS"); assertEquals("deck:$OBS", w.screen.deck.slots[3].hold?.action); w.ui("edit.commit"); w.run(300)
        assertEquals("게임" to 0, w.screen.deck.slots[0].let { it.label.ko to it.tone }); val token = w.screen.deck.slots[1].token
        w.desk.change { text = true; ime = true; lock = "dialog_open"; held = listOf("Ctrl") }; w.run(300); assertEquals("dialog_open", w.screen.deck.slots.first { it.actionId?.startsWith("chrome.") == true }.reason?.code)
        assertEquals(token, w.screen.deck.slots[1].token); w.sent(w.press(1)); w.sent(w.press(2)); w.run(200); assertEquals(ref("게임"), sim.live.now); assertEquals("hold", w.screen.deck.slots[1].gesture); w.sent(w.press(2, "hold")); assertEquals(listOf("obs.scene", "obs.record", "obs.record"), w.actions())
        w.refused(w.press(3), null); w.run(300); assertEquals("OBS Studio", w.screen.deck.app!!.name.ko); assertNull(w.screen.deck.away)
        // 전용 배열을 꺼 두었으면 펼칠 것이 없다. 앱은 열 수 있다.
        w.ui("home", "on" to false); w.ui("pin", "on" to false); w.ui("app.exclude", "hostId" to "host-desk", "ref" to OBS); w.run(300); assertEquals(listOf("layout_off", null), w.screen.deck.slots.subList(2, 4).map { it.reason?.code }); w.refused(w.press(3), "layout_off"); w.ui("app.restore", "hostId" to "host-desk", "ref" to OBS); w.run(300); assertNull(w.screen.deck.slots[2].reason)
        // 껐다 켜도 남는다. OBS를 끄면 이름은 그대로 두고 까닭을 말한다.
        w.relaunch(); assertNotNull(w.wait(4000) { w.screen.deck.hostId == "host-desk" }); w.run(400); assertEquals("게임", w.screen.deck.slots[0].label.ko)
        w.desk.change { obs(running = false) }; w.run(400); assertEquals(listOf("app_closed", "app_closed", "app_closed", null), w.screen.deck.slots.take(4).map { it.reason?.code }); assertEquals("OBS Studio", w.screen.deck.slots[0].reason?.params?.get("app"))
        w.desk.change { live = live.copy(list = emptyList()) }; w.run(400); assertEquals("게임", w.screen.deck.slots[0].label.ko, "이름을 다시 들을 수 없어도 놓을 때의 이름이 있다")
    }

    @Test fun `OBS가 꺼지면 배열을 남긴 채 까닭과 함께 잠기고 다시 켜면 돌아온다`() {
        val w = ready(); val sim = w.obs(); w.desk.change { open(app("obs64")) }; w.run(400); w.ui("pin", "on" to true); w.desk.change { open(app("chrome")) }; w.run(400); val before = w.names()
        val held = sim.live; sim.live = held.copy(link = "lost", code = "observing", items = emptyMap(), now = null); w.desk.host!!.live(sim.live); w.run(300)
        assertEquals("lost", w.screen.deck.app!!.link); assertEquals("live", w.screen.deck.modeId); assertEquals(before, w.names()); assertEquals(setOf("observing"), w.screen.deck.slots.map { it.reason?.code }.toSet()); assertTrue(w.screen.deck.slots.none { it.lit != null }); w.refused(w.tap("obs.record"), "observing")
        sim.live = held.copy(link = "lost", code = null, items = emptyMap()); w.desk.host!!.live(sim.live); w.run(300); w.refused(w.tap("obs.record"), "link_lost")
        sim.live = held; w.desk.host!!.live(sim.live); w.run(300); w.sent(w.tap("obs.record"))
        // 누르는 사이에 꺼졌다. 태블릿은 아직 모른다.
        w.run(200); val s = w.screen.slot(scene("게임")); sim.live = sim.live.copy(link = "lost", code = "app_closed"); w.desk.host!!.live(sim.live); w.ui("press", "ref" to 900, "cell" to s.cell, "token" to s.token, "gesture" to "tap"); w.refused(900, "app_closed")
    }

    @Test fun `연동을 켜지 않았으면 구성부터 보이고 진행의 키는 켜라고 말한다`() {
        val w = ready(); w.obs(); w.desk.change { live = live.copy(link = "none", code = "link_off", items = emptyMap(), list = emptyList(), now = null); open(app("obs64")) }; w.run(400)
        assertEquals("setup", w.screen.deck.modeId); assertEquals("keys", w.screen.deck.app!!.link); w.sent(w.tap("obs.fit"))
        w.ui("mode", "id" to "live"); w.run(50); assertEquals(listOf("studio", "transition", "virtualCamera", "stream", "replay", "muteMic"), w.names().take(6)); assertEquals(1, w.screen.deck.pages, "장면이 없으면 둘째 쪽은 첫 쪽과 같다"); assertEquals(setOf("unsupported" to "link_off"), w.screen.deck.slots.map { it.state to it.reason?.code }.toSet()); w.refused(w.tap("obs.record"), "link_off")
        // 켜면 진행이 저절로 앞으로 나오지는 않지만 키가 열린다.
        w.desk.change { obs() }; w.run(400); assertEquals("ready", w.screen.slot("obs.record").state); assertEquals("linked", w.screen.deck.app!!.link)
        w.ui("edit.begin"); w.desk.change { live = live.copy(link = "none", code = "link_off", items = emptyMap(), list = emptyList(), now = null) }; w.run(300); assertEquals("link_off", w.screen.edit.actions.first { it.id == "obs.record" }.reason?.code)
        w.ui("edit.discard"); w.desk.change { open(app("chrome")) }; w.run(400); w.ui("edit.begin"); assertTrue(w.screen.edit.actions.none { it.id.startsWith("obs.") || it.id.startsWith("deck:") }, "켜지 않은 연동은 다른 배열의 목록에 없다")
    }

    @Test fun `OBS를 모르는 예전 프로그램에는 새 판이 필요하다고 한다`() {
        val w = ready(); w.obs(); w.desk.change { open(app("obs64")) }; w.run(400); w.ui("mode", "id" to "live"); assertEquals("ready", w.screen.slot("obs.record").state)
        w.bend = { text, up -> if (!up && "\"t\":\"live\"" in text) """{"t":"later"}""" else text }
        w.desk.links.toList().forEach { it.cut() }; assertNotNull(w.wait(5000) { w.screen.route.target == "host-desk" }); w.run(400)
        assertEquals("keys", w.screen.deck.app!!.link); w.ui("mode", "id" to "live"); w.run(50); assertEquals("update_host", w.screen.slot("obs.record").reason?.code); assertEquals("unsupported", w.screen.slot("obs.record").state); w.ui("mode", "id" to "setup"); w.run(50); w.sent(w.tap("obs.fit"))
    }

    @Test fun `사라진 장면의 칸은 이름을 지키고 없어졌다고 말한다`() {
        val w = ready(); val sim = w.obs(); w.desk.change { open(app("obs64")) }; w.run(400)
        w.ui("edit.begin"); w.ui("edit.swap", "a" to 2, "b" to 12); w.ui("edit.commit"); w.run(200); assertEquals("게임", w.screen.deck.slots[11].label.ko)
        fun list(vararg c: Pair<String, String>) = w.desk.change { live = live.copy(list = c.map { FromHost.Live.Choice(it.first, it.second) }) }.also { w.run(300) }
        list(ref("대기 화면") to "대기 화면", ref("게임") to "게임 2", ref("카메라") to "카메라"); assertEquals("게임 2", w.screen.deck.slots[11].label.ko, "이름을 바꾸면 따라 바뀐다")
        list(ref("대기 화면") to "대기 화면", ref("카메라") to "카메라"); assertEquals("게임" to "choice_gone", w.screen.deck.slots[11].let { it.label.ko to it.reason?.code }); w.refused(w.press(12), "choice_gone")
        // 누르는 사이에 지웠다.
        val s = w.screen.slot(scene("대기 화면")); sim.live = sim.live.copy(list = sim.live.list.drop(1)); w.desk.host!!.live(sim.live); w.ui("press", "ref" to 900, "cell" to s.cell, "token" to s.token, "gesture" to "tap"); w.refused(900, "choice_gone")
        // 이름이 비었거나 너무 길거나 값이 이상한 것은 다듬는다.
        w.ui("edit.begin"); w.ui("edit.reset"); w.ui("edit.commit"); list("aaa" to "  ", "bbb" to "가".repeat(80), "bbb" to "두 번째 b", "나쁜 값" to "x", "cc" to "너무 짧은 값", "ccc" to "\u0007셋"); assertEquals(listOf("장면", "가".repeat(48), "셋"), w.screen.deck.slots.filter { it.actionId?.startsWith("obs.scene:") == true }.map { it.label.ko })
        list(*(1..150).map { "sc$it" to "장면 $it" }.toTypedArray()); assertEquals(3, w.screen.deck.pages); w.ui("page", "page" to 2); assertEquals((7..18).map { "장면 $it" }, w.screen.deck.slots.map { it.label.ko }); w.ui("edit.begin"); assertEquals(100, w.screen.edit.actions.count { it.id.startsWith("obs.scene:") })
    }

    @Test fun `장면 그림은 보이는 것만 한 장씩 받고 물러난 그림은 지운다`() {
        val w = ready(); val sim = w.obs(); val asked = ArrayList<String>(); val at = ArrayList<Long>(); val late = ArrayList<() -> Unit>(); var number = 0
        sim.scenery = { "/9j/" + java.util.Base64.getEncoder().encodeToString("그림 ${++number}".toByteArray()) }
        w.said = { _, text -> if ("shot.get" in text) { asked += json.parseToJsonElement(text).jsonObject.getValue("ref").jsonPrimitive.content; at += w.now } }
        w.run(1000); assertTrue(asked.isEmpty(), "보이지 않는 장면은 부탁하지 않는다")
        w.desk.change { open(app("obs64")) }; w.run(400); assertEquals(listOf("대기 화면", "게임", "카메라").map(::ref), asked); assertTrue(at.zipWithNext().all { (a, b) -> b > a }, "답을 받은 뒤에 다음 것을 부탁한다")
        fun view(n: Int) = w.screen.deck.slots[n - 1].view
        val first = (1..3).map { assertNotNull(view(it)) }; assertTrue(first.all { it.matches(Regex("shot/[A-Za-z0-9_-]{20}\\.jpg")) && w.engine.picture(it) != null }); assertEquals(3, first.toSet().size); assertTrue(w.screen.deck.slots.drop(3).all { it.view == null })
        // 나가고 있는 장면은 자주, 나머지는 드물게 새로 찍는다. 막 나가기 시작한 장면은 전환이 끝난 뒤에 찍는다.
        w.run(14_000); assertEquals(3, asked.size); w.run(1500); assertEquals(ref("대기 화면"), asked.last()); assertEquals(4, asked.size); assertNotEquals(first[0], view(1)); assertEquals(first[1], view(2))
        w.sent(w.tap(scene("게임"))); val from = w.now; w.run(1300); assertEquals(4, asked.size); w.run(700); assertEquals(ref("게임"), asked.last()); assertTrue(at.last() - from in 1400..1700, "${at.last() - from}")
        // 앞에 다른 앱이 오거나 화면이 꺼지면 더 찍지 않는다. 돌아오면 앞서 받은 그림이 바로 보인다.
        val shown = view(2); w.desk.change { open(app("chrome")) }; w.run(60_000); assertEquals(5, asked.size); var back: String? = null; w.screen.changed = { if (back == null && w.screen.deck.app?.ref == OBS) back = view(2) }; w.desk.change { open(app("obs64")) }; w.run(400); assertEquals(shown, back); val n = asked.size
        w.engine.visible(false); w.run(60_000); assertEquals(n, asked.size); w.engine.visible(true); assertNotNull(w.wait(3000) { w.screen.route.target == "host-desk" }); w.run(400); assertTrue(asked.size > n)
        // 찍지 못했으면 앞의 그림을 그대로 둔다. 답이 없어도 다음 차례로 넘어간다.
        val kept = view(2); sim.scenery = { null }; w.run(16_000); assertEquals(kept, view(2)); w.run(20_000)
        w.bend = { text, up -> if (!up && "\"t\":\"shot\"" in text) """{"t":"later"}""" else text }; val m = asked.size; w.run(40_000); assertTrue(asked.size in m + 2..m + 4, "${asked.size - m}"); w.bend = null
        // 오래 켜 두어도 그림이 쌓이지 않는다.
        sim.scenery = { "/9j/" + java.util.Base64.getEncoder().encodeToString("그림 ${++number}".toByteArray()) }; w.run(20 * 60_000L); val held = Engine::class.java.getDeclaredField("pictures").apply { isAccessible = true }.get(w.engine) as Map<*, *>
        assertTrue(number > 60); assertTrue(held.keys.count { "$it".startsWith("shot/") } <= 9, "${held.keys}"); assertNotNull(w.engine.picture(assertNotNull(view(2)))); assertTrue(late.isEmpty())
    }

    @Test fun `그림을 부탁한 사이에 끊겨도 다시 이어지면 이어서 받는다`() {
        val w = ready(); val sim = w.obs(); w.desk.change { open(app("obs64")) }; w.run(400); w.desk.change { obs("하나", "둘") }
        w.bend = { text, up -> if (!up && "\"t\":\"shot\"" in text) """{"t":"later"}""" else text }; w.run(300); assertNull(w.screen.slot(scene("하나")).view)
        w.bend = null; w.desk.links.toList().forEach { it.cut() }; assertNotNull(w.wait(5000) { w.screen.deck.hostId == "host-desk" }); w.run(400); assertNotNull(w.screen.slot(scene("하나")).view); assertNotNull(w.screen.slot(scene("둘")).view)
        // 너무 크거나 그림이 아닌 답은 없는 것으로 본다.
        sim.scenery = { "x".repeat(LiveLimits.SHOT + 1) }; w.desk.change { obs("셋") }; w.run(400); assertNull(w.screen.slot(scene("셋")).view); sim.scenery = { "그림이 아닌 글" }; w.desk.change { obs("넷") }; w.run(400); assertNull(w.screen.slot(scene("넷")).view)
    }

    private fun World.pictures() = (Engine::class.java.getDeclaredField("pictures").apply { isAccessible = true }.get(engine) as Map<*, *>).keys.map { "$it" }

    @Test fun `기다리지 않은 그림은 지니지 않고 등록을 해제한 컴퓨터의 그림은 지운다`() {
        var number = 0; fun jpg() = "/9j/" + java.util.Base64.getEncoder().encodeToString("그림 ${++number}".toByteArray())
        val w = world(1); for (p in w.pcs) p.sim.artwork = { ref -> java.util.Base64.getEncoder().encodeToString("${p.sim.id} $ref".toByteArray()) }; w.ready(); val sim = w.obs()
        sim.scenery = { jpg() }; w.desk.change { open(app("obs64")) }; w.run(400); assertEquals(3, w.pictures().count { it.startsWith("shot/") })
        // 부탁한 적이 없거나 너무 늦게 온 장면 그림과 앱 그림. 화면의 그림도 바뀌지 않는다.
        val seen = w.pictures().toSet(); val shown = w.screen.slot(scene("게임")).view; var sent = 0
        w.bend = { text, up -> if (up) text else when (sent++ % 3) { 0 -> """{"t":"shot","pack":"obs","ref":"${ref("게임")}","jpg":"${jpg()}"}"""; 1 -> """{"t":"shot","pack":"obs","ref":"none-such","jpg":"${jpg()}"}"""; else -> """{"t":"icon","ref":"windows:none-such","png":"${jpg()}"}""" } }
        w.desk.change { volume = 41 }; w.desk.change { volume = 42 }; w.desk.change { volume = 43 }; w.run(40); assertTrue(sent >= 3, "$sent"); w.bend = null
        assertEquals(seen, w.pictures().toSet()); assertEquals(shown, w.screen.slot(scene("게임")).view)
        // 떠난 컴퓨터의 것은 화면이 막 부르고 있을지 모르는 몇 장만 남고, 남은 컴퓨터의 것은 그대로다.
        val before = w.pictures().size; assertTrue(before > 12, "$before")
        w.ui("host.forget", "hostId" to "host-desk"); w.run(200); val left = w.pictures(); assertTrue(left.size < before, "$before → ${left.size}")
        w.ui("library.host", "hostId" to "host-mac0"); w.run(200); val mine = w.screen.library.apps.mapNotNull { it.icon }; assertTrue(mine.isNotEmpty()); assertTrue(mine.all { it in left }); assertTrue((left - mine.toSet()).size <= 6, "${left - mine.toSet()}")
    }

    @Test fun `OBS가 잠깐 답하지 못한 것으로는 숨은 장면을 다시 찍지 않는다`() {
        val w = ready(); val sim = w.obs(); val asked = ArrayList<String>(); w.said = { _, text -> if ("shot.get" in text) asked += json.parseToJsonElement(text).jsonObject.getValue("ref").jsonPrimitive.content }
        fun hidden() = asked.count { it == ref("게임") }
        w.desk.change { open(app("obs64")) }; w.run(400); assertEquals(1, hidden()); w.run(310_000); assertEquals(2, hidden())
        val good = sim.live; fun away(code: String) { w.desk.host!!.live(good.copy(link = "lost", code = code)); w.run(300); w.desk.host!!.live(good); w.run(400_000) }
        repeat(3) { away("app_busy") }; assertEquals(2, hidden(), "답이 늦었을 뿐 같은 연결이다"); away("link_closed"); assertEquals(4, hidden(), "다시 이어졌으면 두 번까지 새로 찍는다")
    }

    @Test fun `하고 있는 작업이 끝난 작업보다 먼저 보인다`() {
        val w = ready(); fun job(id: String, state: String, ms: Long) = Job(id, "Blender", "render", state, 1, 9, "frame", ms, 0)
        w.desk.host!!.observed(listOf(job("a", "done", 9000), job("b", "running", 50_000), job("c", "failed", 100), job("d", "paused", 90_000)), emptyList()); w.run(1000)
        assertEquals(listOf("b", "d", "a", "c"), w.screen.jobs.map { it.id.substringAfterLast('/') }, "${w.screen.jobs.map { it.id to it.state }}")
    }

    // ── 연결 ──

    @Test fun `답을 받기 전에 끊기면 확인 못 함으로 끝내고 다시 보내지 않는다`() {
        val w = ready()
        var cut = 0L
        w.heard = { _, text -> if ("\"result\"" in text) { cut = w.now; w.desk.links.toList().forEach { it.cut() } } }
        val r = w.result(w.tap("blender.move")); assertEquals("unknown", r.result); assertEquals("no_answer", r.reason?.code)
        assertTrue(r.at - cut < 20, "끊긴 것을 알고도 ${r.at - cut} ms 동안 답을 기다렸다")
        w.heard = null; assertNotNull(w.wait(5000) { w.screen.route.target == "host-desk" }); w.run(3000)
        assertEquals(1, w.desk.sim.executed.size)
    }

    @Test fun `아무 말 없이 사라진 연결은 배열을 둔 채 잠기고 저절로 돌아온다`() {
        val w = ready()
        w.desk.links.toList().forEach { it.vanish() }
        val locked = assertNotNull(w.wait(4000) { w.screen.route.target == null }); assertTrue(locked <= 1100, "$locked ms")
        assertEquals(Phase.DELAYED, w.screen.route.phase); assertEquals("Blender", w.screen.deck.app!!.name.ko)
        assertNotNull(w.wait(6000) { w.screen.route.target == "host-desk" }); w.sent(w.tap("blender.move"))
    }

    @Test fun `순번이 빠지면 잠그고 전체를 다시 받는다`() {
        val w = ready()
        w.engine.javaClass.getDeclaredField("hosts").run { isAccessible = true; get(w.engine) as Map<*, *> }["host-desk"]!!.let { h -> h.javaClass.getDeclaredField("seq").run { isAccessible = true; setLong(h, getLong(h) - 1) } }
        w.desk.change { volume = 55 }
        assertNotNull(w.wait(500) { w.screen.route.target == null }); assertNotNull(w.wait(2000) { w.screen.route.target == "host-desk" && w.screen.audio.output.volume == 55 })
        w.sent(w.tap("blender.move"))
    }

    @Test fun `컴퓨터 프로그램을 다시 켜면 저절로 이어진다`() {
        val w = ready()
        w.desk.stop(); assertNotNull(w.wait(500) { w.screen.route.target == null }); w.run(4000)
        w.desk.start(); val back = assertNotNull(w.wait(5000) { w.screen.route.target == "host-desk" }); assertTrue(back < 2000, "$back ms")
        w.run(300); assertEquals("linked", w.screen.deck.app?.link); w.sent(w.tap("blender.move"))
    }

    @Test fun `컴퓨터에서 등록을 해제하면 다시 걸지 않고 이유를 보여 준다`() {
        val w = ready()
        w.desk.host!!.remove("tablet-0001"); w.run(500)
        assertEquals("unpaired", w.screen.route.reason?.code); assertEquals("down", w.screen.hosts[0].link)
        val before = w.events; w.run(20_000); assertEquals("down", w.screen.hosts[0].link); assertTrue(w.events - before < 3000)
        w.pair(w.desk); assertNotNull(w.wait(5000) { w.screen.route.target == "host-desk" }, "같은 컴퓨터를 다시 등록하면 교정과 배열이 남아 있다")
    }

    @Test fun `등록이 지워진 컴퓨터는 카메라 없이도 다시 등록할 수 있다`() {
        val w = ready(); val near = listOf(Invite("host-desk", "Windows", "windows", w.desk.sim.addresses, null, null), Invite("host-mac0", "MacBook", "macos", w.mac.sim.addresses, null, null))
        w.engine.found(near); w.ui("pair.open"); assertTrue(w.screen.setup.pairing.nearby.isEmpty(), "이미 등록한 컴퓨터는 권하지 않는다")
        w.desk.host!!.remove("tablet-0001"); w.run(500); assertEquals(listOf("host-desk"), w.screen.setup.pairing.nearby.map { it.key })
        w.desk.host!!.openPairing(); w.ui("pair.nearby", "key" to "host-desk"); assertNotNull(w.wait(2000) { w.screen.setup.pairing.step == "compare" }); w.run(100); w.desk.host!!.match(true); w.ui("pair.accept")
        assertNotNull(w.wait(5000) { w.screen.route.target == "host-desk" }); assertTrue(w.screen.setup.pairing.nearby.isEmpty())
    }

    @Test fun `와이파이와 유선에서 따로 찾은 같은 컴퓨터는 주소를 모아 한 대로 본다`() {
        val w = world(); w.boot(); w.desk.host!!.openPairing()
        val gone = Invite("host-desk", "Windows", "windows", listOf("192.168.7.7:47611"), null, null)
        w.engine.found(listOf(gone, gone.copy(addresses = w.desk.sim.addresses))); w.ui("pair.open"); assertEquals("host-desk", w.screen.setup.pairing.nearby.single().key)
        w.ui("pair.nearby", "key" to "host-desk"); assertNotNull(w.wait(2000) { w.screen.setup.pairing.step == "compare" }, "먼저 찾은 주소가 죽어 있어도 등록한다")
    }

    @Test fun `켜 둔 채 잊은 카메라는 스스로 끈다`() {
        val w = world(); w.boot(); w.ui("pair.scan"); assertTrue(w.scanning); w.run(Onboarding.SCAN - 1); assertTrue(w.scanning)
        w.run(2); assertFalse(w.scanning); assertEquals("choose", w.screen.setup.pairing.step)
    }

    @Test fun `이름을 바꾸고 해제하고 다시 등록해도 배열이 남는다`() {
        val w = ready()
        w.ui("edit.begin"); w.ui("edit.assign", "cell" to 1, "actionId" to "common.copy"); w.ui("edit.commit")
        w.ui("host.rename", "hostId" to "host-desk", "name" to "  작업용  "); assertEquals("작업용", w.screen.hosts[0].name)
        w.desk.links.toList().forEach { it.cut() }; assertNotNull(w.wait(4000) { w.screen.hosts[0].link == "up" }); assertEquals("작업용", w.screen.hosts[0].name)
        w.ui("host.forget", "hostId" to "host-desk"); w.run(200); assertEquals(listOf("host-mac0"), w.screen.hosts.map { it.id })
        w.pair(w.desk); w.switch(w.desk)
        assertNotNull(w.wait(4000) { w.screen.route.target == "host-desk" })
        w.run(300); assertEquals("common.copy", w.screen.deck.slots[0].actionId)
    }

    // ── 등록 ──

    @Test fun `가까운 컴퓨터는 양쪽에서 여섯 자리를 비교해야 등록된다`() {
        val w = world(); w.boot(); w.desk.host!!.openPairing()
        w.engine.found(listOf(Invite("host-desk", "Windows", "windows", w.desk.sim.addresses, null, null)))
        w.ui("pair.open"); assertEquals("host-desk", w.screen.setup.pairing.nearby.single().key)
        w.ui("pair.nearby", "key" to "host-desk"); assertNotNull(w.wait(2000) { w.screen.setup.pairing.step == "compare" }); w.run(100)
        assertEquals(w.screen.setup.pairing.code, (w.desk.sim.asked as Ask.Compare).code)
        w.desk.host!!.match(true); w.run(300); assertEquals("compare", w.screen.setup.pairing.step, "한쪽만 같다고 하면 끝나지 않는다")
        w.ui("pair.accept"); assertNotNull(w.wait(2000) { w.screen.setup.pairing.step == "done" }); assertNotNull(w.wait(2000) { w.screen.hosts.single().link == "up" }); assertNull(w.desk.sim.asked)
    }

    @Test fun `태블릿에서 먼저 같다고 하면 컴퓨터를 기다린다고 알린다`() {
        val w = world(); w.boot(); w.desk.host!!.openPairing()
        w.engine.found(listOf(Invite("host-desk", "작업실", "windows", w.desk.sim.addresses, null, null)))
        w.ui("pair.open"); w.ui("pair.nearby", "key" to "host-desk"); assertNotNull(w.wait(2000) { w.screen.setup.pairing.step == "compare" })
        w.screen.setup.pairing.let { assertEquals(listOf("host-desk", "작업실", "windows"), listOf(it.hostId, it.hostName, it.hostOs)); assertFalse(it.accepted) }
        w.ui("pair.accept"); w.run(300); assertEquals("compare", w.screen.setup.pairing.step); assertTrue(w.screen.setup.pairing.accepted)
        w.desk.host!!.match(true); assertNotNull(w.wait(2000) { w.screen.setup.pairing.step == "done" }); w.screen.setup.pairing.let { assertFalse(it.accepted); assertEquals("host-desk", it.hostId) }
    }

    @Test fun `컴퓨터에서 다르다고 하면 등록하지 않는다`() {
        val w = world(); w.boot(); w.desk.host!!.openPairing()
        w.engine.found(listOf(Invite("host-desk", "Windows", "windows", w.desk.sim.addresses, null, null)))
        w.ui("pair.open"); w.ui("pair.nearby", "key" to "host-desk"); assertNotNull(w.wait(2000) { w.screen.setup.pairing.step == "compare" }); w.ui("pair.accept"); w.run(100)
        w.desk.host!!.match(false); w.run(200)
        w.screen.setup.pairing.let { assertFalse(it.accepted); assertEquals("host-desk", it.hostId, "무엇이 실패했는지 남긴다") }
        assertEquals("pair_denied", w.screen.setup.pairing.reason?.code); assertTrue(w.screen.hosts.isEmpty()); assertFalse(w.desk.host!!.pairing)
    }

    @Test fun `지난 QR과 남의 QR은 등록되지 않는다`() {
        val w = world(); w.boot()
        val old = w.desk.host!!.openPairing(); w.desk.host!!.closePairing()
        w.ui("pair.scan"); w.engine.scanned("https://example.com"); assertEquals("scanning", w.screen.setup.pairing.step, "상관없는 QR은 지나친다")
        w.engine.scanned("deck://pair?v=1&h=x"); assertEquals("qr_invalid", w.screen.setup.pairing.reason?.code)
        w.ui("pair.scan"); w.engine.scanned(old); w.run(500); assertEquals("pair_expired", w.screen.setup.pairing.reason?.code)
        w.desk.host!!.openPairing(); w.ui("pair.scan"); w.engine.scanned(old); w.run(500); assertEquals("pair_expired", w.screen.setup.pairing.reason?.code)
        w.ui("pair.scan"); w.engine.scanned(old.replace("192.168.0.10", "8.8.8.8")); assertEquals("qr_invalid", w.screen.setup.pairing.reason?.code, "바깥 주소로는 가지 않는다")
        w.engine.scanClosed(true); assertEquals("qr_invalid", w.screen.setup.pairing.reason?.code)
        w.ui("pair.scan"); w.engine.scanClosed(true); assertEquals("camera_denied", w.screen.setup.pairing.reason?.code)
        w.run(200_000); assertFalse(w.desk.host!!.pairing, "등록 창은 저절로 닫힌다"); assertTrue(w.screen.hosts.isEmpty())
    }

    @Test fun `목록에서 고른 컴퓨터의 등록 창이 닫혀 있으면 열라고 하고, 열면 이어서 된다`() {
        val w = world(); w.boot(); val desk = listOf(Invite("host-desk", "Windows", "windows", w.desk.sim.addresses, null, null))
        w.engine.found(desk); w.ui("pair.open"); w.ui("pair.nearby", "key" to "host-desk"); assertNotNull(w.wait(1000) { w.screen.setup.pairing.step == "failed" })
        assertEquals("pair_closed", w.screen.setup.pairing.reason?.code, "QR을 쓰지 않았는데 QR이 낡았다고 하지 않는다")
        w.desk.host!!.openPairing(); w.ui("pair.open"); w.ui("pair.nearby", "key" to "host-desk"); assertNotNull(w.wait(2000) { w.screen.setup.pairing.step == "compare" })
        // 숫자를 견주다가 등록 창의 시간이 다 되어도 같다.
        assertNotNull(w.wait(Limits.PAIR + 5000) { w.screen.setup.pairing.step == "failed" }); assertEquals("pair_closed", w.screen.setup.pairing.reason?.code); assertTrue(w.screen.hosts.isEmpty())
    }

    @Test fun `토큰을 여러 번 틀려도 등록 창은 열려 있고 맞는 QR로 등록된다`() {
        val w = world(); w.boot(); val good = w.desk.host!!.openPairing()
        repeat(12) { w.ui("pair.scan"); w.engine.scanned(good.replaceAfterLast("t=", "wrong-token-000000000")); w.run(300); assertEquals("pair_expired", w.screen.setup.pairing.reason?.code) }
        assertTrue(w.desk.host!!.pairing); w.ui("pair.scan"); w.engine.scanned(good); assertNotNull(w.wait(1000) { w.screen.setup.pairing.step == "done" })
    }

    @Test fun `숫자를 견주는 동안 컴퓨터가 사라지면 기다리게 두지 않는다`() {
        val w = world(); w.boot(); w.desk.host!!.openPairing()
        w.engine.found(listOf(Invite("host-desk", "Windows", "windows", w.desk.sim.addresses, null, null)))
        w.ui("pair.open"); w.ui("pair.nearby", "key" to "host-desk"); assertNotNull(w.wait(2000) { w.screen.setup.pairing.step == "compare" })
        w.run(60_000); assertEquals("compare", w.screen.setup.pairing.step, "사용자가 천천히 읽는다"); assertTrue(w.desk.sim.asked is Ask.Compare)
        w.desk.links.toList().forEach { it.vanish() }; val gave = assertNotNull(w.wait(5000) { w.screen.setup.pairing.step == "failed" }); assertTrue(gave <= Limits.SILENT, "$gave ms")
        assertEquals("pair_unreachable", w.screen.setup.pairing.reason?.code)
    }

    @Test fun `망가진 QR을 비춰도 멈추지 않는다`() {
        val w = world(); w.boot()
        for (bad in listOf("deck://pair?v=1&n=100%", "deck://pair?v=1&h=host-desk&n=%E0%A4%A&a=192.168.0.10:47611", "deck:", "deck://pair?")) { w.ui("pair.scan"); w.engine.scanned(bad); assertEquals("qr_invalid", w.screen.setup.pairing.reason?.code, bad) }
    }

    // ── 전환 확인 ──

    @Test fun `두 대를 등록해도 장치 확인 없이 제어한다`() {
        val w = world(); w.boot(); w.pair(w.desk); w.pair(w.mac)
        assertNotNull(w.wait(2000) { w.screen.route.target == "host-desk" })
        assertTrue(w.screen.hosts.all { it.control })
        w.switch(w.mac); assertNotNull(w.wait(2000) { w.screen.route.target == "host-mac0" })
        assertNull(w.mac.sim.asked)
        w.desk.hub(true, 0); w.desk.host!!.activity(); w.run(2200)
        assertEquals("host-mac0", w.screen.route.target)
    }

    @Test fun `사용하던 컴퓨터가 끊겨도 다른 컴퓨터로 입력이 넘어가지 않는다`() {
        val w = ready()
        w.desk.stop(); w.run(7000)
        assertNull(w.screen.route.target)
        assertTrue(w.screen.deck.slots.none { it.state == "ready" })
        w.switch(w.mac)
        assertNotNull(w.wait(2000) { w.screen.route.target == "host-mac0" })
        w.desk.start(); w.run(5000)
        assertEquals("host-mac0", w.screen.route.target)
    }

    @Test fun `선택은 다시 열어도 남고 이전 컴퓨터가 꺼져 있으면 연결된 컴퓨터를 쓴다`() {
        val w = ready()
        w.switch(w.mac); assertNotNull(w.wait(2000) { w.screen.route.target == "host-mac0" })
        w.run(500); w.relaunch()
        assertNotNull(w.wait(6000) { w.screen.route.target == "host-mac0" })
        w.mac.stop(); w.run(1000); w.relaunch()
        assertNotNull(w.wait(6000) { w.screen.route.target == "host-desk" })
    }

    @Test fun `잠긴 컴퓨터에서 직접 다른 컴퓨터를 고를 수 있다`() {
        val w = ready()
        w.desk.change { screenState = "locked" }
        assertNotNull(w.wait(2000) { w.screen.route.reason?.code == "host_locked" })
        w.switch(w.mac); assertNotNull(w.wait(2000) { w.screen.route.target == "host-mac0" })
        w.desk.change { screenState = "ready" }; w.run(2000)
        assertEquals("host-mac0", w.screen.route.target)
    }

    @Test fun `내보낸 배열을 다시 가져오면 단축키는 컴퓨터에서 승인해야 열린다`() {
        val w = ready()
        w.ui("edit.begin"); w.ui("edit.record", "cell" to 5, "label" to "합치기"); w.run(100); w.desk.host!!.recorded("Ctrl+J"); w.run(100); w.ui("edit.commit"); w.ui("export")
        val file = w.exported.single(); assertFalse("192.168" in file); assertFalse("host-desk" in file); assertFalse("spki" in file)
        w.ui("app.purge", "hostId" to "host-desk", "ref" to "windows:blender"); w.run(200); w.ui("app.add", "hostId" to "host-desk", "ref" to "windows:blender"); w.run(200)
        assertTrue(w.desk.saved.user.isEmpty(), "지운 앱의 단축키는 함께 지워진다")
        w.engine.exported(true); assertEquals("info", w.screen.notice!!.tone); w.engine.exported(false); assertEquals("warn", w.screen.notice!!.tone)
        w.bring(file); assertEquals("info", w.screen.notice!!.tone)
        assertEquals("not_approved", w.screen.deck.slots[4].reason?.code); w.refused(w.press(5), "not_approved")
        val (id, key) = w.desk.host!!.proposals.entries.single(); assertEquals("Ctrl+J", key.chord)
        w.desk.host!!.approve(id, true); w.run(200); assertEquals("ready", w.screen.deck.slots[4].state); w.sent(w.press(5)); assertEquals("Ctrl+J", w.desk.sim.executed.last().chord)
        for ((bad, why) in listOf("" to "import_invalid", "{}" to "import_invalid", "[1,2" to "import_invalid", file.replace("\"format\":1", "\"format\":9") to "import_newer", """{"kind":"deck-profile","format":2,"apps":"other"}""" to "import_newer")) {
            w.engine.imported(bad); assertEquals("warn", w.screen.notice!!.tone); assertEquals(Reasons.short(Reason(why), "Deck"), w.screen.notice!!.text, bad)
        }
    }

    @Test fun `가져온 배열은 같은 앱에만 놓인다`() {
        val w = ready(); fun of(ref: String, name: String, pack: String?) = Seen("windows:$ref", name, pack, false)
        w.desk.change { installed = installed + of("msedge", "Microsoft Edge", "chrome") + of("a1b2c3", "메모장", null) }; w.run(200)
        for (ref in listOf("msedge", "a1b2c3")) w.ui("app.add", "hostId" to "host-desk", "ref" to "windows:$ref"); w.run(200)
        w.desk.change { open(SimPc.Window("windows:msedge", "Microsoft Edge", "chrome")) }; w.run(400)
        w.ui("edit.begin"); w.ui("edit.record", "cell" to 5, "label" to "모으기"); w.run(100); w.desk.host!!.recorded("Ctrl+J"); w.run(100); w.ui("edit.commit"); w.run(200)
        w.desk.change { open(SimPc.Window("windows:a1b2c3", "메모장", null)) }; w.run(400); w.ui("edit.begin"); w.ui("edit.assign", "cell" to 2, "actionId" to "common.save"); w.ui("edit.commit"); w.run(200)
        fun made() = w.store.load().saved.profiles.filterValues { it.cells.isNotEmpty() }.keys
        w.ui("export"); val file = w.exported.single(); assertEquals(setOf("host-desk|windows:msedge", "host-desk|windows:a1b2c3"), made())
        for (ref in listOf("msedge", "a1b2c3")) { w.ui("app.purge", "hostId" to "host-desk", "ref" to "windows:$ref"); w.run(200) }; assertEquals(emptySet(), made())
        // 배열을 만든 메모장은 사라지고 이름만 같은 다른 앱이 있다. Chrome은 Edge와 같은 팩을 쓴다.
        w.desk.change { installed = installed.filter { it.ref != "windows:a1b2c3" } + of("d4e5f6", "메모장", null) }; w.run(200); w.ui("app.add", "hostId" to "host-desk", "ref" to "windows:d4e5f6"); w.run(200)
        w.engine.imported(file); w.run(300); assertEquals(listOf("메모장" to "import_app"), w.screen.incoming!!.left.map { it.name.ko to it.reason.code }); w.bring(file)
        assertEquals("키 배치 1개를 가져왔습니다", w.screen.notice!!.text.ko); assertEquals("info", w.screen.notice!!.tone)
        assertEquals(setOf("host-desk|windows:msedge"), made()); assertEquals(listOf("windows:msedge"), w.desk.host!!.proposals.values.map { it.ref })
        // 지운 앱을 다시 깔면 별칭이 같으므로 그 앱의 배열이 돌아온다.
        w.desk.change { installed = installed + of("a1b2c3", "메모장", null) }; w.run(200); w.engine.imported(file); w.run(200); assertEquals(1, w.screen.incoming!!.same, "Edge의 배열은 이미 같다"); w.bring(file)
        assertEquals("키 배치 1개를 가져왔습니다", w.screen.notice!!.text.ko); assertEquals(setOf("host-desk|windows:msedge", "host-desk|windows:a1b2c3"), made())
    }

    @Test fun `배열이 놓일 앱은 별칭이 같거나, 팩과 이름이 함께 같아야 한다`() {
        fun app(ref: String, name: String, pack: String?) = App(ref, name, pack, icon = false, state = "available", running = false, link = null)
        fun find(ref: String?, name: String, pack: String?, vararg apps: App) = Transfer.target(Transfer.Entry("macos", pack, name, emptyMap(), ref = ref), apps.toList())
        val chrome = app("macos:chrome", "Google Chrome", "chrome"); val edge = app("macos:edgemac", "Microsoft Edge", "chrome"); val lite = app("macos:davinciresolvelite", "DaVinci Resolve", "resolve")
        assertEquals(edge, find("macos:edgemac", "Microsoft Edge", "chrome", chrome, edge)); assertNull(find("macos:whale", "네이버 웨일", "chrome", chrome, edge))
        assertEquals(lite, find("macos:davinciresolve", "DaVinci Resolve", "resolve", chrome, lite)); assertNull(find(null, "DaVinci Resolve", "resolve", lite, lite.copy(ref = "macos:davinciresolve")), "둘 가운데 어느 것인지 모른다")
        assertNull(find("macos:0a1b2c", "메모", null, app("macos:3d4e5f", "메모", null))); assertNull(find(null, "메모", null, app("macos:3d4e5f", "메모", null)))
        assertNull(find("macos:chrome", "Google Chrome", null, chrome), "배열의 틀이 다르다"); assertEquals("macos:hwp", find("macos:hwp", "한글", null, app("macos:hwp", "한글", "hwp"))?.ref)
    }

    @Test fun `앱을 여는 칸도 함께 내보내고 그 앱이 없는 컴퓨터에서는 빈 칸이 된다`() {
        val w = ready(); val blender = "host-desk|windows:blender"; val home = "host-desk|*"; val chrome = "open:windows:chrome"; val nowhere = "open:windows:nowhere"
        fun cells(key: String) = w.store.load().saved.profiles[key]?.cells.orEmpty()
        fun put(file: String) = w.bring(file)
        fun clear() { w.ui("edit.begin"); w.ui("edit.reset"); w.ui("edit.commit"); w.run(200) }
        w.ui("edit.begin"); w.ui("edit.assign", "cell" to 2, "actionId" to chrome); w.ui("edit.gesture", "cell" to 3, "hold" to chrome, "double" to null); w.ui("edit.commit"); w.run(200)
        w.bare(); w.ui("edit.begin"); w.ui("edit.swap", "a" to 4, "b" to 5); w.ui("edit.commit"); w.run(200)
        val made = listOf(blender, home).map(::cells); val shown = w.screen.deck.slots.map { it.actionId }; assertTrue(made.all { it.size >= 2 }); assertEquals("open:windows:blender" to "common.windows", shown[3] to shown[4])
        w.ui("export"); val file = w.exported.single(); clear(); w.desk.change { open(app("blender")) }; w.run(400); clear(); assertEquals(listOf(blender, home).map { emptyMap<String, Cell>() }, listOf(blender, home).map(::cells))
        put(file); assertEquals(made, listOf(blender, home).map(::cells)); assertEquals(chrome, w.screen.deck.slots[1].actionId); w.bare(); assertEquals(shown, w.screen.deck.slots.map { it.actionId })
        // 제 컴퓨터로 돌아온 것은 지금 없는 앱의 칸도 그대로 둔다. 다시 깔면 열린다.
        val cells = mapOf("object/0/2" to Cell(chrome), "object/0/3" to Cell(nowhere, "내 앱", "star"), "object/0/4" to Cell("blender.scale", "크기 조절", hold = nowhere, double = nowhere), "object/0/5" to Cell("blender.scale", hold = chrome, double = "blender.move"))
        fun with(from: String?) = Transfer.read(file)!!.let { t -> json.encodeToString(Transfer.serializer(), t.copy(apps = t.apps.filter { it.pack == "blender" }.map { it.copy(from = from, cells = cells) })) }
        put(with(Transfer.mark("host-desk"))); assertEquals(cells, cells(blender))
        // 다른 컴퓨터의 것은 이 컴퓨터에 있는 앱만 연다. 없는 앱의 칸은 비우고 다른 동작으로 채우지 않는다.
        for (from in listOf(null, Transfer.mark("host-gone"))) { put(with(from)); assertEquals(cells + ("object/0/3" to Cell(null)) + ("object/0/4" to Cell("blender.scale", "크기 조절")), cells(blender)) }
        w.desk.change { open(app("blender")) }; w.run(400); assertEquals("empty", w.screen.deck.slots[2].state); assertNull(w.screen.deck.slots[3].hold); assertEquals(chrome, w.screen.deck.slots[4].hold?.action)
    }

    @Test fun `새 전용 팩이 생긴 앱은 직접 고친 배열이 있을 때만 예전 배열을 지킨다`() {
        val w = ready()
        w.desk.change { installed = installed + Seen("windows:drawing", "Drawing", null, false) }
        for (ref in listOf("windows:notes", "windows:drawing")) {
            w.run(250); w.ui("app.add", "hostId" to "host-desk", "ref" to ref); w.run(300)
        }
        w.desk.change { open(app("notes")) }; w.run(400)
        fun key(cell: Int) {
            w.ui("edit.begin"); w.ui("edit.assign", "cell" to cell, "actionId" to "common.save"); w.ui("edit.commit"); w.run(300)
        }
        key(2)
        w.desk.change {
            installed = installed.map { if (it.ref in listOf("windows:notes", "windows:drawing")) Seen(it.ref, it.name, "photoshop", it.running) else it }
            open(SimPc.Window("windows:notes", "Notes", "photoshop"))
        }
        w.run(400); assertEquals("common.save", w.screen.deck.slots[1].actionId); key(3)
        w.relaunch(); assertNotNull(w.wait(5000) { w.screen.route.target == "host-desk" }); w.run(400)
        for (i in 1..2) assertEquals("common.save", w.screen.deck.slots[i].actionId)
        w.desk.change { open(app("drawing")) }; w.run(400)
        assertEquals("photoshop.brush", w.screen.deck.slots[2].actionId)
    }

    @Test fun `정해 둔 배열이 없는 앱을 고쳐도 어느 앱인지 잊지 않는다`() {
        val w = ready(); val ref = "windows:powerpnt"; val key = "host-desk|$ref"; val seen = Seen(ref, "PowerPoint", "powerpoint", false)
        fun pack() = w.store.load().saved.apps[key]?.pack
        w.desk.change { installed = installed + seen }; w.run(200); w.ui("app.add", "hostId" to "host-desk", "ref" to ref); w.run(200); w.desk.change { open(SimPc.Window(ref, "PowerPoint", "powerpoint")) }; w.run(400)
        w.ui("edit.begin"); w.ui("edit.assign", "cell" to 2, "actionId" to "common.save"); w.ui("edit.commit"); w.run(200); assertEquals("common.save", w.screen.deck.slots[1].actionId); assertEquals("powerpoint", pack())
        w.ui("export"); assertEquals("powerpoint", Transfer.read(w.exported.single())!!.apps.single().pack)
        // 컴퓨터가 그 앱을 잠시 알아보지 못해도 적어 둔 것을 지우지 않는다.
        w.desk.change { installed = installed - seen + Seen(ref, "PowerPoint", null, false); open(SimPc.Window(ref, "PowerPoint", null)) }; w.run(400)
        w.ui("edit.begin"); w.ui("edit.assign", "cell" to 3, "actionId" to "common.capture"); w.ui("edit.commit"); w.run(200); assertEquals("common.capture", w.screen.deck.slots[2].actionId); assertEquals("powerpoint", pack())
    }

    @Test fun `운영체제가 같은 두 컴퓨터의 배열은 저마다 제 컴퓨터로 돌아간다`() {
        val w = World(1, dir, twin = true).ready(); val seats = listOf(w.desk to "blender.add", w.mac to "blender.join")
        fun cell(pc: World.Pc) = w.store.load().saved.profiles["${pc.sim.id}|windows:blender"]?.cells?.get("object/0/2")?.action
        for ((pc, action) in seats) {
            if (w.target !== pc) { w.switch(pc); assertNotNull(w.wait(8000) { w.target === pc }); w.run(600) }
            w.ui("edit.begin"); w.ui("edit.assign", "cell" to 2, "actionId" to action); w.ui("edit.commit"); w.run(200); assertEquals(action, cell(pc))
        }
        w.ui("export"); val file = w.exported.single(); assertFalse("host-mac0" in file); val old = Transfer.read(file)!!
        fun put(t: Transfer) = w.bring(json.encodeToString(Transfer.serializer(), t))
        fun swapped() = put(old.copy(apps = old.apps.map { it.copy(from = null, cells = mapOf("object/0/2" to Cell("blender.frame"))) }))
        swapped(); assertEquals(listOf("blender.frame", "blender.frame"), seats.map { cell(it.first) }, "모르는 컴퓨터의 배열은 운영체제가 같은 곳에 모두 놓인다")
        put(old); assertEquals(seats.map { it.second }, seats.map { cell(it.first) }); assertEquals("키 배치 2개를 가져왔습니다", w.screen.notice!!.text.ko)
        // 한쪽 컴퓨터의 것만 담긴 파일은 다른 쪽을 건드리지 않는다.
        swapped(); put(old.copy(apps = old.apps.take(1))); assertEquals(listOf("blender.add", "blender.frame"), seats.map { cell(it.first) })
    }

    @Test fun `가져온 배열을 디스크에 쓰지 못하면 하나도 바꾸지 않는다`() {
        val w = ready(); w.ui("edit.begin"); w.ui("edit.assign", "cell" to 2, "actionId" to "blender.add"); w.ui("edit.commit"); w.ui("pref", "key" to "textScale", "value" to 1.3); w.ui("export")
        w.ui("edit.begin"); w.ui("edit.reset"); w.ui("edit.commit"); w.ui("pref", "key" to "textScale", "value" to 1.0); w.run(200)
        val blocked = File(dir, "deck.new.json"); assertTrue(blocked.mkdirs()); val before = w.screen.deck.slots[1].actionId
        w.bring(w.exported.single()); assertNotNull(w.screen.incoming, "다시 해 볼 수 있다")
        assertEquals("warn", w.screen.notice!!.tone); assertEquals(before, w.screen.deck.slots[1].actionId); assertEquals(1.0, w.screen.prefs.textScale); assertTrue(w.desk.host!!.proposals.isEmpty())
        assertTrue(blocked.delete()); w.bring(w.exported.single()); assertNull(w.screen.incoming); assertEquals("blender.add", w.screen.deck.slots[1].actionId); assertEquals(1.3, w.screen.prefs.textScale)
    }

    @Test fun `예전 판에서 저장한 배열에서 사라진 동작은 빈 칸이 되고 사라진 모드는 지워진다`() {
        val w = ready(); w.run(200); val blender = "host-desk|windows:blender"; val own = "user.abcdefgh"
        val cells = mapOf(
            "object/0/2" to Cell("blender.gone", "옛 이름", "star"), "object/0/3" to Cell("blender.scale", hold = "blender.gone", double = "common.zoomIn"), "object/0/5" to Cell(own), "object/0/6" to Cell("open:windows:chrome"),
            "object/0/7" to Cell("agent:claude"), "gone/0/1" to Cell("blender.move"), "object/3/1" to Cell("blender.move"), "object/0/13" to Cell("blender.move"),
        )
        val left = mapOf("object/0/2" to Cell(null), "object/0/3" to Cell("blender.scale"), "object/0/5" to Cell(own), "object/0/6" to Cell("open:windows:chrome"), "object/0/7" to Cell("agent:claude"))
        val s = w.store.load().saved
        fun old(cells: Map<String, Cell>) = Profile(cells, listOf(Profile.Version("v1", 5, Text("가"), cells), Profile.Version("v0", 4, Text("나"), emptyMap())))
        val strange = SavedApp("모르는 앱", "unknownpaint", 3); val odd = mapOf("paint/0/1" to Cell("unknownpaint.brush"), "paint/0/2" to Cell("common.copy"))
        assertTrue(w.store.save(s.copy(
            profiles = mapOf(blender to old(cells), "host-desk|*" to old(mapOf("home/0/9" to Cell("open:windows:blender"), "view/0/1" to Cell("common.copy"))), "host-desk|windows:unknownpaint" to old(odd), "host-desk|windows:nobody" to old(odd)),
            apps = s.apps + (blender to SavedApp("Blender", "blender", 5)) + ("host-desk|windows:unknownpaint" to strange),
        )))
        val now = w.store.load().saved.profiles; assertEquals(old(left), now[blender]); assertEquals(old(mapOf("home/0/9" to Cell("open:windows:blender"))), now["host-desk|*"])
        // 이 판이 모르는 팩의 배열은 모드를 따지지 않고 그대로 둔다. 나중 판이 다시 알 수도 있다.
        for (key in listOf("host-desk|windows:unknownpaint", "host-desk|windows:nobody")) assertEquals(old(mapOf("paint/0/1" to Cell(null), "paint/0/2" to Cell("common.copy"))), now[key])
        w.relaunch(); assertNotNull(w.wait(5000) { w.screen.deck.app?.link == "linked" }); w.run(600)
        val d = w.screen.deck.slots; assertEquals(null to "empty", d[1].let { it.actionId to it.state }); assertNull(d[2].hold); assertNull(d[2].double); w.sent(w.press(3)); assertEquals("not_approved", d[4].reason?.code)
        assertTrue(d.none { it.label.ko == "?" && it.reason?.code != "not_approved" }); assertEquals(5, w.screen.library.apps.single { it.ref == "windows:blender" }.customKeys)
    }

    @Test fun `키가 잠긴 까닭은 컴퓨터가 대는 차례대로 말한다`() {
        val w = ready(); fun why(id: String) = w.screen.slot(id).let { it.state to it.reason?.code }
        // 연동이 끊긴 것이 먼저다. 이어지면 되는 일을 이 컴퓨터에서 못 하는 일처럼 말하지 않는다.
        w.desk.change { front!!.mode = "EDIT_MESH" }; w.run(400); w.ui("page", "page" to 1); w.run(50); w.desk.change { front!!.link = "lost" }; w.run(400); assertEquals("locked" to "link_lost", why("blender.loopSelect"))
        w.desk.change { front!!.link = "none"; front!!.mode = null }; w.run(400); w.ui("mode", "id" to "mesh"); w.ui("page", "page" to 1); w.run(50); assertEquals("unsupported" to "link_needed", why("blender.loopSelect"))
        w.desk.change { open(app("chrome")) }; w.run(400); w.ui("app.block", "hostId" to "host-desk", "ref" to "windows:chrome"); w.run(400); assertTrue(w.screen.deck.blocked)
        w.ui("mode", "id" to "edit"); w.run(50); assertTrue(w.screen.deck.slots.filter { it.actionId != null && it.legend.kind != "host" }.all { it.reason?.code == "app_blocked" })
    }

    @Test fun `컴퓨터가 허용하지 않은 일은 누르기 전에 까닭과 함께 잠기고 허용하면 풀린다`() {
        val w = ready(); w.switch(w.mac); assertNotNull(w.wait(5000) { w.screen.route.target == "host-mac0" }); w.mac.change { front = null }; w.run(1000)
        fun now(id: String = "common.search") = w.screen.slot(id).let { it.state to it.reason?.code }
        assertEquals("ready" to null, now())
        w.mac.run { w.mac.host!!.bar(setOf("search.open")) }; w.run(100); assertEquals("locked" to "permission_denied", now()); assertEquals("MacBook", w.screen.slot("common.search").reason?.params?.get("host")); assertEquals("ready" to null, now("common.windows"))
        w.refused(w.tap("common.search"), "permission_denied"); assertTrue(w.actions(w.mac).isEmpty())
        // 고칠 때도 까닭을 보이지만, 허용하면 되는 것이라 자리에 둘 수는 있다.
        w.ui("edit.begin"); assertEquals("permission_denied", w.screen.slot("common.search").reason?.code); w.ui("edit.assign", "cell" to 12, "actionId" to "common.search"); w.ui("edit.commit"); w.run(100); assertEquals("common.search", w.screen.deck.slots[11].actionId)
        w.mac.run { w.mac.host!!.bar(emptySet()) }; w.run(100); assertEquals("ready" to null, now()); w.sent(w.tap("common.search")); assertEquals(listOf("common.search"), w.actions(w.mac))
    }

    @Test fun `다른 프로그램이 먼저 가져가는 단축키는 보내지 않고 까닭을 말한다`() {
        val w = ready(); fun xray() = w.screen.slot("blender.xray")
        fun state() = xray().let { it.state to it.reason?.code }
        // 직접 기록한 단축키는 그 프로그램을 부리려고 만든 것일 수 있으므로 막지 않는다.
        w.ui("edit.begin"); w.ui("edit.assign", "cell" to 11, "actionId" to "blender.xray"); w.ui("edit.record", "cell" to 5, "label" to "화면 겹침"); w.run(100); assertNull(w.desk.host!!.recorded("Alt+Z")); w.run(200); w.ui("edit.commit"); w.run(100)
        w.desk.change { front!!.link = "none"; front!!.mode = null }; w.run(400); assertEquals("ready" to null, state()); val n = w.actions().size
        w.desk.run { w.desk.host!!.take(setOf("Alt+Z", "Ctrl+Alt+F9")) }; w.run(100); assertEquals("locked" to "chord_taken", state()); assertEquals(listOf("Alt", "Z"), xray().legend.keys, "무엇이 겹치는지 보인다")
        w.refused(w.tap("blender.xray"), "chord_taken"); assertEquals(n, w.actions().size); w.sent(w.press(5)); assertEquals("Alt+Z", w.desk.sim.executed.last().chord)
        // 연동으로 실행하면 키를 보내지 않으므로 겹쳐도 된다.
        w.desk.change { front!!.link = "on"; front!!.mode = "OBJECT" }; w.run(400); assertEquals("ready" to null, state()); w.sent(w.tap("blender.xray")); assertEquals("blender.xray", w.actions().last())
        w.desk.change { front!!.link = "none"; front!!.mode = null }; w.run(400); assertEquals("locked" to "chord_taken", state())
        w.desk.run { w.desk.host!!.take(emptySet()) }; w.run(100); assertEquals("ready" to null, state()); w.sent(w.tap("blender.xray")); assertEquals("Alt+Z", w.desk.sim.executed.last().chord)
    }

    @Test fun `연동이 있어야 하는 짝은 할 수 있을 때만 보이고 고칠 때는 늘 보인다`() {
        val w = ready(); fun edge() = w.screen.slot("blender.edge")
        w.desk.change { front!!.mode = "EDIT_MESH" }; w.run(400); assertEquals("blender.loopSelect", edge().hold?.action); w.sent(w.tap("blender.edge", "hold")); assertEquals("blender.loopSelect", w.actions().last())
        // 잠시 끊긴 것은 돌아올 수 있으므로 그대로 두고 누르면 까닭을 말한다.
        w.desk.change { front!!.link = "lost" }; w.run(400); assertEquals("blender.loopSelect", edge().hold?.action); w.refused(w.press(edge().cell, "hold"), "link_lost")
        w.desk.change { front!!.link = "none"; front!!.mode = null }; w.run(400); w.ui("mode", "id" to "mesh"); w.run(100)
        assertEquals("ready", edge().state); assertNull(edge().hold); w.refused(w.press(edge().cell, "hold"), "unknown"); w.sent(w.tap("blender.edge")); assertEquals("blender.edge", w.actions().last())
        w.ui("edit.begin"); assertEquals("blender.loopSelect", edge().hold?.action); w.ui("edit.gesture", "cell" to edge().cell, "hold" to "none", "double" to "blender.loopSelect"); assertEquals("blender.loopSelect", edge().double?.action); w.ui("edit.commit"); w.run(200)
        assertNull(edge().double); w.desk.change { front!!.link = "on"; front!!.mode = "EDIT_MESH" }; w.run(400); assertEquals("blender.loopSelect", edge().double?.action)
    }

    @Test fun `고정한 앱의 표를 다시 받지 못해도 짝은 그대로 보인다`() {
        val w = ready(); fun holds() = w.screen.deck.slots.map { it.hold?.action }
        val first = holds(); assertTrue("blender.frameAll" in first, "$first")
        w.ui("pin", "on" to true); w.desk.change { open(app("notes")) }; w.run(300); assertEquals("Notes", w.screen.deck.away!!.name); assertEquals(first, holds())
        // 다시 이어지면 컴퓨터는 앞에 있는 앱의 표만 준다. 거기 없는 동작은 못 하는 것이 아니라 모르는 것이다.
        w.desk.stop(); w.run(500); w.desk.start(); assertNotNull(w.wait(8000) { w.screen.route.target == "host-desk" }); w.run(400)
        assertEquals("Blender", w.screen.deck.app!!.name.ko); assertEquals("Notes", w.screen.deck.away!!.name); assertEquals(first, holds()); assertEquals("away", w.screen.slot("blender.move").reason?.code)
        w.ui("pin.return"); assertNotNull(w.wait(1000) { w.screen.deck.away == null }); w.desk.change { front!!.link = "on"; front!!.mode = "OBJECT" }; w.run(400); assertEquals(first, holds()); w.sent(w.tap("blender.move"))
    }

    @Test fun `앱을 여는 짝은 그 앱을 열 수 있을 때만 보인다`() {
        val w = ready(); val chrome = "open:windows:chrome"; fun hold() = w.screen.deck.slots[2].hold?.action
        w.ui("edit.begin"); w.ui("edit.gesture", "cell" to 3, "hold" to chrome, "double" to null); w.ui("edit.commit"); w.run(200); assertEquals(chrome, hold())
        w.ui("app.block", "hostId" to "host-desk", "ref" to "windows:chrome"); w.run(300); assertNull(hold()); w.refused(w.press(3, "hold"), "unknown"); assertTrue(w.actions().isEmpty())
        w.ui("edit.begin"); assertEquals(chrome, hold(), "고칠 때는 보인다"); w.ui("edit.discard")
        w.ui("app.restore", "hostId" to "host-desk", "ref" to "windows:chrome"); w.run(300); assertEquals(chrome, hold()); w.sent(w.press(3, "hold")); w.run(400); assertEquals("Chrome", w.screen.deck.app!!.name.ko)
    }

    @Test fun `연동으로만 되는 동작은 연동이 끊긴 동안 새로 깔라고 하지 않는다`() {
        val w = ready(); w.switch(w.mac); assertNotNull(w.wait(5000) { w.screen.route.target == "host-mac0" && w.screen.deck.hostId == "host-mac0" }); w.run(300)
        w.ui("edit.begin"); w.ui("edit.assign", "cell" to 2, "actionId" to "blender.maximize"); w.ui("edit.commit"); w.run(200); fun now() = w.screen.slot("blender.maximize").let { it.state to it.reason?.code }
        assertEquals("ready" to null, now()); w.mac.change { front!!.link = "lost" }; w.run(400); assertEquals("locked" to "link_lost", now()); w.refused(w.tap("blender.maximize"), "link_lost")
        w.mac.change { front!!.link = "none"; front!!.mode = null }; w.run(400); assertEquals("unsupported" to "link_needed", now())
        w.mac.change { front!!.link = "on"; front!!.mode = "OBJECT" }; w.run(400); w.sent(w.tap("blender.maximize")); assertEquals(listOf("blender.maximize"), w.actions(w.mac))
    }

    @Test fun `편집하던 앱을 처음으로 되돌리면 편집도 닫히고 지운 배열이 되살아나지 않는다`() {
        val w = ready(); val blender = "host-desk|windows:blender"
        fun kept() = w.store.load().saved.let { it.profiles[blender] to it.apps[blender] }
        fun purge(ref: String) = w.ui("app.purge", "hostId" to "host-desk", "ref" to ref)
        fun change(action: String) { w.ui("edit.begin"); w.ui("edit.assign", "cell" to 2, "actionId" to action) }
        change("blender.add"); purge("windows:chrome"); assertTrue(w.screen.edit.active, "다른 앱의 편집은 그대로다")
        w.ui("edit.commit"); w.run(200); assertNotNull(kept().first); val undo = w.screen.notice!!.action!!.id
        change("blender.join"); w.ui("edit.record", "cell" to 5, "label" to "가"); w.run(100); purge("windows:blender"); assertFalse(w.screen.edit.active); assertNull(w.screen.edit.recording); assertNull(w.screen.notice)
        w.ui("edit.commit"); w.ui("notice.action", "id" to undo); w.run(300); assertEquals(null to null, kept())
        w.ui("app.add", "hostId" to "host-desk", "ref" to "windows:blender"); w.run(400); assertEquals("blender.rotate", w.screen.deck.slots[1].actionId)
    }

    @Test fun `맞는 앱이 없는 파일에서도 설정은 고를 수 있고, 읽을 수 없는 파일은 까닭을 말한다`() {
        val w = ready(); w.ui("pref", "key" to "textScale", "value" to 1.3); w.ui("export"); val file = w.exported.single(); w.ui("pref", "key" to "textScale", "value" to 1.0)
        val some = Transfer.read(file)!!.copy(apps = listOf(Transfer.Entry("windows", "affinity", "Affinity", mapOf("composite/0/1" to Cell("affinity.undo")))))
        w.engine.imported(json.encodeToString(Transfer.serializer(), some)); w.run(200); val seen = w.screen.incoming!!; assertEquals(emptyList(), seen.layouts); assertEquals("import_app", seen.left.single().reason.code); assertEquals(Incoming.Look(textScale = 1.3), seen.prefs); assertEquals(1.0, w.screen.prefs.textScale, "고르기 전에는 바꾸지 않는다")
        w.ui("import.apply", "layouts" to JsonArray(emptyList()), "prefs" to false); assertEquals(1.0, w.screen.prefs.textScale); assertNotNull(w.screen.incoming)
        w.ui("import.apply", "layouts" to JsonArray(emptyList()), "prefs" to true); assertNull(w.screen.incoming); assertEquals("info", w.screen.notice!!.tone); assertEquals("설정을 가져왔습니다", w.screen.notice!!.text.ko); assertEquals(1.3, w.screen.prefs.textScale)
        w.engine.imported(" ".repeat(Transfer.LARGEST) + file); assertEquals("warn", w.screen.notice!!.tone); w.engine.imported(" ".repeat(Transfer.LARGEST) + file.replace("\"format\":1", "\"format\":9")); assertEquals(Reasons.short(Reason("import_invalid"), "Deck"), w.screen.notice!!.text)
    }

    @Test fun `뒤에서 쓰던 설정을 쓰지 못하면 알리고, 되면 다시 쓴다`() {
        val w = ready(); val blocked = File(dir, "deck.new.json"); assertTrue(blocked.mkdirs())
        w.ui("pref", "key" to "textScale", "value" to 1.3); w.run(10); assertEquals(Reasons.short(Reason("storage_failed"), "Deck"), w.screen.notice!!.text); assertEquals(1.3, w.screen.prefs.textScale)
        assertTrue(blocked.delete()); w.ui("pref", "key" to "haptics", "value" to false); w.relaunch(); assertEquals(1.3, w.screen.prefs.textScale); assertFalse(w.screen.prefs.haptics)
    }

    @Test fun `설정은 바로 바뀌고 껐다 켜도 남는다`() {
        val w = ready()
        assertEquals("space", w.screen.prefs.skin)
        for (style in listOf("aurora", "space", "silver")) {
            w.ui("pref", "key" to "skin", "value" to style)
            assertEquals(style, w.screen.prefs.skin)
        }
        w.ui("pref", "key" to "skin", "value" to "missing")
        assertEquals("silver", w.screen.prefs.skin)
        assertEquals("preset", w.screen.prefs.theme); assertFalse(w.screen.prefs.legends)
        w.ui("pref", "key" to "theme", "value" to "dark"); w.ui("pref", "key" to "legends", "value" to true); assertEquals("dark", w.screen.prefs.theme); assertTrue(w.screen.prefs.legends)
        w.ui("pref", "key" to "theme", "value" to "neon"); w.ui("pref", "key" to "legends", "value" to "yes"); w.ui("pref", "key" to "textScale", "value" to 9); w.ui("pref", "key" to "nope", "value" to 1)
        assertEquals("dark", w.screen.prefs.theme); assertTrue(w.screen.prefs.legends); assertEquals(1.0, w.screen.prefs.textScale)
        w.relaunch(); assertNotNull(w.wait(4000) { w.screen.deck.hostId != null }); assertEquals("silver", w.screen.prefs.skin); assertEquals("dark", w.screen.prefs.theme); assertTrue(w.screen.prefs.legends)
    }

    @Test fun `기기는 지금 적용할 설정과 이어진 컴퓨터가 있는지를 안다`() {
        val w = ready()
        assertTrue(w.linked)
        assertEquals(0, w.applied.dimAfterMin, "설치 직후에는 화면을 어둡게 하지 않는다")
        w.ui("pref", "key" to "dimAfterMin", "value" to 5); assertEquals(5, w.applied.dimAfterMin)
        w.ui("pref", "key" to "dimAfterMin", "value" to 0); assertEquals(0, w.applied.dimAfterMin)
        w.ui("pref", "key" to "theme", "value" to "light"); assertEquals("light", w.applied.theme); assertEquals(w.screen.prefs, w.applied)
        w.mac.stop(); w.run(5000); assertTrue(w.linked, "한 대라도 이어져 있다")
        w.desk.stop(); w.run(5000); assertFalse(w.linked)
        w.desk.start(); assertNotNull(w.wait(8000) { w.linked })
    }

    @Test fun `엔진이 다시 시작하면 앞의 엔진이 켜 둔 카메라와 찾기를 끈다`() {
        val w = ready()
        w.ui("pair.open"); w.ui("pair.scan"); assertTrue(w.scanning); assertTrue(w.searching); assertTrue(w.linked)
        w.recover(); assertFalse(w.scanning); assertFalse(w.linked); assertEquals("restarted", w.screen.notice?.id?.let { "restarted" })
        assertNotNull(w.wait(5000) { w.screen.hosts.all { it.link == "up" } }); w.run(200); assertFalse(w.searching); assertTrue(w.linked)
    }

    @Test fun `측정 공유를 끄면 직전 기록도 버리지만 작업 알림만으로는 지우지 않는다`() {
        val w = ready(); w.run(1600)
        fun cpu() = w.screen.monitor.hosts["host-desk"]?.history?.cpu?.filterNotNull()
        assertNotNull(cpu()); w.desk.host!!.observed(emptyList(), emptyList()); w.run(200); assertNotNull(cpu())
        w.bend = { text, up -> if (!up && "\"metrics\"" in text) """{"t":"info"}""" else text }
        w.run(1400); assertNull(cpu())
        w.bend = null; assertNotNull(w.wait(2000) { cpu() != null }); assertEquals(1, cpu()?.size)
    }

    @Test fun `부하와 작업을 보여 주고 화면이 꺼지면 묻지 않는다`() {
        val w = ready()
        w.desk.host!!.observed(listOf(Job("j1", "Blender", "render", "running", 30, 120, "frame", 60_000, 0)), listOf(Node("n1", "NAS", "ok", 62, null, 0))); w.run(1500)
        assertNotNull(w.screen.monitor.hosts["host-desk"]?.cpu); assertEquals("NAS", w.screen.monitor.nodes.single().name); assertEquals(30, w.screen.jobs.single().done)
        w.engine.visible(false); w.run(500); assertNull(w.screen.route.target)
        var info = 0; w.heard = { _, text -> if ("\"metrics\"" in text) info++ }; w.run(5000); assertEquals(0, info)
        w.engine.visible(true); assertNotNull(w.wait(3000) { w.screen.route.target == "host-desk" })
    }

    @Test fun `화면이 꺼진 동안 끊기면 다시 걸지 않다가 켜지는 순간 건다`() {
        val w = ready(); w.engine.visible(false); w.run(500); assertTrue(w.pcs.all { it.links.size == 1 }, "이어진 것은 그대로 둔다")
        w.pcs.forEach { p -> p.links.toList().forEach { it.cut() } }; w.run(60_000); assertTrue(w.pcs.all { it.links.isEmpty() })
        w.engine.visible(true); val back = assertNotNull(w.wait(3000) { w.screen.route.target == "host-desk" }); assertTrue(back < 800, "$back ms")
    }

    @Test fun `기기가 잠든 사이에 죽은 연결은 켜지는 순간 버리고 새로 건다`() {
        val w = ready(); w.engine.visible(false); w.run(200)
        // 태블릿이 통째로 잠들었다. 그 사이의 시계 말고는 아무것도 듣지 못했다.
        w.pcs.forEach { p -> p.links.toList().forEach { it.vanish() } }; w.now += 30_000
        w.engine.visible(true); val back = assertNotNull(w.wait(3000) { w.screen.route.target == "host-desk" }); assertTrue(back < 800, "$back ms")
    }

    @Test fun `네트워크가 바뀌면 조용해질 때까지 기다리지 않는다`() {
        val w = ready(); w.pcs.forEach { p -> p.links.toList().forEach { it.vanish() } }
        w.engine.network(true); val back = assertNotNull(w.wait(3000) { w.screen.route.target == null }) + assertNotNull(w.wait(3000) { w.screen.route.target == "host-desk" }); assertTrue(back < 800, "$back ms")
        w.engine.network(false); assertTrue(w.screen.hosts.none { it.link == "up" }); w.engine.network(true); assertNotNull(w.wait(2000) { w.screen.route.target == "host-desk" })
    }

    @Test fun `잠든 컴퓨터는 깨우라고 하고, 떠난 컴퓨터를 잇는 중이라고 하지 않는다`() {
        val w = ready(); w.desk.run { w.desk.host!!.shutdown("asleep"); w.desk.online = false }; w.run(100); assertEquals("down", w.screen.hosts[0].link)
        w.run(4000); assertEquals("host_asleep", w.screen.route.reason?.code); assertEquals("Windows", w.screen.route.reason?.params?.get("host"))
        w.desk.online = true; assertNotNull(w.wait(5000) { w.screen.route.target == "host-desk" })
        w.desk.run { w.desk.host!!.shutdown("shutdown"); w.desk.online = false }; w.run(100); assertEquals("down", w.screen.hosts[0].link); w.run(4000); assertEquals("target_unreachable", w.screen.route.reason?.code, "꺼진 것은 잠든 것이 아니다")
    }

    @Test fun `작업의 경과 시간과 장비의 나이는 보내는 순간의 값이다`() {
        val w = ready()
        fun near(want: Long, got: Long?) = assertTrue(got != null && got in want - 50..want + 400, "$want: $got")          // 오는 데 걸린 시간은 알 수 없다.
        w.desk.host!!.observed(listOf(Job("j1", "Blender", "render", "running", 30, 120, "frame", 60_000, 2000), Job("j2", "Blender", "render", "done", 9, 9, "frame", 9000, 7000)), listOf(Node("n1", "NAS", "ok", 62, null, 1000), Node("n2", "서버", "unknown", null, null, null)))
        w.run(5000); w.ui("ready")
        near(67_000, w.screen.jobs.first { it.id.endsWith("j1") }.elapsedMs); assertEquals(9000, w.screen.jobs.first { it.id.endsWith("j2") }.elapsedMs, "끝난 작업의 시간은 늘지 않는다")
        near(6000, w.screen.monitor.nodes.first { it.name == "NAS" }.ageMs); assertNull(w.screen.monitor.nodes.first { it.name == "서버" }.ageMs)
        // 끊겼다 다시 이어진 태블릿에도 처음 살핀 때부터 센다.
        w.desk.links.toList().forEach { it.cut() }; w.run(100)
        w.ui("ready"); assertEquals("stale", w.screen.jobs.first { it.id.endsWith("j1") }.state)
        assertNotNull(w.wait(4000) { w.screen.jobs.any { it.id.endsWith("j1") && it.state == "running" } }); w.ui("ready")
        val passed = w.screen.monitor.nodes.first { it.name == "NAS" }.ageMs!! - 1000; assertTrue(passed >= 5100, "$passed"); near(62_000 + passed, w.screen.jobs.first { it.id.endsWith("j1") }.elapsedMs)
    }

    @Test fun `알림은 하나만, 정한 시간 뒤 사라진다`() {
        val w = ready()
        val prior = w.screen.notice?.id
        w.ui("app.exclude", "hostId" to "host-desk", "ref" to "windows:chrome")
        assertEquals(prior, w.screen.notice?.id, "컴퓨터의 응답이 오기 전에는 성공을 알리지 않는다")
        assertNotNull(w.wait(1500) { w.screen.library.apps.any { it.ref == "windows:chrome" && it.state == "excluded" } })
        val first = w.screen.notice!!
        w.ui("app.block", "hostId" to "host-desk", "ref" to "windows:chrome")
        assertNotNull(w.wait(1500) { w.screen.library.apps.any { it.ref == "windows:chrome" && it.state == "blocked" } })
        val second = w.screen.notice!!; assertNotEquals(first.id, second.id)
        w.ui("notice.action", "id" to first.id); assertEquals(second.id, w.screen.notice!!.id, "지나간 알림의 버튼은 아무 일도 하지 않는다")
        w.run(second.ttlMs + 10); assertNull(w.screen.notice)
    }

    @Test fun `보기 전용으로 바꾼 태블릿은 아무것도 보내지 못한다`() {
        val w = ready()
        w.desk.host!!.role("tablet-0001", "observe"); val told = assertNotNull(w.wait(2000) { w.screen.route.reason?.code == "observe_only" }); assertTrue(told < 1000, "$told ms")
        w.run(3000); assertEquals("observe_only", w.screen.route.reason?.code); assertNull(w.screen.route.target)
        w.desk.host!!.role("tablet-0001", "control"); assertNotNull(w.wait(4000) { w.screen.route.target == "host-desk" })
    }

    // ── 핵심 리뷰에서 나온 자리 ──

    @Test fun `연결이 잠깐 늦어지면 입력을 막고 같은 컴퓨터에서 다시 연다`() {
        val w = ready()
        w.switch(w.mac); assertNotNull(w.wait(2000) { w.screen.route.target == "host-mac0" })
        w.run(400)
        w.stalledUntil = w.now + 1600
        w.run(900)
        assertNull(w.screen.route.target)
        assertNotNull(w.wait(7000) { w.screen.route.target == "host-mac0" })
        assertNull(w.mac.sim.asked)
    }

    @Test fun `순번이 빠진 사이에 다른 컴퓨터를 골라도 막히지 않는다`() {
        for (latency in listOf(2L..5L, 30L..35L, 90L..120L)) for (gap in listOf(0L, 40L, 100L, 400L, 900L)) {
            val w = World(1, File(dir, "$latency-$gap")).ready()
            w.switch(w.mac); assertNotNull(w.wait(1000) { w.target === w.mac }); w.run(25); w.delay = latency
            w.engine.javaClass.getDeclaredField("hosts").run { isAccessible = true; get(w.engine) as Map<*, *> }["host-desk"]!!.let { h -> h.javaClass.getDeclaredField("seq").run { isAccessible = true; setLong(h, getLong(h) - 1) } }
            w.desk.change { volume = 55 }; w.run(40); w.run(gap); w.switch(w.desk)
            val took = assertNotNull(w.wait(8000) { w.screen.route.target == "host-desk" }, "$latency $gap ${w.screen.route}"); assertTrue(took < 3500, "$latency $gap: $took ms")
        }
    }

    @Test fun `보기만 하는 컴퓨터는 고르거나 설정을 바꿀 수 없고 이유를 말한다`() {
        val w = world(); w.desk.hub(true, 0); w.boot(); w.pair(w.desk); w.pair(w.mac); w.mac.host!!.role("tablet-0001", "observe"); assertNotNull(w.wait(6000) { w.run(300); w.screen.hosts.all { it.link == "up" } })
        assertFalse(w.screen.hosts.single { it.id == "host-mac0" }.control)
        w.switch(w.mac); w.run(500); assertEquals("host-desk", w.screen.route.target)
        for (t in listOf("app.add", "app.exclude", "app.block", "app.purge")) { w.ui(t, "hostId" to "host-mac0", "ref" to "macos:chrome"); assertEquals("MacBook에서 이 태블릿은 보기 전용입니다", w.screen.notice!!.text.ko, t); w.ui("notice.close", "id" to w.screen.notice!!.id) }
        w.run(300); assertFalse("macos:chrome" in w.mac.saved.apps); w.ui("app.add", "hostId" to "host-desk", "ref" to "windows:chrome"); w.run(300); assertEquals("active", w.desk.saved.apps["windows:chrome"])
    }

    @Test fun `기록한 단축키는 컴퓨터가 꺼져 있어도 내보낸다`() {
        val w = ready()
        w.ui("edit.begin"); w.ui("edit.record", "cell" to 5, "label" to "합치기"); w.run(100); w.desk.host!!.recorded("Ctrl+J"); w.run(100); w.ui("edit.commit"); w.run(100)
        w.desk.change { open(app("chrome")) }; w.run(300); w.relaunch(); assertNotNull(w.wait(4000) { w.screen.deck.app?.name?.ko == "Chrome" })
        fun blender() = Transfer.read(w.exported.last())!!.apps.first { it.pack == "blender" }
        w.ui("export"); assertEquals(listOf("Ctrl+J" to "합치기"), blender().shortcuts.map { it.chord to it.label }); assertTrue("object/0/5" in blender().cells)
        w.desk.stop(); w.mac.stop(); w.relaunch(); w.run(500); w.ui("export"); assertEquals("Ctrl+J", blender().shortcuts.single().chord)
        // 앱을 지우면 기억해 둔 단축키도 함께 지운다.
        w.desk.start(); assertNotNull(w.wait(6000) { w.screen.hosts[0].link == "up" }); w.run(300); w.ui("app.purge", "hostId" to "host-desk", "ref" to "windows:blender"); w.run(200); assertTrue(w.store.load().saved.keys.isEmpty())
    }

    @Test fun `두 대에서 한 대로 줄여도 계속 쓴다`() {
        val w = ready(); w.ui("host.forget", "hostId" to "host-mac0"); w.desk.hub(false, 0)
        assertNotNull(w.wait(4000) { w.screen.route.target == "host-desk" }, "${w.screen.route}"); w.run(5000); w.sent(w.tap("blender.move"))
        assertEquals(1, w.screen.hosts.size)
    }

    @Test fun `앱 목록이 덜 왔거나 순서가 어긋나면 앞의 목록을 쓴다`() {
        val w = ready(); w.ui("pin", "on" to true); w.run(300); val before = w.screen.library.apps
        val events = w.desk.links.single().let { l -> l.javaClass.getDeclaredField("events").run { isAccessible = true; get(l) as SocketEvents } }
        fun list(rev: Int, part: Int, parts: Int) = events.text(HostWire.write(FromHost.Apps(rev, part, parts, emptyList())))
        list(99, 2, 2); list(99, 1, 2); list(98, 2, 2); list(97, 1, 5000); list(97, 3, 2); w.run(300)
        assertTrue(w.screen.deck.pinned); assertEquals(before, w.screen.library.apps)
        list(100, 1, 2); list(100, 2, 2); w.run(300); assertFalse(w.screen.deck.pinned); assertTrue(w.screen.library.apps.none { it.running })
    }

    @Test fun `앱을 아주 많이 바꿔도 공통 배열이 남는다`() {
        val w = ready()
        w.desk.sim.installed = w.desk.sim.installed + (1..80).map { Seen("windows:app$it", "App$it", "chrome", true) }; w.desk.run { w.desk.host!!.appsChanged() }; w.run(100)
        for (i in 1..80) { w.ui("app.add", "hostId" to "host-desk", "ref" to "windows:app$i"); w.desk.change { open(SimPc.Window("windows:app$i", "App$i", "chrome")) }; w.run(20) }
        w.desk.change { open(app("notes")) }; w.run(300); w.sent(w.tap("common.save"))
    }

    @Test fun `잠든다고 하면 답을 기다리지 않고 바로 잠근다`() {
        val w = ready()
        val events = w.desk.links.single().let { l -> l.javaClass.getDeclaredField("events").run { isAccessible = true; get(l) as SocketEvents } }
        events.text(HostWire.write(FromHost.Bye("asleep"))); assertNull(w.screen.route.target); assertTrue(w.screen.deck.slots.none { it.state == "ready" })
    }

    @Test fun `기록하는 동안 컴퓨터가 답을 잃어버려도 창이 닫힌다`() {
        val w = ready(); w.ui("edit.begin"); w.ui("edit.record", "cell" to 5, "label" to "가"); w.run(100); assertEquals("waiting", w.screen.edit.recording!!.state)
        w.desk.host!!.javaClass.getDeclaredField("recording").run { isAccessible = true; set(w.desk.host, null) }
        w.run(Limits.RECORD + Limits.RESULT + 200); assertEquals("failed", w.screen.edit.recording!!.state); assertEquals("rec_timeout", w.screen.edit.recording!!.reason?.code)
        w.ui("edit.record", "cell" to 5, "label" to "나"); w.run(100); assertNull(w.desk.host!!.recorded("Ctrl+J")); w.run(100); assertEquals("done", w.screen.edit.recording!!.state)
    }

    @Test fun `길게 눌러야 하는 동작은 두 번 누르기로 몰래 실행되지 않는다`() {
        val w = ready(); val undo = w.screen.slot("blender.undo").cell
        w.ui("edit.begin"); w.ui("edit.gesture", "cell" to undo, "hold" to "none", "double" to "blender.render"); w.ui("edit.commit"); w.run(100)
        assertNull(w.screen.deck.slots[undo - 1].double); w.refused(w.press(undo, "double"), "unknown"); assertTrue(w.actions().isEmpty())
    }

    @Test fun `엔진이 다시 시작하면 저장하지 않은 편집이 사라졌다고 알린다`() {
        val w = ready(); val e = Engine(object : Identity { override val id = "tablet-0001"; override val publicKey = ByteArray(1); override fun sign(data: ByteArray) = ByteArray(1) }, { _, _, _ -> object : Socket { override fun send(text: String) {}; override fun close() {} } }, w.store, w.device)
        w.screen.clear(); e.start(again = true); e.intent("""{"t":"ready"}"""); assertEquals("오류로 앱을 다시 시작했습니다", w.screen.notice!!.text.ko)
        // 사용자가 닫을 때까지 둔다.
        assertEquals(0, w.screen.notice!!.ttlMs); w.now += 60_000; e.tick(); assertNotNull(w.screen.notice); e.intent("""{"t":"notice.close","id":"${w.screen.notice!!.id}"}"""); assertNull(w.screen.notice)
    }

    @Test fun `다른 컴퓨터를 고르면 공유 스피커를 기다리지 않고 그쪽의 현재 출력을 쓴다`() {
        val w = ready()
        w.mac.change { desktopSpeaker = false }
        w.switch(w.mac); assertNotNull(w.wait(1000) { w.screen.audio.hostId == "host-mac0" })
        assertEquals("ready", w.screen.audio.output.state)
        assertEquals("Built-in", w.screen.audio.output.name)
        assertFalse(w.screen.audio.output.shared)
        assertNull(w.screen.audio.output.reason)
    }

    private companion object {
        const val OBS = "windows:obs64"
        /** 사용량을 읽을 컴퓨터가 없을 때와 있을 때 기본 덱의 첫 줄 */
        val SPARE = listOf("common.folder", "common.search", "common.lock", "common.windows")
        val TRIO = listOf("agent:claude", "agent:codex", "agent:gemini", "common.windows")
    }
}
