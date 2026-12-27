package deck.host

import deck.core.Limits
import deck.core.LiveLimits
import deck.core.json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlin.random.Random
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

/** OBS와 나누는 말. 가짜 OBS는 진짜 OBS에서 잰 시간으로 답한다. */
class ObsTest {
    private fun ObsLab.names() = live!!.list.map { it.name }
    private fun ObsLab.ref(name: String) = live!!.list.first { it.name == name }.ref
    private fun ObsLab.name(ref: String?) = live!!.list.firstOrNull { it.ref == ref }?.name
    private fun ObsLab.result(p: ObsLab.Pressed): Pair<String, String?> { until { p.done != null }; return p.done!!.state to p.done!!.code }
    private val done = "done" to null
    private val labs = ArrayList<ObsLab>()
    private fun lab(seed: Int = 1, brisk: Boolean = true) = ObsLab(seed, brisk).also { labs += it }

    @Test fun `켜 달라고 하기 전에는 붙지 않는다`() {
        val l = lab(); l.start(); l.app(); l.want(true); l.run(60_000)
        assertEquals("none" to "link_off", l.live!!.link to l.live!!.code)
        assertEquals(Obs.Card("off", "obsWhat", "33.0.3"), l.card); assertEquals(0, l.reads); assertTrue(l.sent.isEmpty())
    }
    @Test fun `OBS가 깔리지 않았으면 그렇다고 한다`() { val l = lab(); l.app(installed = false); assertEquals("not_found", l.link.card.state) }

    @Test fun `켜면 붙어서 장면과 상태를 읽는다`() {
        val l = lab(); val f = l.ready()
        assertEquals(listOf("화면", "카메라", "쉬는 시간"), l.names()); assertEquals("화면", l.name(l.live!!.now)); assertNull(l.live!!.next); assertNull(l.live!!.code)
        assertEquals("connected", l.card!!.state); assertEquals("33.0.3", l.card!!.version)
        fun code(name: String) = l.item(name).code
        assertEquals(listOf(null, "studio_off", null, "not_recording", "not_recording", null, null, "replay_off", null, null, null, "no_camera"),
            listOf("studio", "transition", "record", "pause", "chapter", "stream", "replay", "replaySave", "virtualCamera", "muteSound", "muteMic", "hideCamera").map(::code))
        assertEquals(false, l.item("muteMic").on); assertNull(l.item("hideCamera").on)
        val before = f.heard; l.run(20_000); assertTrue(f.heard - before in 6..10, "가만히 있는 동안 ${f.heard - before}번 물었다")
    }

    // ── 누르기 ──

