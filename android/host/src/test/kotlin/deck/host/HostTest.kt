package deck.host

import deck.core.*
import java.security.KeyPairGenerator
import java.security.Signature
import java.security.spec.ECGenParameterSpec
import kotlin.random.Random
import kotlin.test.*

/** 규약을 알지만 정직하지 않은 상대를 컴퓨터가 어떻게 다루는가. Windows와 macOS 구현도 같은 시험을 갖는다. */
class HostTest {
    private var now = 1_000L
    private val sim = SimPc("host-desk", "windows", "PC", { now }, Random(3))
    private val spki = "s".repeat(43)
    private var saved = HostSaved()
    private val host = Host(sim, spki, saved) { saved = it }

    private inner class Tablet(val id: String = "tablet-1") : Socket {
        val key = KeyPairGenerator.getInstance("EC").run { initialize(ECGenParameterSpec("secp256r1")); generateKeyPair() }
        val heard = ArrayList<FromHost>(); var closed = false
        var session = host.connect(this)
        override fun send(text: String) { heard += FromHost.read(text)!! }
        override fun close() { closed = true }
        fun say(m: ToHost) = session.text(ToHost.write(m))
        val nonce get() = heard.filterIsInstance<FromHost.Challenge>().last().nonce
        fun sign(vararg lines: String) = Proof.encode(Signature.getInstance("SHA256withECDSA").run { initSign(key.private); update(lines.joinToString("\n").toByteArray()); sign() })
        fun again() { heard.clear(); closed = false; session = host.connect(this) }
        fun pair(token: String?, proof: String = sign("deck.1 pair", "host-desk", id, nonce, spki, token ?: "")) = say(ToHost.Pair(VERSION, id, "T", "1", Proof.encode(key.public.encoded), token, proof))
        fun hello(proof: String = sign("deck.1 hello", "host-desk", id, nonce, spki)) = say(ToHost.Hello(VERSION, id, "T", "1", proof))
        val last get() = heard.last()
        inline fun <reified T> all() = heard.filterIsInstance<T>()
    }
    private fun token() = host.openPairing().substringAfter("&t=")
    private fun registered(id: String = "tablet-1") = Tablet(id).apply { pair(token()); check(FromHost.Paired in heard && closed); again(); hello(); check(all<FromHost.Welcome>().size == 1) }

    @Test fun `등록 증명이 틀리면 토큰을 알아도 등록하지 않는다`() {
        val t = Tablet(); val token = token()
        t.pair(token, t.sign("deck.1 pair", "host-desk", t.id, "nonce-else", spki, token)); assertEquals(FromHost.Reject("pair_denied"), t.last); assertTrue(t.closed); assertTrue(saved.tablets.isEmpty())
        // 다른 컴퓨터의 인증서 앞에서 만든 증명이다. 가운데서 넘겨준 것이다.
        val m = Tablet(); m.pair(token, m.sign("deck.1 pair", "host-desk", m.id, m.nonce, "m".repeat(43), token)); assertEquals(FromHost.Reject("pair_denied"), m.last); assertTrue(saved.tablets.isEmpty())
        val ok = Tablet(); ok.pair(token); assertEquals(FromHost.Paired, ok.last); assertEquals("control", saved.tablets.single().role)
    }

    @Test fun `다른 곡선의 열쇠나 엉뚱한 값은 등록하지 않는다`() {
        val token = token(); val other = KeyPairGenerator.getInstance("EC").run { initialize(ECGenParameterSpec("secp384r1")); generateKeyPair() }
        val t = Tablet(); val lines = "deck.1 pair\nhost-desk\n${t.id}\n${t.nonce}\n$spki\n$token".toByteArray()
        t.say(ToHost.Pair(VERSION, t.id, "T", "1", Proof.encode(other.public.encoded), token, Proof.encode(Signature.getInstance("SHA256withECDSA").run { initSign(other.private); update(lines); sign() })))
        assertEquals(FromHost.Reject("pair_denied"), t.last); assertTrue(saved.tablets.isEmpty())
        val u = registered(); u.say(ToHost.AppSet("windows:notes", "strange")); u.say(ToHost.AppSet("windows:nothing", "active")); assertEquals(GIVEN, saved.apps.keys)
        u.say(ToHost.Record(7, "windows:nothing", "가")); assertEquals(FromHost.RecordState(7, "failed", null, null, "not_approved"), u.last); assertNull(sim.asked)
        u.say(ToHost.CalBegin("x".repeat(65))); u.say(ToHost.CalMark("x".repeat(65), 1)); assertTrue(u.all<FromHost.CalReport>().isEmpty())
    }

