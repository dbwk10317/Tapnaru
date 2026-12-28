package deck.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull

class LoadTest {
    private fun metrics(cpu: Int?, gpu: Int?) = Metrics(cpu, gpu, null, null, null, null)

    @Test fun separateSensorsAndGaps() {
        val load = Load()
        load.put(metrics(84, 1), 0)
        load.put(metrics(0, null), 980)
        assertEquals("cpu", load.view(1000)!!.lead)
        load.put(metrics(null, 98), 2002)
        load.put(metrics(27, 0), 4010)
        val m = load.view(4011)!!
        assertEquals("gpu", m.lead)
        assertEquals(listOf(84, 0, null, null, 27), m.history.cpu.takeLast(5))
        assertEquals(listOf(1, null, 98, null, 0), m.history.gpu.takeLast(5))
        assertEquals(1L, m.ageMs)
    }

    @Test fun rollingMinuteAndReset() {
        val load = Load()
        repeat(101) { load.put(metrics(it, null), it * 1000L) }
        assertEquals((41..100).toList(), load.view(100_000)!!.history.cpu)
        assertEquals(listOf(100, null, null, null), load.view(103_000)!!.history.cpu.takeLast(4))
        assertEquals(List<Int?>(60) { null }, load.view(160_000)!!.history.cpu)
        load.put(null, 161_000)
        assertNull(load.view(161_000))
        load.put(metrics(2, null), 162_000)
        assertEquals(listOf(2), load.view(162_000)!!.history.cpu.filterNotNull())
    }
}