    @Test fun `장면을 누르면 곧바로 바뀌고 바뀐 모습을 먼저 알린다`() {
        val l = lab(); val f = l.ready(); val p = l.press("scene", true, l.ref("카메라"))
        assertEquals(done, l.result(p)); assertTrue(p.doneAt - p.at <= 10, "$p"); assertEquals("카메라", l.name(l.live!!.now)); assertEquals("카메라", f.program!!.name)
        assertEquals(false, l.item("hideCamera").on)
    }
    @Test fun `스튜디오 모드에서는 올리고 내보낸다`() {
        val l = lab(); val f = l.ready()
        assertEquals(done, l.result(l.press("studio", true))); assertEquals("화면" to "화면", l.name(l.live!!.now) to l.name(l.live!!.next)); assertNull(l.item("transition").code)
        assertEquals(done, l.result(l.press("scene", false, l.ref("카메라")))); assertEquals("화면" to "카메라", l.name(l.live!!.now) to l.name(l.live!!.next))
        f.did.clear(); assertEquals(done, l.result(l.press("scene", true, l.ref("카메라")))); l.run(400)
        assertEquals("카메라" to "화면", l.name(l.live!!.now) to l.name(l.live!!.next)); assertEquals(listOf("SetCurrentProgramScene"), f.did.map { it.substringBefore(' ') })
        f.did.clear(); assertEquals(done, l.result(l.press("scene", true, l.ref("쉬는 시간")))); l.run(400)
        assertEquals("쉬는 시간", l.name(l.live!!.now)); assertEquals(listOf("SetCurrentProgramScene"), f.did.map { it.substringBefore(' ') })
        assertEquals(done, l.result(l.press("transition"))); l.run(400); assertEquals("카메라", l.name(l.live!!.now))
        assertEquals(done, l.result(l.press("studio", false))); assertNull(l.live!!.next)
        assertEquals("failed" to "studio_off", l.result(l.press("scene", false, l.ref("카메라"))))
    }
    private fun studio(fade: Long): Pair<ObsLab, FakeObs> { val l = lab(); val f = l.ready { this.fade = fade }; l.result(l.press("studio", true)); return l to f }
    private fun FakeObs.shown() = air!!.name to preview!!.name
    @Test fun `바뀌는 중에 다른 장면을 내보내면 다 바뀐 뒤에 내보낸다`() {
        val (l, f) = studio(600); assertEquals(done, l.result(l.press("scene", true, l.ref("카메라")))); l.run(200)
        val p = l.press("scene", true, l.ref("쉬는 시간")); assertEquals(done, l.result(l.press("muteMic", true))); assertNull(p.done)
        assertEquals(done, l.result(p)); assertTrue(p.doneAt - p.at in 390..440, "$p"); assertEquals("쉬는 시간", f.air!!.name); assertEquals("쉬는 시간", l.name(l.live!!.now)); assertEquals(0, f.lied)
    }
    @Test fun `오래 바뀌는 동안에는 내보낼 수 없다고 한다`() {
        val (l, f) = studio(3000); l.result(l.press("scene", true, l.ref("카메라"))); l.run(Obs.SLOW - 50); assertNull(l.item("scene").code); l.run(100)
        assertEquals("working" to "working", l.item("scene").code to l.item("transition").code); assertNull(l.item("studio").code)
        for (p in listOf(l.press("scene", true, l.ref("쉬는 시간")), l.press("transition"))) { assertEquals("cancelled" to "working", l.result(p)); assertEquals(Obs.LATE, p.doneAt - p.at) }
        l.until { l.item("scene").code == null }; assertNull(l.item("transition").code); assertEquals("카메라", f.air!!.name); assertEquals(done, l.result(l.press("scene", true, l.ref("쉬는 시간")))); assertEquals("쉬는 시간", f.air!!.name); assertEquals(0, f.lied)
    }
    @Test fun `앞의 것이 끝나고 다음 것이 막 나가는 사이에 때가 지나도 까닭은 같다`() {
        for (lag in listOf(0L, 8L)) for (at in 0L..40L) {
            labs.clear(); val (l, f) = studio(1000); f.lag = lag; val all = listOf("카메라" to 0L, "쉬는 시간" to at, "화면" to 0L).map { (name, ms) -> l.run(ms); l.press("scene", true, l.ref(name)) }; l.run(4000)
            assertTrue(all.all { p -> p.done!!.let { it.state to it.code } in setOf(done, "cancelled" to "working") }, "$lag $at $all"); assertEquals(all.last { it.done!!.state == "done" }.args.ref, f.air!!.uuid); assertEquals(0, f.lied)
        }
    }
    @Test fun `두 번 눌린 것은 한 번만 내보낸다`() {
        val (l, f) = studio(600); l.result(l.press("scene", false, l.ref("카메라")))
        for (name in listOf("scene", "transition")) {
            val to = l.live!!.next!!; val a = l.press(name, true.takeIf { name == "scene" }, to.takeIf { name == "scene" }); l.run(80); val b = l.press(name, true.takeIf { name == "scene" }, to.takeIf { name == "scene" })
            assertEquals(done, l.result(a)); assertEquals("cancelled" to "working", l.result(b)); assertTrue(b.doneAt - b.at <= 10, "$b"); l.run(1500); assertEquals(to, f.air!!.uuid)
        }
        assertEquals(2, f.aired.size); assertEquals(0, f.lied)
    }
    @Test fun `바뀌는 중에 고른 미리 보기는 다 바뀐 뒤에도 남는다`() {
        val (l, f) = studio(600); l.result(l.press("scene", false, l.ref("카메라"))); l.result(l.press("transition")); l.run(150)
        assertEquals(done, l.result(l.press("scene", false, l.ref("쉬는 시간")))); assertEquals("쉬는 시간", l.name(l.live!!.next)); l.run(700); assertEquals("카메라" to "쉬는 시간", f.shown()); assertEquals("쉬는 시간", l.name(l.live!!.next))
        // 고른 것을 바로 내보내면 남길 것이 없다. 미리 보기에는 앞에 나가던 장면이 올라온다.
        l.result(l.press("transition")); l.run(150); l.result(l.press("scene", false, l.ref("화면"))); val p = l.press("scene", true, l.ref("화면")); assertEquals(done, l.result(p)); l.run(1000)
        assertEquals("화면" to "쉬는 시간", f.shown()); assertEquals(0, f.lied)
        // 다 바뀐 뒤에 고른 것은 그대로 둔다.
        f.did.clear(); l.result(l.press("scene", false, l.ref("카메라"))); l.run(5000); assertEquals(1, f.did.size)
    }
    @Test fun `내보내기를 기다리는 동안 고른 미리 보기도 그 장면이 나간 뒤에 남는다`() {
        val (l, f) = studio(600); l.result(l.press("scene", true, l.ref("카메라"))); l.run(150)
        val a = l.press("scene", true, l.ref("쉬는 시간")); l.run(80); val b = l.press("scene", false, l.ref("화면")); assertEquals(done, l.result(b)); assertNull(a.done); assertEquals(done, l.result(a)); l.run(1000); assertEquals("쉬는 시간" to "화면", f.shown())
        // 기다리다 지나간 것 뒤에 고른 것도 남는다.
        f.fade = 1600; l.result(l.press("scene", true, l.ref("카메라"))); l.run(100); val late = l.press("scene", true, l.ref("화면")); l.run(100); l.result(l.press("scene", false, l.ref("쉬는 시간"))); assertEquals("cancelled" to "working", l.result(late)); l.run(1500); assertEquals("카메라" to "쉬는 시간", f.shown())
        // 여럿을 고르면 마지막에 고른 것이다.
        f.fade = 600; l.result(l.press("transition")); for (name in listOf("화면", "카메라", "화면")) { l.run(60); val _ = l.press("scene", false, l.ref(name)) }; l.run(1500); assertEquals("쉬는 시간" to "화면", f.shown()); assertEquals(0, f.lied)
    }
    @Test fun `언제 고르더라도 마지막에 고른 미리 보기가 남는다`() {
        // 다 바뀌었다는 알림과 읽는 중인 답 사이의 틈까지 한 번씩 지나가 본다.
        for (wait in listOf(false, true)) for (at in 0L..340L) {
            labs.clear(); val (l, f) = studio(300); l.result(l.press("scene", true, l.ref("카메라"))); if (wait) { val _ = l.press("scene", true, l.ref("쉬는 시간")) }
            l.run(at / 2); val _ = l.press("scene", false, l.ref("쉬는 시간")); l.run(at - at / 2); val p = l.press("scene", false, l.ref("화면")); l.run(1500)
            assertEquals(listOf(done, if (wait) "쉬는 시간" else "카메라", "화면", 0), listOf(p.done?.let { it.state to it.code }, f.air!!.name, f.preview!!.name, f.lied), "$wait $at"); assertEquals("화면", l.name(l.live!!.next))
        }
    }
    @Test fun `고르자마자 전환을 눌러도 방금 고른 장면이 나간다`() {
        // 무선이 잠깐 막히면 두 번 누른 것이 한꺼번에 온다. OBS의 창이 바쁘면 고른 것은 늦게 올라온다.
        for (lag in listOf(0L, 5L, 60L, 250L)) for (gap in listOf(0L, 1L, 2L, 5L, 30L, 120L, 260L)) {
            labs.clear(); val (l, f) = studio(300); f.lag = lag; l.result(l.press("scene", false, l.ref("카메라"))); l.run(1000)
            val a = l.press("scene", false, l.ref("쉬는 시간")); l.run(gap); val b = l.press("transition"); l.run(1500)
            assertEquals(listOf(done, done), listOf(a, b).map { it.done?.let { d -> d.state to d.code } }, "$lag $gap"); assertEquals("쉬는 시간" to "화면", f.shown(), "$lag $gap"); assertEquals(1, f.aired.size)
            // 내보낸 뒤에 누른 전환은 앞의 장면으로 되돌아간다. 앞서 고른 것은 지나간 것이다.
            assertEquals(done, l.result(l.press("transition"))); l.run(1500); assertEquals("화면" to "쉬는 시간", f.shown(), "$lag $gap")
        }
    }
    @Test fun `나가고 있는 장면을 또 내보낸 뒤에도 고른 장면이 나간다`() {
        for (fade in listOf(0L, 20L, 300L)) for (gap in listOf(0L, 3L, 50L, 400L)) {
            labs.clear(); val (l, f) = studio(fade); f.lag = 20; l.result(l.press("scene", false, l.ref("쉬는 시간"))); l.run(500)
            val all = listOf("화면", "쉬는 시간").map { val p = l.press("scene", true, l.ref(it)); l.run(gap); p } + l.press("scene", false, l.ref("카메라")); l.run(1500)
            assertTrue(all.all { it.done!!.state == "done" }, "$fade $gap $all"); assertEquals("쉬는 시간" to "카메라", f.shown(), "$fade $gap"); assertEquals("쉬는 시간" to "카메라", l.name(l.live!!.now) to l.name(l.live!!.next)); assertEquals(0, f.lied)
        }
    }
    @Test fun `올라온 것을 본 뒤에 되었다고 하고 사람이 바로 바꿔도 오래 기다리지 않는다`() {
        val (l, f) = studio(300); f.lag = 120; repeat(12) { i -> val to = l.ref(listOf("카메라", "쉬는 시간")[i % 2]); val p = l.press("scene", false, to); assertEquals(done, l.result(p)); assertEquals(to, l.live!!.next); assertEquals(to, f.preview!!.uuid) }
        // 올라오자마자 사람이 OBS에서 다른 것을 올리면 우리는 그것이 올라온 줄도 모른다.
        f.lag = 0; l.run(500); f.changed = { if (f.preview!!.name == "화면") { f.changed = {}; f.window { f.raise(f.scenes[1]) } } }
        val p = l.press("scene", false, l.ref("화면")); assertEquals(done, l.result(p)); assertTrue(p.doneAt - p.at in Obs.RISE..Obs.RISE + 300, "$p"); assertEquals("카메라", l.name(l.live!!.next))
    }
    @Test fun `뒤에 누른 것이 대신한 것은 기다리지 않는다`() {
        // 자르기로 내보내면 고른 것이 올라오자마자 앞에 나가던 장면이 그 자리를 대신한다.
        for (fade in listOf(0L, 300L)) for (lag in listOf(0L, 40L)) for (air in listOf(false, true)) {
            labs.clear(); val (l, f) = studio(fade); f.lag = lag; val a = l.press("scene", false, l.ref("카메라")); val b = l.press("scene", air, l.ref("쉬는 시간"))
            assertEquals(done, l.result(a)); assertTrue(a.doneAt - a.at <= 20 + 2 * lag, "$fade $lag $a"); assertEquals(done, l.result(b)); l.run(1000); assertEquals(if (air) "쉬는 시간" to "화면" else "화면" to "쉬는 시간", f.shown())
        }
    }
    @Test fun `내보낸 뒤에 누른 전환은 그 앞에 고른 것을 내보내지 않는다`() {
        // 화면이 나가는 중에 카메라를 고르고 쉬는 시간을 내보냈다. 전환은 화면으로 되돌아가는 것이다.
        val (l, f) = studio(300); f.did.clear(); val a = l.press("scene", false, l.ref("카메라")); val b = l.press("scene", true, l.ref("쉬는 시간")); l.until { f.did.size == 2 }
        val c = l.press("transition"); for (p in listOf(a, b, c)) assertEquals(done, l.result(p)); l.run(1000); assertEquals("화면" to "쉬는 시간", f.shown()); assertEquals(0, f.lied)
    }
    @Test fun `스튜디오 모드를 껐다 켜면 그 앞에 고른 것은 잊는다`() {
        val (l, f) = studio(600); l.result(l.press("scene", true, l.ref("카메라"))); l.run(100); l.result(l.press("scene", false, l.ref("쉬는 시간")))
        val all = listOf(false, true).map { l.press("studio", it) }; for (p in all) assertEquals(done, l.result(p)); l.run(2000); assertEquals("카메라" to "카메라", f.shown()); assertEquals("카메라", l.name(l.live!!.next))
    }
    @Test fun `OBS에서 바꾸는 중에도 기다렸다가 내보낸다`() {
        val (l, f) = studio(600); f.cut(f.scenes[1]); l.run(50); val p = l.press("scene", true, l.ref("쉬는 시간")); assertEquals(done, l.result(p)); assertTrue(p.doneAt - p.at in 540..590, "$p"); assertEquals("쉬는 시간" to 0, f.air!!.name to f.lied)
    }
    @Test fun `이어지기 전에 바뀌기 시작한 것도 끝나기를 기다린다`() {
        val (l, f) = studio(2000); l.want(false); l.run(31_000); f.cut(f.scenes[1]); l.run(300); l.want(true); l.until { l.live!!.link == "on" }; l.run(600); assertEquals("working", l.item("scene").code)
        l.run(500); val p = l.press("scene", true, l.ref("쉬는 시간")); assertEquals(done, l.result(p)); assertTrue(p.doneAt - p.at in 550..650, "$p"); assertEquals("쉬는 시간" to 0, f.air!!.name to f.lied); assertNull(l.item("scene").code)
    }
    @Test fun `바뀌는 중에 스튜디오 모드를 켜면 그때부터 기다린다`() {
        for (ours in listOf(false, true)) {
            val l = lab(); val f = l.ready { fade = 800 }; l.result(l.press("scene", true, l.ref("카메라"))); l.run(200)
            if (ours) { val _ = l.press("studio", true) } else { f.studio(true); l.run(2) }
            val p = l.press("scene", true, l.ref("쉬는 시간")); assertEquals(done, l.result(p)); assertTrue(p.doneAt - p.at in 580..650, "$p"); assertEquals("쉬는 시간" to 0, f.air!!.name to f.lied)
        }
    }
    @Test fun `스튜디오 모드가 아니면 바뀌는 중에도 바로 바꾼다`() {
        val l = lab(); val f = l.ready { fade = 2000 }; for (name in listOf("카메라", "쉬는 시간", "화면")) { val p = l.press("scene", true, l.ref(name)); assertEquals(done, l.result(p)); assertTrue(p.doneAt - p.at <= 10, "$p"); assertEquals(name, f.air!!.name); l.run(700); assertNull(l.item("scene").code) }
    }
    @Test fun `시작과 끝이 거꾸로 알려져도 막히지 않는다`() {
        val (l, f) = studio(800); f.flip(); l.run(1000); assertNull(l.item("scene").code); val p = l.press("scene", true, l.ref("카메라")); assertEquals(done, l.result(p)); assertTrue(p.doneAt - p.at <= 10, "$p"); assertEquals("카메라", f.air!!.name)
        // 앞의 것이 끝났다는 알림을 지금 것이 끝난 것으로 여기지 않는다.
        l.run(100); f.cross(); l.run(100); val q = l.press("scene", true, l.ref("쉬는 시간")); assertEquals(done, l.result(q)); assertTrue(q.doneAt - q.at >= 550, "$q"); assertEquals("쉬는 시간" to 0, f.air!!.name to f.lied)
    }
    @Test fun `실패한 답에 딸려 온 값은 쓰지 않는다`() {
        val l = lab(); l.bend = { t -> if ("GetReplayBufferStatus" !in t) null else Regex("\\{\"requestStatus\":\\{\"code\":100,\"result\":true},\"requestType\":\"GetReplayBufferStatus\"").replace(t) { it.value.replace("100", "604") }.also { check(it != t) } }
        l.ready(); assertNull(l.item("replay").on); assertEquals("replay_unavailable", l.item("replay").code)
    }

