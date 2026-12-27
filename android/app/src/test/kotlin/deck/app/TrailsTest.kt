package deck.app

import kotlin.test.*

/** 화면을 떠난 손가락의 길 */
class TrailsTest {
    private val ms = 1_000_000L
    private fun Trails.path(id: Int, lasted: Double, x: Double, y: Double) = of(id, lasted, x, y).split(' ').filter { it.isNotEmpty() }.map { it.toDouble() }.chunked(3)

    @Test fun `떠나기 앞 0점15초의 자리를 떠난 때부터 센 시각과 함께 준다`() {
        val t = Trails()
        t.down(0, 1000 * ms, 10f, 900f)
        for (i in 1..50) t.move(0, (1000 + 8 * i) * ms, 10f, 900f - 5 * i)
        t.up(0, 1405 * ms)
        val path = t.path(0, 405.0, 10.4, 899.6)
        assertEquals(listOf(-5.0, 10.0, 650.0), path.last())
        assertEquals(-149.0, path.first()[0], "0.15초보다 오래된 것은 뺀다")
        assertEquals(19, path.size); assertTrue(path.zipWithNext().all { (a, b) -> a[0] < b[0] })
    }

    @Test fun `아주 자주 재는 칩에서도 마지막 0점1초는 남는다`() {
        val t = Trails()
        t.down(3, 0, 0f, 0f)
        for (i in 1..400) t.move(3, i * 5 * ms / 2, i.toFloat(), 0f)
        t.up(3, 1000 * ms)
        val path = t.path(3, 1000.0, 0.0, 0.0)
        assertEquals(400.0, path.last()[1]); assertTrue(path.first()[0] < -140, "${path.first()}")
    }

    @Test fun `같은 번호의 다음 손가락이 먼저 떠났으면 그 길을 주지 않는다`() {
        val t = Trails()
        t.down(0, 0, 0f, 0f); t.move(0, 90 * ms, 0f, 50f); t.up(0, 100 * ms)
        t.down(0, 200 * ms, 0f, 0f); t.up(0, 260 * ms)
        assertEquals("", t.of(0, 100.0, 0.0, 0.0)); assertEquals(1, t.path(0, 60.4, 0.0, 0.0).size)
        assertEquals("", t.of(1, 60.0, 0.0, 0.0), "모르는 번호")
    }

    @Test fun `번호와 머문 시간이 같아도 닿은 자리가 다르면 다른 손가락이다`() {
        val t = Trails()
        t.down(0, 0, 300f, 900f); t.move(0, 50 * ms, 300f, 700f); t.up(0, 60 * ms)
        t.down(0, 90 * ms, 300f, 640f); t.move(0, 140 * ms, 300f, 641f); t.up(0, 151 * ms)
        assertEquals("", t.of(0, 60.0, 300.0, 900.0)); assertEquals("", t.of(0, 60.0, 640.0, 300.0))
        assertEquals(641.0, t.path(0, 61.0, 300.0, 640.0).last()[2])
    }

    @Test fun `두 손가락은 따로 적는다`() {
        val t = Trails()
        t.down(0, 0, 0f, 0f); t.down(1, 50 * ms, 5f, 5f)
        for (i in 1..5) { t.move(0, (50 + 8L * i) * ms, 0f, 0f); t.move(1, (50 + 8L * i) * ms, 5f, 5f + 9 * i) }
        t.up(1, 95 * ms); t.up(0, 99 * ms)
        assertEquals(listOf(-5.0, 5.0, 50.0), t.path(1, 45.0, 5.0, 5.0).last()); assertTrue(t.path(0, 99.0, 0.0, 0.0).all { it[2] == 0.0 })
    }

    @Test fun `거둬진 접촉과 닿은 적 없는 번호는 아무것도 남기지 않는다`() {
        val t = Trails()
        t.down(0, 0, 0f, 0f); t.clear(); t.move(0, 5 * ms, 1f, 1f); t.up(0, 10 * ms)
        assertEquals("", t.of(0, 10.0, 0.0, 0.0))
    }
}
