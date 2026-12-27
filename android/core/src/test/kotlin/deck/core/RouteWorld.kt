package deck.core

import deck.host.HostEnv
import deck.host.HostLease
import java.util.PriorityQueue
import kotlin.random.Random

/** 독립적인 세 시계, 두 연결과 두 호스트의 실제 입력 자격 검사를 가상 시간에 돌린다. */
internal class World(seed: Long, val hosts: List<String> = listOf("a", "b")) {
    val random = Random(seed)
    var t = 0L
    private var order = 0L
    private class Event(val at: Long, val order: Long, val run: () -> Unit)
    private val queue = PriorityQueue<Event>(compareBy<Event>({ it.at }, { it.order }))
    fun after(ms: Long, run: () -> Unit) { queue += Event(t + ms, order++, run) }

    val trace = ArrayDeque<String>()
    fun log(line: String) { trace += "$t $line"; if (trace.size > 400) trace.removeFirst() }

    inner class Pipe(val spike: () -> Long) {
        private var last = 0L
        var open = true
        fun push(run: () -> Unit) {
            if (!open) return
            last = maxOf(last, t + spike())
            queue += Event(last, order++) { if (open) run() }
        }
    }

    /** 연결 한 번. 다시 이으면 새 것이다. */
    inner class Link(val host: String) { val down = Pipe(latency); val up = Pipe(latency); var ready = false; var dead = false }

    inner class Host(val id: String) {
        val clock = random.nextLong(1_000_000_000)
        val now get() = t + clock
        var env = HostEnv()
        var nonces = 0
        /** 이 컴퓨터가 지금 상대하는 연결. 새 연결이 오면 옛 연결의 메시지는 버린다. */
        var link: Link? = null
        var frozenUntil = 0L
        val lease = HostLease({ "$id${++nonces}" }, { "J" }) { m -> say(m) }
        var seq = 0L
        var stamp = 0
        fun say(m: FromHost) { val l = link ?: return; log("$id→ $m"); l.down.push { tabletHears(l, m) } }
        /** 멈춘 프로세스는 깨어난 뒤에 온 순서대로 처리한다. */
        private val inbox = ArrayDeque<() -> Unit>()
        fun run(work: () -> Unit) { inbox += work; if (inbox.size == 1) pump() }
        private fun pump() {
            while (inbox.isNotEmpty()) {
                if (t < frozenUntil) { after(frozenUntil - t) { pump() }; return }
                inbox.first()(); inbox.removeFirst()
            }
            timer()
        }
        private fun timer() { val at = lease.wakeAt ?: return; val mine = ++stamp; after((at - now).coerceAtLeast(0)) { if (mine == stamp) run { lease.tick(now); lease.wakeAt?.let { if (it <= now) fail("$id: 이미 지난 시각에 깨우라고 한다") } } } }
        fun update(next: HostEnv) = run {
            if (next != env) { env = next; lease.update(next); report(null) }
        }
        fun change(f: (HostEnv) -> HostEnv) = run { val next = f(env); if (next != env) { env = next; lease.update(next); report(null) } }
        fun report(probe: String?) = say(FromHost.Context(++seq, false, probe, screen = env.screen, paused = env.paused))
        val accepts get() = lease.run { nonceList.any { check(currentEpoch, it, now) == null } }
        private val nonceList get() = (1..nonces).toList().takeLast(8).map { "$id$it" }
        private val currentEpoch get() = lease.highest
        fun hears(from: Link, m: ToHost) = run {
            if (from === link) when (m) {
                is ToHost.LeaseRequest -> { lease.request(m.epoch, m.basis, now); if (lease.confirming) fail("컴퓨터에서 추가 확인을 요구했다") }
                is ToHost.LeaseAnswer -> lease.answer(m.epoch, m.nonce, now)
                is ToHost.LeaseRelease -> lease.release(m.epoch)
                is ToHost.Action -> { val code = lease.check(m.epoch, m.nonce, now); executed(this, m, code) }
                else -> Unit
            }
        }
    }
    val computers = hosts.associateWith { Host(it) }

    // ── 태블릿 ──
    private val tabletClock = random.nextLong(1_000_000_000)
    val now get() = t + tabletClock
    private val links = HashMap<String, Link>()
    var latency: () -> Long = { random.nextLong(1, 12) }
    val route = Route({ host, m -> log("→$host $m"); links[host]?.let { l -> if (l.ready) l.up.push { computers.getValue(host).hears(l, m) } } })
    private var stamp = 0
    private fun tick() { val at = route.wakeAt ?: return; val mine = ++stamp; after((at - now).coerceAtLeast(0)) { if (mine == stamp) {
        route.step(now)
        // 할 일을 마치고도 지난 시각을 주면 부르는 쪽이 쉬지 않고 돈다.
        route.wakeAt?.let { if (it <= now) fail("이미 지난 시각에 깨우라고 한다") }
        after()
    } } }
    private var lastPhase = ""
    private fun after() {
        tick()
        val p = "${route.phase} ${route.target} ${route.expected} ${route.reason?.code}"
        if (p != lastPhase) { lastPhase = p; log("태블릿 $p"); onPhase() }
        check()
    }
    var onPhase: () -> Unit = {}
    fun tablet(f: () -> Unit) { f(); after() }

