package deck.core

import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.ScheduledFuture
import java.util.concurrent.ScheduledThreadPoolExecutor
import java.util.concurrent.ThreadFactory
import java.util.concurrent.TimeUnit

/**
 * 엔진을 스레드 하나에서 돌린다. 화면의 의도, 소켓의 사건, 기기의 알림이 어느 스레드에서 오든 온 순서대로 하나씩 처리하고,
 * 엔진이 바라는 시각에 깨운다.
 *
 * 예상하지 못한 오류가 나면 모든 연결을 끊는다. 컴퓨터는 끊긴 연결의 자격을 그 자리에서 버리므로 어긋난 상태로 명령이 나갈 수 없다.
 * 그 뒤 저장된 설정에서 새 엔진을 시작한다. 되풀이되면 점점 늦게 시작한다.
 *
 * dialer는 사건을 아무 스레드에서나 알려도 된다. 연결마다 순서만 지키면 된다.
 */
class Runner(
    private val me: Identity, private val dialer: Dialer, private val store: Store, private val device: Device,
    threads: ThreadFactory, private val crashed: (Throwable) -> Unit,
) {
    private val thread = ScheduledThreadPoolExecutor(1, threads).apply {
        removeOnCancelPolicy = true
        executeExistingDelayedTasksAfterShutdownPolicy = false
    }

    // 아래는 모두 엔진의 스레드에서만 만진다.
    @Volatile private var engine: Engine? = null
    private val lines = LinkedHashSet<Line>()
    private var alarm: ScheduledFuture<*>? = null
    private var alarmAt = 0L
    private var attached = false
    private var online = true
    private var awake = true
    private var failures = 0
    private var failedAt = 0L

    init { store.failed = { with { it.unsaved() } } }

    // ── 바깥에서 부르는 것. 어느 스레드에서나 부른다. ──

    fun start() = post { boot() }
    fun stop() { post { hangUp(); engine = null }; thread.shutdown() }
    fun intent(text: String) = post { if (!attached && "\"ready\"" in text) attached = true; engine?.intent(text) }
    fun network(on: Boolean) = post { online = on; engine?.network(on) }
    fun visible(on: Boolean) = post { awake = on; engine?.visible(on) }
    fun metaChanged() = with { it.metaChanged() }
    fun found(list: List<Invite>) = with { it.found(list) }
    fun scanned(text: String) = with { it.scanned(text) }
    fun scanClosed(denied: Boolean) = with { it.scanClosed(denied) }
    /** 내보낼 글을 건넨다. 엔진이 다시 시작하는 중이면 null */
    fun export(take: (String?) -> Unit) = post { take(engine?.export()) }
    fun exported(ok: Boolean) = with { it.exported(ok) }
    fun imported(text: String?) = with { it.imported(text) }
    fun picture(path: String): ByteArray? = engine?.picture(path)

    // ── 스레드 ──

    private fun with(work: (Engine) -> Unit) = post { engine?.let(work) }
    private fun post(work: () -> Unit) { try { thread.execute { guard(work) } } catch (_: RejectedExecutionException) {} }

    private fun guard(work: () -> Unit) {
        try { work(); plan() } catch (e: Exception) { fail(e) } catch (e: StackOverflowError) { fail(e) } catch (e: AssertionError) { fail(e) }
    }

    /**
     * 엔진이 바라는 시각에 한 번 깨운다. 시각이 그대로면 이미 맞춰 둔 것을 쓴다.
     * 예약을 재는 시계는 기기가 잠든 동안 멈춘다. 그만큼 늦어졌으면 다시 맞춘다.
     */
    private fun plan() {
        val at = engine?.wakeAt
        val old = alarm
        val left = if (at == null) 0 else (at - device.now()).coerceAtLeast(0)
        if (at != null && old != null && at == alarmAt && !old.isDone && old.getDelay(TimeUnit.MILLISECONDS) <= left + SLACK) return
        old?.cancel(false)
        alarm = if (at == null) null else thread.schedule({ alarm = null; guard { engine?.tick() } }, left, TimeUnit.MILLISECONDS)
        alarmAt = at ?: 0
    }

    private fun boot() {
        val e = Engine(me, Dialer(::dial), store, device)
        engine = e
        e.start(again = failures > 0)
        if (!online) e.network(false)
        if (!awake) e.visible(false)
        if (attached) e.intent("{\"t\":\"ready\"}")
    }

    private fun fail(error: Throwable) {
        engine = null
        alarm?.cancel(false); alarm = null
        hangUp()
        val now = device.now()
        failures = if (now - failedAt < CALM) failures + 1 else 1
        failedAt = now
        crashed(error)
        try { val _ = thread.schedule({ guard(::boot) }, (FIRST shl (failures - 1).coerceAtMost(5)), TimeUnit.MILLISECONDS) } catch (_: RejectedExecutionException) {}
    }

    // ── 연결 ──

    private fun hangUp() { val old = lines.toList(); lines.clear(); old.forEach { it.close() } }
    private fun dial(address: String, pin: String?, events: SocketEvents): Socket {
        val line = Line(events)
        lines += line
        line.socket = dialer.dial(address, pin, line)
        return line
    }

    /** 연결 하나. 사건을 엔진의 스레드로 옮긴다. 닫은 뒤에 도착한 것은 버린다. */
    private inner class Line(private val events: SocketEvents) : SocketEvents, Socket {
        lateinit var socket: Socket
        private var over = false
        override fun opened(spki: String) = post { if (!over) events.opened(spki) }
        override fun text(text: String) = post { if (!over) events.text(text) }
        override fun closed() = post { if (!over) { over = true; lines -= this; events.closed() } }
        override fun send(text: String) { if (!over) socket.send(text) }
        override fun close() { if (!over) { over = true; lines -= this; socket.close() } }
    }

    private companion object {
        const val FIRST = 200L
        /** 이만큼 탈이 없었으면 처음부터 다시 센다. */
        const val CALM = 60_000L
        const val SLACK = 20L
    }
}