    @Test fun `없는 장면은 없다고 한다`() { val l = lab(); l.ready(); assertEquals("failed" to "choice_gone", l.result(l.press("scene", true, "00000000-gone"))) }
    @Test fun `모르는 동작은 보내지 않는다`() { val l = lab(); l.ready(); assertEquals("cancelled" to "update_host", l.result(l.press("dance", true))); assertEquals("cancelled" to "update_host", l.result(l.press("scene", true, null))) }

    @Test fun `녹화를 시작하고 멈추고 잇고 끝낸다`() {
        val l = lab(); val f = l.ready(); val p = l.press("record", true)
        assertEquals(done, l.result(p)); assertTrue(p.doneAt - p.at <= 15, "$p"); assertTrue(f.record.active); assertEquals(true, l.item("record").on); assertNull(l.item("pause").code)
        l.run(5000); assertEquals(listOf("running"), l.link.jobs(l.now).map { it.state })
        assertEquals(done, l.result(l.press("pause", true))); assertTrue(f.paused); assertEquals("record_paused", l.item("chapter").code); assertEquals("paused", l.link.jobs(l.now).single().state)
        val held = l.link.jobs(l.now).single().elapsedMs!!; l.run(20_000); assertEquals(held, l.link.jobs(l.now).single().elapsedMs)
        assertEquals(done, l.result(l.press("pause", false))); assertFalse(f.paused)
        assertEquals(done, l.result(l.press("chapter")))
        val stop = l.press("record", false); assertEquals(done, l.result(stop)); assertTrue(stop.doneAt - stop.at <= 10)
        l.run(300); assertEquals("working", l.item("record").code); l.run(1500); assertEquals(false to null, l.item("record").run { on to code }); assertTrue(l.link.jobs(l.now).isEmpty())
        assertEquals("not_recording", l.item("chapter").code)
    }
    @Test fun `금방 끝나는 것은 처리하는 중이라고 하지 않는다`() {
        val l = lab(); l.ready(); val from = l.steps.size; l.result(l.press("record", true)); l.run(100)
        assertTrue(l.steps.drop(from).flatMap { it.said }.none { "working" in it.toString() })
    }
    @Test fun `시작하지 못하고 창이 뜨면 그 창을 보라고 한다`() {
        val l = lab(); val f = l.ready { asking = true }; fun asks(name: String) { val p = l.press(name, true); assertEquals("failed" to "app_asking", l.result(p)); assertTrue(p.doneAt - p.at in 2000..2010, "$p"); assertNull(l.item(name).code); l.run(50); assertTrue(l.link.jobs(l.now).isEmpty()); f.dismiss() }
        asks("record"); asks("replay"); f.asking = false; f.broken = true; asks("stream"); asks("record")
        f.broken = false; assertEquals(done, l.result(l.press("stream", true))); assertEquals(done, l.result(l.press("record", true)))
        // 시작한 뒤에 뜬 창은 상관없다.
        f.pop(); l.app(); l.run(5000); assertEquals(listOf("running", "running"), l.link.jobs(l.now).map { it.state })
    }
    @Test fun `창을 바로 닫아도 시작하지 못한 것을 안다`() {
        val l = lab(); val f = l.ready { broken = true }; val p = l.press("stream", true); l.run(600); f.dismiss(); assertFalse(f.box); assertEquals("failed" to "app_asking", l.result(p)); assertNull(l.item("stream").code)
    }
    @Test fun `다른 창이 떠 있어도 늦지 않게 시작하면 된 것이다`() {
        val l = lab(); val f = l.ready { reach = 1800 }; f.pop(); val p = l.press("stream", true); assertEquals(done, l.result(p)); assertTrue(p.doneAt - p.at in 1800..1850, "$p"); l.run(3000); assertEquals("running", l.link.jobs(l.now).single().state)
    }
    @Test fun `창을 볼 수 없는 컴퓨터에서는 되지 않은 것만 안다`() {
        val l = lab(); l.sees = false; val f = l.ready { broken = true }; val p = l.press("record", true); assertEquals("failed" to "not_applied", l.result(p)); assertEquals(Obs.WAIT, p.doneAt - p.at); assertNull(l.item("record").code)
        // 방송은 서버에 오래 붙어 보는 것과 가릴 수 없다.
        assertEquals("sent" to null, l.result(l.press("stream", true))); l.run(50_000); assertEquals("working", l.item("stream").code); l.run(10_000); assertNull(l.item("stream").code); assertEquals("failed" to "stream", l.link.jobs(l.now).single().run { state to kind })
        f.broken = false; assertEquals(done, l.result(l.press("stream", true))); assertEquals("running", l.link.jobs(l.now).single().state)
    }
    @Test fun `OBS에서 시작하다 창이 떠도 실패로 남긴다`() {
        val l = lab(); val f = l.ready { broken = true }; f.start(f.stream, 33); l.run(1900); assertEquals("working", l.item("stream").code); l.run(200); assertNull(l.item("stream").code); assertEquals("failed", l.link.jobs(l.now).single().state)
    }
    @Test fun `방송과 같은 품질로 녹화하면 멈출 수 없다고 미리 알린다`() {
        val l = lab(); l.ready { profile["SimpleOutput/RecQuality"] = "Stream" }; l.result(l.press("record", true))
        assertEquals("pause_unavailable", l.item("pause").code); assertEquals("failed" to "not_applied", l.result(l.press("pause", true)))
        val m = lab(); m.ready { profile["Output/Mode"] = "Advanced"; profile["AdvOut/RecEncoder"] = "jim_nvenc" }; m.result(m.press("record", true)); assertNull(m.item("pause").code)
    }
    @Test fun `이미 그런 상태면 된 것이다`() {
        val l = lab(); l.ready(); l.result(l.press("record", true))
        assertEquals(done, l.result(l.press("record", true))); l.result(l.press("pause", true)); assertEquals(done, l.result(l.press("pause", true))); assertEquals(done, l.result(l.press("replay", false))); assertEquals(done, l.result(l.press("virtualCamera", false)))
    }
    @Test fun `끝나는 중에 시작하라고 하면 하는 중이라고 한다`() {
        val l = lab(); val f = l.ready(); l.result(l.press("record", true)); l.result(l.press("record", false)); assertEquals("failed" to "working", l.result(l.press("record", true)))
        l.run(1500); assertFalse(f.record.active)
    }
    /** 끝났다는 알림을 들은 뒤에 한 말들 */
    private fun ObsLab.after() = steps.drop(steps.indexOfLast { "OUTPUT_STOPPED" in it.put.toString() }).flatMap { it.said }.map { it.toString() }
    @Test fun `끝났다고 한 뒤에 아직 하는 중이라고 답해도 되살아나지 않는다`() {
        val l = lab(); val f = l.ready(); l.result(l.press("record", true)); l.run(3000); l.result(l.press("record", false))
        l.until { f.record.dying }; assertTrue(l.until { l.item("record").on == false } <= Obs.CALM + 20); assertNull(l.item("record").code); assertFalse(f.record.active)
        l.run(6000); assertTrue(l.after().none { "running" in it }); assertTrue(l.link.jobs(l.now).isEmpty()); assertEquals(done, l.result(l.press("record", true))); assertEquals("running", l.link.jobs(l.now).single().state)
    }
    @Test fun `시작하자마자 끝난 녹화는 그 전에 물은 답에 되살아나지 않는다`() {
        for (seed in 1..40) for (at in 0L..3L) for (tail in listOf(6L, 120L)) {
            labs.clear(); val l = lab(seed); val f = l.ready { linger = tail }; l.run(4000); f.rename(f.scenes[0], "바꿈"); l.run(at); val p = if (seed % 2 == 0) l.press("record", true) else null; if (p == null) f.start(f.record, 2); while (!f.record.active) l.run(1); l.run(seed % 3L); f.fall(f.record); l.run(2)
            val seen = ArrayList<String?>(); repeat(1500) { l.link.jobs(l.now).singleOrNull()?.state.let { if (seen.isEmpty() || seen.last() != it) seen += it }; l.run(1) }
            assertTrue(seen.size == 1 && seen[0] in setOf(null, "failed"), "$seed $at $tail $seen"); assertEquals(false, l.item("record").on); assertNull(l.item("record").code)
            // 시작했다고 듣기도 전에 끝났으면 시작하지 못한 것이다.
            if (p != null) assertTrue(p.done!!.let { it.state == "done" || it.state == "failed" && it.code == "not_applied" }, "$p")
        }
    }
    @Test fun `마무리가 길면 끝날 때까지 처리하는 중이다`() {
        val l = lab(); val f = l.ready { linger = 4000 }; l.result(l.press("record", true)); l.run(3000); l.result(l.press("record", false)); l.until { f.record.dying }; l.run(1000)
        assertEquals(true to "working", l.item("record").run { on to code }); assertEquals("working", l.item("pause").code); assertTrue(l.link.jobs(l.now).isEmpty())
        assertEquals("failed" to "working", l.result(l.press("record", true))); assertEquals(done, l.result(l.press("record", false)))
        val before = f.heard; l.run(1000); assertTrue(f.heard - before in 6..14, "마무리하는 동안 ${f.heard - before}번 물었다")
        l.until { !f.record.active }; assertTrue(l.until { l.item("record").on == false } <= 260); assertNull(l.item("record").code); assertTrue(l.after().none { "running" in it })
    }
    @Test fun `알림보다 먼저 멈춰 있어도 끝낸 것은 실패가 아니다`() {
        val l = lab(); val f = l.ready { linger = -30 }; l.result(l.press("record", true)); l.run(3000); l.result(l.press("record", false)); l.until { !f.record.active }; l.run(6000)
        assertEquals(false to null, l.item("record").run { on to code }); assertTrue(l.link.jobs(l.now).isEmpty())
    }
    @Test fun `하고 있는데 끝났다고 잘못 알려도 곧 알아본다`() {
        val l = lab(); val f = l.ready(); l.result(l.press("record", true)); l.result(l.press("stream", true)); l.result(l.press("virtualCamera", true)); l.run(3000)
        f.stray(f.record); f.stray(f.stream); f.stray(f.camera); l.run(200); assertEquals(setOf("record", "stream"), l.link.jobs(l.now).filter { it.state == "running" }.map { it.kind }.toSet())
        assertEquals(true to null, l.item("record").run { on to code }); assertEquals(true to null, l.item("stream").run { on to code }); l.run(3300); assertEquals(true to null, l.item("virtualCamera").run { on to code })
    }
    @Test fun `끝난 뒤에 끝내라고 하면 된 것이다`() {
        val l = lab(); val f = l.ready(); l.result(l.press("record", true)); l.run(3000); f.stop(f.record); l.until { f.record.dying }; l.until { !f.record.active }
        assertEquals(done, l.result(l.press("record", false)))
    }