    @Test fun `인사 증명은 이 연결의 nonce로만 통한다`() {
        val t = registered(); val old = t.nonce
        t.again(); t.hello(t.sign("deck.1 hello", "host-desk", t.id, old, spki)); assertEquals(FromHost.Reject("unpaired"), t.last)
        val thief = Tablet(); thief.hello(); assertEquals(FromHost.Reject("unpaired"), thief.last)
    }

    @Test fun `등록 창이 닫혀 있으면 등록하지 않고 토큰은 한 번만 쓴다`() {
        val a = Tablet(); a.pair("anything"); assertEquals(FromHost.Reject("pair_expired"), a.last)
        val token = token(); val b = Tablet("tablet-2"); b.pair(token); assertEquals(FromHost.Paired, b.last)
        val c = Tablet("tablet-3"); c.pair(token); assertEquals(FromHost.Reject("pair_expired"), c.last); assertEquals(1, saved.tablets.size)
    }

    @Test fun `떨어져서 조종하는 앱의 모습은 인사한 뒤 먼저 한 번, 그 뒤로는 달라질 때만 보낸다`() {
        val t = registered(); val first = t.heard.map { it::class.simpleName }
        assertEquals(listOf("Challenge", "Welcome", "Live", "ActionMap", "Context"), first.take(5)); assertEquals(FromHost.Live("obs", "none", "link_off", emptyMap(), emptyList(), null, null), t.all<FromHost.Live>().single())
        assertTrue(t.all<FromHost.ActionMap>().flatMap { it.items.keys }.none { Packs.owner(it) != null }, "단축키 표에는 없다")
        sim.obs("하나", "둘"); host.live(sim.live); host.live(sim.live.copy()); assertEquals(2, t.all<FromHost.Live>().size); assertEquals(sim.live, t.last)
        host.live(sim.live.copy(pack = "blender")); host.live(sim.live.copy(pack = "no.such")); assertEquals(2, t.all<FromHost.Live>().size, "그런 동작이 없는 앱의 모습은 보내지 않는다")
        val late = registered("tablet-2"); assertEquals(sim.live, late.all<FromHost.Live>().single(), "나중에 붙은 태블릿에는 지금 모습을 준다")
        t.session.closed(); host.live(sim.live.copy(next = null, now = null)); assertEquals(2, late.all<FromHost.Live>().size); assertEquals(2, t.all<FromHost.Live>().size)
    }

    @Test fun `장면 그림은 있는 장면만 한 장씩 찍고 너무 큰 것은 보내지 않는다`() {
        val t = registered(); sim.obs("하나", "둘"); val (one, two) = sim.live.list.map { it.ref }
        fun ask(ref: String, pack: String = "obs") = t.say(ToHost.ShotGet(pack, ref))
        ask(one); assertEquals(FromHost.Shot("obs", one, null), t.last, "아직 모습을 모른다"); host.live(sim.live)
        ask(one); assertEquals(FromHost.Shot("obs", one, SimPc.JPEG), t.last); ask("scene-0"); assertEquals(FromHost.Shot("obs", "scene-0", null), t.last); ask(one, "blender"); assertEquals(FromHost.Shot("blender", one, null), t.last)
        sim.scenery = { "x".repeat(LiveLimits.SHOT) }; ask(two); assertEquals(LiveLimits.SHOT, (t.last as FromHost.Shot).jpg?.length); assertTrue(HostWire.write(t.last).toByteArray().size < Limits.MESSAGE_BYTES)
        sim.scenery = { "x".repeat(LiveLimits.SHOT + 1) }; ask(two); assertEquals(FromHost.Shot("obs", two, null), t.last)
        host.live(sim.live.copy(link = "lost", code = "app_closed")); val n = t.heard.size; ask(one); assertEquals(FromHost.Shot("obs", one, null), t.heard[n], "이어져 있지 않으면 찍지 않는다")
        // 보기만 하는 태블릿도 그림은 받는다. 인사하지 않은 연결은 받지 못한다.
        host.live(sim.live); sim.scenery = { SimPc.JPEG }; val watcher = registered("tablet-2"); assertEquals("observe", watcher.all<FromHost.Welcome>().single().role); watcher.say(ToHost.ShotGet("obs", one)); assertEquals(FromHost.Shot("obs", one, SimPc.JPEG), watcher.last)
        val stranger = Tablet("tablet-3"); stranger.say(ToHost.ShotGet("obs", one)); assertTrue(stranger.closed || stranger.all<FromHost.Shot>().isEmpty())
    }

