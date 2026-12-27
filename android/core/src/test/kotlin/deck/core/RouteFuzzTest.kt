package deck.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

/** 전환, 끊김, 지연, 절전, 잠금, 직접 고르기를 마구 섞는다. 검사는 World.check()가 매 사건마다 한다. */
class RouteFuzzTest {
    private fun chaos(seed: Long, single: Boolean): World {
        val hosts = if (single) listOf("a") else listOf("a", "b")
        val w = World(seed, hosts)
        val r = w.random
        w.latency = {
            when (r.nextInt(100)) { 0 -> r.nextLong(500, 3500); in 1..5 -> r.nextLong(50, 500); else -> r.nextLong(1, 15) }
        }
        w.start()
        fun act() {
            val h = w.computers.getValue(hosts.random(r))
            when (r.nextInt(26)) {
                // 컴퓨터를 고르는 순간 기존 컴퓨터가 멈추거나 끊기면 이전 자격의 만료를 기다려야 한다.
                in 20..23 -> if (!single) {
                    val from = w.route.leaseHost() ?: hosts.random(r); val to = hosts.first { it != from }
                    val old = w.computers.getValue(from)
                    w.after(r.nextLong(0, 80)) { old.frozenUntil = maxOf(old.frozenUntil, w.t + r.nextLong(300, 5000)) }
                    if (r.nextInt(3) > 0) w.after(r.nextLong(0, 80)) { w.cut(from, r.nextLong(0, 40), r.nextBoolean()) }
                    w.after(r.nextLong(0, 80)) { w.pick(to) }
                }
                in 0..5 -> if (!single) w.pick(hosts.random(r))
                6 -> repeat(3) { w.pick(hosts.random(r)) }
                7, 8 -> { w.cut(h.id, r.nextLong(0, 3000), r.nextBoolean()) }
                9 -> h.frozenUntil = maxOf(h.frozenUntil, w.t + r.nextLong(100, 6000))
                10 -> h.change { it.copy(screen = listOf("ready", "locked", "asleep").random(r)) }
                11 -> h.change { it.copy(paused = !it.paused) }
                24, 25 -> w.skip(h.id)
                12 -> w.tablet { w.route.pick(h.id, w.now) }
                13 -> w.tablet { w.route.visible(false, w.now) }
                14 -> w.tablet { w.route.visible(true, w.now) }
                15 -> w.tablet { w.route.refresh(w.now) }
                16 -> w.tablet { w.route.network(r.nextBoolean(), w.now) }
                17 -> w.tablet { w.route.restart(w.now) }
                else -> hosts.forEach { w.connect(it) }
            }
        }
        fun loop() { if (w.t < CHAOS) w.after(r.nextLong(5, 1500)) { act(); loop() } }
        fun tapping() { if (w.t < CHAOS + CALM) w.after(r.nextLong(20, 160)) { w.tap(); tapping() } }
        loop(); tapping()
        w.run(CHAOS)
        // 소란이 멎는다. 모두 켜지고 이어지고 버튼은 더 누르지 않는다.
        w.latency = { r.nextLong(1, 12) }
        w.run(w.t + 6500)
        w.computers.values.forEach { h -> h.change { it.copy(screen = "ready", paused = false) } }
        hosts.forEach { w.cut(it, 0, false); w.after(50) { w.connect(it) } }
        w.tablet { w.route.network(true, w.now); w.route.visible(true, w.now) }
        w.run(w.t + 6000)
        return w
    }

    private fun many(count: Int, first: Long, single: Boolean = false) {
        var events = 0L; var done = 0; var rejected = 0
        for (seed in first until first + count) {
            val w = try { chaos(seed, single) } catch (e: AssertionError) { throw AssertionError("씨앗 $seed: ${e.message}", e) }
            events += w.steps; done += w.done; rejected += w.rejected
            assertEquals(Phase.CONTROLLING, w.route.phase, "씨앗 $seed 끝나고도 돌아오지 않았다\n" + w.trace.takeLast(60).joinToString("\n"))
            assertTrue(w.route.target in w.hosts, "씨앗 $seed")
        }
        println("소란 ${count}회 · 사건 $events · 실행 $done · 거절 $rejected")
        assertTrue(done > 0)
    }

    @Test fun twoHostsFirstSet() = many(1500, 1)
    @Test fun twoHostsSecondSet() = many(1500, 100_000)
    @Test fun twoHostsThirdSet() = many(1000, 200_000)
    @Test fun singleHost() = many(1300, 300_000, single = true)

    @Test fun directSwitchCompletesWithinHalfASecondOnALocalLink() {
        val w = World(77)
        w.start(); w.run(1000)
        repeat(2000) { i ->
            val to = if (w.route.target == "a") "b" else "a"
            w.pick(to)
            assertEquals(null, w.route.permit(w.now))
            w.run(w.t + 500)
            assertEquals(to, w.route.target, "선택 $i")
            w.tap()
        }
        w.run(w.t + 100)
        assertEquals(2000, w.done)
    }

    private companion object { const val CHAOS = 60_000L; const val CALM = 13_000L }
}