    @Test fun `방송은 이어질 때까지 기다린다`() {
        val l = lab(); l.ready { reach = 1200 }; val p = l.press("stream", true); l.run(500); assertNull(p.done); assertEquals("working", l.item("stream").code)
        assertEquals(done, l.result(p)); assertTrue(p.doneAt - p.at in 1200..1230, "$p"); assertEquals(listOf("stream"), l.link.jobs(l.now).map { it.kind })
    }
    @Test fun `방송이 오래 걸리면 보냈다고만 한다`() {
        val l = lab(); l.ready { reach = 4000 }; val p = l.press("stream", true); assertEquals("sent" to null, l.result(p)); assertEquals(Obs.WAIT, p.doneAt - p.at)
        l.run(3000); assertEquals(true, l.item("stream").on)
    }
    @Test fun `방송 서버에 닿지 못하면 되지 않았다고 한다`() {
        val l = lab(); l.ready { reach = -1500 }; val p = l.press("stream", true); assertEquals("failed" to "not_applied", l.result(p)); assertTrue(p.doneAt - p.at in 1500..1520, "$p")
        assertNull(l.item("stream").code); assertTrue(l.link.jobs(l.now).isEmpty())
    }
    @Test fun `오래 붙어 보다 실패한 방송은 작업에 남긴다`() {
        val l = lab(); l.ready { reach = -9000 }; l.run(5000); assertEquals("sent" to null, l.result(l.press("stream", true))); l.run(9000)
        val j = l.link.jobs(l.now).single(); assertEquals("failed" to "stream", j.state to j.kind); l.want(false); l.run(3_600_000); assertTrue(l.link.jobs(l.now).isEmpty())
    }

    @Test fun `방송이 끊겨 다시 붙는 동안을 알리고 시간은 이어서 센다`() {
        val l = lab(); val f = l.ready(); l.result(l.press("stream", true)); val from = l.now
        fun job(state: String) { val j = l.link.jobs(l.now).single(); assertEquals(state, j.state); val off = j.elapsedMs!! + j.ageMs - (l.now - from); assertTrue(kotlin.math.abs(off) <= 1010, "$off"); assertEquals(true to null, l.item("stream").run { on to code }) }
        l.run(60_000); job("running"); f.drop(f.stream); l.run(100); job("reconnecting"); l.run(8000); job("reconnecting"); f.rejoin(f.stream); l.run(100); job("running"); l.run(20_000); job("running")
        f.drop(f.stream); l.run(100); assertEquals(done, l.result(l.press("stream", false))); l.run(300); assertEquals(false to null, l.item("stream").run { on to code }); assertTrue(l.link.jobs(l.now).isEmpty())
        // 새로 시작한 방송은 처음부터 센다.
        l.result(l.press("stream", true)); l.run(3000); assertTrue(l.link.jobs(l.now).single().run { elapsedMs!! + ageMs } in 2900..4100)
    }
    @Test fun `끝내 다시 붙지 못한 방송은 실패로 남는다`() {
        val l = lab(); val f = l.ready(); l.result(l.press("stream", true)); l.run(10_000); f.drop(f.stream); l.run(20_000); f.fall(f.stream); l.run(50); assertEquals("failed" to "stream", l.link.jobs(l.now).single().run { state to kind }); l.run(300); assertEquals(false to null, l.item("stream").run { on to code })
    }

    @Test fun `리플레이는 저장했다는 알림을 듣고 답한다`() {
        val l = lab(); l.ready(); assertEquals("failed" to "replay_off", l.result(l.press("replaySave"))); assertEquals(done, l.result(l.press("replay", true))); assertNull(l.item("replaySave").code)
        val p = l.press("replaySave"); assertEquals(done, l.result(p)); assertTrue(p.doneAt - p.at in 900..920, "$p")
        l.result(l.press("record", true)); l.result(l.press("pause", true)); assertEquals("record_paused", l.item("replaySave").code)
        val q = l.press("replaySave"); assertEquals("sent" to null, l.result(q))
    }
    @Test fun `가상 카메라는 끄자마자 다시 켜도 처리하는 중에 머물지 않는다`() {
        val l = lab(); val f = l.ready(); l.result(l.press("virtualCamera", true)); l.run(1000); assertEquals(done, l.result(l.press("virtualCamera", false))); l.until { !f.camera.active }; f.start(f.camera, 1)
        repeat(100) { l.run(10); assertEquals(true to null, l.item("virtualCamera").let { it.on to it.code }) }
    }
    @Test fun `없는 기능은 까닭을 말한다`() {
        val l = lab(); l.ready { replayable = false; cameraable = false; special["mic1"] = null; chapterable = false }
        assertEquals("replay_unavailable", l.item("replay").code); assertEquals("replay_unavailable", l.item("replaySave").code); assertEquals("camera_unavailable", l.item("virtualCamera").code); assertEquals("no_source", l.item("muteMic").code); assertNull(l.item("muteMic").on)
        assertEquals("failed" to "replay_unavailable", l.result(l.press("replay", true))); assertEquals("failed" to "camera_unavailable", l.result(l.press("virtualCamera", true)))
        l.result(l.press("record", true)); assertEquals("failed" to "no_chapters", l.result(l.press("chapter")))
    }

    // ── 함께 켜고 끄는 것 ──

