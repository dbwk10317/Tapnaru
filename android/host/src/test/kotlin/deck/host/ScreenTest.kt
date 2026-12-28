package deck.host

import deck.core.*
import kotlinx.serialization.json.*
import java.security.KeyPairGenerator
import java.security.Signature
import java.security.spec.ECGenParameterSpec
import kotlin.random.Random
import kotlin.test.*

/** 컴퓨터 창이 사실만 보여 주는가. 그 창에서 온 뜻이 제자리로 가는가. */
class ScreenTest {
    private var now = 1_000L
    private val sim = SimPc("host-desk", "windows", "PC", { now }, Random(3))
    private val spki = "s".repeat(43)
    private var saved = HostSaved()
    private val host = Host(sim, spki, saved) { saved = it }
    private val screen = HostScreen(host, sim)
    private val key = KeyPairGenerator.getInstance("EC").run { initialize(ECGenParameterSpec("secp256r1")); generateKeyPair() }

    private inner class Tablet(on: Host = host) : Socket {
        val heard = ArrayList<FromHost>(); var closed = false
        val session = on.connect(this)
        override fun send(text: String) { heard += FromHost.read(text)!! }
        override fun close() { closed = true }
        fun say(m: ToHost) = session.text(ToHost.write(m))
        private fun sign(vararg lines: String) = Proof.encode(Signature.getInstance("SHA256withECDSA").run { initSign(key.private); update(lines.joinToString("\n").toByteArray()); sign() })
        private val nonce get() = (heard.first() as FromHost.Challenge).nonce
        fun pair(token: String?) = say(ToHost.Pair(VERSION, "tablet-1", "내 태블릿", "1", Proof.encode(key.public.encoded), token, sign("deck.1 pair", "host-desk", "tablet-1", nonce, spki, token ?: "")))
        fun hello() = say(ToHost.Hello(VERSION, "tablet-1", "내 태블릿", "1", sign("deck.1 hello", "host-desk", "tablet-1", nonce, spki)))
        inline fun <reified T> last() = heard.filterIsInstance<T>().last()
        fun lease(epoch: Int, basis: String) { say(ToHost.LeaseRequest(epoch, basis)); heard.filterIsInstance<FromHost.LeaseChallenge>().lastOrNull()?.let { say(ToHost.LeaseAnswer(epoch, it.nonce)) } }
        fun act(id: Int, epoch: Int, action: String) { val f = heard.filterIsInstance<FromHost.Context>().mapNotNull { it.focus }.last(); say(ToHost.Action(id, epoch, last<FromHost.LeaseChallenge>().nonce, action, f.epoch, f.modeEpoch, f.map)) }
        val results get() = heard.filterIsInstance<FromHost.ActionResult>().filter { it.id > 0 }
    }
    private fun intent(t: String, vararg p: Pair<String, Any>) = assertTrue(screen.intent(JsonObject(mapOf("t" to JsonPrimitive(t)) + p.associate { (k, v) -> k to if (v is Boolean) JsonPrimitive(v) else JsonPrimitive(v as String) })))
    private fun section(name: String) = screen.whole().getValue(name)
    private fun text(path: String) = path.split('.').fold<String, JsonElement?>(screen.whole()) { e, k -> if (e is JsonArray) e[k.toInt()] else (e as? JsonObject)?.get(k) }.let { it?.jsonPrimitive?.contentOrNull }
    private fun registered(): Tablet { intent("pair.open"); Tablet().pair(text("pairing.link")!!.substringAfter("&t=")); intent("pair.close"); return Tablet().also { it.hello() } }
    private val log get() = section("log").jsonArray.map { it.jsonObject.getValue("text").jsonObject.getValue("ko").jsonPrimitive.content }

    @Test fun `등록 창은 열림, 비교, 끝을 차례로 보인다`() {
        assertEquals("closed", text("pairing.step")); assertEquals("none", text("status.control")); assertEquals(JsonNull, section("status").jsonObject["tablet"])
        intent("pair.open"); assertEquals("open", text("pairing.step")); assertEquals("120000", text("pairing.expiresInMs")); now += 500; assertEquals("119500", text("pairing.expiresInMs"))
        val link = text("pairing.link"); intent("pair.open"); assertEquals(link, text("pairing.link"), "두 번 눌러도 태블릿이 읽고 있던 QR이 그대로다"); assertEquals("119500", text("pairing.expiresInMs"))
        val t = Tablet(); t.pair(null); t.say(ToHost.PairNonce("nonce-of-tablet")); assertEquals("compare", text("pairing.step")); assertEquals("내 태블릿", text("pairing.tablet"))
        val code = (sim.asked as Ask.Compare).code; assertEquals(code, text("pairing.code")); assertNull(text("pairing.link"), "비교하는 동안에는 QR을 보이지 않는다"); intent("pair.open"); assertEquals(code, text("pairing.code"), "비교하던 숫자도 그대로다")
        assertEquals("false", text("pairing.matched")); intent("pair.match", "same" to true); assertEquals("compare", text("pairing.step")); assertEquals("true", text("pairing.matched"), "태블릿의 답을 기다린다")
        t.say(ToHost.PairAccept); assertEquals("done", text("pairing.step")); assertEquals("false", text("pairing.matched")); assertEquals("control", text("tablets.0.role")); intent("pair.close"); assertEquals("closed", text("pairing.step"))
        intent("pair.open"); now += 120_000; host.tick(); assertEquals("failed", text("pairing.step")); assertEquals("pair_expired", text("pairing.reason.code"))
        assertEquals(listOf("등록 실패", "내 태블릿 등록"), log)
    }

