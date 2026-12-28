package deck.core

import kotlin.test.*

class RouteTest {
    private val sent = mutableListOf<Pair<String, ToHost>>()
    private val route = Route { host, m -> sent.add(host to m) }

    private fun up(host: String, time: Long = 0L, control: Boolean = true, highest: Int = 0) {
        route.linkUp(host, highest, time, control)
        state(host, time)
    }
    private fun state(host: String, time: Long, screen: String = "ready", paused: Boolean = false) {
        route.context(host, FromHost.Context(1, true, screen = screen, paused = paused), time)
    }
    private fun request(host: String): Int {
        val (id, m) = sent.last()
        assertEquals(host, id)
        assertIs<ToHost.LeaseRequest>(m)
        assertEquals("single", m.basis)
        return m.epoch
    }
    private fun open(): Int {
        route.configure(listOf("a", "b"), 0)
        up("a"); up("b")
        val epoch = request("a")
        route.challenge("a", epoch, "token", 1)
        assertEquals(Permit("a", epoch, "token"), route.permit(1))
        return epoch
    }

    @Test fun oneComputerNeedsNoPeripheralOrExtraStep() {
        route.configure(listOf("pc"), 0)
        up("pc")
        assertEquals(1, sent.size)
        route.challenge("pc", request("pc"), "nonce", 22)
        assertEquals("pc", route.target)
    }

    @Test fun aSingleOnlineComputerWinsAfterTheOtherHasHadTimeToJoin() {
        route.configure(listOf("a", "b"), 0, "b")
        up("a")
        assertTrue(sent.isEmpty())
        route.step(500)
        assertTrue(sent.isEmpty())
        route.step(Limits.LEASE + Limits.MARGIN)
        route.challenge("a", request("a"), "n", 1010)
        up("b", 1020)
        assertEquals("a", route.target)
    }

    @Test fun firstSessionPrefersLastChoiceWhenBothRespond() {
        route.configure(listOf("a", "b"), 0, "b")
        up("a"); up("b", 70)
        route.challenge("b", request("b"), "b", 80)
        assertEquals("b", route.target)
    }

    @Test fun pendingReconnectMustNotCommitToTheFastestComputer() {
        route.configure(listOf("pc", "mac"), 0, "pc")
        up("mac", 75)
        route.step(520)
        // 이전 제어 권한을 기다리는 동안 마지막으로 고른 PC가 돌아왔다.
        route.linkUp("pc", 7, 710)
        assertTrue(sent.isEmpty())
        state("pc", 745)
        route.challenge("pc", request("pc"), "n", 750)
        assertEquals("pc", route.target)
        assertTrue(sent.none { it.first == "mac" })
    }

    @Test fun slowApplicationStartupDoesNotConsumeTheChoiceWindow() {
        route.configure(listOf("pc", "mac"), 0, "pc")
        up("mac", 1200)
        assertTrue(sent.isEmpty())
        route.linkUp("pc", 0, 1590)
        route.step(1605)
        assertTrue(sent.isEmpty())
        state("pc", 1630)
        route.challenge("pc", request("pc"), "n", 1635)
        assertEquals("pc", route.target)
    }

    @Test fun explicitSelectionWinsOverPendingPreference() {
        route.configure(listOf("pc", "mac"), 0, "pc")
        up("mac", 1300)
        assertTrue(route.pick("mac", 1340))
        up("pc", 1350)
        route.challenge("mac", request("mac"), "n", 1360)
        assertEquals("mac", route.target)
    }

    @Test fun previouslySelectedHostIsNotReplacedOnLinkLoss() {
        open()
        route.linkDown("a", 100)
        route.step(5000)
        assertNull(route.target)
        assertEquals("a", route.expected)
        assertEquals("target_unreachable", route.reason?.code)
        up("a", 5500)
        assertTrue(request("a") > 1)
    }