    @Test fun `인사하지 않은 연결은 오래 두지 않고 쌓이지도 않는다`() {
        val many = (1..12).map { Tablet() }
        assertEquals(4, many.count { it.closed }); assertTrue(many.takeLast(8).none { it.closed })
        now += 5000; host.tick(); assertTrue(many.all { it.closed })
    }

    @Test fun `인사하기 전의 큰 메시지와 명령은 받지 않는다`() {
        val t = Tablet(); t.say(ToHost.Hello(VERSION, "x".repeat(5000), "T", "1", "p")); assertTrue(t.closed)
        val u = Tablet(); u.say(ToHost.Probe("p1")); u.say(ToHost.LeaseRequest(1, "auto")); u.say(ToHost.Resync); assertEquals(1, u.heard.size)
    }

    private fun Tablet.lease(epoch: Int = 1): String { say(ToHost.LeaseRequest(epoch, "single")); val n = all<FromHost.LeaseChallenge>().last().nonce; say(ToHost.LeaseAnswer(epoch, n)); return n }
    private fun Tablet.act(id: Int, nonce: String, action: String = "common.save", epoch: Int = 1): FromHost.ActionResult {
        val f = heard.filterIsInstance<FromHost.Context>().mapNotNull { it.focus }.last()
        say(ToHost.Action(id, epoch, nonce, action, f.epoch, f.modeEpoch, f.map)); return all<FromHost.ActionResult>().last()
    }

    @Test fun `같은 번호의 명령은 한 번만 실행하고 내용이 다르면 거절한다`() {
        sim.open(SimPc.Window("windows:notes", "Notes", null)); val t = registered(); val n = t.lease()
        assertEquals("sent", t.act(1, n).state); assertEquals("sent", t.act(1, n).state); assertEquals(1, sim.executed.size)
        assertEquals("duplicate_mismatch", t.act(1, n, "common.undo").code); assertEquals(1, sim.executed.size)
    }

    @Test fun `기한이 지난 증표와 남의 증표로는 실행하지 않는다`() {
        sim.open(SimPc.Window("windows:notes", "Notes", null)); val t = registered(); val n = t.lease()
        now += 899; assertEquals("sent", t.act(1, n).state); now += 1; assertEquals("expired", t.act(2, n).code)
        val m = t.lease(2); assertEquals("route_lost", t.act(3, m, epoch = 1).code); assertEquals("expired", t.act(4, "made-up", epoch = 2).code); assertEquals(1, sim.executed.size)
    }

    @Test fun `1초에 마흔 번 넘게 실행하지 않는다`() {
        sim.open(SimPc.Window("windows:notes", "Notes", null)); val t = registered(); val n = t.lease()
        val codes = (1..60).map { t.act(it, n).code }; assertEquals(40, sim.executed.size); assertEquals(20, codes.count { it == "rate_limited" })
    }

    @Test fun `끊긴 연결의 증표는 다음 연결에서 쓸 수 없다`() {
        sim.open(SimPc.Window("windows:notes", "Notes", null)); val t = registered(); val n = t.lease()
        t.session.closed(); t.again(); t.hello(); assertEquals(1, t.all<FromHost.Welcome>().last().epoch); assertEquals("route_lost", t.act(1, n).code); assertTrue(sim.executed.isEmpty())
        t.say(ToHost.LeaseRequest(1, "single")); assertEquals("stale_session", t.all<FromHost.LeaseRefused>().last().code)
    }

    @Test fun `둘째 태블릿은 보기만 하고 첫째의 자격으로도 명령하지 못한다`() {
        sim.open(SimPc.Window("windows:notes", "Notes", null)); val a = registered("tablet-1"); val b = registered("tablet-2"); val n = a.lease()
        assertEquals("observe", b.all<FromHost.Welcome>().last().role); b.say(ToHost.LeaseRequest(1, "single")); assertEquals("observe_only", b.all<FromHost.LeaseRefused>().last().code)
        assertEquals("observe_only", b.act(1, n).code); b.say(ToHost.AppSet("windows:notes", "active")); assertEquals(GIVEN, saved.apps.keys); assertTrue(sim.executed.isEmpty())
        host.role("tablet-2", "control"); assertEquals(FromHost.Bye("replaced"), a.last); assertTrue(a.closed && b.closed); assertEquals(listOf("observe", "control"), saved.tablets.map { it.role })
    }

