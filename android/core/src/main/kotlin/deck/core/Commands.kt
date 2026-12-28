package deck.core

/** 보낸 명령과 그 결과. 답이 없으면 '확인 못 함'으로 끝낸다. 어떤 경우에도 다시 보내지 않는다. */
class Commands(private val send: (String, ToHost) -> Unit, private val wall: () -> Long, private val events: Events) {
    interface Events {
        fun finished(ref: Int, result: String, reason: Reason?)
        fun logged()
    }
    private class Waiting(val host: String, val app: String?, val ref: Int?, val entry: String?, val at: Long, val after: (result: String, reason: Reason?) -> Unit)
    private val waiting = LinkedHashMap<Int, Waiting>()
    private var last = 0
    private var entries = 0
    private val log = ArrayDeque<LogEntry>()
    val entriesView: List<LogEntry> get() = log.toList()

    val wakeAt: Long? get() = waiting.values.firstOrNull()?.let { it.at + Limits.RESULT }

    /**
     * quiet면 기록에 남기지 않는다(음량을 끄는 동안의 중간값, 길게 눌러 반복하는 동안의 둘째부터). after는 결과가 정해지면 한 번 불린다.
     * 돌려주는 값은 기록의 이름이다. 컴퓨터가 하지 않은 것을 다시 보낼 때 entry로 건네면 새 줄 대신 그 줄에 적는다.
     */
    fun send(permit: Permit, target: Target, focus: Focus?, ref: Int?, label: Text, app: String?, now: Long, quiet: Boolean, entry: String? = null, after: (result: String, reason: Reason?) -> Unit): String? {
        val id = ++last
        val window = focus.takeIf { target.scope != "host" }
        send(permit.host, ToHost.Action(id, permit.epoch, permit.nonce, target.action, window?.epoch, window?.modeEpoch, window?.map, target.args))
        val line = if (quiet) null else entry?.takeIf { rewrite(it, "pending", null) } ?: note(permit.host, app, label, "pending", null)
        waiting[id] = Waiting(permit.host, app, ref, line, now, after)
        return line
    }

    /** 보내지 않고 끝난 누름도 기록한다. 왜 아무 일도 없었는지 알 수 있어야 한다. */
    fun refuse(host: String?, ref: Int?, label: Text, app: String?, reason: Reason?) {
        if (host != null) note(host, app, label, "cancelled", reason)
        if (ref != null) events.finished(ref, "cancelled", reason)
    }
    /** 여러 명령으로 이루어진 누름이 끝났다. 하나하나는 따로 기록했다. */
    fun finish(ref: Int, result: String, reason: Reason?) = events.finished(ref, result, reason)

    fun result(host: String, m: FromHost.ActionResult, reason: Reason?) {
        val w = waiting[m.id]?.takeIf { it.host == host } ?: return
        // 답이 도착하기 전에 다른 창이 앞으로 와도 누른 순간의 앱 이름으로 안내한다.
        val why = if (reason == null || w.app == null) reason else reason.copy(params = reason.params.orEmpty() + ("app" to w.app))
        close(m.id, m.state, why)
    }
    /** 연결이 끝났다. 기다리던 명령은 실행됐는지 알 수 없다. */
    fun lost(host: String) = waiting.filterValues { it.host == host }.keys.toList().forEach { close(it, "unknown", Reason("no_answer")) }
    fun tick(now: Long) = waiting.filterValues { now - it.at >= Limits.RESULT }.keys.toList().forEach { close(it, "unknown", Reason("no_answer")) }
    fun forget(host: String) { waiting.values.removeIf { it.host == host }; log.removeAll { it.hostId == host }; events.logged() }

    private fun close(id: Int, result: String, reason: Reason?) {
        val w = waiting.remove(id) ?: return
        if (w.entry != null) { val _ = rewrite(w.entry, result, reason) }
        if (w.ref != null) events.finished(w.ref, result, reason)
        w.after(result, reason)
    }
    /** 그 줄이 이미 밀려났으면 false */
    private fun rewrite(entry: String, result: String, reason: Reason?): Boolean {
        val i = log.indexOfFirst { it.id == entry }
        if (i >= 0) { log[i] = log[i].copy(result = result, reason = reason); events.logged() }
        return i >= 0
    }

    private fun note(host: String, app: String?, label: Text, result: String, reason: Reason?): String {
        val id = "c${++entries}"
        log.addFirst(LogEntry(id, wall(), host, app, label, result, reason)); if (log.size > 50) log.removeLast()
        events.logged()
        return id
    }
}
