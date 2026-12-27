package deck.core

import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.security.KeyPairGenerator
import java.security.spec.ECGenParameterSpec
import kotlin.test.*

/** 연결과 등록에서 상대를 의심하는 부분 */
class PeerTest {
    private class Wire(val address: String, val pin: String?, val events: SocketEvents) : Socket {
        val sent = ArrayList<String>(); var closed = false
        override fun send(text: String) { sent += text }
        override fun close() { closed = true }
        val kinds get() = sent.map { json.parseToJsonElement(it).jsonObject.getValue("t").jsonPrimitive.content }
    }
    private val wires = ArrayList<Wire>()
    private val dialer = Dialer { address, pin, events -> Wire(address, pin, events).also { wires += it } }
    private val key = KeyPairGenerator.getInstance("EC").run { initialize(ECGenParameterSpec("secp256r1")); generateKeyPair() }
    private val me = object : Identity { override val id = "tablet-1"; override val publicKey: ByteArray = key.public.encoded; override fun sign(data: ByteArray) = byteArrayOf(1) }

    private val said = ArrayList<String>()
    private val peer = Peer(me, { "T" }, "1.0.0", dialer, object : Peer.Events {
        override fun up(welcome: FromHost.Welcome, address: String) { said += "up $address" }
        override fun message(m: FromHost) { said += "$m" }
        override fun down() { said += "down" }
        override fun refused(code: String) { said += "refused $code" }
    })
    private val spki = "s".repeat(43); private val other = "x".repeat(43)
    private val record = HostRecord("host-desk", "PC", "windows", "desktop", 1, spki, listOf("192.168.0.10:47611", "192.168.0.11:47611"))
    private fun challenge(host: String = "host-desk", v: String = "[1,0]", nonce: String = "nonce123") = """{"t":"challenge","v":$v,"host":"$host","nonce":"$nonce"}"""
    private val welcome = """{"t":"welcome","session":"s1","role":"control","epoch":3,"host":{"id":"host-desk","name":"PC","os":"windows","form":"desktop","version":"1"},"addresses":[],"features":[]}"""

    @Test fun `아는 주소에 모두 걸고 먼저 증명한 쪽과만 이야기한다`() {
        peer.start(record, 0); assertEquals(record.addresses, wires.map { it.address }); assertTrue(wires.all { it.pin == spki })
        val (a, b) = wires
        for (w in wires) w.events.opened(spki)
        b.events.text(challenge()); assertEquals(listOf("hello"), b.kinds); assertTrue(a.closed); assertTrue(a.sent.isEmpty())
        a.events.text(challenge()); assertTrue(a.sent.isEmpty(), "이미 버린 연결에는 답하지 않는다")
        b.events.text(welcome); assertEquals(listOf("up 192.168.0.11:47611"), said); assertTrue(peer.isUp)
    }

    @Test fun `지문이나 이름이 다르거나 nonce가 이상하면 아무 말도 하지 않는다`() {
        for ((seen, text) in listOf(other to challenge(), spki to challenge(host = "host-else"), spki to challenge(nonce = "a\\nb-long-enough"), null to challenge())) {
            wires.clear(); val p = Peer(me, { "T" }, "1", dialer, object : Peer.Events { override fun up(welcome: FromHost.Welcome, address: String) = fail(); override fun message(m: FromHost) = fail(); override fun down() = fail(); override fun refused(code: String) = fail() })
            p.start(record.copy(addresses = record.addresses.take(1)), 0)
            val w = wires.single(); if (seen != null) w.events.opened(seen); w.events.text(text)
            assertTrue(w.sent.isEmpty(), "$seen $text"); assertTrue(w.closed); assertFalse(p.isUp); assertNotNull(p.wakeAt, "다시 건다")
        }
    }

    @Test fun `증명 전에 온 welcome은 믿지 않는다`() {
        peer.start(record, 0); val w = wires[0]; w.events.opened(spki); w.events.text(welcome); assertFalse(peer.isUp); assertTrue(said.isEmpty())
    }

    @Test fun `큰 버전이 다르면 어느 쪽을 올려야 하는지 알려 주고 멈춘다`() {
        peer.start(record, 0); wires[0].events.opened(spki); wires[0].events.text(challenge(v = "[2,0]"))
        assertEquals(listOf("refused update_tablet"), said); assertNull(peer.wakeAt); assertTrue(wires.all { it.closed })
    }