    @Test fun `마이크를 끄면 모두 끄고 켤 때는 켜져 있던 것만 켠다`() {
        val l = lab(); val f = l.ready { mutes["캡처 카드"] = true; special["mic2"] = "캡처 카드"; mutes["무선"] = false; special["mic3"] = "무선" }
        fun mics() = listOf("마이크/보조", "캡처 카드", "무선").map { f.mutes[it] }
        assertEquals(false, l.item("muteMic").on); assertEquals(done, l.result(l.press("muteMic", true))); assertEquals(listOf<Boolean?>(true, true, true), mics()); assertEquals(true, l.item("muteMic").on)
        assertEquals(done, l.result(l.press("muteMic", false))); assertEquals(listOf<Boolean?>(false, true, false), mics()); assertEquals(false, f.mutes["데스크탑 오디오"])
    }
    @Test fun `처음부터 모두 꺼져 있었으면 모두 켠다`() {
        val l = lab(); val f = l.ready { mutes["마이크/보조"] = true; mutes["무선"] = true; special["mic2"] = "무선" }
        assertEquals(true, l.item("muteMic").on); assertEquals(done, l.result(l.press("muteMic", false))); assertEquals(false to false, f.mutes["마이크/보조"] to f.mutes["무선"])
    }
    @Test fun `카메라는 묶음과 다른 장면 안에 있어도 가린다`() {
        val l = lab(); lateinit var inner: FakeObs.Scene; lateinit var group: FakeObs.Scene
        val f = l.ready {
            inner = FakeObs.Scene(uuid(), "카메라 장면").also { it.items += FakeObs.Item(1, true, "av_capture_input_v2"); it.items += FakeObs.Item(2, true, "image_source"); groups += it }
            group = FakeObs.Scene(uuid(), "묶음", group = true).also { it.items += FakeObs.Item(7, false, "dshow_input"); groups += it }
            scene("방송", "monitor_capture", "dshow_input").items.let { it += FakeObs.Item(3, true, null, inner); it += FakeObs.Item(4, true, null, group); it += FakeObs.Item(5, false, null, FakeObs.Scene(uuid(), "꺼진 묶음", true).also { g -> g.items += FakeObs.Item(1, true, "dshow_input"); groups += g }) }
        }
        fun shown() = listOf(f.scenes[0].items[1].on, inner.items[0].on, inner.items[1].on, group.items[0].on, f.groups[2].items[0].on)
        assertEquals(false, l.item("hideCamera").on); assertEquals(done, l.result(l.press("hideCamera", true))); assertEquals(listOf(false, false, true, false, true), shown()); assertEquals(true, l.item("hideCamera").on)
        assertEquals(done, l.result(l.press("hideCamera", false))); assertEquals(listOf(true, true, true, false, true), shown())
    }

    // ── 앱에서 달라진 것 ──

    @Test fun `앱에서 바꾼 것이 곧 보인다`() {
        val l = lab(); val f = l.ready()
        fun soon(what: () -> Boolean) = assertTrue(l.until { what() } <= Obs.CALM + 15)
        f.mute("마이크/보조", true); soon { l.item("muteMic").on == true }
        f.rename(f.scenes[0], "새 이름"); soon { l.names()[0] == "새 이름" }
        f.start(f.record, 2); soon { l.item("record").on == true }
        f.studio(true); soon { l.live!!.next != null }
        f.remove(f.scenes[1]); soon { l.live!!.list.size == 2 }
        f.cut(f.scenes[1]); assertTrue(l.until { l.name(l.live!!.now) == "쉬는 시간" } <= 320)
    }
    @Test fun `알리지 않는 것도 오래지 않아 알아챈다`() { val l = lab(); val f = l.ready(); f.scenes.reverse(); assertTrue(l.until { l.names()[0] == "쉬는 시간" } <= Obs.EVERY + 10) }
    @Test fun `장면 모음을 바꾸면 새 장면을 읽는다`() {
        val l = lab(); val f = l.ready(); f.change { scene2(f) }; l.run(10); val p = l.press("scene", true, l.ref("화면")); assertEquals("cancelled" to "app_busy", l.result(p))
        assertTrue(l.until { l.names() == listOf("다른 것") } <= 60)
    }
    private fun scene2(f: FakeObs) { val _ = f.scene("다른 것") }
    @Test fun `이름은 정리해서 보내고 차례는 앱에 보이는 대로다`() {
        val l = lab(); l.ready { scene("\u202E뒤집힌 이름\u0007"); scene("가".repeat(60)); scene("\u0000"); repeat(120) { scene("장면 $it") } }
        assertEquals("뒤집힌 이름", l.names()[0]); assertEquals(48, l.names()[1].length); assertEquals("…", l.names()[2]); assertEquals("장면 0", l.names()[3]); assertEquals(LiveLimits.LIST, l.names().size)
    }

    // ── 끊기고 멈추기 ──

    @Test fun `OBS를 닫으면 꺼졌다고 하고 장면 이름은 남긴다`() {
        val l = lab(); val f = l.ready(); l.result(l.press("record", true)); f.stop(f.record); l.run(1500); f.quit()
        l.until { l.live!!.link == "lost" }; assertEquals("app_closed", l.live!!.code); assertEquals(3, l.live!!.list.size); assertTrue(l.live!!.items.isEmpty()); assertNull(l.live!!.now)
        l.run(5000); l.app(); assertEquals("installed" to null, l.card!!.state to l.card!!.steps); assertTrue(l.link.jobs(l.now).isEmpty())
        l.start(); l.app(); assertTrue(l.until { l.live!!.link == "on" } <= 20)
    }
    @Test fun `녹화하다 OBS가 사라지면 실패로 남긴다`() {
        val l = lab(); val f = l.ready(); l.result(l.press("record", true)); l.run(10_000); f.die(1006); l.run(100); assertEquals("running", l.link.jobs(l.now).single().state)
        l.run(3000); val j = l.link.jobs(l.now).single(); assertEquals("failed", j.state); assertTrue(j.elapsedMs!! in 9_900..13_500, "$j")
    }
    @Test fun `잠깐 끊겼다 이어지면 하던 녹화가 그대로다`() {
        val l = lab(); val f = l.ready(); l.result(l.press("record", true)); l.run(10_000); val from = l.steps.size
        val run = l.run; f.die(1001); l.run = run; f.alive = true; l.until { l.live!!.link == "lost" }; l.until { l.live!!.link == "on" }; l.run(5000)
        assertEquals("running", l.link.jobs(l.now).single().state); assertTrue(l.steps.drop(from).flatMap { it.said }.none { "failed" in it.toString() })
    }
    @Test fun `말없이 끝난 녹화는 실패다`() {
        val l = lab(); val f = l.ready(); l.result(l.press("record", true)); l.run(8000); f.fall(f.record); l.run(20); assertEquals("failed", l.link.jobs(l.now).single().state)
        f.start(f.record, 2); l.run(Obs.CALM + 20); assertEquals("running", l.link.jobs(l.now).single().state)
    }
    @Test fun `OBS가 멈추면 그렇다고 하고 늦은 것은 보내지 않는다`() {
        val l = lab(); val f = l.ready(); f.frozen = true; val a = l.press("scene", true, l.ref("카메라")); val b = l.press("scene", true, l.ref("쉬는 시간"))
        assertEquals("cancelled" to "app_busy", l.result(b)); assertTrue(b.doneAt - b.at in 1000..1001); assertEquals("sent" to null, l.result(a)); assertEquals(Obs.WAIT, a.doneAt - a.at)
        l.run(600); assertEquals("lost" to "app_busy", l.live!!.link to l.live!!.code); assertEquals("connected", l.card!!.state)
        f.thaw(); assertTrue(l.until { l.live!!.link == "on" } <= 10); assertEquals("카메라", l.name(l.live!!.now)); assertEquals(1, f.did.count { "SetCurrentProgramScene" in it })
    }
    @Test fun `오래 답이 없으면 새로 붙는다`() {
        val l = lab(); val f = l.ready(); f.frozen = true; l.run(30_000); f.thaw(); l.until { l.live!!.link == "on" }; assertTrue(l.steps.flatMap { it.said }.any { "hang" in it.toString() })
    }
    @Test fun `끊기면 기다리던 것을 모두 끝낸다`() {
        val l = lab(); val f = l.ready(); f.frozen = true; val a = l.press("record", true); val b = l.press("studio", true); val c = l.shot(l.ref("화면")); l.run(5); f.die(1006); l.run(5)
        assertEquals("failed" to "link_lost", a.done!!.state to a.done!!.code); assertEquals("cancelled" to "link_lost", b.done!!.state to b.done!!.code); assertTrue(c.answered); assertNull(c.jpg)
        assertEquals("cancelled" to "link_lost", l.result(l.press("record", true)))
    }

    // ── 붙지 못할 때 ──

