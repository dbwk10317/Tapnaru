package deck.core

import java.security.MessageDigest
import java.util.Base64

/** 이 태블릿의 신원. 개인키는 기기 밖으로 나가지 않는다. */
interface Identity {
    val id: String
    /** 공개키(SPKI DER) */
    val publicKey: ByteArray
    /** SHA-256 ECDSA(P-256), DER */
    fun sign(data: ByteArray): ByteArray
}

/** 연결 하나. 글자 프레임만 오간다. */
interface Socket { fun send(text: String); fun close() }
interface SocketEvents {
    /** TLS까지 끝났다. spki는 상대 인증서의 실제 지문 */
    fun opened(spki: String)
    fun text(text: String)
    fun closed()
}
fun interface Dialer {
    /**
     * pin이 있으면 지문이 다른 상대와는 연결하지 않는다. 없으면(가까운 컴퓨터에서 고른 첫 등록) 지문을 알려 주기만 한다.
     * 사건은 돌려준 뒤에, 엔진의 스레드에서 알린다.
     */
    fun dial(address: String, pin: String?, events: SocketEvents): Socket
}

/** 규약의 글자열과 지문. contract/vectors/pairing.json으로 확인한다. */
object Proof {
    fun encode(bytes: ByteArray): String = Base64.getUrlEncoder().withoutPadding().encodeToString(bytes)
    fun decode(text: String): ByteArray = Base64.getUrlDecoder().decode(text)
    fun hash(bytes: ByteArray) = encode(MessageDigest.getInstance("SHA-256").digest(bytes))
    private fun digest(vararg lines: String) = MessageDigest.getInstance("SHA-256").digest(lines.joinToString("\n").toByteArray())

    fun hello(me: Identity, host: String, nonce: String, spki: String) = sign(me, "deck.1 hello", host, me.id, nonce, spki)
    fun pair(me: Identity, host: String, nonce: String, spki: String, token: String?) = sign(me, "deck.1 pair", host, me.id, nonce, spki, token ?: "")
    private fun sign(me: Identity, vararg lines: String) = encode(me.sign(lines.joinToString("\n").toByteArray()))

    fun commit(spki: String, keyHash: String, hostNonce: String) = encode(digest("deck.1 commit", spki, keyHash, hostNonce))
    fun code(spki: String, keyHash: String, tabletNonce: String, hostNonce: String): String {
        val d = digest("deck.1 code", spki, keyHash, tabletNonce, hostNonce)
        val n = (0..3).fold(0L) { acc, i -> acc shl 8 or (d[i].toLong() and 0xff) }
        return (n % 1_000_000).toString().padStart(6, '0')
    }
    /** 줄바꿈으로 잇는 글자열에 끼어들 수 없는 이름인가 */
    fun plain(text: String) = text.length in 3..64 && text.all { it.isLetterOrDigit() && it.code < 128 || it == '-' || it == '_' }
}

val VERSION = listOf(1, 0)

/**
 * 등록한 컴퓨터 한 대와의 연결을 지킨다. 끊기면 아는 주소 모두에 다시 걸고, 먼저 신원을 증명한 쪽과 이어진다.
 * 주소마다 따로 걸고 따로 다시 건다. 답이 없는 옛 주소가 살아 있는 주소를 늦추지 않는다.
 */
