package deck.core

import kotlin.random.Random
import kotlin.test.*

/** 장면 그림의 차례. 시간은 모두 부르는 쪽이 준다. */
class ShotsTest {
    private val shots = Shots()
    private fun s(n: Int) = Shots.Scene("obs", "sc$n")
    private val all = listOf(s(0), s(1), s(2))
    /** 답이 바로 오는 컴퓨터에 부탁한 차례 */
    private fun flow(from: Long, to: Long, on: Shots.Scene? = s(0), next: Shots.Scene? = null, shown: List<Shots.Scene> = all): List<Pair<Long, Shots.Scene>> {
        val out = ArrayList<Pair<Long, Shots.Scene>>(); var now = from
        while (now <= to) {
            while (true) { val q = shots.next(shown, on, next, now) ?: break; out += now to q; assertEquals(emptyList(), shots.got(q, "p${q.ref}-$now", now).filter(shots::uses)) }
            now = maxOf(now + 1, shots.wakeAt ?: break)
        }
        return out
    }

    @Test fun `그림이 없는 장면은 보이는 차례대로 바로 부탁한다`() { assertEquals(listOf(0L to s(0), 0L to s(1), 0L to s(2)), flow(0, 14_999)); assertEquals("psc1-0", shots.name(s(1))) }

    @Test fun `나가고 있거나 다음에 나갈 장면은 자주 찍고 숨어 있는 장면은 두 번만 찍는다`() {
        val seen = flow(0, 900_000, next = s(2)).groupBy({ it.second }, { it.first })
        assertEquals((0..60).map { it * 15_000L }, seen[s(0)]); assertEquals((0..60).map { it * 15_000L }, seen[s(2)]); assertEquals(listOf(0L, 300_000), seen[s(1)])
        // 앱과 다시 이어지면 찍은 지 오래된 것부터 두 번까지 새로 찍는다. 컴퓨터와 잠깐 끊긴 것으로는 새로 찍지 않는다.
        shots.again(); assertEquals(listOf(900_001L to s(1)), flow(900_001, 900_001)); assertEquals(listOf(1_200_001L), flow(900_002, 2_000_000).filter { it.second == s(1) }.map { it.first })
        shots.down(2_000_000); shots.up(2_200_000); assertEquals(emptyList(), flow(2_200_000, 2_900_000, on = null)); shots.down(3_000_000); shots.up(4_000_000); assertEquals(listOf(4_000_000L, 4_300_000), flow(4_000_000, 5_000_000, on = null).filter { it.second == s(1) }.map { it.first })
        // 나갔던 장면은 내려온 뒤에 다시 찍지 않는다. 볼 장면이 모두 그러면 깨울 것도 없다.
        assertEquals(emptyList(), flow(5_000_001, 9_000_000, on = null)); assertNull(shots.wakeAt)
    }

    @Test fun `까맣게 찍힌 숨은 장면은 조금 뒤에 한 번만 더 찍는다`() {
        fun blank(from: Long, to: Long): List<Long> { val at = ArrayList<Long>(); var now = from; while (now <= to) { shots.next(listOf(s(1)), null, null, now)?.let { at += now; val _ = shots.got(it, null, now) }; now = maxOf(now + 1, shots.wakeAt ?: break) }; return at }
        assertEquals(listOf(0L, 15_000), blank(0, 9_000_000)); assertNull(shots.wakeAt); shots.again(); assertEquals(listOf(9_000_001L, 9_015_001), blank(9_000_001, 99_000_000))
        // 나가면 곧바로 찍는다.
        assertNull(shots.next(listOf(s(1)), s(0), null, 99_000_001)); assertNull(shots.next(listOf(s(1)), s(1), null, 99_000_002)); assertEquals(99_001_502, shots.wakeAt); assertEquals(s(1), shots.next(listOf(s(1)), s(1), null, 99_001_502))
    }

    @Test fun `막 나가기 시작한 장면은 전환이 끝난 뒤에 한 번 찍는다`() {
        flow(0, 1000); assertNull(shots.next(all, s(1), null, 2000)); assertEquals(3500, shots.wakeAt); assertEquals(listOf(3500L to s(1)), flow(2001, 10_000, on = s(1)))
        // 처음 본 장면은 전환을 기다리지 않는다. 언제부터 나갔는지 모르지만 이미 나가고 있다.
        val fresh = Shots(); assertEquals(s(0), fresh.next(all, s(0), null, 50)); val _ = fresh.got(s(0), "a", 60); assertEquals(s(1), fresh.next(all, s(0), null, 61))
    }

    @Test fun `답을 받기 전에는 다음 것을 부탁하지 않고 오지 않으면 다음 차례로 넘어간다`() {
        assertEquals(s(0), shots.next(all, null, null, 0)); assertNull(shots.next(all, null, null, 100)); assertEquals(Limits.RESULT, shots.wakeAt)
        assertEquals(emptyList(), shots.got(s(1), "다른 것", 200), "부탁하지 않은 그림은 버린다"); assertNull(shots.name(s(1))); assertNull(shots.next(all, null, null, 2999))
        assertEquals(s(1), shots.next(all, null, null, 3000)); assertEquals(emptyList(), shots.got(s(0), "늦은 것", 3001)); assertNull(shots.name(s(0)))
        shots.up(3002); assertEquals(s(1), shots.next(listOf(s(1)), null, null, 3002), "새로 이어지면 앞의 부탁은 잊는다")
    }