    @Test fun `서버를 켜지 않았으면 켜는 방법을 보이고 켜면 이어진다`() {
        val l = lab(); l.config = l.config!!.copy(enabled = false); l.start(); l.app(); l.enable(true); l.want(true); l.run(100)
        assertEquals("lost" to "link_closed", l.live!!.link to l.live!!.code); assertEquals(Obs.Card("installed", "obsServer", "33.0.3"), l.card)
        l.run(20_000); assertTrue(l.reads in 6..8); l.config = l.config!!.copy(enabled = true); assertTrue(l.until { l.live!!.link == "on" } <= Obs.RETRY + 20)
    }
    @Test fun `비밀번호를 받지 않으면 되풀이하지 않고 달라지면 다시 붙는다`() {
        val l = lab(); l.start(); l.config = ObsServer(true, 4455, "틀린 것"); l.app(); l.enable(true); l.want(true); l.run(100)
        assertEquals(Obs.Card("failed", "obsPassword", "33.0.3"), l.card); assertEquals("link_closed", l.live!!.code); val before = l.sent.size; l.run(60_000); assertEquals(before, l.sent.size)
        l.config = ObsServer(true, 4455, "p4ss-word-만"); assertTrue(l.until { l.live!!.link == "on" } <= Obs.RETRY + 20)
    }
    @Test fun `비밀번호를 쓰지 않는 OBS에도 붙는다`() { val l = lab(); l.config = ObsServer(true, 4455, null); l.ready(); assertFalse(l.sent.any { "authentication" in it }) }
    @Test fun `붙지 못하면 얼마 뒤에 까닭을 말한다`() {
        val l = lab(); val f = l.start(); f.alive = false; l.app(); l.enable(true); l.want(true); l.run(15_000); assertEquals("observing", l.live!!.code); assertNull(l.card!!.steps)
        l.run(6000); assertEquals("link_closed", l.live!!.code); assertEquals(Obs.Card("installed", "obsDeaf", "33.0.3"), l.card); f.alive = true; l.until { l.live!!.link == "on" }; assertEquals("connected", l.card!!.state)
    }
    @Test fun `옛 OBS에는 붙지 않는다`() {
        for (v in listOf("5.4.2", "5.3.4", "4.9.1", "")) { val l = lab(); l.start { version = v }; l.app(); l.enable(true); l.want(true); l.run(100); assertEquals(Obs.Card("failed", "obsOld", "33.0.3"), l.card, v); val n = l.reads; l.run(60_000); assertEquals(n, l.reads) }
        // 설정 파일이 없다: 옛것이거나 판을 모를 때만 옛것이라고 한다.
        for ((v, state) in listOf("30.1.2" to "failed", "29.0.0" to "failed", null to "failed", "30.2.0" to "installed", "33.0.3" to "installed")) {
            val l = lab(); l.config = null; l.start().alive = false; l.app(version = v); l.enable(true); l.want(true); l.run(25_000); assertEquals(Obs.Card(state, if (state == "failed") "obsOld" else "obsDeaf", v), l.card)
        }
    }
    @Test fun `쓸 일이 없으면 놓고 다시 쓰면 붙는다`() {
        val l = lab(); l.ready(); l.want(false); l.run(29_000); assertEquals("on", l.live!!.link); l.run(1100); assertEquals("lost", l.live!!.link); val n = l.reads; l.run(60_000); assertEquals(n, l.reads)
        l.want(true); assertTrue(l.until { l.live!!.link == "on" } <= 20); l.want(false); l.run(5000); l.want(true); l.run(60_000); assertEquals("on", l.live!!.link)
    }
    @Test fun `끄면 바로 놓고 이름을 잊는다`() {
        val l = lab(); l.ready(); l.result(l.press("record", true)); val p = l.press("studio", true); l.enable(false); assertEquals("cancelled" to "link_lost", p.done.let { "cancelled" to it!!.code })
        assertEquals("none" to "link_off", l.live!!.link to l.live!!.code); assertTrue(l.live!!.list.isEmpty()); assertTrue(l.link.jobs(l.now).isEmpty()); l.run(60_000); assertEquals("off", l.card!!.state)
        l.enable(true); assertTrue(l.until { l.live!!.link == "on" } <= 20)
    }

    @Test fun `알림이 쏟아져도 쉬어 가며 읽고 마지막 모습을 놓치지 않는다`() {
        val l = lab(); val f = l.ready(); l.run(3000); val before = f.heard
        repeat(500) { f.mute("마이크/보조", it % 2 == 0).let { }; l.run(2) }
        f.mute("마이크/보조", true).let { }; assertTrue(f.heard - before <= 2 * (1000 / Obs.CALM + 2), "1초 동안 ${f.heard - before}번 물었다"); assertTrue(l.until { l.item("muteMic").on == true } <= Obs.CALM + 10)
        l.run(200); assertEquals(true, l.item("muteMic").on)
    }
    /** OBS가 아닌 것이 그 포트에 있거나 앞으로의 OBS가 다르게 답하더라도 넘어지지 않는다. */
    @Test fun `뒤틀린 답을 들어도 넘어지지 않고 바로잡힌다`() { for (seed in 1..150) { labs.clear(); twist(seed, 30) } }
    private fun twist(seed: Int, moves: Int) {
        try {
            val l = lab(seed); val r = Random(seed); l.bend = { text -> if (r.nextInt(3) == 0) bent(text, r) else null }
            l.start { scene("하나", "dshow_input"); scene("둘") }; l.app(); l.enable(true); l.want(true)
            repeat(moves) {
                l.run(r.nextLong(2000)); val name = listOf("scene", "studio", "record", "pause", "muteMic", "hideCamera", "replaySave", "stream", "chapter").random(r)
                val _ = l.press(name, r.nextBoolean(), l.live?.list?.randomOrNull(r)?.ref ?: "aaa"); if (r.nextInt(4) == 0) { val _ = l.shot("aaa") }
            }
            l.bend = null; l.run(26_000); l.fake!!.let { if (it.alive) it.die(1001) }; l.run(10); l.start { scene("셋") }; l.app(); l.run(8000)
            assertEquals("on" to "셋", l.live!!.link to l.live!!.list.single().name); assertTrue(l.presses.all { it.done != null && it.doneAt - it.at <= Obs.WAIT }); assertTrue(l.pictures.all { it.answered })
            assertTrue(l.steps.flatMap { it.said }.mapNotNull { it["live"] as? JsonPrimitive }.all { it.content.toByteArray().size < Limits.MESSAGE_BYTES })
        } catch (e: Throwable) { throw AssertionError("씨앗 $seed: $e", e) }
    }
    private fun bent(text: String, r: Random): String {
        if (r.nextInt(12) == 0) return listOf("", "{", "[]", "null", "{\"op\":9,\"d\":null}", "{\"op\":\"9\"}", text.dropLast(1), text + text, text.replace(':', ',')).random(r)
        val odd = listOf<JsonElement>(JsonNull, JsonPrimitive(-1), JsonPrimitive(1e18), JsonPrimitive(3.5), JsonPrimitive(""), JsonPrimitive("\u0000\u202E"), JsonPrimitive(true), JsonArray(emptyList()), JsonObject(emptyMap()), JsonArray(listOf(JsonNull, JsonPrimitive(1))), JsonPrimitive("글".repeat(400)))
        fun walk(e: JsonElement): JsonElement = if (r.nextInt(25) == 0) odd.random(r) else when (e) {
            is JsonObject -> JsonObject(e.entries.filter { r.nextInt(30) != 0 }.associate { it.key to walk(it.value) }); is JsonArray -> JsonArray(e.flatMap { v -> List(if (r.nextInt(30) == 0) r.nextInt(3) else 1) { walk(v) } }); else -> e
        }
        val m = json.parseToJsonElement(text) as JsonObject; return JsonObject(m + ("d" to walk(m["d"]!!))).toString()
    }

    // ── 그림 ──

    @Test fun `장면의 그림은 하나씩 찍고 누른 것을 막지 않는다`() {
        val l = lab(); val f = l.ready { picture = { "B".repeat(5000) } }; val a = l.shot(l.ref("화면")); val b = l.shot(l.ref("카메라")); val p = l.press("scene", true, l.ref("카메라"))
        assertEquals(done, l.result(p)); l.run(10); assertEquals("B".repeat(5000), a.jpg); assertEquals(a.jpg, b.jpg)
        for ((size, ok) in listOf(4400 to false, 4401 to true, 45_000 to true, 45_001 to false)) { f.picture = { "C".repeat(size) }; val s = l.shot(l.ref("화면")); l.run(5); assertTrue(s.answered); assertEquals(ok, s.jpg != null, "$size") }
        val gone = l.shot("없는-장면"); l.run(5); assertTrue(gone.answered); assertNull(gone.jpg)
        f.frozen = true; val late = l.shot(l.ref("화면")); l.run(Obs.WAIT); assertTrue(late.answered); assertNull(late.jpg)
    }

    // ── 설정 파일 ──

    @Test fun `설정 파일을 읽는다`() {
        assertEquals(ObsServer(true, 4455, "비밀"), ObsServer.read("""{"alerts_enabled":false,"auth_required":true,"first_load":false,"server_enabled":true,"server_password":"비밀","server_port":4455}"""))
        assertEquals(ObsServer(true, 4460, null), ObsServer.read("""{"auth_required":false,"server_enabled":true,"server_password":"x","server_port":4460}"""))
        assertEquals(ObsServer(false, 4455, ""), ObsServer.read("{}")); assertEquals(ObsServer(false, 4455, ""), ObsServer.read("""{"server_enabled":"yes","server_port":-1,"server_password":7}"""))
        for (bad in listOf("", "[]", "{", "{\"server_port\":01}", "null")) assertNull(ObsServer.read(bad), bad)
        assertFalse("비밀" in ObsServer(true, 1, "비밀").toString())
    }

    // ── 흔들기 ──

    /** 사람이 OBS와 태블릿에서 아무렇게나 한다. 어떤 차례로 하더라도 지켜야 하는 것들을 본다. */
    @Test fun `무엇을 어떤 차례로 하더라도 어긋나지 않는다`() {
        val range = System.getProperty("seeds")?.split("..")?.let { (a, b) -> a.toInt()..b.toInt() } ?: 1..300
        var pressed = 0; val ends = HashMap<String, Int>()
        for (seed in range) try { labs.clear(); val l = shake(seed, 120); pressed += l.presses.size; l.presses.forEach { ends.merge(it.done!!.state + (it.done!!.code?.let { c -> " $c" } ?: ""), 1, Int::plus) } } catch (e: Throwable) { throw AssertionError("씨앗 $seed: ${e.message}", e) }
        println("OBS 흔들기 ${range.count()}판, 어긋난 채로 가장 오래 ${apart}ms, 누름 $pressed: ${ends.entries.sortedByDescending { it.value }.joinToString { "${it.key} ${it.value}" }}")
        assertTrue(ends.keys.containsAll(listOf("done", "sent", "failed not_applied", "cancelled app_busy", "failed link_lost", "cancelled link_lost")))
    }