    @Test fun `제어 상태는 자격을 그대로 따른다`() {
        val t = registered(); assertEquals("elsewhere", text("status.control")); assertEquals("not_calibrated", text("status.reason.code")); assertEquals("up", text("status.tablet.link"))
        t.lease(1, "single"); assertEquals("here", text("status.control")); assertNull(text("status.reason.code"))
        intent("control.pause", "on" to true); assertEquals("paused", text("status.control")); intent("control.pause", "on" to false); assertEquals("elsewhere", text("status.control"))
        t.lease(2, "manual"); assertEquals("elsewhere", text("status.control")); assertEquals("Shift", text("confirm.key")); assertEquals(Ask.Confirm("내 태블릿", "Shift"), sim.asked)
        host.tapped(null); assertEquals("manual", text("status.control")); assertEquals(JsonNull, section("confirm"))
        t.session.closed(); assertEquals("none", text("status.control")); assertEquals("down", text("tablets.0.link")); assertNotNull(text("tablets.0.lastSeenAt"))
        assertEquals(listOf("내 태블릿 연결 끊김", "내 태블릿 제어 종료", "내 태블릿 제어 시작", "태블릿 입력 재개", "내 태블릿 제어 종료", "태블릿 입력 일시 정지", "내 태블릿 제어 시작", "내 태블릿 연결", "내 태블릿 등록").toSet(), log.toSet())
        assertEquals("host_paused", section("log").jsonArray.map { it.jsonObject }.last { it.getValue("text").jsonObject.getValue("ko").jsonPrimitive.content == "내 태블릿 제어 종료" }.getValue("reason").jsonObject.getValue("code").jsonPrimitive.content)
    }

    @Test fun `기록 창에서는 보인 조합만 저장하고 Enter와 Esc로 끝낸다`() {
        val t = registered(); intent("app.state", "ref" to "windows:blender", "state" to "active")
        t.say(ToHost.Record(1, "windows:blender", "합치기")); assertEquals("waiting", text("recorder.state")); intent("recorder.accept"); assertEquals("waiting", text("recorder.state"), "누르기 전에는 저장할 것이 없다")
        host.captured("Ctrl"); assertEquals("rejected", text("recorder.state")); assertEquals("rec_modifier_only", text("recorder.reason.code"))
        host.captured("Alt+F4"); assertEquals("rec_os_combo", text("recorder.reason.code")); intent("recorder.accept"); assertEquals("rejected", text("recorder.state")); assertTrue(saved.user.isEmpty())
        host.captured("Ctrl+J"); assertEquals("captured", text("recorder.state")); assertEquals("Ctrl", text("recorder.legend.keys.0")); host.captured("Enter")
        assertEquals("saved", t.last<FromHost.RecordState>().state); assertEquals(UserKey("windows:blender", "Ctrl+J", "합치기"), saved.user.values.single()); assertEquals("1", screen.whole().getValue("apps").jsonArray.map { it.jsonObject }.single { it.getValue("ref").jsonPrimitive.content == "windows:blender" }.getValue("customKeys").jsonPrimitive.content)
        t.say(ToHost.Record(2, null, "그만")); assertEquals("모든 앱", text("recorder.app")); host.captured("Enter"); assertEquals("captured", text("recorder.state"), "Enter 자체도 기록할 수 있다"); host.captured("Esc"); assertEquals("denied", t.last<FromHost.RecordState>().state)
        assertEquals(1, saved.user.size); assertEquals(JsonNull, section("recorder"))
    }