    @Test fun `가져온 단축키는 승인하기 전에는 실행되지 않고 막는 조합은 목록에도 오르지 않는다`() {
        sim.open(SimPc.Window("windows:notes", "Notes", null)); val t = registered(); val n = t.lease()
        t.say(ToHost.ShortcutPropose(listOf(ToHost.ShortcutPropose.Item("user.good", null, null, "Ctrl+Shift+K", "좋은 키"), ToHost.ShortcutPropose.Item("user.bad1", null, null, "Alt+F4", "닫기"), ToHost.ShortcutPropose.Item("blender.move", null, null, "Ctrl+K", "가로채기"), ToHost.ShortcutPropose.Item("user.bad2", null, "windows:none", "Ctrl+K", "없는 앱"))))
        assertEquals(setOf("user.good"), host.proposals.keys); assertEquals("not_approved", t.act(1, n, "user.good").code)
        host.approve("user.good", true); assertEquals("sent", t.act(2, n, "user.good").state); assertEquals("Ctrl+Shift+K", sim.executed.single().chord)
    }

    // ── 등록 방해 ──

    /** 가까운 컴퓨터에서 고른 등록. 숫자를 견주는 데까지 간다. */
    private fun comparing(id: String = "tablet-9") = Tablet(id).apply { pair(null); say(ToHost.PairNonce("nonce-of-tablet")); check(sim.asked is Ask.Compare) }

    @Test fun `모르는 연결이 몰려와도 등록 창과 견주고 있는 연결은 그대로다`() {
        val token = token()
        repeat(40) { val t = Tablet("bad-$it"); t.pair("wrong-token-$it"); assertEquals(FromHost.Reject("pair_expired"), t.last); assertTrue(t.closed) }
        assertTrue(host.pairing); val good = comparing()
        repeat(40) { Tablet("idle-$it") }
        assertFalse(good.closed); repeat(40) { Tablet("late-$it").pair(null) }; assertFalse(good.closed)
        assertEquals("tablet-9".length, good.id.length); good.say(ToHost.PairAccept); host.match(true); assertEquals(FromHost.Paired, good.last)
        assertTrue(token.length >= 20)
    }

    @Test fun `견주는 동안에도 답이 없으면 끝내고 창은 다시 기다린다`() {
        val old = token(); val t = comparing()
        repeat(30) { now += 1000; val at = host.wakeAt; if (at != null && at <= now) host.tick(); t.say(ToHost.Beat); assertTrue(host.wakeAt!! > now) }
        assertFalse(t.closed); assertTrue(t.all<FromHost.Beat>().size >= 25, "서로 살아 있는지 알린다")
        now += Limits.SILENT; host.tick(); assertTrue(t.closed); assertNull(sim.asked); assertTrue(host.pairing); assertTrue(host.wakeAt!! > now)
        val next = Tablet("tablet-7"); next.pair(old); assertEquals(FromHost.Paired, next.last)
    }

    @Test fun `받은 이름은 다듬어서 보인다`() {
        val token = token(); val t = Tablet()
        val lines = arrayOf("deck.1 pair", "host-desk", t.id, t.nonce, spki, token)
        t.say(ToHost.Pair(VERSION, t.id, "\u202E갤럭시\n 탭 " + "가".repeat(60), "1", Proof.encode(t.key.public.encoded), token, t.sign(*lines)))
        val name = saved.tablets.single().name; assertTrue(name.startsWith("갤럭시 탭 ")); assertEquals(24, name.length)
    }

    // ── 다시 보내기와 소리 ──

    @Test fun `처음부터 다시 달라고 하면 단축키 표까지 모두 다시 보낸다`() {
        sim.open(SimPc.Window("windows:notes", "Notes", null)); val t = registered(); t.say(ToHost.AppSet("windows:notes", "active")); t.say(ToHost.AppSet("windows:chrome", "active"))
        sim.open(SimPc.Window("windows:chrome", "Chrome", "chrome")); host.changed()
        val maps = t.all<FromHost.ActionMap>().associateBy { it.ref }; assertEquals(setOf(null, "windows:notes", "windows:chrome"), maps.keys)
        t.heard.clear(); t.say(ToHost.Resync); assertEquals(maps, t.all<FromHost.ActionMap>().associateBy { it.ref }); val c = t.last as FromHost.Context; assertTrue(c.full); assertEquals(maps["windows:chrome"]!!.rev, c.focus!!.map)
        t.heard.clear(); host.changed(); assertTrue(t.heard.isEmpty(), "달라진 것이 없으면 보내지 않는다")
    }