    private fun tabletHears(link: Link, m: FromHost) {
        val host = link.host
        if (links[host] !== link || !link.ready) return
        when (m) {
            is FromHost.Context -> route.context(host, m, now)
            is FromHost.LeaseChallenge -> route.challenge(host, m.epoch, m.nonce, now)
            is FromHost.LeaseRefused -> route.refused(host, m.epoch, m.code, now)
            is FromHost.LeaseEnded -> route.ended(host, m.epoch, m.code, now)
            else -> Unit
        }
        after()
    }

    /** 태블릿이 이 컴퓨터의 말을 하나 빠뜨렸다. 처음부터 다시 듣는다. */
    fun skip(host: String) {
        val l = links[host]?.takeIf { it.ready && !it.dead } ?: return
        log("순번 빠짐 $host")
        tablet { route.resync(host, now) }
        l.up.push { computers.getValue(host).let { h -> h.run { if (h.link === l) h.report(null) } } }
    }

    fun connect(host: String) {
        if (host in links) return
        val c = computers.getValue(host)
        val l = Link(host)
        links[host] = l
        c.run {
            if (l.dead) return@run
            c.lease.close(); c.link = l
            val highest = c.lease.highest
            l.down.push { if (links[host] === l) { l.ready = true; log("연결 $host"); route.linkUp(host, highest, now); after() } }
            c.report(null)
        }
    }
    /** 연결이 끊긴다. 태블릿은 늦게 알 수 있고, 보내던 것은 사라지거나 늦게 닿는다. */
    fun cut(host: String, noticed: Long, deliverPending: Boolean) {
        val l = links[host]?.takeIf { !it.dead } ?: return
        l.dead = true; l.down.open = false
        if (!deliverPending) l.up.open = false
        log("끊김 $host")
        after(noticed) { if (links[host] === l) { links.remove(host); if (l.ready) { route.linkDown(host, now); after() } } }
    }

    fun pick(host: String) = tablet { route.pick(host, now) }

    // ── 사용자 ──
    var commands = 0
    var done = 0
    var rejected = 0
    val doneAt = ArrayList<Pair<Long, String>>()
    fun tap() {
        val p = route.permit(now) ?: return
        val message = ToHost.Action(++commands, p.epoch, p.nonce, "x")
        sentTo[message.id] = p.host to t
        links.getValue(p.host).let { l -> l.up.push { computers.getValue(p.host).hears(l, message) } }
    }
    private val sentTo = HashMap<Int, Pair<String, Long>>()
    private fun executed(h: Host, m: ToHost.Action, code: String?) {
        if (code != null) { rejected++; return }
        done++
        val (to, at) = sentTo.getValue(m.id)
        if (h.lease.holding != "single") fail("연결에 부여한 자격이 다르다")
        if (to != h.id) fail("다른 컴퓨터가 실행했다")
        // 명령을 보낸 순서와 실행한 순서가 컴퓨터 사이에서 뒤바뀌지 않는다.
        doneAt.lastOrNull()?.let { (prev, host) -> if (host != h.id && at < prev) fail("앞 컴퓨터의 명령이 뒤늦게 실행됐다") }
        doneAt += at to h.id
        if (doneAt.size > 50) doneAt.removeAt(0)
    }

    // ── 검사 ──
    fun fail(why: String): Nothing = throw AssertionError("$why @${t}\n" + trace.joinToString("\n"))
    private fun check() {
        val holders = computers.values.filter { it.accepts }
        if (holders.size > 1) fail("두 컴퓨터가 동시에 명령을 받아들인다")
        val p = route.permit(now)
        if (p != null && holders.any { it.id != p.host }) fail("${p.host}에 보내는 동안 ${holders.map { it.id }}도 받아들인다")
        if ((route.phase == Phase.CONTROLLING) != (route.target != null)) fail("대상 표시가 상태와 다르다")
        if (p != null && route.target != p.host) fail("보이는 대상과 보내는 곳이 다르다")
    }

    fun run(until: Long) {
        while (true) {
            val e = queue.peek() ?: break
            if (e.at > until) break
            queue.poll(); t = maxOf(t, e.at); e.run()
            steps++
            if (steps % 4 == 0L) check()
        }
        t = maxOf(t, until)
    }
    var steps = 0L

    fun start() {
        route.configure(hosts, now)
        hosts.forEach { connect(it) }
        tablet { route.step(now) }
    }

}