    @Test fun `기록한 단축키를 창에서 지우면 태블릿에서도 쓸 수 없다`() {
        sim.open(SimPc.Window("windows:blender", "Blender", "blender")); val t = registered(); intent("app.state", "ref" to "windows:blender", "state" to "active")
        for ((ref, chord) in listOf("windows:blender" to "Ctrl+J", null to "F6")) { t.say(ToHost.Record(1, ref, "새 키 $chord")); host.captured(chord); host.captured("Enter") }
        val (own, any) = saved.user.keys.toList(); assertEquals(listOf("Blender", "모든 앱"), listOf(text("shortcuts.0.app"), text("shortcuts.1.app"))); assertEquals("windows:blender", text("shortcuts.0.ref")); assertNull(text("shortcuts.1.ref"))
        assertEquals(own, text("shortcuts.0.id")); assertEquals("새 키 Ctrl+J", text("shortcuts.0.label")); assertEquals("J", text("shortcuts.0.legend.keys.1"))
        t.lease(1, "single"); t.act(1, 1, own); assertEquals("sent", t.results.last().state); assertTrue(own in t.last<FromHost.ActionMap>().items)
        intent("shortcut.remove", "id" to own); assertEquals(setOf(any), saved.user.keys); assertFalse(own in t.last<FromHost.ActionMap>().items); assertTrue(any in t.last<FromHost.ActionMap>().items)
        t.act(2, 1, own); assertEquals("not_approved", t.results.last().code); t.act(3, 1, any); assertEquals("sent", t.results.last().state); assertEquals("단축키 삭제 · 새 키 Ctrl+J", log[2])
        intent("shortcut.remove", "id" to own); intent("shortcut.remove", "id" to "blender.move"); assertEquals(1, saved.user.size); assertEquals("0", text("apps.0.customKeys"))
    }

    @Test fun `단축키는 정한 수까지만 저장하고 그때도 표는 한 메시지에 담긴다`() {
        val long = "Ctrl+Alt+Shift+PageDown"; fun id(i: Int) = "user." + "x".repeat(60) + "%03d".format(i)
        fun full(label: String) = HostSaved(apps = mapOf("windows:blender" to "active"), user = (0 until Limits.SHORTCUTS - 1).associate { id(it) to UserKey("windows:blender", long, label) }, proposals = mapOf(id(999) to UserKey(null, long, label)))
        for (label in listOf("가".repeat(24), "😀".repeat(12), "\"".repeat(24))) {
            val size = Packs.all.values.maxOf { p -> val k = Keymap(Os.WINDOWS); full(label).user.forEach { (n, u) -> k.user[n] = u.copy(ref = null) }; HostWire.write(FromHost.ActionMap("windows:" + "r".repeat(120), 1_000_000, k.items(Focus.App("x", "x", p.id, "active"), true))).toByteArray().size }
            assertTrue(size < Limits.MESSAGE_BYTES * 95 / 100, "$size")
        }
        val h = Host(sim, spki, full("키").copy(tablets = listOf(PairedTablet("tablet-1", "내 태블릿", Proof.encode(key.public.encoded), "control")))) { saved = it }
        val t = Tablet(h); t.hello(); t.say(ToHost.Record(1, null, "하나 더")); assertEquals("rec_full", t.last<FromHost.RecordState>().code); assertNull(h.recording)
        t.say(ToHost.ShortcutPropose(listOf(ToHost.ShortcutPropose.Item("user.more", null, null, "F7", "더")))); assertEquals(setOf("user.more"), h.saved.proposals.keys, "승인을 기다리는 것끼리 자리를 나눈다")
        h.approve("user.more", true); assertEquals(Limits.SHORTCUTS, h.saved.user.size); h.forget(id(0)); t.say(ToHost.Record(2, null, "하나 더")); assertEquals("waiting", t.last<FromHost.RecordState>().state)
    }

    @Test fun `앱이 나중에 답한 결과를 한 번만 전한다`() {
        val w = sim.open(SimPc.Window("windows:blender", "Blender", "blender", "on", "OBJECT")); val t = registered(); intent("app.state", "ref" to "windows:blender", "state" to "active")
        val linked = t.last<FromHost.ActionMap>().items.entries.first { it.value.via == "link" }.key
        t.lease(1, "single"); sim.slow = true; t.act(1, 1, linked); assertTrue(t.results.isEmpty()); t.act(1, 1, linked); assertTrue(t.results.isEmpty(), "아직 답이 없는 명령을 다시 실행하지 않는다"); assertEquals(1, sim.executed.size)
        sim.late[0](); sim.late[0](); assertEquals(listOf("done"), t.results.map { it.state }); t.act(1, 1, linked); assertEquals(2, t.results.size); assertEquals(1, sim.executed.size)
        t.act(2, 1, linked); val count = t.heard.size; t.session.closed(); sim.late[1](); assertEquals(count, t.heard.size, "끊긴 연결에는 아무 말도 하지 않는다"); assertEquals("Blender", w.name)
    }