    private fun Tablet.calibrated(): Tablet {
        sim.seenHub = true; host.changed(); say(ToHost.CalBegin("run-1"))
        for (leg in 1..2) { say(ToHost.CalMark("run-1", leg)); sim.seenHub = !sim.seenHub; host.changed(); now += 1000; host.tick() }
        say(ToHost.CalEnd("run-1", true, "hub")); check(saved.boundary?.speakers?.size == 1); return this
    }
    private val Tablet.speaker get() = all<FromHost.Context>().mapNotNull { it.audio }.last()

    @Test fun `공유 스피커는 기다리다가 끝내 오지 않으면 그렇다고 알린다`() {
        val t = registered().calibrated(); host.changed(); assertEquals("here", t.speaker.speaker); assertTrue(t.speaker.output!!.shared)
        sim.seenHub = false; host.changed(); assertEquals("none", t.speaker.speaker); assertFalse(t.speaker.output!!.shared)
        sim.speakerLate = true; sim.seenHub = true; host.changed(); assertEquals("pending", t.speaker.speaker); val from = now
        fun flow(until: Long) { while (now < until) { now = minOf(until, host.wakeAt ?: until); if (host.wakeAt.let { it != null && it <= now }) host.tick(); t.say(ToHost.Beat) } }
        flow(from + Limits.SPEAKER - 1); assertEquals("pending", t.speaker.speaker); flow(from + Limits.SPEAKER); assertEquals("absent", t.speaker.speaker)
        flow(now + 5000); sim.speakerLate = false; host.changed(); assertEquals("here", t.speaker.speaker); assertTrue(t.speaker.output!!.shared)
    }

    // ── 실행 직전 ──

    @Test fun `눌려 있는 키의 이름을 결과와 기록에 남긴다`() {
        sim.open(SimPc.Window("windows:notes", "Notes", null)); val t = registered(); val n = t.lease(); sim.held = listOf("Ctrl", "Shift")
        val r = t.act(1, n); assertEquals(listOf("cancelled", "modifiers_held", "Ctrl"), listOf(r.state, r.code, r.key)); assertTrue(sim.executed.isEmpty())
        assertEquals("Ctrl", host.entries.first().key); assertEquals(r, t.act(1, n))
    }

    @Test fun `예전에 저장된 막는 조합은 보내지 않는다`() {
        sim.open(SimPc.Window("windows:notes", "Notes", null))
        val old = HostSaved(user = mapOf("user.danger" to UserKey(null, "Alt+F4", "닫기"), "user.broken" to UserKey(null, "Ctrl+", "깨짐"), "user.fine" to UserKey(null, "Ctrl+K", "좋음")))
        val items = Keymap(Os.WINDOWS).also { it.user += old.user }.items(null, false)
        assertEquals(listOf("none", "none", "keys"), listOf("user.danger", "user.broken", "user.fine").map { items.getValue(it).via }); assertNull(items.getValue("user.danger").chord); assertEquals("닫기", items.getValue("user.danger").label)
        val at = Now(Focus(1, 1, Focus.App("windows:notes", "Notes", null, "available"), "none", null, 0, 1), Input(false, false, null))
        for (id in listOf("user.danger", "user.broken")) assertEquals<Verdict>(Verdict.No("unsupported_os"), Gate(Keymap(Os.WINDOWS).also { it.user += old.user }).judge(ToHost.Action(1, 1, "n", id, 1, 0, 1), null, at))
    }

    @Test fun `앱의 답이 늦게 와도 그 명령에만 한 번 답한다`() {
        sim.open(SimPc.Window("windows:notes", "Notes", null)); val t = registered(); val n = t.lease(); sim.slow = true
        t.say(ToHost.Action(1, 1, n, "host.output.open")); t.say(ToHost.Action(2, 1, n, "host.output.open")); assertTrue(t.all<FromHost.ActionResult>().isEmpty())
        sim.late[1](); sim.late[0](); sim.late[0](); assertEquals(listOf(2, 1), t.all<FromHost.ActionResult>().map { it.id })
    }
}