    @Test fun `형식이 틀리면 끊고 다시 건다`() {
        peer.start(record, 0); val w = wires[0]; w.events.opened(spki); w.events.text(challenge()); w.events.text(welcome)
        w.events.text("""{"t":"beat"}"""); w.events.text("""{"t":"later","x":1}"""); assertTrue(peer.isUp)
        w.events.text("""{"t":"context","seq":"x"}"""); assertFalse(peer.isUp); assertEquals("down", said.last()); assertTrue(w.closed)
        val n = wires.size; peer.tick(peer.wakeAt!!); assertEquals(n + 2, wires.size)
        // 닫은 연결의 늦은 말은 새 연결에 섞이지 않는다.
        w.events.text(welcome); w.events.closed(); assertFalse(peer.isUp)
    }

    private fun linked(): Wire { peer.start(record, 0); val w = wires[0]; w.events.opened(spki); w.events.text(challenge()); w.events.text(welcome); check(peer.isUp); wires.clear(); said.clear(); return w }

    @Test fun `답이 없는 주소가 살아 있는 주소를 늦추지 않는다`() {
        peer.start(record, 0); val (dead, live) = wires.toList(); wires.clear()
        var now = 0L; val dials = ArrayList<Long>()
        live.events.closed()
        while (peer.wakeAt!! < 2500) { now = peer.wakeAt!!; peer.tick(now); wires.toList().forEach { assertEquals(live.address, it.address); dials += now; it.events.closed() }; wires.clear() }
        assertEquals(listOf(300L, 900L, 1900L), dials); assertFalse(dead.closed, "답을 기다리는 시도는 그대로 둔다")
        peer.tick(2500); assertTrue(dead.closed)
    }

    @Test fun `받기는 하는데 답이 느린 컴퓨터는 점점 더 오래 기다린다`() {
        // 늘 같은 때에 접으면 인사에 3초가 걸리는 바쁜 컴퓨터와는 영영 이어지지 않는다.
        var now = 0L
        fun turn() { now = peer.wakeAt!!; peer.tick(now) }
        fun after(w: Wire): Wire { while (wires.last() === w) turn(); return wires.last() }
        fun held(w: Wire): Long { val from = now; while (!w.closed) turn(); return now - from }
        peer.start(record.copy(addresses = record.addresses.take(1)), 0); var w = wires.single(); assertEquals(2500, held(w)); w = after(w); assertEquals(5000, held(w))
        // 신원을 묻는 데까지 갔어도 마지막 답이 늦으면 같다. 끝없이 늘리지는 않는다.
        w = after(w); w.events.opened(spki); w.events.text(challenge()); assertEquals(listOf("hello"), w.kinds); assertEquals(10_000, held(w)); w = after(w); assertEquals(10_000, held(w)); assertTrue(said.isEmpty())
        // 이어진 적이 있으면 처음부터 다시 센다. 스스로 끊긴 것은 느린 것이 아니다.
        w = after(w); w.events.opened(spki); w.events.text(challenge()); w.events.text(welcome); assertTrue(peer.isUp); w.events.closed()
        w = after(w); w.events.closed(); w = after(w); assertEquals(2500, held(w)); w = after(w); assertEquals(5000, held(w))
        // 사용자가 다시 찾아 달라고 하면 처음처럼 건다.
        w = after(w); peer.hurry(now + 600); now += 600; assertTrue(w.closed); assertEquals(2500, held(wires.last()))
    }

    @Test fun `네트워크에서 들은 주소는 함께 걸기만 하고 이어질 때까지 믿지 않는다`() {
        peer.start(record, 0); val before = wires.toList(); wires.clear()
        peer.found(listOf("8.8.8.8:47611", "192.168.0.99:47611", "192.168.0.10:47611"), 10)
        assertEquals(listOf("192.168.0.99:47611"), wires.map { it.address }); assertTrue(before.none { it.closed }, "하던 시도를 접지 않는다"); assertEquals(spki, wires[0].pin)
        repeat(20) { peer.found(listOf("192.168.1.$it:47611"), 20) }; assertTrue(wires.count { !it.closed } <= 4, "거짓 주소가 쌓이지 않는다")
        val real = wires.last(); real.events.opened(spki); real.events.text(challenge()); real.events.text(welcome); assertEquals(listOf("up ${real.address}"), said)
    }