    @Test fun `글자 단축키를 보내기 직전에만 입력 상태를 정확히 묻는다`() {
        val asked = ArrayList<Boolean>(); val watched = object : Machine by sim { override fun input(exact: Boolean) = sim.input(exact).also { asked += exact } }
        val h = Host(watched, spki, HostSaved(tablets = listOf(PairedTablet("tablet-1", "내 태블릿", Proof.encode(key.public.encoded), "control")), apps = mapOf("windows:blender" to "active"))) {}
        sim.open(SimPc.Window("windows:blender", "Blender", "blender")); h.changed(); assertFalse(h.typing, "보는 태블릿이 없으면 살피지 않는다")
        val heard = ArrayList<FromHost>(); val s = h.connect(object : Socket { override fun send(text: String) { heard += FromHost.read(text)!! }; override fun close() {} })
        val nonce = (heard.first() as FromHost.Challenge).nonce
        s.text(ToHost.write(ToHost.Hello(VERSION, "tablet-1", "내 태블릿", "1", Proof.encode(Signature.getInstance("SHA256withECDSA").run { initSign(key.private); update("deck.1 hello\nhost-desk\ntablet-1\n$nonce\n$spki".toByteArray()); sign() }))))
        assertTrue(h.typing); s.text(ToHost.write(ToHost.LeaseRequest(1, "single"))); val n = heard.filterIsInstance<FromHost.LeaseChallenge>().last().nonce; s.text(ToHost.write(ToHost.LeaseAnswer(1, n)))
        fun act(id: Int, action: String): Boolean { val f = heard.filterIsInstance<FromHost.Context>().mapNotNull { it.focus }.last(); asked.clear(); s.text(ToHost.write(ToHost.Action(id, 1, n, action, f.epoch, f.modeEpoch, f.map))); return asked.any { it } }
        assertFalse(act(1, "common.save")); assertTrue(act(2, "blender.move")); assertFalse(act(3, "host.volume")); assertFalse(act(4, "blender.none"))
        sim.open(SimPc.Window("windows:chrome", "Chrome", "chrome")); h.changed(); assertFalse(h.typing)
    }

    @Test fun agentReadings() {
        assertEquals(JsonArray(emptyList()), screen.whole()["agents"])
        host.usage(listOf(Agent("claude", 200, listOf(Agent.Limit(300, null, 36, 5000)))))
        assertNull(screen.patch(all = false))
        now += 1250
        val patch = screen.patch()!!
        assertEquals(setOf("agents"), patch.keys)
        val read = patch.getValue("agents").jsonArray.single().jsonObject
        assertEquals(1450, read.getValue("ageMs").jsonPrimitive.int)
        assertEquals(3750, read.getValue("limits").jsonArray.single().jsonObject.getValue("leftMs").jsonPrimitive.int)
        now += 4000
        assertNull(screen.patch())
        val current = screen.whole().getValue("agents").jsonArray.single().jsonObject
        assertEquals(0, current.getValue("limits").jsonArray.single().jsonObject.getValue("used").jsonPrimitive.int)
        host.usage(emptyList())
        assertEquals(JsonArray(emptyList()), screen.patch()!!["agents"])
    }

    @Test fun `달라진 구획만 보내고 시간만 흐른 것은 보내지 않는다`() {
        assertEquals(setOf("status", "devices", "pairing", "tablets", "apps", "approvals", "shortcuts", "recorder", "confirm", "log", "agents"), screen.patch()!!.keys); assertNull(screen.patch())
        intent("pair.open"); assertEquals(setOf("pairing"), screen.patch()!!.keys); now += 3000; assertNull(screen.patch())
        assertFalse(screen.intent(JsonObject(mapOf("t" to JsonPrimitive("quit"))))); intent("tablet.role", "id" to "none", "role" to "control"); intent("app.state", "ref" to "windows:notes", "state" to "nonsense"); assertNull(screen.patch()); assertEquals(GIVEN, saved.apps.keys)
    }

    @Test fun `전체를 받은 창에는 그 뒤에 달라진 것을 빠짐없이 보낸다`() {
        intent("app.state", "ref" to "windows:blender", "state" to "active"); val first = screen.whole(); assertNull(screen.patch(), "방금 다 보냈다")
        // 창이 닫힌 사이에 바뀌었다가, 다시 연 뒤에 처음으로 돌아왔다. 처음과 같다고 보내지 않으면 창에는 바뀐 것이 남는다.
        intent("app.state", "ref" to "windows:blender", "state" to "blocked"); intent("pair.open"); val second = screen.whole(); assertNotEquals(first["apps"], second["apps"]); assertNull(screen.patch())
        intent("app.state", "ref" to "windows:blender", "state" to "active"); intent("pair.close"); val back = screen.patch()!!; assertEquals(first["apps"], back["apps"]); assertEquals(first["pairing"], back["pairing"]); assertNull(screen.patch())
    }
}