class Peer(private val me: Identity, private val name: () -> String, private val app: String, private val dialer: Dialer, private val events: Events) {
    interface Events {
        /** address는 이번에 통한 주소 */
        fun up(welcome: FromHost.Welcome, address: String)
        fun message(m: FromHost)
        fun down()
        /** 컴퓨터가 거절했다. 스스로 다시 걸지 않는다. */
        fun refused(code: String)
    }
    /** 한 번 건 것. 접은 뒤에 도착한 사건은 버린다. */
    private inner class Attempt(val door: Door) : SocketEvents {
        lateinit var socket: Socket
        val since = now
        var spki: String? = null
        override fun opened(spki: String) { this.spki = spki }
        override fun text(text: String) { if (door.attempt === this) heard(this, text) }
        override fun closed() { if (door.attempt === this) { door.attempt = null; if (chosen === this) hangUp() else door.later() } }
    }
    private inner class Door(val address: String) {
        var attempt: Attempt? = null
        /** 다음에 걸 시각 */
        var at = now
        private var delay = FIRST
        /** 인사를 마치기까지 기다리는 시간 */
        var limit = HANDSHAKE; private set

        fun dial(spki: String) { val a = Attempt(this); attempt = a; a.socket = dialer.dial(address, spki, a) }
        fun close() { val a = attempt; attempt = null; a?.socket?.close() }
        fun later() { close(); at = now + delay; delay = (delay * 2).coerceAtMost(LAST) }
        fun soon() { close(); at = now; delay = FIRST; limit = HANDSHAKE }
        /** 받기는 했는데 인사가 늦어 접는다. 렌더링으로 바쁜 컴퓨터는 암호 인사에만 몇 초가 걸리기도 한다. 늘 같은 때에 접으면 영영 이어지지 않으므로 다음에는 더 기다린다. */
        fun slow() { limit = (limit * 2).coerceAtMost(SLOWEST) }
    }

    private var record: HostRecord? = null
    /** 네트워크에서 새로 들은 주소. 아직 신원을 모르므로 여기에만 둔다. 이어지면 기록에 남는다. */
    private var hints = emptyList<String>()
    private val doors = LinkedHashMap<String, Door>()
    private var chosen: Attempt? = null
    var isUp = false; private set
    private var wanted = false
    private var quiet = false
    private var now = 0L
    /** 끊겼거나 다시 찾기 시작한 시각 */
    private var since = 0L
    private var heardAt = 0L
    private var saidAt = 0L

    /** 곧 이어질 만하다. 오래 닿지 않으면 뒤에서 계속 걸더라도 끊긴 것으로 보인다. */
    val connecting get() = wanted && !quiet && !isUp && (chosen != null || now - since < TRYING)

    val wakeAt: Long? get() = when {
        isUp -> minOf(heardAt + Limits.SILENT, saidAt + Limits.BEAT)
        !wanted || quiet -> null
        else -> listOfNotNull(chosen?.let { it.since + it.door.limit } ?: doors.values.minOfOrNull { d -> d.attempt?.let { it.since + d.limit } ?: d.at }, (since + TRYING).takeIf { it > now }).minOrNull()
    }

    fun start(record: HostRecord, now: Long) {
        this.now = now; this.record = record; wanted = true
        if (isUp || chosen != null) return
        since = now
        sync(); doors.values.forEach { if (it.attempt == null) it.soon() }
        dial()
    }
    /** 이름이나 주소가 달라졌다. 이어져 있는 연결은 그대로다. */
    fun update(record: HostRecord) { this.record = record; hints = hints - record.addresses.toSet() }

    /** 보는 사람이 없다. 이어진 것은 그대로 두고 새로 걸지는 않는다. 다시 보면 곧바로 건다. */
    fun quiet(on: Boolean, now: Long) {
        this.now = now; quiet = on
        if (!on) hurry(now) else if (!isUp) { chosen = null; doors.values.forEach { it.close() } }
    }

    /** 네트워크가 돌아왔거나 사용자가 다시 찾아 달라고 했다. 기다리지 않고 바로 건다. 옛 네트워크에 매달린 시도는 접는다. */
    fun hurry(now: Long) {
        this.now = now
        if (!wanted || quiet || isUp || chosen.let { it != null && now - it.since < FRESH }) return
        chosen = null; since = now
        sync(); doors.values.forEach { d -> if (d.attempt.let { it == null || now - it.since >= FRESH }) d.soon() }
        dial()
    }