    internal fun shake(seed: Int, moves: Int): ObsLab {
        val l = lab(seed, brisk = false); val r = Random(seed * 31 + 7); fun coin(p: Double) = r.nextDouble() < p
        fun prepare(f: FakeObs) = with(f) {
            repeat(2 + r.nextInt(6)) { i -> scene("장면 $i", *listOf("monitor_capture", "dshow_input", "image_source").shuffled(r).take(r.nextInt(3)).toTypedArray()) }
            val nested = FakeObs.Scene(uuid(), "안쪽", coin(.5)).also { it.items += FakeObs.Item(9, coin(.7), "dshow_input"); groups += it }
            scenes.filter { coin(.3) }.forEach { it.items += FakeObs.Item(50, coin(.7), null, nested) }
            replayable = coin(.8); cameraable = coin(.8); chapterable = coin(.8); reach = listOf(33L, 900L, 4000L, -1500L, -4000L).random(r); fade = listOf(0L, 300L, 1200L).random(r); linger = listOf(-20L, 4L, 16L, 300L, 3000L).random(r); studio = coin(.3); if (studio) preview = program; lag = listOf(0L, 0L, 3L, 40L, 200L).random(r)
            profile["SimpleOutput/RecQuality"] = if (coin(.3)) "Stream" else "Small"; if (coin(.3)) { mutes["무선"] = coin(.5); special["mic2"] = "무선" }
            picture = { "D".repeat(listOf(4000, 6000, 45_000, 50_000).random(r)) }
        }
        var peek = {}
        fun boot() { l.start { prepare(this); changed = { peek() } } }
        boot(); l.app(); l.enable(true); l.want(true)
        // 되었다고 한 것은 누른 때와 답한 때 사이에 정말 그런 적이 있어야 한다.
        val watching = ArrayList<ObsLab.Pressed>(); val seen = HashSet<ObsLab.Pressed>()
        fun watch() = watching.removeAll { p ->
            if (p.truth()) seen += p; val d = p.done ?: return@removeAll false
            if (p.truth !== ANY) { check(d.state != "done" || p.held || p in seen) { "되지 않았는데 되었다고 했다: $p\n${l.fake!!.history()}\n${l.tail(40)}" }; check(d.code != "not_applied" || !p.held) { "되었는데 되지 않았다고 했다: $p\n${l.tail(40)}" } }
            true
        }.let { }
        peek = ::watch
        // 이어져 있는 동안 보이는 것이 진짜와 어긋난 채로 있으면 안 된다. 알림이 오는 것은 곧바로, 끝난 것을 하는 중이라고 하는 일은 없어야 한다.
        val wrong = HashMap<String, Long>(); val ends = HashMap<String, Long>(); var chosen: ObsLab.Pressed? = null; var chose = 0
        fun compare() {
            val f = l.fake!!; val live = l.live
            if (live?.link != "on" || f.frozen || f.changing || !f.alive) { wrong.clear(); ends.clear(); chosen = null; return }
            // OBS의 창이 바쁘면 장면을 내보낸 답이 늦고 그동안에는 읽지 못한다.
            // 붙기 전에 끝났다고 알렸고 붙은 뒤에도 마무리하고 있었으면 다음에 읽을 때 안다.
            fun see(name: String, right: Boolean, missed: Boolean = false) { if (right) { wrong -= name; ends -= name } else { val since = wrong.getOrPut(name) { l.now }; val end = maxOf(ends[name] ?: 0, since + APART + 3 * f.lag + (if (missed) Obs.EVERY + Obs.HUSH else 0)); ends[name] = end; if (end == since + APART) apart = maxOf(apart, l.now - since); check(l.now <= end) { "$name: ${l.now - since}ms 동안 진짜와 다르게 보인다\n${live.items}\n${f.history()}\n${l.tail(30)}" } } }
            fun look(name: String, real: Boolean, o: FakeObs.Output?) = see(name, live.items[name]!!.on.let { it == null || it == real }, o != null && o.key in f.missed)
            // 나가고 있다고 보이는 장면은 정말 나가고 있는 장면이어야 한다. OBS가 그렇다고 하는 것만으로는 모자라다.
            see("air", f.crossed || live.now == f.air?.uuid); see("next", live.next == f.preview?.uuid)
            chosen?.let { c -> if (c.done != null && c.done!!.state != "done") chosen = null else see("pick", c.done == null || f.turning || l.presses.any { it.done == null && it.name in setOf("scene", "transition", "studio") } || f.preview?.uuid == c.args.ref) } ?: run { wrong -= "pick" }
            look("studio", f.studio, null); look("pause", f.paused, f.record); for ((name, o) in listOf("record" to f.record, "stream" to f.stream, "replay" to f.replay, "virtualCamera" to f.camera)) look(name, o.active, o)
            val jobs = l.link.jobs(l.now).associate { it.kind to it.state }
            for ((kind, o) in listOf("record" to f.record, "stream" to f.stream)) see("job:$kind", when (jobs[kind]) { "running" -> o.active && !o.retrying; "paused" -> o.active; "reconnecting" -> o.active && o.retrying; else -> !o.active || o.dying }, o.key in f.missed)
        }
        fun go(ms: Long) { val end = l.now + ms; while (l.now < end) { l.run(minOf(1 + r.nextLong(12), end - l.now)); watch(); compare() } }
        repeat(moves) {
            // OBS가 꺼져 있거나 쓰지 않는 채로 오래 두지 않는다. 볼 것은 이어져 있을 때 더 많다.
            if (l.run == null && !l.fake!!.alive && coin(.4)) { boot(); if (coin(.8)) l.app() }
            if (coin(.3)) { l.config = l.config!!.copy(enabled = true); l.enable(true); l.want(true) }
            val f = l.fake!!
            // 사람이 OBS의 창에서 하는 일도 창을 맡은 줄이 차례로 한다.
            fun hand(work: () -> Unit) { chosen = null; f.window { chosen = null; if (f.alive && !f.changing) work() } }
            when (r.nextInt(100)) {
                in 0..54 -> {
                    val live = l.live; if (live?.link != "on" && !coin(.1)) return@repeat
                    val name = listOf("scene", "scene", "scene", "studio", "transition", "record", "record", "pause", "chapter", "stream", "replay", "replaySave", "virtualCamera", "muteSound", "muteMic", "hideCamera").random(r)
                    // 대개는 태블릿에 보이는 대로 누르고 가끔은 옛 모습을 보고 누른다.
                    val item = live?.items?.get(name); if (item?.code != null && !coin(.1)) return@repeat
                    val scene = live?.list?.randomOrNull(r)?.ref; if (name == "scene" && scene == null) return@repeat
                    val on = when { name == "scene" -> if (live!!.next == null) true else coin(.5); name in setOf("transition", "chapter", "replaySave") -> null; else -> item?.on?.let { if (coin(.95)) !it else it } ?: coin(.5) }
                    // 방금 고른 것이 아직 올라오지 않았더라도 누른 사람은 그것을 내보내려는 것이다.
                    val before = f.did.size; val aired = f.aired.size; val target = if (name == "transition") chosen?.takeIf { it.done.let { d -> d == null || d.state == "done" } }?.args?.ref ?: live?.next else scene
                    val taken = { f.crossed || f.air?.uuid == target || f.aired.drop(aired).any { it == target } }
                    val truth: () -> Boolean = when (name) {
                        "transition" -> if (target == null) ANY else taken
                        "scene" -> if (on == true) taken else ({ f.preview?.uuid == scene || f.did.drop(before).any { scene!! in it } })
                        "studio" -> ({ f.studio == on || f.did.drop(before).any { it == "SetStudioModeEnabled $on" } }); "record" -> ({ f.record.be(on!!) }); "pause" -> ({ f.paused == on }); "stream" -> ({ f.stream.be(on!!) })
                        "replay" -> ({ f.replay.be(on!!) }); "virtualCamera" -> ({ f.camera.be(on!!) })
                        "muteSound" -> ({ f.mutes["데스크탑 오디오"] == on }); "muteMic" -> ({ f.special.filterKeys { "mic" in it }.values.filterNotNull().map { f.mutes[it] == true }.let { m -> if (on == true) m.all { it } else m.any { !it } } })
                        else -> ANY
                    }
                    val p = l.press(name, on, scene.takeIf { name == "scene" }, truth); watching += p; watch()
                    if (name == "scene" || name == "transition" || name == "studio") chosen = p.takeIf { name == "scene" && on == false && f.studio }?.also { chose++ }
                }
                in 55..62 -> l.live?.list?.randomOrNull(r)?.let { val _ = l.shot(it.ref) }
                in 63..88 -> if (f.alive && !f.changing) when (r.nextInt(22)) {
                    // 바뀌는 중에는 OBS의 창에 있는 단추가 눌리지 않는다.
                    0 -> hand { if (!f.studio || !f.turning) f.cut(f.scenes.random(r)) }; 1 -> hand { f.studio(!f.studio) }; 2 -> if (f.record.active) f.stop(f.record) else f.start(f.record, 2); 3 -> f.pause(!f.paused); 4 -> f.mute("마이크/보조", coin(.5)).let { }
                    5 -> f.rename(f.scenes.random(r), "이름 ${r.nextInt(99)}"); 6 -> hand { f.remove(f.scenes.random(r)) }; 7 -> f.scenes.shuffle(r); 8 -> hand { f.change { prepareScenes(f, r) } }; 9 -> f.asking = coin(.3); 10 -> if (f.record.active) f.fall(f.record)
                    11 -> if (f.stream.active) f.fall(f.stream); 12 -> f.frozen = coin(.5).also { if (!it) f.thaw() }; 13 -> f.program?.let { s -> s.items.randomOrNull(r)?.let { i -> f.show(s, i, !i.on) } }; 14 -> f.profile["SimpleOutput/RecQuality"] = if (coin(.5)) "Stream" else "Small"
                    15 -> f.mute("데스크탑 오디오", coin(.5)).let { }; 16 -> if (f.replay.active) f.stop(f.replay)
                    17 -> f.broken = coin(.3); 18 -> f.dismiss(); 19 -> if (coin(.6)) f.drop(f.stream) else f.rejoin(f.stream); 20 -> hand { if (f.studio) f.cut(f.preview!!.takeIf { !f.turning } ?: f.air!!) }; 21 -> hand { if (f.studio) f.raise(f.scenes.random(r)) }
                }
                89 -> if (f.alive) { if (coin(.5)) f.quit() else f.die(1006) }
                in 90..93 -> repeat(20) { f.mute("마이크/보조", it % 2 == 0).let { } }
                94 -> l.config = l.config!!.copy(enabled = coin(.7)); 95 -> l.enable(coin(.8)); 96 -> l.want(coin(.7)); in 97..99 -> l.app()
            }
            go(listOf(1L, 5L, 40L, 400L, 3000L, 9000L)[minOf(r.nextInt(8), 5)])
        }
        // 가라앉히면 진짜와 같아야 한다.
        go(200); l.config = l.config!!.copy(enabled = true); l.fake!!.let { if (it.frozen) it.thaw() }; if (l.run == null) boot(); l.fake!!.let { it.asking = false; it.broken = false }; l.enable(true); l.want(true); l.app(); go(40_000)
        try { same(l) } catch (e: AssertionError) { throw AssertionError("${e.message} ${l.live} ${l.card}\n${l.tail(12)}", e) }; check(l.presses.all { it.done != null && it.doneAt - it.at <= Obs.WAIT }) { "늦게 답했다: ${l.presses.first { it.done == null || it.doneAt - it.at > Obs.WAIT }}" }; check(l.pictures.all { it.answered && it.doneAt - it.at <= Obs.WAIT }); check(l.fakes.all { it.lied == 0 }) { "바뀌는 중에 또 내보냈다" }
        return l
    }
    private fun prepareScenes(f: FakeObs, r: Random) { repeat(1 + r.nextInt(5)) { i -> val _ = f.scene("모음 $i", *listOf("dshow_input", "image_source").take(r.nextInt(3)).toTypedArray()) } }

