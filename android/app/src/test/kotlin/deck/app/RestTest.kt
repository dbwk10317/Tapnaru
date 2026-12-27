package deck.app

import kotlin.test.*

/** 화면을 켜 두는 때와 어둡게 하는 때 */
class RestTest {
    private val minute = 60_000L
    private fun rest(after: Long = 15 * minute, linked: Boolean = true) = Rest().also { it.after = after; it.update(0, visible = true, linked = linked) }

    @Test fun `손을 대지 않으면 어두워지고 그때의 첫 손길은 화면만 밝힌다`() {
        val r = rest()
        assertFalse(r.dim(15 * minute - 1)); assertFalse(r.blind(15 * minute - 1)); assertTrue(r.dim(15 * minute)); assertTrue(r.blind(15 * minute))
        val at = 20 * minute; r.touch(at); assertFalse(r.dim(at)); assertTrue(r.blind(at), "어두울 때 닿은 것은 키에 전하지 않는다")
        // 펜이 다가오기만 해도 밝아진다. 곧바로 이어 닿는 것도 보고 누른 것이 아니다.
        r.touch(at + 100); assertTrue(r.blind(at + Rest.BLIND - 1)); assertFalse(r.blind(at + Rest.BLIND), "그다음부터는 전한다")
        assertFalse(r.dim(35 * minute + 99)); assertTrue(r.dim(35 * minute + 100), "마지막 손길부터 다시 센다")
    }

    @Test fun `기본값으로 연결 중이면 하루가 지나도 밝기와 입력을 유지한다`() {
        val r = Rest()
        r.update(0, visible = true); assertFalse(r.keep)
        r.update(minute, linked = true)
        assertTrue(r.keep); assertNull(r.next(minute))
        val day = 1440 * minute
        assertFalse(r.dim(day)); r.touch(day); assertFalse(r.blind(day)); assertNull(r.next(day))
    }

    @Test fun `연결을 잃으면 바로 놓고 다시 연결한 시점부터 센다`() {
        val r = rest()
        assertTrue(r.dim(20 * minute))
        r.update(20 * minute, linked = false)
        assertFalse(r.keep); assertFalse(r.blind(20 * minute)); assertNull(r.next(20 * minute))
        r.touch(21 * minute); assertFalse(r.keep)
        r.update(60 * minute, linked = true); assertTrue(r.keep)
        r.update(61 * minute, linked = true); assertEquals(14 * minute, r.next(61 * minute))
    }

    @Test fun `다른 앱을 보는 동안 연결 소식이 와도 화면을 붙잡지 않는다`() {
        val r = Rest().also { it.after = 5 * minute }
        r.update(0, linked = true); assertFalse(r.keep)
        r.update(minute, visible = true); assertTrue(r.keep)
        r.touch(7 * minute); assertTrue(r.blind(7 * minute))
        r.update(7 * minute, visible = false); assertFalse(r.keep); assertFalse(r.blind(7 * minute))
        r.update(8 * minute, linked = false); r.update(10 * minute, linked = true)
        assertFalse(r.keep); assertFalse(r.dim(20 * minute)); assertNull(r.next(20 * minute))
        r.update(21 * minute, visible = true); assertTrue(r.keep); assertEquals(5 * minute, r.next(21 * minute))
    }

    /** 알림 하나로 다음 일을 예약한다. 때를 놓치면 어두워지지 않거나 밤새 켜져 있다. */
    @Test fun `답이 바뀌는 때를 빠짐없이 예고한다`() {
        val random = kotlin.random.Random(1)
        repeat(300) {
            val r = rest(after = listOf(0L, 5 * minute, 15 * minute, 30 * minute).random(random), linked = random.nextBoolean())
            var now = 0L
            repeat(40) {
                fun look(t: Long) = Triple(r.dim(t), r.blind(t), r.keep)
                val seen = look(now)
                val next = r.next(now)
                assertTrue(next == null || next > 0, "지난 때를 예고하지 않는다")
                val until = now + (next ?: (60 * minute))
                for (t in listOf(now + 1, (now + until) / 2, until - 1).filter { it in now..<until }) assertEquals(seen, look(t), "예고한 때까지는 그대로다")
                if (next != null) assertNotEquals(seen, look(until), "예고한 때에 바뀐다")
                now = until + random.nextLong(0, 3 * minute)
                when (random.nextInt(4)) { 0 -> r.touch(now); 1 -> r.update(now, linked = random.nextBoolean()); 2 -> r.after = listOf(0L, 5 * minute, 30 * minute).random(random); 3 -> r.update(now, visible = random.nextBoolean()) }
            }
        }
    }
}