    /** 네트워크에서 이 컴퓨터라고 밝힌 주소를 들었다. 사실인지는 이어 봐야 안다. 하던 시도는 그대로 두고 함께 건다. */
    fun found(addresses: List<String>, now: Long) {
        this.now = now
        val fresh = addresses.filter { it !in hints && it !in record?.addresses.orEmpty() && Invite.address(it) }.distinct()
        if (fresh.isEmpty()) return
        hints = (fresh + hints).take(HINTS)
        if (!wanted || quiet || isUp || chosen != null) return
        sync(); dial()
    }

    fun stop() { wanted = false; hangUp(); doors.clear() }
    /** 말이 되지 않는 상대이거나 네트워크가 바뀌어 더는 닿지 않는다. 끊고 처음부터 다시 잇는다. */
    fun reset(now: Long) { this.now = now; hangUp() }

    fun send(m: ToHost, now: Long) { if (isUp) { saidAt = now; chosen!!.socket.send(ToHost.write(m)) } }

    fun tick(now: Long) {
        this.now = now
        val c = chosen
        when {
            isUp -> if (now - heardAt >= Limits.SILENT) hangUp() else if (now - saidAt >= Limits.BEAT) send(ToHost.Beat, now)
            c != null -> if (now - c.since >= c.door.limit) { c.door.slow(); hangUp() }
            wanted -> { for (d in doors.values) d.attempt?.let { if (now - it.since >= d.limit) { d.slow(); d.later() } }; dial() }
        }
    }
    fun time(now: Long) { this.now = now }

    /** 걸 주소를 기록에 맞춘다. 그대로인 주소는 하던 대로 둔다. */
    private fun sync() {
        val all = (record!!.addresses + hints).distinct()
        for (gone in doors.keys - all.toSet()) doors.remove(gone)!!.close()
        for (address in all) if (address !in doors) doors[address] = Door(address)
    }
    private fun dial() { if (!quiet) for (d in doors.values) if (d.attempt == null && now >= d.at) d.dial(record!!.spki) }

    private fun hangUp() {
        val was = isUp
        isUp = false; chosen = null
        if (was) { since = now; sync(); doors.values.forEach { it.soon() } }
        doors.values.forEach { it.later() }
        if (was) events.down()
    }

    private fun heard(a: Attempt, text: String) {
        heardAt = now
        val m = try { FromHost.read(text) } catch (_: BadMessage) { if (a === chosen) hangUp() else a.door.later(); return } ?: return
        if (isUp) {
            when {
                m !is FromHost.Bye -> events.message(m)
                m.code == "unpaired" -> refuse("unpaired")
                // 상대가 떠난다고 했다. 조용해질 때까지 기다리지 않는다. 금세 돌아올 일이 아니므로 잇는 중이라고도 하지 않는다.
                else -> { events.message(m); hangUp(); since = now - TRYING }
            }
            return
        }
        val r = record ?: return
        when (m) {
            is FromHost.Challenge -> {
                if (chosen != null || m.host != r.id || a.spki != r.spki || !Proof.plain(m.nonce)) { if (a !== chosen) a.door.later() else hangUp(); return }
                if (m.v.firstOrNull() != VERSION[0]) { refuse(if ((m.v.firstOrNull() ?: 0) > VERSION[0]) "update_tablet" else "update_host"); return }
                chosen = a
                for (d in doors.values) if (d !== a.door) d.close()
                a.socket.send(ToHost.write(ToHost.Hello(VERSION, me.id, name(), app, Proof.hello(me, r.id, m.nonce, r.spki))))
            }
            is FromHost.Welcome -> if (a === chosen) { isUp = true; saidAt = now; events.up(m, a.door.address) }
            is FromHost.Reject -> if (a === chosen) refuse(m.code)
            else -> Unit
        }
    }
    private fun refuse(code: String) { wanted = false; hangUp(); events.refused(code) }