    @Test fun `떠난다고 하면 바로 끊고 뒤에서만 다시 건다`() {
        val w = linked(); w.events.text("""{"t":"bye","code":"asleep"}""")
        assertFalse(peer.isUp); assertTrue(w.closed); assertEquals("down", said.last()); assertTrue(said.first().startsWith("Bye")); assertFalse(peer.connecting, "금세 이어질 것처럼 보이지 않는다")
        peer.tick(peer.wakeAt!!); assertEquals(record.addresses, wires.map { it.address })
    }

    @Test fun `보는 사람이 없으면 이어진 것만 지키고 다시 걸지 않는다`() {
        val w = linked(); peer.quiet(true, 100); assertTrue(peer.isUp); assertFalse(w.closed); peer.tick(peer.wakeAt!!); assertEquals("beat", w.kinds.last())
        w.events.closed(); assertFalse(peer.isUp); assertNull(peer.wakeAt, "깨어날 일도 없다"); assertFalse(peer.connecting)
        peer.tick(5000); peer.hurry(5000); peer.found(listOf("192.168.0.99:47611"), 5000); peer.start(record, 5000); assertTrue(wires.isEmpty())
        peer.quiet(false, 9000); assertEquals(record.addresses + "192.168.0.99:47611", wires.map { it.address }); assertTrue(peer.connecting)
        // 거는 도중에 꺼져도 마찬가지다.
        peer.quiet(true, 9100); assertTrue(wires.all { it.closed }); assertNull(peer.wakeAt)
    }

    @Test fun `네트워크가 바뀌면 이어져 보여도 끊고 바로 다시 건다`() {
        val w = linked(); peer.reset(200); assertFalse(peer.isUp); assertTrue(w.closed); assertEquals("down", said.last()); assertTrue(wires.isEmpty())
        peer.hurry(210); assertEquals(record.addresses, wires.map { it.address }, "기다리지 않는다")
    }

    @Test fun `등록을 해제했다고 하면 다시 걸지 않는다`() {
        val w = linked(); w.events.text("""{"t":"bye","code":"unpaired"}"""); assertTrue(w.closed); assertEquals("refused unpaired", said.last()); assertNull(peer.wakeAt); assertFalse(peer.connecting)
    }

    @Test fun `오래 닿지 않으면 계속 걸면서도 끊긴 것으로 보인다`() {
        peer.start(record, 0); assertTrue(peer.connecting)
        var now = 0L; var seen = 0L
        while (now < 20_000) { now = peer.wakeAt!!; peer.tick(now); if (!peer.connecting && seen == 0L) seen = now; wires.filter { !it.closed }.forEach { it.events.closed(); it.close() } }
        assertEquals(Peer.TRYING, seen); assertTrue(wires.size > 30, "${wires.size}번 걸었다"); peer.hurry(now); assertTrue(peer.connecting)
    }

    @Test fun `조용하면 말을 걸고 답이 없으면 끊는다`() {
        val w = linked(); peer.tick(peer.wakeAt!!); assertEquals("beat", w.kinds.last()); peer.tick(2000); assertTrue(peer.isUp); peer.tick(3000); assertFalse(peer.isUp); assertTrue(w.closed)
    }

    // ── 등록 ──

    private var clock = 0L
    private fun pairing(invite: Invite) = Pairing(me, "T", "1", dialer, invite, { "mine-nonce" }, { clock }, {}).also { it.start(0) }
    private val qr = Invite("host-desk", "PC", "windows", listOf("192.168.0.10:47611"), spki, "token")
    private val near = qr.copy(spki = null, token = null)

    @Test fun `QR과 지문이 다른 상대에게는 토큰을 보내지 않는다`() {
        val p = pairing(qr); val w = wires.single(); assertEquals(spki, w.pin)
        w.events.opened(other); w.events.text(challenge()); assertTrue(w.sent.isEmpty()); assertEquals("pair_untrusted", p.failure)
    }

    @Test fun `숫자를 비교하기 전에 등록됐다고 말하는 상대는 믿지 않는다`() {
        val p = pairing(near); val w = wires.single(); w.events.opened(other); w.events.text(challenge()); assertEquals(listOf("pair"), w.kinds)
        w.events.text("""{"t":"paired"}"""); assertEquals("pair_untrusted", p.failure); assertNull(p.record)
    }

