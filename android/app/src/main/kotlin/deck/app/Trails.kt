package deck.app

import java.util.concurrent.ConcurrentHashMap
import kotlin.math.abs
import kotlin.math.roundToLong

/**
 * 손가락마다 화면을 떠나기 앞 0.15초의 길. 목록이 던진 만큼 미끄러지게 한다. 얼마나 빨랐는지는 화면이 셈한다(ui/src/flow.ts의 speedOf).
 *
 * 화면이 받는 좌표는 프레임마다 하나인데, 자리는 프레임에 맞춰 앞당겨 짐작한 것이고 시각은 그 묶음에서 가장 오래된 것이라 서로 어긋난다.
 * 여기에는 터치 칩이 보낸 것이 모두 온다. 적는 것은 메인 스레드이고 읽는 것은 웹뷰의 뒤 스레드다. 시각은 ns, 자리는 기기의 px이다.
 */
class Trails {
    private class Trail(val since: Long, val fromX: Float, val fromY: Float) {
        val at = LongArray(ROOM); val x = FloatArray(ROOM); val y = FloatArray(ROOM); var count = 0
        init { put(since, fromX, fromY) }
        fun put(now: Long, toX: Float, toY: Float) { val i = count++ % ROOM; at[i] = now; x[i] = toX; y[i] = toY }
        fun until(up: Long): String = buildString {
            for (n in (count - ROOM).coerceAtLeast(0) until count) {
                val i = n % ROOM
                if (up - at[i] <= SPAN) for (v in doubleArrayOf((at[i] - up) / MS, x[i].toDouble(), y[i].toDouble())) append(if (isEmpty()) "" else " ").append((v * 100).roundToLong() / 100.0)
            }
        }
    }
    private class Left(val up: Long, val trail: Trail)
    private val live = HashMap<Int, Trail>()
    private val left = ConcurrentHashMap<Int, Left>()

    fun down(id: Int, now: Long, x: Float, y: Float) { live[id] = Trail(now, x, y) }
    fun move(id: Int, now: Long, x: Float, y: Float) { live[id]?.put(now, x, y) }
    fun up(id: Int, now: Long) { live.remove(id)?.let { left[id] = Left(now, it) } }
    fun clear() { live.clear() }

    /**
     * (x, y)에 닿아 이 번호로 lasted(ms) 동안 머물다 떠난 손가락의 길. "시각 x y"가 이어진 글이고, 시각은 떠난 때가 0인 ms다.
     * 번호는 다시 쓰인다. 화면이 바빠 늦게 묻는 사이 같은 번호의 다음 손가락이 떠났으면 그 길을 주지 않는다. 모르면 빈 글이다.
     * 떠난 자리로는 견주지 않는다. 안드로이드는 떠날 때의 자리에도 앞당겨 짐작한 것을 적어 보낸다. 닿은 자리는 칩이 잰 그대로다.
     */
    fun of(id: Int, lasted: Double, x: Double, y: Double): String =
        left[id]?.takeIf { abs((it.up - it.trail.since) / MS - lasted) < SLIP && abs(it.trail.fromX - x) < NEAR && abs(it.trail.fromY - y) < NEAR }?.run { trail.until(up) } ?: ""

    companion object {
        /** 0.1초의 길과 멈춤을 알아볼 0.04초에 조금 더한 것 */
        const val SPAN = 150_000_000L
        /** 1초에 400번 재는 칩까지 담는다. */
        const val ROOM = 64
        private const val MS = 1e6
        private const val SLIP = 3.0
        private const val NEAR = 1.0
    }
}
