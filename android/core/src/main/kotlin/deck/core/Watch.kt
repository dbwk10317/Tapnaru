package deck.core

import kotlin.math.roundToInt
import kotlin.math.roundToLong

/** 컴퓨터 한 대의 부하 기록. 끊긴 동안은 빈 값으로 남겨 선을 잇지 않는다. */
class Load {
    private var last: Metrics? = null
    private var at: Long? = null
    private val history = ArrayDeque<Pair<Long, Int?>>()

    fun put(m: Metrics?, now: Long) {
        last = m; at = if (m == null) null else now
        if (m != null) { history.addLast(now to lead(m)); while (history.size > 90) history.removeFirst() }
    }

    private fun lead(m: Metrics) = m.gpu ?: m.cpu

    fun view(now: Long): HostMetrics? {
        val m = last ?: return null
        val seconds = arrayOfNulls<Int>(SPAN)
        for ((t, v) in history) { val i = SPAN - 1 - ((now - t) / 1000).toInt(); if (i in 0 until SPAN) seconds[i] = v }
        // 보고 간격이 1초에서 조금 어긋나 생긴 한 칸짜리 구멍은 앞의 값으로 메운다. 두 칸부터는 끊긴 것이다.
        for (i in 1 until SPAN - 1) if (seconds[i] == null && seconds[i - 1] != null && seconds[i + 1] != null) seconds[i] = seconds[i - 1]
        return HostMetrics(
            ageMs = now - at!!, lead = if (m.gpu != null) "gpu" else "cpu", cpu = m.cpu, gpu = m.gpu,
            ramUsed = m.ram?.getOrNull(0), ramTotal = m.ram?.getOrNull(1), vramUsed = m.vram?.getOrNull(0), vramTotal = m.vram?.getOrNull(1),
            temp = m.temp, diskUsed = m.disk, history = seconds.toList(),
        )
    }
    private companion object { const val SPAN = 60 }
}

/** 작업 목록과 남은 시간 추정 */
class Jobs {
    private class Track(var job: Job, var at: Long) { val samples = ArrayDeque<Pair<Long, Int>>() }
    private val tracks = LinkedHashMap<Pair<String, String>, Track>()

    fun put(host: String, jobs: List<Job>, now: Long) {
        tracks.keys.removeIf { it.first == host && jobs.none { j -> j.id == it.second } }
        for (j in jobs) {
            val t = tracks.getOrPut(host to j.id) { Track(j, now) }
            // 번호가 같아도 되돌아간 진행은 새로 시작한 작업이다. 옛 표본으로 예측하지 않는다.
            if (j.done != null && (t.samples.lastOrNull()?.second ?: 0) > j.done || j.state != "running") t.samples.clear()
            if (j.state == "running" && j.done != null && t.samples.lastOrNull()?.second != j.done) {
                t.samples.addLast(now - j.ageMs to j.done); if (t.samples.size > 20) t.samples.removeFirst()
            }
            t.job = j; t.at = now
        }
    }

    fun view(now: Long, linked: (String) -> Boolean): List<JobView> = tracks.entries.map { (key, t) ->
        val j = t.job
        val age = now - t.at + j.ageMs
        val state = if (j.state in Unfinished && !linked(key.first)) "stale" else j.state
        JobView(
            id = "${key.first}/${j.id}", hostId = key.first, app = j.app, kind = j.kind, state = state, done = j.done, total = j.total, unit = j.unit,
            // 앱이 알린 뒤로도 시간은 흘렀다.
            elapsedMs = j.elapsedMs?.plus(if (state == "running" || state == "reconnecting") age else 0), etaMs = eta(t, now), ageMs = age,
        )
    }.sortedWith(compareBy({ it.state !in Unfinished }, { it.ageMs }))

    /** 표본이 다섯 개 이상일 때만 최근 속도로 남은 시간을 어림한다. */
    private fun eta(t: Track, now: Long): Long? {
        val total = t.job.total ?: return null
        if (t.job.state != "running" || t.samples.size < 5) return null
        val (t0, d0) = t.samples.first(); val (t1, d1) = t.samples.last()
        if (d1 <= d0 || t1 <= t0) return null
        val perStep = (t1 - t0).toDouble() / (d1 - d0)
        return ((total - d1) * perStep - (now - t1)).roundToLong().coerceAtLeast(0)
    }
    private companion object { val Unfinished = setOf("running", "reconnecting", "queued", "paused") }
}

internal fun percent(value: Double) = value.roundToInt().coerceIn(0, 100)