    @Test fun `약속과 다른 값을 밝히면 그만둔다`() {
        val p = pairing(near); val w = wires.single(); w.events.opened(other); w.events.text(challenge())
        val commit = Proof.commit(other, Proof.hash(me.publicKey), "host-nonce")
        w.events.text("""{"t":"pair.commit","commit":"$commit"}"""); assertEquals(listOf("pair", "pair.nonce"), w.kinds)
        w.events.text("""{"t":"pair.reveal","nonce":"host-other"}"""); assertEquals("pair_untrusted", p.failure); assertNull(p.code)
    }

    @Test fun `약속대로 밝히면 여섯 자리를 보여 주고 받아들인 뒤에만 등록한다`() {
        val p = pairing(near); val w = wires.single(); w.events.opened(other); w.events.text(challenge())
        w.events.text("""{"t":"pair.commit","commit":"${Proof.commit(other, Proof.hash(me.publicKey), "host-nonce")}"}"""); w.events.text("""{"t":"pair.reveal","nonce":"host-nonce"}""")
        assertEquals(Proof.code(other, Proof.hash(me.publicKey), "mine-nonce", "host-nonce"), p.code)
        p.accept(); p.accept(); assertEquals(listOf("pair", "pair.nonce", "pair.accept"), w.kinds)
        w.events.text("""{"t":"paired"}"""); assertEquals(other, p.record?.spki); assertTrue(w.closed)
    }

    @Test fun `바깥 주소로 이끄는 QR을 받지 않는다`() {
        fun parse(a: String) = Invite.parse("deck://pair?v=1&h=host-desk&n=PC&o=windows&a=$a&k=$spki&t=tok")
        assertNotNull(parse("192.168.0.10:47611")); assertNull(parse("8.8.8.8:443")); assertNull(parse("example.com:47611")); assertNull(parse("192.168.0.10:80")); assertNull(parse("192.168.0.999:47611"))
        assertEquals(listOf("10.0.0.2:47611"), parse("8.8.8.8:4430,10.0.0.2:47611")?.addresses)
        assertNull(Invite.parse("https://example.com")); assertNull(Invite.parse("deck://pair?v=2&h=host-desk&a=10.0.0.2:47611&k=$spki&t=x"))
    }

    @Test fun `망가진 QR에도 멈추지 않는다`() {
        val good = "deck://pair?v=1&h=host-desk&n=PC&o=windows&a=192.168.0.10:47611&k=$spki&t=token"
        assertNotNull(Invite.parse(good))
        for (bad in listOf("deck://pair?v=1&n=100%", good.replace("n=PC", "n=%ZZ"), good.replace("k=$spki", "k=short"), good.replace("k=$spki", "k=" + "%0A".repeat(43)), good.replace("t=token", "t="), good.replace("t=token", "t=a%0Ab"), good.replace("&k=$spki", ""), "$good&x=${"y".repeat(2000)}")) assertNull(Invite.parse(bad), bad)
        assertEquals("PC", Invite.parse(good.replace("n=PC", "n=%E2%80%AE%0A"))?.name, "보이지 않는 글자뿐인 이름")
        assertNull(Invite.parse(good.replace("192.168.0.10", "127.0.0.1")), "자기 자신에게 걸지 않는다"); assertFalse(Invite.address("127.0.0.1:47611"))
        val random = kotlin.random.Random(5)
        repeat(20_000) { Invite.parse(buildString { append(good); repeat(random.nextInt(1, 6)) { setCharAt(random.nextInt(length), "%&=,:.\u0000A9한"[random.nextInt(10)]) } }) }
    }

    @Test fun `숫자를 견주는 동안에도 살아 있는지 서로 본다`() {
        clock = 0; val p = pairing(near); val w = wires.single(); w.events.opened(other); w.events.text(challenge())
        w.events.text("""{"t":"pair.commit","commit":"${Proof.commit(other, Proof.hash(me.publicKey), "host-nonce")}"}"""); w.events.text("""{"t":"pair.reveal","nonce":"host-nonce"}"""); assertEquals(Pairing.Step.COMPARE, p.step)
        repeat(60) { clock = p.wakeAt!!; p.tick(clock); assertTrue(p.wakeAt!! > clock); w.events.text("""{"t":"beat"}""") }
        assertEquals(Pairing.Step.COMPARE, p.step); assertTrue(w.kinds.count { it == "beat" } in 55..60)
        clock += Limits.SILENT; p.tick(clock); assertEquals("pair_unreachable", p.failure); assertTrue(w.closed)
    }
}