    private fun same(l: ObsLab) {
        val f = l.fake!!; val live = assertNotNull(l.live)
        assertEquals("on", live.link); assertEquals(f.scenes.map { it.uuid to it.name }, live.list.map { it.ref to it.name }); assertEquals(f.program!!.uuid, live.now); assertEquals(if (f.studio) f.preview!!.uuid else null, live.next)
        fun check(name: String, on: Boolean?, code: String?) = assertEquals(on to code, live.items[name]!!.let { it.on to it.code }, name)
        check("studio", f.studio, null); check("record", f.record.active, null); check("stream", f.stream.active, null); check("virtualCamera", f.camera.active.takeIf { f.cameraable }, if (f.cameraable) null else "camera_unavailable")
        check("pause", f.paused, if (!f.record.active) "not_recording" else if (!f.pausable && !f.paused) "pause_unavailable" else null); check("chapter", null, if (!f.record.active) "not_recording" else if (f.paused) "record_paused" else null)
        check("replay", f.replay.active.takeIf { f.replayable }, if (f.replayable) null else "replay_unavailable"); check("muteSound", f.mutes["데스크탑 오디오"], null)
        val cams = f.program!!.items.filter { it.kind == "dshow_input" } + f.program!!.items.filter { it.on && it.scene != null }.flatMap { it.scene!!.items }.filter { it.kind == "dshow_input" }
        check("hideCamera", if (cams.isEmpty()) null else cams.none { it.on }, if (cams.isEmpty()) "no_camera" else null)
        val jobs = l.link.jobs(l.now).filter { it.state != "failed" }.associateBy { it.kind }
        assertEquals(setOfNotNull("record".takeIf { f.record.active }, "stream".takeIf { f.stream.active }), jobs.keys)
        for ((kind, o) in listOf("record" to f.record, "stream" to f.stream)) jobs[kind]?.let { j ->
            assertEquals(if (kind == "record" && f.paused) "paused" else if (o.retrying) "reconnecting" else "running", j.state)
            val real = if (kind == "stream") o.bases.map { l.now - it } else listOf(f.elapsed(o)); assertTrue(real.any { kotlin.math.abs(j.elapsedMs!! + (if (j.state == "paused") 0 else j.ageMs) - it) <= 1010 }, "$kind ${j.elapsedMs} ${j.ageMs} $real")
        }
    }

    // ── 기록 ──

    /**
     * 위의 시험들이 한 일을 contract/vectors/obs.json에 남긴다. C#과 Swift 구현은 같은 입력에 같은 말을 해야 한다.
     * 기계를 고쳤으면 -Dtraces=write로 다시 만든다. 긴 글은 texts에 한 번만 적고 부탁의 번호는 #로 바꾸어 따로 적는다.
     */
    @Test fun `기록과 같다`() {
        val runs = LinkedHashMap<String, ObsLab>()
        val skip = setOf("기록과 같다", "무엇을 어떤 차례로 하더라도 어긋나지 않는다", "뒤틀린 답을 들어도 넘어지지 않고 바로잡힌다", "알림이 쏟아져도 쉬어 가며 읽고 마지막 모습을 놓치지 않는다", "설정 파일을 읽는다")
        for (m in javaClass.declaredMethods.filter { it.isAnnotationPresent(Test::class.java) && it.name !in skip }.sortedBy { it.name }) { labs.clear(); m.invoke(this); labs.forEachIndexed { i, l -> runs[m.name + if (labs.size > 1) " ${i + 1}" else ""] = l } }
        for (seed in 9001..9012) runs["흔들기 $seed"] = shake(seed, 40)
        for (seed in 9001..9010) { labs.clear(); twist(seed, 8); runs["뒤틀기 $seed"] = labs.single() }

        val texts = LinkedHashMap<String, String>()
        fun text(t: String) = texts.getOrPut(t) { "t${texts.size + 1}" }
        fun short(o: JsonObject) = JsonObject(buildMap {
            for ((k, v) in o) when {
                v is JsonNull -> {}
                k == "text" -> { val t = (v as JsonPrimitive).content; val id = Regex("\"requestId\":\"(\\d+)\"").find(t); put("text", JsonPrimitive(text(if (id == null) t else t.replaceRange(id.range, "\"requestId\":\"#\"")))); id?.let { put("id", JsonPrimitive(it.groupValues[1])) } }
                k == "live" -> put("live", JsonPrimitive(text((v as JsonPrimitive).content)))
                else -> put(k, v)
            }
        })
        val body = runs.entries.joinToString(",\n") { (name, l) ->
            "{\"name\":${JsonPrimitive(name)},\"steps\":[\n" + l.steps.joinToString(",\n") { s ->
                JsonObject(mapOf<String, JsonElement>("at" to JsonPrimitive(s.at)) + short(s.put) + (if (s.said.isEmpty()) emptyMap() else mapOf("out" to JsonArray(s.said.map(::short)))) + (s.wake?.let { mapOf("wake" to JsonPrimitive(it)) } ?: emptyMap())).toString()
            } + "]}"
        }
        val out = "{\"note\":\"OBS와 나누는 말의 기록. ObsTest.kt가 만든다. 손으로 고치지 않는다. 컴퓨터는 모두 지어낸 것이다.\",\n\"texts\":{\n" + texts.entries.joinToString(",\n") { (t, id) -> "\"$id\":${JsonPrimitive(t)}" } + "},\n\"runs\":[\n$body]}\n"
        val file = java.io.File(System.getProperty("contract"), "vectors/obs.json")
        if (System.getProperty("traces") == "write") file.writeText(out)
        println("OBS 기록 ${runs.size}판, 걸음 ${runs.values.sumOf { it.steps.size }}, 글 ${texts.size}, ${out.toByteArray().size / 1024}KB")
        assertTrue(file.readText() == out, "기록이 달라졌다. 뜻한 것이면 -Dtraces=write로 다시 만든다")
    }
    private companion object {
        val ANY: () -> Boolean = { true }
        /** 진짜와 다르게 보여도 되는 시간과 (OBS의 창이 바쁘지 않을 때) 지금까지 가장 오래 달랐던 시간 */
        const val APART = 300L; var apart = 0L
    }
}