    @Test fun `찍지 못해도 앞의 그림을 지키고 새 그림이 오면 앞의 것을 물린다`() {
        fun one(at: Long, name: String?): List<String> { assertEquals(s(0), shots.next(listOf(s(0)), s(0), null, at)); return shots.got(s(0), name, at) }
        assertEquals(emptyList(), one(0, "a")); assertEquals(emptyList(), one(15_000, null)); assertEquals("a", shots.name(s(0))); assertEquals(listOf("a"), one(30_000, "b")); assertEquals(emptyList(), one(45_000, "b"), "같은 그림이면 물릴 것이 없다"); assertEquals("b", shots.name(s(0)))
        // 다른 장면이 같은 그림을 쓰고 있으면 물리지 않는다.
        assertEquals(s(1), shots.next(listOf(s(1)), null, null, 45_001)); assertEquals(emptyList(), shots.got(s(1), "b", 45_002)); assertEquals(emptyList(), one(60_001, "c")); assertTrue(shots.uses("b"))
    }

    @Test fun `장면이 아무리 많아도 목록에 담기는 만큼만 지닌다`() {
        val gone = ArrayList<String>(); val most = LiveLimits.LIST
        for (i in 0 until most + 36) { assertEquals(s(i), shots.next(listOf(s(i)), null, null, i * 10L)); gone += shots.got(s(i), "p$i", i * 10L) }
        assertEquals((0 until 36).map { "p$it" }, gone); assertEquals((36 until most + 36).map { "p$it" }, (0 until most + 36).mapNotNull { shots.name(s(it)) })
    }

    @Test fun `장면이 많아 쪽을 오가도 숨은 장면은 두 번만 찍는다`() {
        val pages = (0 until LiveLimits.LIST).map(::s).chunked(12); val times = HashMap<Shots.Scene, Int>(); var now = 0L
        repeat(60) { round -> for ((_, scene) in flow(now, now + 20_000, on = null, shown = pages[round % pages.size])) times.merge(scene, 1, Int::plus); now += 100_000 }
        assertEquals(LiveLimits.LIST, times.size); assertEquals(setOf(2), times.values.toSet())
        assertTrue(pages.flatten().all { shots.name(it) != null }, "앞서 찍은 그림은 그대로 보인다")
    }

    @Test fun `기다리던 장면의 그림인지 알려 준다`() {
        assertFalse(shots.awaits(s(0))); assertEquals(s(0), shots.next(all, null, null, 0)); assertTrue(shots.awaits(s(0))); assertFalse(shots.awaits(s(1)))
        assertEquals(s(1), shots.next(all, null, null, Limits.RESULT)); assertFalse(shots.awaits(s(0)), "늦으면 더 기다리지 않는다"); shots.up(Limits.RESULT); assertFalse(shots.awaits(s(1)))
    }

    @Test fun `보이는 장면이 없으면 깨울 것도 없다`() { assertNull(shots.next(emptyList(), null, null, 0)); assertNull(shots.wakeAt) }

    /** 어떤 순서로 보이고 답이 오든 한 번에 하나만 부탁하고, 깨울 때가 이미 지난 시각이 아니다. */
    @Test fun `무작위`() = repeat(300) { seed ->
        val r = Random(seed); val x = Shots(); val scenes = if (seed % 3 == 0) 160 else 40; var now = 0L; var asked: Shots.Scene? = null; var askedAt = 0L; val held = HashSet<String>()
        repeat(400) {
            now += listOf(0L, 1L, 40L, 900L, 4000L, 20_000L).random(r)
            if (asked != null && r.nextInt(3) != 0) { val name = if (r.nextInt(5) == 0) null else "g${r.nextInt(40)}"; if (name != null) held += name; held -= x.got(asked, name, now).toSet(); asked = null }
            if (r.nextInt(40) == 0) { x.down(now); x.up(now + r.nextInt(400_000)); asked = null }; if (r.nextInt(30) == 0) x.again()
            val shown = List(r.nextInt(5)) { s(r.nextInt(scenes)) }.distinct(); val q = x.next(shown, s(r.nextInt(scenes)).takeIf { r.nextBoolean() }, s(r.nextInt(scenes)).takeIf { r.nextBoolean() }, now)
            assertTrue(q == null || x.awaits(q))
            if (q != null) { assertTrue(q in shown); assertTrue(asked == null || now - askedAt >= Limits.RESULT, "답을 받기 전에 또 부탁했다"); asked = q; askedAt = now }
            assertTrue(x.wakeAt.let { it == null || it > now }, "$seed: $now ${x.wakeAt}")
        }
        assertEquals((0 until scenes).mapNotNull { x.name(s(it)) }.toSet(), held.filterTo(HashSet(), x::uses)); assertTrue((0 until scenes).count { x.name(s(it)) != null } <= LiveLimits.LIST)
    }
}