    companion object {
        /** 등록한 주소는 마지막으로 통한 것부터 이만큼 기억하고 한꺼번에 건다. */
        const val ADDRESSES = 6
        /** 새로 들은 주소는 이만큼만 함께 건다. */
        private const val HINTS = 4
        private const val FIRST = 300L
        private const val LAST = 1000L
        private const val HANDSHAKE = 2500L
        private const val SLOWEST = 10_000L
        private const val FRESH = 500L
        const val TRYING = 5000L
    }
}

/** QR에 담긴 등록 정보 */
data class Invite(val host: String, val name: String, val os: String, val addresses: List<String>, val spki: String?, val token: String?) {
    companion object {
        private val PRINT = Regex("[A-Za-z0-9_-]{43}")
        private val ADDRESS = Regex("(\\d{1,3})\\.(\\d{1,3})\\.(\\d{1,3})\\.(\\d{1,3}):(\\d{2,5})")
        /** PC에서 시험할 때만 자기 자신에게 건다. */
        private val LOCAL = System.getProperty("deck.local") == "true"

        fun parse(text: String): Invite? {
            val query = text.removePrefix("deck://pair?").takeIf { it != text && text.length <= 1024 } ?: return null
            val q = try {
                query.split('&').mapNotNull { p -> p.split('=', limit = 2).takeIf { it.size == 2 }?.let { it[0] to java.net.URLDecoder.decode(it[1], "UTF-8") } }.toMap()
            } catch (_: IllegalArgumentException) { return null }
            if (q["v"] != "1") return null
            val addresses = q["a"].orEmpty().split(',').filter(::address).distinct()
            val host = q["h"]?.takeIf(Proof::plain) ?: return null
            val spki = q["k"]?.takeIf(PRINT::matches) ?: return null
            val token = q["t"]?.takeIf(Proof::plain) ?: return null
            if (addresses.isEmpty()) return null
            return Invite(host, tidy(q["n"].orEmpty(), 40).ifEmpty { "PC" }, if (q["o"] == "macos") "macos" else "windows", addresses, spki, token)
        }
        /** 집 안 네트워크의 주소와 포트만 받는다. QR이나 옆 기기가 태블릿을 바깥 서버로 보내지 못하게 한다. */
        fun address(text: String): Boolean {
            val m = ADDRESS.matchEntire(text) ?: return false
            val (a, b, c, d) = m.groupValues.drop(1).take(4).map { it.toInt() }
            if (listOf(a, b, c, d).any { it > 255 } || m.groupValues[5].toInt() !in 1024..65535) return false
            return a == 10 || a == 172 && b in 16..31 || a == 192 && b == 168 || a == 100 && b in 64..127 || a == 169 && b == 254 || a == 127 && LOCAL
        }
    }
}