    @Test fun discardPacketsFromPreviousSession() {
        val first = open()
        route.linkDown("a", 2)
        up("a", 10, highest = 55)
        val next = request("a")
        assertEquals(56, next)
        route.challenge("a", first, "old", 11)
        assertNull(route.permit(11))
        route.challenge("a", next, "current", 12)
        route.ended("a", first, "released", 13)
        route.refused("a", first, "host_paused", 14)
        assertEquals("current", route.permit(15)?.nonce)
    }

    @Test fun waitForTheExactReleaseBeforeSwitching() {
        val old = open()
        assertTrue(route.pick("b", 2))
        assertNull(route.permit(2))
        assertIs<ToHost.LeaseRelease>(sent.last().second)
        route.ended("a", old + 1, "released", 3)
        route.ended("b", old, "released", 4)
        route.challenge("a", old, "late", 5)
        assertIs<ToHost.LeaseRelease>(sent.last().second)
        route.ended("a", old, "released", 6)
        route.challenge("b", request("b"), "new", 7)
        assertEquals("b", route.permit(7)?.host)
    }

    @Test fun forgettingAHostDoesNotBypassTheLease() {
        open()
        route.configure(listOf("b"), 20)
        route.step(Limits.LEASE + Limits.MARGIN)
        assertNull(route.permit(1000))
        assertEquals("prior_release", route.reason?.code)
        route.step(1 + Limits.LEASE + Limits.MARGIN)
        request("b")
    }

    @Test fun latePacketsCannotReopenInput() {
        route.configure(listOf("a"), 0)
        up("a")
        val first = request("a")
        route.challenge("a", first, "late", Limits.LEASE)
        assertNull(route.target)
        route.challenge("a", first, "fresh", Limits.LEASE + 10)
        assertEquals("a", route.target)
        assertNull(route.permit(Limits.LEASE + 10 + Route.LATE))
        route.step(Limits.LEASE + 10 + Route.LATE)
        assertEquals(Phase.DELAYED, route.phase)
    }

    @Test fun anObserverCannotStealFocus() {
        route.configure(listOf("a", "b"), 0)
        up("a", control = false); up("b")
        route.step(400)
        route.challenge("b", request("b"), "n", 405)
        assertFalse(route.pick("a", 410))
        assertEquals("b", route.target)
    }

    @Test fun neverAnswerAfterLockPauseOrSleep() {
        val first = open()
        state("a", 10, "locked")
        assertEquals("host_locked", route.reason?.code)
        route.challenge("a", first, "late", 11)
        assertNull(route.permit(11))
        state("a", 12, paused = true)
        assertEquals("host_paused", route.reason?.code)
        state("a", 13, "asleep")
        assertEquals("host_asleep", route.reason?.code)
        state("a", 14)
        request("a")
    }

    @Test fun hideAndDisconnectCancelControlImmediately() {
        open()
        route.visible(false, 10)
        assertNull(route.permit(10))
        assertFalse(route.pick("b", 11))
        route.visible(true, 12)
        route.challenge("a", request("a"), "a2", 13)
        route.network(false, 14)
        assertNull(route.target)
        assertFalse(route.pick("b", 15))
        route.network(true, 16)
        request("a")
    }

    @Test fun contextGapNeedsFreshScreenStatus() {
        val old = open()
        route.resync("a", 5)
        assertNull(route.target)
        route.challenge("a", old, "gone", 6)
        assertNull(route.permit(6))
        state("a", 8)
        assertTrue(request("a") > old)
    }

    @Test fun retriesAreBoundedAndSelfRecover() {
        route.configure(listOf("a"), 0)
        up("a")
        val first = request("a")
        route.refused("a", first, "host_paused", 20)
        assertEquals(20L + Route.RETRY, route.wakeAt)
        route.step(20L + Route.RETRY)
        assertTrue(request("a") > first)
        route.step(20L + Route.RETRY + Route.ANSWER)
        assertNull(route.target)
        assertEquals("target_unreachable", route.reason?.code)
        route.refresh(5000L)
        request("a")
    }

    @Test fun noRegisteredComputer() {
        route.configure(emptyList(), 0)
        assertEquals(Phase.UNPAIRED, route.phase)
        assertFalse(route.pick("x", 10))
        assertTrue(sent.isEmpty())
    }
}