/** 등록 한 번. QR이면 토큰으로 바로 끝나고, 가까운 컴퓨터에서 골랐으면 양쪽에서 여섯 자리를 비교한다. */
class Pairing(
    private val me: Identity, private val name: String, private val app: String, private val dialer: Dialer, private val invite: Invite,
    private val nonce: () -> String, private val clock: () -> Long, private val changed: () -> Unit,
) {
    enum class Step { CONNECTING, COMPARE, DONE, FAILED }
    var step = Step.CONNECTING; private set
    var code: String? = null; private set
    var failure: String? = null; private set
    var record: HostRecord? = null; private set
    private val keyHash = Proof.hash(me.publicKey)
    private val attempts = ArrayList<Attempt>()
    private var chosen: Attempt? = null
    private var commit: String? = null
    private var mine: String? = null
    var accepted = false; private set
    private var limitAt = 0L
    private var heardAt = 0L
    private var saidAt = 0L
    val wakeAt: Long? get() = when (step) {
        Step.CONNECTING -> limitAt
        Step.COMPARE -> minOf(limitAt, heardAt + Limits.SILENT, saidAt + Limits.BEAT)
        else -> null
    }

    private inner class Attempt : SocketEvents {
        lateinit var socket: Socket
        var spki = ""
        override fun opened(spki: String) { this.spki = spki }
        override fun text(text: String) { if (this in attempts) { heardAt = clock(); receive(this, text) } }
        override fun closed() { if (attempts.remove(this) && (this === chosen || attempts.isEmpty())) fail("pair_unreachable") }
    }
    private fun say(m: ToHost) { saidAt = clock(); chosen?.socket?.send(ToHost.write(m)) }

    fun start(now: Long) {
        limitAt = now + CONNECT
        for (address in invite.addresses.take(Peer.ADDRESSES)) { val a = Attempt(); attempts += a; a.socket = dialer.dial(address, invite.spki, a) }
        if (attempts.isEmpty()) fail("pair_unreachable")
    }
    /** 숫자를 견주는 동안에도 서로 살아 있는지 본다. 상대가 사라졌는데 사용자가 기다리고 있으면 안 된다. */
    fun tick(now: Long) {
        when (step) {
            Step.CONNECTING -> if (now >= limitAt) fail("pair_unreachable")
            Step.COMPARE -> if (now >= limitAt) fail("pair_expired") else if (now - heardAt >= Limits.SILENT) fail("pair_unreachable") else if (now - saidAt >= Limits.BEAT) say(ToHost.Beat)
            else -> Unit
        }
    }
    fun accept() { if (step == Step.COMPARE && !accepted) { accepted = true; say(ToHost.PairAccept); changed() } }
    fun cancel() { close(); if (step != Step.DONE) { step = Step.FAILED; failure = null } }

    private fun receive(a: Attempt, text: String) {
        val m = try { FromHost.read(text) } catch (_: BadMessage) { fail("pair_unreachable"); return } ?: return
        when {
            m is FromHost.Reject -> fail(m.code)
            m is FromHost.Challenge && chosen == null -> {
                if (m.host != invite.host || !Proof.plain(m.nonce) || invite.spki != null && a.spki != invite.spki) { fail("pair_untrusted"); return }
                if (m.v.firstOrNull() != VERSION[0]) { fail(if ((m.v.firstOrNull() ?: 0) > VERSION[0]) "update_tablet" else "update_host"); return }
                chosen = a
                for (other in attempts.filter { it !== a }) { attempts.remove(other); other.socket.close() }
                say(ToHost.Pair(VERSION, me.id, name, app, Proof.encode(me.publicKey), invite.token, Proof.pair(me, invite.host, m.nonce, a.spki, invite.token)))
            }
            a !== chosen -> Unit
            // 컴퓨터가 약속을 먼저 냈다. 그 뒤에야 내 nonce를 보여 준다.
            m is FromHost.PairCommit && commit == null && invite.token == null -> { commit = m.commit; mine = nonce(); say(ToHost.PairNonce(mine!!)) }
            m is FromHost.PairReveal && mine != null && code == null -> {
                if (Proof.commit(a.spki, keyHash, m.nonce) != commit) { fail("pair_untrusted"); return }
                code = Proof.code(a.spki, keyHash, mine!!, m.nonce)
                step = Step.COMPARE; limitAt += Limits.PAIR
                changed()
            }
            m is FromHost.Paired -> {
                // 태블릿에서 숫자가 같다고 하기 전에 등록됐다고 말하는 상대는 믿지 않는다.
                if (invite.token == null && !accepted) { fail("pair_untrusted"); return }
                record = HostRecord(invite.host, invite.name, invite.os, "desktop", 1, a.spki, invite.addresses.take(Peer.ADDRESSES))
                step = Step.DONE; close(); changed()
            }
        }
    }
    private fun fail(code: String) {
        if (step == Step.DONE || step == Step.FAILED) return
        // QR 없이 고른 사람에게 QR이 낡았다고 하지 않는다. 컴퓨터의 등록 창이 닫혀 있는 것이다.
        step = Step.FAILED; failure = if (code == "pair_expired" && invite.token == null) "pair_closed" else code; close(); changed()
    }
    private fun close() { val old = attempts.toList(); attempts.clear(); old.forEach { it.socket.close() } }

    private companion object { const val CONNECT = 6000L }
}
