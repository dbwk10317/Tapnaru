package deck.host

import deck.core.*
import kotlinx.serialization.json.*
import org.junit.jupiter.api.io.TempDir
import java.io.File
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicLong
import kotlin.random.Random
import kotlin.test.Test
import kotlin.test.assertTrue

/**
 * 태블릿 엔진 전체를 무작위로 괴롭힌다. 전환, 끊김, 침묵, 멈춤, 재시작, 창과 모드와 입력 상태의 변화, 편집, 고정, 기록, 연속 동작, 가져오기를 섞는다.
 *
 * 언제나 지켜야 하는 것
 *  - 실행된 동작은 누른 순간 화면에 보이던 컴퓨터, 앱, 모드, 단축키와 같다. 한 번 누르면 많아야 한 번 실행된다.
 *  - 취소했다고 보여 준 것은 실행되지 않았고, 보냈다고 보여 준 것은 실행됐다. 누름마다 결과가 하나씩 온다.
 *  - 공유 허브가 없는 컴퓨터에서는 실행되지 않는다. 예외는 사용자가 그 컴퓨터에서 확인 키를 눌러 허락한 동안뿐이다.
 *  - 글자를 입력하는 중에는 글자 키가 들어가지 않는다.
 *  - 떨어져서 조종하는 앱(OBS)에는 누른 순간 화면에 보이던 모습에서 바라는 상태로 바꾸라고만 한다. 켜려던 것이 꺼지지 않는다.
 *  - 앞의 창으로 가는 키는 누른 순간 태블릿이 앞에 있다고 알던 바로 그 창에만 들어간다. 같은 앱의 다른 창도 다른 창이다.
 *  - 연속 동작의 단계는 화면에 보이던 차례대로 한 번씩, 앞의 답을 받은 뒤에만, 와 있어야 할 앱에만 실행된다. 끝났다고 한 뒤에는 아무것도 나가지 않는다.
 *  - 연속 동작은 쓰던 창과 앱이 그 뒤에 띄운 창에만 이어진다. 전부터 있던 다른 창으로 옮겨 가면 멈추고, 옮겨 가지 않았으면 멈추지 않는다.
 *  - 다빈치 리졸브에 열린 프로젝트가 없는 동안에는 리졸브의 키가 들어가지 않는다. 태블릿이 아직 모르고 보냈으면 컴퓨터가 막는다. 그 밖의 때에는 그 이유로 거절하지 않는다.
 *  - 가져오기는 사용자가 넣겠다고 할 때까지 아무것도 바꾸지 않는다. 넣은 것은 그대로 들어가고 되돌리면 앞의 것이 된다.
 *  - 대상이 없으면 어떤 키도 눌러지는 모양이 아니다. 배열의 컴퓨터와 소리의 컴퓨터는 언제나 대상과 같다.
 *  - 괴롭힘이 끝나면 사용자가 태블릿을 만지지 않아도 정상으로 돌아온다.
 */
class EngineFuzzTest {
    @TempDir lateinit var dir: File
    private val executed = AtomicLong(); private val refused = AtomicLong(); private val events = AtomicLong(); private val unknown = AtomicLong(); private val manuals = AtomicLong()
    private val wishes = AtomicLong(); private val chained = AtomicLong(); private val whole = AtomicLong(); private val brought = AtomicLong(); private val strays = AtomicLong(); private val adopted = AtomicLong(); private val blank = AtomicLong()
    private val reasons = java.util.concurrent.ConcurrentHashMap<String, AtomicLong>()

    /** 처리하는 사이에도 시계가 흐른다. 방금 받은 것의 나이가 음수로 보이지 않는다([World]가 화면으로 나가는 말을 모두 본다). */
    @Test fun `흐르는 시계의 소란`() = swarm(System.getProperty("seeds")?.split("..")?.let { it[0].toInt()..it[1].toInt() } ?: 1..40, creeping = true)
    @Test fun `소란`() {
        swarm(System.getProperty("seeds")?.split("..")?.let { it[0].toInt()..it[1].toInt() } ?: 1..240)
        assertTrue(executed.get() > 1000); assertTrue(wishes.get() > 100, "${wishes.get()}"); assertTrue(brought.get() > 100, "${brought.get()}"); assertTrue(blank.get() > 20, "${blank.get()}")
    }
    /** 연속 동작이 끝까지 갈 만큼 조용한 가운데, 사이사이에 창과 입력과 연결이 흔들린다. */
    @Test fun `연속 동작 소란`() {
        swarm(System.getProperty("seeds")?.split("..")?.let { it[0].toInt()..it[1].toInt() } ?: 1..160, series = true)
        assertTrue(chained.get() > 3000 && whole.get() > 600, "${chained.get()} ${whole.get()}"); assertTrue(brought.get() > 100, "${brought.get()}"); assertTrue(strays.get() > 20 && adopted.get() > 20 && blank.get() > 10, "${strays.get()} ${adopted.get()} ${blank.get()}")
    }
    internal fun swarm(seeds: IntRange, series: Boolean = false, creeping: Boolean = false) {
        val pool = Executors.newFixedThreadPool((Runtime.getRuntime().availableProcessors() / 2).coerceAtLeast(2))
        val failures = seeds.map { seed -> pool.submit<String?> { try { Mayhem(seed, File(dir, "$seed"), series, creeping).run(); null } catch (e: Throwable) { "씨앗 $seed: ${e.message}\n    ${e.stackTrace.filter { "deck." in it.className }.take(4).joinToString("\n    ")}" } } }.mapNotNull { it.get() }
        pool.shutdown()
        println("엔진 소란 ${seeds.count()}회 · 사건 ${events.get()} · 실행 ${executed.get()} · 거절 ${refused.get()} · 확인 못 함 ${unknown.get()} · 직접 고르기 ${manuals.get()} · 떨어져서 조종 ${wishes.get()} · 연속 동작의 단계 ${chained.get()} 끝까지 ${whole.get()} 같은 앱의 다른 창에서 멈춤 ${strays.get()} 앱이 낸 창으로 이어 감 ${adopted.get()} · 프로젝트가 없어서 거절 ${blank.get()} · 가져오기 ${brought.get()}")
        println(reasons.entries.sortedByDescending { it.value.get() }.joinToString(" · ") { "${it.key} ${it.value}" })
        assertTrue(failures.isEmpty(), "실패 ${failures.size}건\n" + failures.sortedBy { it.substringAfter(": ").take(14) }.joinToString("\n"))
    }

    /** 태블릿이 들은 앞의 창과 들은 때, 들은 차례. 대화상자는 그것이 딸린 창으로 친다. */
    private class View(val n: Int, val at: Long, val epoch: Long, val window: SimPc.Window?)
    /** 컴퓨터 한 대의 앞의 창을 태블릿이 들은 대로 적는다. 창마다 이름이 달라 이름으로 알아본다. 엔진이 쓰는 창의 번호는 보지 않는다. */
    private class Sight {
        val views = ArrayList<View>(); val last get() = views.lastOrNull(); var lock: String? = null
        /** 앞의 앱이 이어졌는데 열린 프로젝트가 없다고 들었다. */
        var bare = false
        /** 창 → 처음 들은 차례 */
        val met = HashMap<SimPc.Window, Int>()
        fun see(at: Long, epoch: Long, window: SimPc.Window?) {
            if (last?.let { it.epoch == epoch && it.window === window } == true) return
            if (window != null) { val _ = met.putIfAbsent(window, views.size) }
            views += View(views.size, at, epoch, window)
        }
    }

    /** front와 seen은 누른 순간 태블릿이 알고 있던 앞의 앱과 창이다. 기본 덱에는 앱의 이름이 없으므로 이것과 견준다. */
    private class Pressed(val at: Long, val ref: Int?, val deck: DeckView, val cell: Int, val gesture: String, val host: String?, val front: String?, val seen: View?, val bare: Boolean = false) { val slot get() = deck.slots[cell - 1] }
    /** 보낸 명령 하나와 그때 앞에 있던 창. 연속 동작이면 몇 번째 단계인지도 안다. */
    private class Sent(val by: Pressed, val at: Long, val of: Chain? = null, val step: Int = 0, val seen: View? = by.seen, val bare: Boolean = by.bare)

    /** 누른 연속 동작 하나. 누른 순간 화면에 보이던 단계만 보고 따라간다. 엔진의 셈은 쓰지 않는다. */
    /** link는 막 켠 리졸브의 창이 나온 뒤 연동을 기다리는 시간 */
    private class Chain(val by: Pressed, private val link: Long) {
        val steps = by.slot.steps!!.map { it.id }
        /** 마지막으로 보낸 단계와 그 명령의 이름, 컴퓨터의 답과 그때. 답이 null이면 아직 받지 않았다. */
        var last = -1; var key = ""; var answer: String? = "done"; var at = by.at
        val ran = java.util.TreeSet<Int>(); var keys = false
        /** 어느 앱이 올지 모르는 단계 → 그 뒤로 처음 보낸 앱 */
        val places = HashMap<Int, String>()
        /** 쓰던 창들과, 그것을 정한 때의 차례. 그 뒤로 처음 들은 창은 앱이 띄운 것이다. */
        val own = hashSetOf(by.seen?.window); private var chosen = by.seen?.n ?: 0
        /** 앞의 창으로 보내 답을 받은 마지막 단계와, 그런 단계마다 앱이 답해 창을 바꿀 수 있는 동안 */
        private var placed = -1; private val replies = ArrayList<LongRange>()
        /** 단계마다 보낸 때, 그때까지 들은 창의 수, 그때 앞에 있던 창. 그리고 답을 받은 때 */
        private val sends = HashMap<Int, Triple<Long, Int, View?>>(); private val heard = HashMap<Int, Long>()

        fun send(n: Int, now: Long, s: Sight) { sends[n] = Triple(now, s.views.size, s.last) }
        fun hear(state: String, now: Long) {
            answer = state; at = now; if (state != "sent" && state != "done") return
            heard[last] = now; val (from, _, seen) = sends.getValue(last)
            if (front(last)) { placed = last; replies += from..now + 700; own += seen?.window }
        }
        /** 앞의 창으로 가는 단계인가 */
        private fun front(n: Int) = steps[n].substringBefore(':').substringBefore('=').let { a -> a != "open" && a != "wait" && (Packs.action(a)?.scope ?: if (a.startsWith("host.")) "host" else "app") != "host" }
        /** n번째 단계 앞에서, 앞의 창으로 보낸 마지막 단계보다 뒤에 창을 바꾼 단계 */
        fun turn(n: Int) = (n - 1 downTo maxOf(placed, 0)).firstOrNull { moves(it) != null }
        /** 어느 창이 올지 정해져 있거나, 반드시 다른 창이 와야 하는 단계인가. 아니면 사용자가 창을 고른다. */
        fun sure(n: Int) = moves(n)!!.isNotEmpty() || steps[n] in SURE
        fun choose(v: View) { own.clear(); own += v.window; chosen = v.n }
        /** 창을 바꾼 단계 뒤에 틀림없이 자리를 잡은 창. 막 켠 앱은 늦게 자리를 잡으므로 넉넉히 머문 것만 친다. 아직 모르면 null */
        fun settled(turn: Int, s: Sight, now: Long): View? {
            val at = heard[turn] ?: return null; val ref = moves(turn)!!; val from = sends.getValue(turn).second
            val calm = if (ref.endsWith(":resolve")) maxOf(link, 1500) else if (ref.isNotEmpty() || steps.take(turn).any { it.startsWith("open:") }) 1500 else 300
            return s.views.drop(if (ref.isEmpty()) from else maxOf(0, from - 1)).firstOrNull { v -> (ref.isEmpty() || v.window?.ref == ref) && (s.views.getOrNull(v.n + 1)?.at ?: now) > maxOf(v.at + calm, at + if (ref.isEmpty()) 0 else 1500) }
        }
        /** 창을 정한 뒤에 처음 들은 창 */
        fun fresh(s: Sight, v: View) = s.met[v.window]?.let { it > chosen } == true
        /** 그런 창이거나 우리 키에 답해 나온 창 */
        fun brought(s: Sight, v: View) = fresh(s, v) || s.views.any { it.window === v.window && replies.any { r -> it.at in r } }
        /** 바로 앞의 키에 답해 나온 창 */
        fun replied(v: View) = replies.lastOrNull()?.let { v.at in it } == true

        /** 지금 이 명령을 보내도 되면 그것이 몇 번째 단계인지, 아니면 null */
        fun next(action: String, args: Args?, now: Long): Int? {
            fun take(n: Int) = n.also { last = n; answer = null }
            if (last >= 0 && answer == "cancelled" && same(steps[last], action, args)) return take(last)
            if (answer != "sent" && answer != "done") return null
            var n = last + 1; var rest = 0L
            while (n < steps.size && !same(steps[n], action, args)) { val s = steps[n]; if (s.startsWith("wait:")) rest += s.drop(5).toLong() else if (!sound(s)) return null; n++ }
            return if (n < steps.size && now - at >= rest) take(n) else null
        }
        /** 이미 그렇게 되어 있으면 보내지 않고 넘어가는 단계 */
        fun sound(id: String) = listOf("host.mic", "host.mute", "host.volume", "host.output").any(id::startsWith)
        fun same(id: String, action: String, args: Args?) = when {
            id.startsWith("open:") -> action == "host.open" && args?.ref == id.drop(5)
            id.startsWith("host.volume:") -> action == "host.volume" && args?.value == id.substringAfter(':').toInt()
            id.startsWith("host.output:") -> action == "host.output" && args?.ref != null
            ':' in id -> action == id.substringBefore(':') && args?.ref == id.substringAfter(':') && args.on == true
            '=' in id -> action == id.substringBefore('=') && args?.on == id.endsWith("=on")
            else -> action == id && args == null
        }
        /** 앞의 창을 바꾸는 단계가 데려올 앱. 어느 앱일지 모르면 빈 글자, 창을 바꾸지 않으면 null */
        fun moves(n: Int): String? = moves(steps[n])?.ifEmpty { if (steps[n] == "common.folder") if (by.host == "host-desk") "windows:explorer" else "macos:finder" else "" }
    }

    private inner class Mayhem(private val seed: Int, dir: File, private val series: Boolean, creeping: Boolean) {
        val w = World(seed, dir).also { it.creeping = creeping }
        val r = Random(seed * 7919)
        val trail = ArrayDeque<String>()
        val pressed = HashMap<Int, Pressed>()                         // 누름 번호 → 누른 순간의 화면
        val sent = HashMap<String, Sent>()                            // "컴퓨터/세션 안의 번호" → 보낸 것
        val gone = HashMap<String, Sent>()                            // 앱을 끄기 전에 보낸 것. 수명이 남아 있으면 아직 실행될 수 있다.
        val done = HashSet<Pressed>()
        var pressing: Pressed? = null
        val chains = HashMap<Pressed, Chain>()
        var chain: Chain? = null
        /** 키가 아닌 단추가 곧바로 보내는 중이다. */
        var direct = false
        fun button(t: String, vararg fields: Pair<String, Any?>) { direct = true; w.ui(t, *fields); direct = false }
        val old = ArrayDeque<DeckView>()
        val shortcuts = HashMap<String, String>()
        val sights = HashMap<World.Pc, Sight>()
        fun sight(p: World.Pc) = sights.getOrPut(p) { Sight() }
        fun note(text: String) { trail.addLast("${w.now} $text"); if (trail.size > 24) trail.removeFirst() }
        fun fail(why: String): Nothing = error("$why\n      ${trail.joinToString("\n      ")}")

        fun run() {
            w.taken = ::took
            w.heard = { pc, text -> if ("\"no_project\"" in text) { if (!bare(pc)) fail("프로젝트가 열려 있는데 컴퓨터가 없다고 했다"); emptied[pc] = w.now } }
            w.ready()
            for (p in w.pcs) { p.change { installed = installed.map { if (it.pack == "resolve") Seen(it.ref, it.name, it.pack, false, link = if (awaited) "wait" else "off") else it } }; w.ui("app.add", "hostId" to p.sim.id, "ref" to "${p.sim.os}:resolve") }
            // 씨앗 셋에 둘은 OBS도 쓴다.
            if (seed % 3 != 0) { for (p in w.pcs) { p.change { obs(*SCENES.take(r.nextInt(1, 5)).toTypedArray()) }; w.run(100); w.ui("app.add", "hostId" to p.sim.id, "ref" to p.sim.installed.last().ref) }; w.run(300) }
            if (series || seed % 4 != 0) { w.ui("edit.begin"); repeat(if (series) 8 else 3) { chainUp() }; w.ui("edit.commit"); w.run(100) }
            w.said = { pc, text -> if ("\"t\":\"action\"" in text) said(pc, wire.decodeFromString(ToHost.serializer(), text) as ToHost.Action) }
            w.screen.told = { ref, end ->
                chain?.takeIf { it.by.ref == ref && end.reason?.code == "run_window" }?.let(::strayed)
                if (end.reason?.code == "no_project") { val pc = (chains[pressed[ref]]?.by?.host ?: w.screen.deck.hostId)?.let(w::pc); if (pc != null && !sight(pc).bare && w.now - (emptied[pc] ?: 0) > 4000) fail("프로젝트가 열려 있는데 없다고 했다"); val _ = blank.incrementAndGet() }
            }
            w.screen.changed = { parts -> invariants(); if ("deck" in parts) { old.addLast(w.screen.deck); if (old.size > 4) old.removeFirst() } }
            for (p in w.pcs) p.sim.spied = { e -> watch(p, e) }
            val before = w.pcs.associateWith { it.sim.executed.size }
            var checked = HashMap(before)
            repeat(170) {
                if (series) serial() else act(); w.run(r.nextLong(0, listOf(5L, 40L, 400L, 2500L).random(r)))
                for (p in w.pcs) { val list = p.sim.executed; for (i in checked.getValue(p) until list.size) audit(p, list[i]); checked[p] = list.size }
            }
            settle()
            for (p in w.pcs) { val list = p.sim.executed; for (i in checked.getValue(p) until list.size) audit(p, list[i]) }
            for ((ref, p) in pressed) {
                val result = w.screen.results[ref] ?: fail("누름 $ref 의 결과가 없다")
                reasons.getOrPut("${result.result} ${result.reason?.code ?: "-"}") { AtomicLong() }.incrementAndGet()
                chains[p]?.let { c -> ended(c, result); continue }
                when (result.result) {
                    "cancelled" -> { refused.incrementAndGet(); if (p in done) fail("취소했다고 했는데 실행됐다: ${p.deck.slots[p.cell - 1].actionId} ${result.reason}") }
                    "sent", "done" -> { executed.incrementAndGet(); if (p !in done) fail("보냈다고 했는데 실행되지 않았다: ${p.deck.slots[p.cell - 1].actionId}") }
                    "failed", "unknown" -> unknown.incrementAndGet()
                    else -> fail("모르는 결과 ${result.result}")
                }
            }
            events.addAndGet(w.events)
        }

        /** 컴퓨터의 말이 태블릿에 닿았다. */
        private fun took(pc: World.Pc, text: String) {
            if ("\"t\":\"result\"" in text) (wire.decodeFromString(FromHost.serializer(), text) as FromHost.ActionResult).let { m -> chain?.takeIf { it.key == "${pc.sim.id}/${m.id}" }?.hear(m.state, w.now) }
            if ("\"t\":\"context\"" !in text) return
            val m = wire.decodeFromString(FromHost.serializer(), text) as FromHost.Context; val s = sight(pc); m.input?.let { s.lock = it.lock }
            m.focus?.let { f -> s.bare = f.app?.pack == "resolve" && f.link == "on" && f.mode == null; s.see(w.now, f.epoch, f.app?.let { a -> pc.sim.windows.last { it.name == a.name }.root }) }
        }
        /** 앞의 창으로 가는 단계를 지금 앞에 있는 창에 보내도 되는가. 태블릿이 들은 것만 보고 가린다. */
        private fun place(c: Chain, n: Int, s: Sight) {
            val here = s.last ?: fail("앞에 무엇이 있는지 모르면서 보냈다"); val turn = c.turn(n)
            if (turn != null && !c.sure(turn)) { if (w.now - here.at < 300) fail("창이 바뀐 지 ${w.now - here.at}ms 만에 보냈다: ${c.steps}"); return c.choose(here) }
            if (turn != null) c.choose(c.settled(turn, s, w.now) ?: here)
            if (here.window in c.own) return
            if (!c.brought(s, here)) fail("쓰던 창이 아닌 ${here.window?.name}에 ${n + 1}번째 단계를 보냈다: ${c.steps} 쓰던 창 ${c.own.map { it?.name }}")
            val _ = adopted.incrementAndGet()
        }
        /** 다른 창이 나와서 멈췄다고 했다. 정말 그런가 */
        private fun strayed(c: Chain) {
            val s = sight(w.pc(c.by.host!!)); val here = s.last!!; val turn = c.turn(c.last + 1); fun wrong(why: String): Nothing = fail("$why 멈췄다: ${here.window?.name} ${c.steps} ${c.last + 1}번째 뒤, 쓰던 창 ${c.own.map { it?.name }}")
            if (w.now - here.at < 300) wrong("창이 바뀐 지 ${w.now - here.at}ms 만에")
            if (turn != null) { if (!c.sure(turn)) wrong("사용자가 창을 고르는 사이에"); c.choose(c.settled(turn, s, w.now) ?: return) }
            if (here.window in c.own) wrong("쓰던 창이 앞에 있는데")
            if (here.window == null || c.own.none { it?.ref == here.window.ref }) return
            if (c.fresh(s, here) || c.replied(here)) wrong("앱이 낸 창인데"); if (s.lock == "dialog_open") wrong("대화상자가 떠 있는데")
            val _ = strays.incrementAndGet()
        }
        private var made = 0
        /** 창을 앞에 낸다. 앱마다 창이 여럿이고 대화상자도 있다. 창마다 이름이 다르다. mine이면 앞에 있는 앱의 창이다. */
        private fun SimPc.turn(mine: Boolean = r.nextBoolean()) {
            val s = installed.firstOrNull { mine && it.ref == front?.ref } ?: installed.random(r); val there = windows.filter { it.ref == s.ref && it.root === it }; val like = there.firstOrNull(); val now = front?.takeIf { it.ref == s.ref }
            fun name() = "${s.name} ${++made}"
            val to = when (r.nextInt(8)) { 0 -> null; 1, 2 -> now?.let { SimPc.Window(s.ref, name(), s.pack, it.link, it.mode, owner = it) }; 3, 4, 5 -> there.randomOrNull(r); else -> like } ?: SimPc.Window(s.ref, name(), s.pack, like?.link ?: "none", like?.mode)
            note("창 $os ${to.name}${if (to.root === to) "" else " ← ${to.root.name}"}"); val _ = open(to)
        }

        /** 태블릿이 명령을 보냈다. 누름이 시킨 것인지, 하던 연속 동작의 다음 단계인지 가린다. */
        private fun said(pc: World.Pc, a: ToHost.Action) {
            val key = "${pc.sim.id}/${a.id}"; val p = pressing
            if (p != null && p !in chains && listOfNotNull(p.slot.actionId, p.slot.hold?.action, p.slot.double?.action).any { it.substringBefore(':') == a.action || it == "open:${a.args?.ref}" && a.action == "host.open" }) { sent[key] = Sent(p, w.now); return }
            if (direct && a.action.startsWith("host.")) return
            val c = (if (p in chains) chains[p] else chain)?.takeIf { it.by.ref !in w.screen.results }
            // 음량을 끌고 난 뒤의 값은 앞의 답을 받은 뒤에 나간다.
            val n = c?.next(a.action, a.args, w.now) ?: if (a.action == "host.volume") return else fail("시키지 않은 것을 보냈다: ${a.action} ${a.args} 하던 것 ${c?.steps} ${c?.last} ${c?.answer}")
            val s = sight(pc); if ((Packs.action(a.action)?.scope ?: if (a.action.startsWith("host.")) "host" else "app") != "host") place(c, n, s)
            note("단계 ${n + 1} ${a.action}"); c.key = key; c.send(n, w.now, s); sent[key] = Sent(c.by, w.now, c, n, s.last, s.bare)
        }
        private fun ended(c: Chain, r: Screen.Result) = when (r.result) {
            "cancelled" -> { refused.incrementAndGet(); if (r.reason?.code != "run_stopped" && c.ran.isNotEmpty()) fail("하지 않았다고 했는데 ${c.ran}번째가 실행됐다: ${c.steps} ${r.reason}") else Unit }
            "sent", "done" -> {
                whole.incrementAndGet(); val _ = executed.incrementAndGet()
                c.steps.forEachIndexed { i, id -> if (i !in c.ran && !id.startsWith("wait:") && !c.sound(id)) fail("다 했다고 했는데 ${i + 1}번째가 실행되지 않았다: ${c.steps} ${c.ran}") }
                if (c.keys && r.result == "done") fail("키로 보낸 것은 보냈다고만 해야 한다: ${c.steps}") else Unit
            }
            "failed", "unknown" -> { val _ = unknown.incrementAndGet() }
            else -> fail("모르는 결과 ${r.result}")
        }
        /** 연속 동작의 한 단계가 실행됐다. */
        private fun follow(pc: World.Pc, e: SimPc.Executed, s: Sent) {
            val c = s.of!!; val n = s.step; val id = c.steps[n]
            if (!c.ran.add(n)) fail("${n + 1}번째 단계가 두 번 실행됐다: $id"); if (c.ran.last() != n) fail("차례가 뒤집혔다: ${c.steps} ${c.ran}")
            if (e.at - s.at > 1000) fail("${e.at - s.at}ms 뒤에 실행됐다: $id"); if (pc.sim.id != c.by.host) fail("화면에는 ${c.by.host}였는데 ${pc.sim.id}에서 실행됐다")
            if (!c.same(id, e.action, e.args)) fail("화면에는 $id 였는데 ${e.action} ${e.args}가 실행됐다")
            if (e.via == "keys") c.keys = true
            val _ = chained.incrementAndGet(); val scope = Packs.action(e.action)?.scope ?: if (e.action.startsWith("host.")) "host" else "app"
            if (scope == "host") return
            if (e.window !== s.seen?.window) fail("${s.seen?.window?.name}에 보낸 ${n + 1}번째 단계가 ${e.window?.name}에서 실행됐다")
            val turn = (n - 1 downTo 0).firstOrNull { c.moves(it) != null }
            val app = if (turn == null) c.by.front else c.moves(turn)!!.ifEmpty { c.places.getOrPut(turn) { "${e.app}" } }
            if (app != e.app) fail("${app}에 가야 할 ${n + 1}번째 단계 ${id}를 ${e.app}에 보냈다: ${c.steps}")
            if (scope == "app" && id.substringBefore('.') in Packs.all && pc.sim.installed.none { it.ref == e.app && it.pack == id.substringBefore('.') }) fail("${e.app}에 ${id}를 보냈다")
            if (s.bare && e.action.startsWith("resolve.")) fail("열린 프로젝트가 없는데 ${n + 1}번째 단계 ${id}를 보냈다")
            Packs.action(e.action)?.modes?.let { m -> if (e.mode != null && mode(e) !in m) fail("${e.mode}에서 ${id}가 실행됐다") }
        }
        /** 실행한 순간의 상태가 그 앱의 어느 모드인가 */
        private fun mode(e: SimPc.Executed) = Layout(Packs.layout(e.action.substringBefore('.')), emptyMap()).linked(e.mode)?.id

        fun invariants() {
            val route = w.screen.route; val deck = w.screen.deck; val editing = w.screen.edit.active; val run = w.screen.run
            // 하고 있는 연속 동작의 키는 멈추는 단추다. 응답이 늦는 동안에도 멈출 수 있어야 한다.
            if (route.target == null && !editing && (deck.hostId != null || deck.slots.any { it.state == "ready" && !(run?.state == "running" && run.cell == it.cell) })) fail("대상이 없는데 배열이 열려 있다: ${route.phase} ${deck.hostId} ${deck.slots.filter { it.state == "ready" }.map { "${it.cell} ${it.actionId}" }} 하던 것 ${run?.cell} ${run?.state} ${run?.reason?.code}")
            if (run != null && run.state == "running" && (run.step !in run.steps.indices || run.reason?.code in setOf("update_tablet", "unknown"))) fail("하고 있는 것이 이상하다: ${run.step} ${run.reason}")
            if (run?.cell != null && deck.slots[run.cell!! - 1].actionId != Steps.RUN) fail("하고 있는 키가 그 자리에 없다: ${run.cell} ${deck.slots[run.cell!! - 1].actionId}")
            if (route.target != null && !editing && !deck.pending && deck.hostId != null && deck.hostId != route.target) fail("배열의 컴퓨터가 대상과 다르다")
            if (w.screen.audio.hostId != route.target) fail("소리의 컴퓨터가 대상과 다르다: ${w.screen.audio.hostId} ${route.target}")
            if (route.target != null && route.phase != Phase.CONTROLLING) fail("${route.phase}인데 대상이 있다")
            deck.slots.firstOrNull { it.reason?.code in setOf("update_host", "update_tablet", "unknown") }?.let { fail("엉뚱한 이유: ${it.actionId} ${it.reason?.code} 앱 ${deck.app?.ref} 고정 ${deck.pinned}") }
            if (deck.slots.size != 12 || deck.slots.map { it.token }.toSet().size != 12) fail("칸이 이상하다")
        }
        /** 컴퓨터가 열린 프로젝트가 없다며 거절한 때 */
        private val emptied = HashMap<World.Pc, Long>()
        /** 지금 앞에 있는 것이 열린 프로젝트가 없는 리졸브인가. 태블릿이 아는 것이 아니라 컴퓨터의 진짜 상태다. */
        private fun bare(pc: World.Pc) = pc.sim.front?.let { it.pack == "resolve" && it.link == "on" && it.mode == null } == true

        fun audit(pc: World.Pc, e: SimPc.Executed) {
            note("실행 ${pc.sim.os} ${e.action} ${e.chord} 앱 ${e.app} 모드 ${e.mode}")
            val far = Packs.owner(e.action) != null
            if (e.via == "link" && e.text && !far) fail("글자 입력 중에 앱 안에서 ${e.action}이 실행됐다")
            if ((e.via == "link" || e.via == "keys") && e.lock != null && !far) fail("${e.lock}인데 ${e.action}이 실행됐다")
            if (e.via == "keys") {
                val chord = Chord.parse(e.chord!!, Os.of(pc.sim.os))!!
                if (e.text && chord.typing) fail("글자 입력 중에 ${e.chord}가 들어갔다")
                if (chord.blocked) fail("막아야 할 조합 ${e.chord}")
            }
            if (e.action == "host.volume") return
            val key = "${pc.sim.id}/${e.id}"
            gone[key]?.let { s -> if (e.at - s.at <= 1000 && s !== sent[key] && (sent[key] == null || shows(s, e) && !shows(sent.getValue(key), e))) { gone -= key; return } }
            sent[key]?.takeIf { it.of != null }?.let { return follow(pc, e, it) }
            val p = sent[key]?.by ?: if (e.action.startsWith("host.") || e.action == "common.capture") return else fail("누르지 않았는데 실행됐다: ${e.action}")
            if (!done.add(p)) fail("한 번 눌렀는데 두 번 실행됐다: ${e.action}")
            if (e.at - p.at > 1000) fail("${e.at - p.at}ms 뒤에 실행됐다")
            if (p.host != pc.sim.id) fail("화면에는 ${p.host}였는데 ${pc.sim.id}에서 실행됐다")
            val slot = p.deck.slots[p.cell - 1]
            if (p.gesture == "tap" || p.gesture == "repeat" || slot.gesture == "hold") {
                if (far) wish(p, slot, e)
                else if (slot.actionId?.removePrefix("open:") != e.action && !(e.action == "host.open" && slot.actionId == "open:${e.value}")) fail("화면에는 ${slot.actionId}였는데 ${e.action}이 실행됐다")
                if (e.via == "keys" && Chord.parse(e.chord!!, Os.of(pc.sim.os))!!.legend != slot.legend.keys) fail("화면에는 ${slot.legend.keys}였는데 ${e.chord}를 보냈다")
            }
            val scope = Packs.action(e.action)?.scope ?: if (e.action.startsWith("host.")) "host" else "app"
            if (p.bare && e.action.startsWith("resolve.")) fail("열린 프로젝트가 없는데 ${e.action}을 보냈다")
            if (scope != "host") {
                val shown = p.deck.app?.ref.let { if (it == Engine.COMMON) p.front else it }
                if (shown != e.app) fail("화면에는 ${p.deck.app?.ref}, 앞에는 ${p.front}였는데 ${e.app}에 보냈다")
                if (e.window !== p.seen?.window) fail("${p.seen?.window?.name}가 앞에 있을 때 눌렀는데 ${e.window?.name}에 보냈다")
                if (p.deck.app?.link == "linked" && scope == "app" && Packs.action(e.action)?.modes != null && mode(e) != p.deck.modeId) fail("화면에는 ${p.deck.modeId}였는데 ${e.mode}에서 실행됐다")
            }
        }

        private fun shows(s: Sent, e: SimPc.Executed) = s.of?.let { it.same(it.steps[s.step], e.action, e.args) } ?: s.by.slot.let { it.actionId?.substringBefore(':') == e.action || it.actionId == "open:${e.value}" }

        /** 화면에 보이던 모습과 컴퓨터에 부탁한 상태가 맞는가 */
        private fun wish(p: Pressed, slot: Slot, e: SimPc.Executed) {
            val list = Packs.action(e.action)!!.list; val on = e.args?.on
            if (slot.actionId != (if (list) "${e.action}:${e.args?.ref}" else e.action)) fail("화면에는 ${slot.actionId}였는데 ${e.action} ${e.args?.ref}가 실행됐다")
            val want = if (list) slot.lit == "next" || p.deck.slots.none { it.lit == "next" } && on == true || on == false && slot.lit != "next" else if (Packs.action(e.action)!!.lit != null) on == (slot.lit != "on") else on == null
            if (!want) fail("${slot.actionId}가 ${slot.lit}로 보였는데 $on 하라고 했다")
            wishes.incrementAndGet()
        }
        /** OBS의 모습이 달라진다. 사용자가 OBS에서 직접 바꾸거나 OBS를 껐다 켠다. */
        private fun obs(p: World.Pc) {
            if (p.sim.installed.none { it.pack == "obs" }) return
            p.change {
                val kinds = live.items.keys.toList()
                when (r.nextInt(9)) {
                    0 -> live = live.copy(link = "lost", code = listOf("app_closed", "link_closed", "observing").random(r), items = emptyMap(), now = null, next = null)
                    1 -> if (r.nextInt(3) == 0) live = live.copy(link = "none", code = "link_off", items = emptyMap(), list = emptyList(), now = null, next = null)
                    2, 3 -> obs(*SCENES.shuffled(r).take(r.nextInt(0, 8)).toTypedArray())
                    4, 5 -> kinds.randomOrNull(r)?.let { k -> live = live.copy(items = live.items + (k to live.items.getValue(k).let { FromHost.Live.Item(it.on?.not(), if (r.nextInt(3) == 0) "working" else null) })) }
                    6 -> if (live.link == "on") live = live.copy(now = live.list.randomOrNull(r)?.ref)
                    7 -> if (live.link == "on") live = live.copy(next = if (r.nextBoolean()) null else live.list.randomOrNull(r)?.ref)
                    8 -> live = live.copy(list = live.list.map { it.copy(name = it.name + r.nextInt(9)) })
                }
                note("OBS $os ${live.link} 장면 ${live.list.size} ${live.now} ${live.next}")
            }
        }

        private fun watch(p: World.Pc, e: SimPc.Executed) {
            if (e.action.startsWith("resolve.") && bare(p)) fail("열린 프로젝트가 없는 리졸브에 ${e.action}이 들어갔다")
            // 키를 받은 앱이 다른 창을 내놓기도 한다.
            if (e.via == "keys" && r.nextInt(10) == 0) w.at(r.nextLong(5, 900)) { p.change { if (front?.ref == e.app) turn(mine = true) } }
            val holding = p.host!!.lease("tablet-0001")?.holding
            if (holding != "single") fail("선택한 연결이 아닌 자격으로 실행됐다: $holding")
            if (w.pcs.any { it !== p && it.host?.lease("tablet-0001")?.acceptsAt(w.now) == true }) fail("두 대에 동시에 자격이 있다")
        }
        val pc get() = w.pcs.random(r)
        private val computers = Engine::class.java.getDeclaredField("hosts").apply { isAccessible = true }
        private fun front(id: String?): String? = (computers.get(w.engine) as Map<*, *>)[id]?.let { h -> (h.javaClass.getDeclaredField("state").apply { isAccessible = true }.get(h) as HostState).focus?.app?.ref }
        fun other(p: World.Pc) = w.pcs.first { it !== p }

        /** 사용자가 끌어 맞춘 음량. 연속 동작의 음량은 열씩이므로 그 사이의 값만 써서 누가 보낸 것인지 가린다. */
        private fun drag() = r.nextInt(100).let { if (it % 10 == 0) it + 1 else it }
        fun tap() {
            // 가끔은 이미 바뀐 화면을 보고 누른다.
            val deck = if (r.nextInt(12) == 0) old.randomOrNull(r) ?: w.screen.deck else w.screen.deck
            val cell = deck.slots.filter { it.actionId == Steps.RUN }.takeIf { r.nextInt(4) == 0 }?.randomOrNull(r)?.cell ?: (r.nextInt(12) + 1)
            val slot = deck.slots[cell - 1]
            val gesture = if (slot.actionId == Steps.RUN) slot.gesture else when (r.nextInt(10)) { 0 -> "hold"; 1 -> "double"; 2 -> "repeat"; else -> if (slot.gesture == "hold") "hold" else "tap" }
            val ref = 10_000 + pressed.size
            val p = Pressed(w.now, ref, deck, cell, gesture, deck.hostId, front(deck.hostId), deck.hostId?.let { sight(w.pc(it)).last }, deck.hostId?.let { sight(w.pc(it)).bare } == true)
            pressed[ref] = p; pressing = p; val c = if (slot.actionId == Steps.RUN) Chain(p, if (awaited) Run.LINK else 0).also { chains[p] = it } else null
            note("누름 $cell ${slot.actionId} ${c?.steps ?: ""} $gesture [${slot.state}] ${deck.hostId} ${deck.app?.ref} ${deck.modeId}")
            w.ui("press", "ref" to ref, "cell" to cell, "token" to slot.token, "gesture" to gesture)
            pressing = null; if (c != null && ref !in w.screen.results) chain = c
        }

        /** 씨앗의 절반은 평소 쓰는 정도로만 흔든다. 늘 난장판이면 대부분 잠겨 있어 실행을 충분히 대조하지 못한다. */
        val calm = seed % 2 == 0
        /** 절반은 리졸브의 연동이 켜져 있다. 창이 나온 뒤 저절로 이어지거나, 끝내 이어지지 않는다. */
        val awaited = seed / 2 % 2 == 0
        fun serial() {
            when (r.nextInt(100)) {
                in 0..39 -> { if (w.screen.deck.slots.none { it.actionId == Steps.RUN } && !w.screen.edit.active) { w.ui("edit.begin"); repeat(6) { chainUp() }; w.ui("edit.commit"); w.run(50) }
                    // 하는 사이에 같은 앱의 다른 창이 나오기도 한다.
                    if (r.nextBoolean()) repeat(r.nextInt(1, 3)) { w.at(r.nextLong(0, 2500)) { w.target?.change { turn(mine = r.nextInt(5) != 0) } } }
                    tap(); w.run(r.nextLong(0, 6000)) }
                in 40..47 -> tap()
                in 48..53 -> pc.let { p -> p.change { turn() } }
                in 54..56 -> pc.let { p -> p.change { text = r.nextInt(2) == 0; held = if (r.nextInt(4) == 0) listOf("Shift") else emptyList(); note("입력 $os $text $held") }; w.at(r.nextLong(100, 7000)) { p.change { text = false; held = emptyList() } } }
                57 -> pc.let { p -> p.change { front?.let { f -> states(f).takeIf { f.link == "on" || f.pack == "resolve" }?.let { f.link = "on"; f.mode = it.random(r); note("모드 $os ${f.mode}") } } } }
                58 -> pc.let { p -> note("입력 거부 ${p.sim.os}"); p.sim.refuse = true }
                59 -> pc.let { p -> note("창이 뜨지 않는다 ${p.sim.os}"); p.sim.stuck = true; w.at(r.nextLong(100, 20_000)) { p.change { stuck = false } } }
                60 -> { val ms = r.nextLong(50, 2500); note("네트워크 정체 $ms"); w.stalledUntil = w.now + ms }
                61 -> pc.let { p -> val ms = r.nextLong(50, 3000); note("프로그램 멈춤 ${p.sim.os} $ms"); p.freeze(ms) }
                62 -> { note("전환"); w.switch(other(w.target ?: pc)) }
                63 -> { note("끊김"); pc.links.toList().forEach { it.cut() } }
                64 -> { note("태블릿 앱 재시작"); expectLost(); w.relaunch(); w.screen.changed?.invoke(emptySet()) }
                in 65..67 -> { note("연속 동작 멈춤"); w.ui("run.stop") }
                in 68..70 -> { val a = w.screen.audio; button("mute", "token" to a.token, "on" to r.nextBoolean()); a.mics.randomOrNull(r)?.let { button("mic", "token" to it.token, "live" to r.nextBoolean()) }; button("volume", "token" to a.token, "value" to drag(), "final" to true) }
                in 71..73 -> obs(pc)
                in 74..76 -> edit()
                in 77..79 -> bring()
                in 80..82 -> { note("쪽"); w.ui("page", "page" to r.nextInt(3)) }
                83 -> pin()
                84 -> { note("기본 덱"); w.ui("home", "on" to r.nextBoolean()) }
                85 -> w.screen.notice?.let { note("알림 버튼"); w.ui("notice.action", "id" to it.id) }
                else -> w.run(r.nextLong(0, 3000))
            }
        }
        /** 이어진 앱이 알려 줄 수 있는 상태. 리졸브는 프로젝트를 열기 전에는 아무것도 알려 주지 않는다. */
        private fun states(f: SimPc.Window) = when (f.pack) { "blender" -> listOf("OBJECT", "EDIT_MESH", "SCULPT", "PAINT"); "resolve" -> listOf(null, null, "edit", "color", "deliver", "fairlight"); else -> null }
        fun act() {
            val dice = r.nextInt(100)
            when (if (calm && dice in 56..79 && r.nextInt(5) != 0) r.nextInt(40) else dice) {
                in 0..39 -> tap()
                in 40..47 -> { val to = other(w.target ?: pc); note("전환 ${to.sim.os}"); w.switch(to) }
                in 48..55 -> pc.let { p -> p.change { turn(); if (calm) { text = false; ime = false; held = emptyList(); lock = null } } }
                56 -> pc.let { p -> note("창 없음"); p.change { front = null } }
                in 57..60 -> pc.let { p -> p.change { text = r.nextInt(3) == 0; ime = r.nextInt(4) == 0; held = if (r.nextInt(6) == 0) listOf("Shift") else emptyList(); lock = if (r.nextInt(8) == 0) listOf("dialog_open", "elevated_window", "secure_input").random(r) else null; note("입력 $os 글자 $text 한글 $ime $held $lock") } }
                61 -> pc.let { p -> note("몰래 입력 ${p.sim.os}"); p.sim.text = true }
                in 62..64 -> pc.let { p -> p.change { front?.let { f -> states(f)?.let { f.link = listOf("on", "on", "lost", "none").random(r); f.mode = if (f.link == "on") it.random(r) else null; note("연동 $os ${f.link} ${f.mode}") } } } }
                65 -> pc.let { p -> p.sim.front?.takeIf { it.link == "on" }?.let { it.mode = states(it)!!.random(r); note("몰래 모드 ${p.sim.os} ${it.mode}") } }
                66, 67 -> pc.let { p -> p.change { screenState = if (screenState == "ready") listOf("locked", "asleep").random(r) else "ready"; note("화면 $os $screenState") }; if (calm) w.at(1500) { p.change { screenState = "ready" } } }
                68 -> pc.let { p -> note("멈춤 단추 ${p.sim.os}"); p.run { p.host?.let { it.pause(!it.paused) } }; if (calm) w.at(1500) { p.run { p.host?.pause(false) } } }
                69, 70 -> { note("끊김"); pc.links.toList().forEach { it.cut() } }
                71 -> { note("침묵"); pc.links.toList().forEach { it.vanish() } }
                72, 73 -> { val ms = r.nextLong(50, 2500); note("네트워크 정체 $ms"); w.stalledUntil = w.now + ms }
                74, 75 -> pc.let { p -> val ms = r.nextLong(50, 3000); note("프로그램 멈춤 ${p.sim.os} $ms"); p.freeze(ms) }
                76 -> pc.let { p -> note("프로그램 재시작 ${p.sim.os}"); if (p.host != null) { p.stop(); w.at(r.nextLong(100, 3000)) { if (p.host == null) { sights -= p; p.start() } } } }
                77 -> { val n = r.nextLong(1, 60); note("지연 $n"); w.delay = n..n + r.nextLong(1, 40) }
                78 -> { note("태블릿 화면 끔"); w.engine.visible(false); w.at(r.nextLong(50, 2000)) { w.engine.visible(true) } }
                79 -> { note("네트워크 변경"); w.engine.network(false); w.at(r.nextLong(10, 800)) { w.engine.network(true) } }
                80 -> { note("연속 동작 멈춤"); w.ui("run.stop") }
                81, 82 -> { note("쪽"); w.ui("page", "page" to r.nextInt(3)) }
                83 -> { w.screen.deck.modes.randomOrNull(r)?.let { note("모드 탭 ${it.id}"); w.ui("mode", "id" to it.id) } }
                84 -> if (r.nextInt(3) != 0) obs(pc) else pin()
                85 -> pin()
                86 -> if (r.nextBoolean()) { note("고정 앱 열기"); button("pin.return") } else { val on = r.nextInt(3) != 0; note("기본 덱 $on"); w.ui("home", "on" to on) }
                87 -> edit()
                88 -> if (r.nextInt(3) == 0) bring() else edit()
                89, 90 -> { val a = w.screen.audio; note("음량"); repeat(4) { button("volume", "token" to a.token, "value" to drag(), "final" to (it == 3)); w.run(r.nextLong(0, 30)) } }
                91 -> { val a = w.screen.audio; button("mute", "token" to a.token, "on" to r.nextBoolean()); a.mics.randomOrNull(r)?.let { button("mic", "token" to it.token, "live" to r.nextBoolean()) } }
                92, 93 -> { val h = pc.sim; val ref = "${h.os}:${listOf("blender", "chrome", "notes").random(r)}"; val t = listOf("app.add", "app.add", "app.restore", "app.exclude", "app.block").random(r); note("$t $ref"); w.ui(t, "hostId" to h.id, "ref" to ref) }
                94 -> { if (r.nextInt(4) == 0) { val h = pc.sim; note("지우기"); w.ui("app.purge", "hostId" to h.id, "ref" to "${h.os}:chrome") } else w.screen.notice?.let { note("알림 버튼"); w.ui("notice.action", "id" to it.id) } }
                95, 96 -> pick()
                97 -> pc.let { p -> note("입력 거부 ${p.sim.os}"); p.sim.refuse = true }
                98 -> if (r.nextInt(3) == 0) { note("태블릿 앱 재시작"); expectLost(); w.relaunch(); w.screen.changed?.invoke(emptySet()) } else { note("선택 연타"); repeat(3) { w.switch(pc) } }
                99 -> pc.let { p -> p.sim.receiver = !p.sim.receiver; note("수신기 ${p.sim.receiver}"); other(p).sim.receiver = p.sim.receiver; w.pcs.forEach { x -> x.run { x.host?.changed() } } }
            }
        }
        private fun pin() {
            // 앞에 있는 앱을 고정하거나, 앱은 뒤에 두고 배열만 펼치는 키를 누른다.
            val spread = w.screen.deck.slots.firstOrNull { it.hold?.action?.startsWith(Compose.DECK) == true && it.state == "ready" }
            if (spread != null && r.nextInt(3) != 0) { note("덱만 보기"); val ref = 50_000 + pressed.size; pressed[ref] = Pressed(w.now, ref, w.screen.deck, spread.cell, "hold", w.screen.deck.hostId, null, null); w.ui("press", "ref" to ref, "cell" to spread.cell, "token" to spread.token, "gesture" to "hold") }
            else { note("고정"); w.ui("pin", "on" to r.nextBoolean()) }
        }
        /** 태블릿 앱을 끄면 기다리던 결과는 화면과 함께 사라진다. */
        fun expectLost() { pressed.clear(); gone.clear(); gone.putAll(sent); sent.clear(); chain = null }

        /** 연속 동작 하나를 아무렇게나 짜서 놓는다. 이미 놓은 앱을 여는 단계가 있으면 그 앱의 동작도 섞인다. */
        fun chainUp() {
            val ids = w.screen.edit.actions.filter { it.only != "key" }.map { it.id }.filter { !it.startsWith("wait:") || it.drop(5).toInt() <= 2000 }.ifEmpty { return }
            val open = ids.filter { it.startsWith("open:") }; val waits = ids.filter { it.startsWith("wait:") }; val turns = ids.filter { it in OTHER || it == "common.folder" }; val sound = ids.filter { it.startsWith("host.") }
            // 셋에 하나는 앞의 창으로만 가는 키를 이어 놓는다. 창이 바뀌는 데 가장 예민하다.
            val near = ids.filter { Packs.action(it)?.scope.let { s -> s != null && s != "host" } && moves(it) == null }
            val steps = if (series && r.nextInt(3) == 0 && near.isNotEmpty()) List(r.nextInt(2, 7)) { (if (r.nextInt(3) == 0) waits else near).ifEmpty { near }.random(r) }
                else List(r.nextInt(1, 7)) { listOf(open, waits, turns, sound, ids, ids, ids).random(r).ifEmpty { ids }.random(r) }
            w.ui("edit.steps", "cell" to r.nextInt(12) + 1, "steps" to JsonArray(steps.map(::JsonPrimitive)))
        }

        /** 내보낸 것을 모아 두었다가 가져온다. */
        private val files = ArrayList<String>()
        private fun shape(text: String) = json.parseToJsonElement(text).jsonObject.let { o -> o["prefs"] to o.getValue("apps").jsonArray.toSet() }
        fun bring() {
            files += w.engine.export(); if (files.size > 4) files.removeFirst()
            val file = files.random(r); val before = shape(files.last()); note("가져오기"); w.engine.imported(file)
            if (w.screen.incoming == null) fail("내보낸 것을 읽지 못한다: ${w.screen.notice}"); if (shape(w.engine.export()) != before) fail("고르기 전에 달라졌다")
            w.run(r.nextLong(0, 400)); val seen = w.screen.incoming ?: fail("미리보기가 사라졌다"); val was = shape(w.engine.export()); val _ = brought.incrementAndGet()
            if (r.nextInt(4) == 0) { w.ui("import.cancel"); if (w.screen.incoming != null || shape(w.engine.export()) != was) fail("닫았는데 달라졌다"); return }
            val picked = seen.layouts.filter { r.nextInt(3) != 0 }.map { it.id }; val prefs = r.nextBoolean(); w.ui("import.apply", "layouts" to JsonArray(picked.map(::JsonPrimitive)), "prefs" to prefs)
            // 고른 것이 없으면 아무 일도 없다.
            if (picked.isEmpty() && (!prefs || seen.prefs == Incoming.Look())) { if (w.screen.incoming == null || shape(w.engine.export()) != was) fail("고른 것이 없는데 달라졌다"); w.ui("import.cancel"); return }
            if (w.screen.incoming != null) fail("넣은 뒤에도 미리보기가 남았다"); val notice = w.screen.notice
            if (r.nextInt(3) == 0 && notice?.action != null) { w.ui("notice.action", "id" to notice.id); if (shape(w.engine.export()) != was) fail("되돌렸는데 앞의 것과 다르다: ${notice.text.ko}"); return }
            w.engine.imported(file); val left = w.screen.incoming!!; if (left.layouts.any { it.id in picked } || prefs && left.prefs != Incoming.Look()) fail("넣었는데 아직 다르다고 한다: $picked ${left.layouts.map { it.id }} ${left.prefs}"); w.ui("import.cancel")
        }

        fun edit() {
            note("편집")
            w.ui("edit.begin")
            if (!w.screen.edit.active) return
            repeat(r.nextInt(5)) {
                when (r.nextInt(8)) {
                    6, 7 -> chainUp()
                    0 -> w.ui("edit.swap", "a" to r.nextInt(12) + 1, "b" to r.nextInt(12) + 1)
                    1 -> w.ui("edit.assign", "cell" to r.nextInt(12) + 1, "actionId" to w.screen.edit.actions.randomOrNull(r)?.id)
                    2 -> w.ui("edit.style", "cell" to r.nextInt(12) + 1, "label" to "이름 ${r.nextInt(9)}", "icon" to null)
                    3 -> w.ui("edit.gesture", "cell" to r.nextInt(12) + 1, "hold" to listOf("none", "repeat", "common.copy").random(r), "double" to w.screen.edit.actions.randomOrNull(r)?.id)
                    4 -> w.ui(listOf("edit.undo", "edit.redo", "edit.reset").random(r))
                    5 -> { w.ui("edit.record", "cell" to r.nextInt(12) + 1, "label" to "기록"); w.run(r.nextLong(10, 300)); w.pcs.forEach { p -> if (p.sim.asked is Ask.Record) p.run { if (r.nextInt(3) == 0) p.host?.recordDenied() else p.host?.recorded(listOf("Ctrl+J", "Ctrl+Shift+K", "F9").random(r)) } } }
                }
                w.run(r.nextLong(0, 200))
            }
            w.ui(if (r.nextInt(3) == 0) "edit.discard" else "edit.commit")
        }

        fun pick() {
            val p = pc; note("선택 ${p.sim.os}")
            w.switch(p); w.run(r.nextLong(50, 400))
            if (w.target === p) manuals.incrementAndGet()
            repeat(r.nextInt(6)) { w.run(r.nextLong(20, 400)); tap() }
        }

        /** 괴롭힘을 멈춘다. 컴퓨터와 네트워크가 정상이면 사용자가 태블릿을 만지지 않아도 제어로 돌아와야 한다. */
        fun settle() {
            note("정리"); w.ui("run.stop")
            w.stalledUntil = 0; w.delay = 2L..6L
            w.run(3500)                                                  // 멈춤과 재시작 예약이 끝난다.
            w.engine.network(true); w.engine.visible(true)
            for (p in w.pcs) { if (p.host == null) p.start(); if (p.host!!.paused) p.host!!.pause(false); p.sim.receiver = true; p.sim.refuse = false; p.change { screenState = "ready"; text = false; ime = false; held = emptyList(); lock = null } }
            w.wait(9000) { w.screen.route.target != null } ?: fail("스스로 돌아오지 못했다: ${w.screen.route}")
            val at = w.target ?: fail("제어 대상이 없다")
            w.ui("edit.discard"); w.ui("home", "on" to false); w.ui("pin", "on" to false)
            w.wait(9000) { w.screen.route.target == at.sim.id && !w.screen.deck.pending && w.screen.deck.hostId == at.sim.id } ?: fail("돌아오지 못했다: ${w.screen.route} 링크 ${w.screen.hosts.map { it.link }}")
            w.run(600)
            val app = at.sim.front
            if (w.screen.deck.app?.ref != (app?.ref ?: Engine.COMMON)) fail("앞에 있는 앱과 배열이 다르다: ${w.screen.deck.app} ${app?.ref}")
            // 열려 있는 키를 하나 골라 끝까지 간다.
            w.screen.deck.slots.firstOrNull { it.state == "ready" && it.gesture == "tap" && it.actionId.let { id -> id != null && id != Compose.ADD && id != Steps.RUN && !id.startsWith(Compose.OPEN) } }?.let { s ->
                val ref = 90_000; pressed[ref] = Pressed(w.now, ref, w.screen.deck, s.cell, "tap", at.sim.id, front(at.sim.id), sight(at).last).also { pressing = it }
                note("마지막 누름 ${s.actionId}")
                w.ui("press", "ref" to ref, "cell" to s.cell, "token" to s.token, "gesture" to "tap"); pressing = null
                w.run(500)
                val result = w.screen.results[ref]; if (result == null || result.result !in setOf("sent", "done")) fail("정상인데 실행되지 않았다: ${s.actionId} ${result?.result} ${result?.reason}")
            }
            w.run(4000)
        }
    }

    private companion object {
        val SCENES = listOf("대기 화면", "게임", "카메라", "화면 공유", "잠시 쉬는 중", "끝", "인터뷰", "글자만")
        /** 반드시 다른 창이 앞에 와야 하는 공통 동작 */
        val SURE = setOf("common.last", "common.minimize", "common.spaceLeft", "common.spaceRight")
        /** 앞의 창을 바꾸는 단계가 데려올 앱. 이름만으로 알 수 없으면 빈 글자, 창을 바꾸지 않으면 null */
        fun moves(id: String): String? = if (id.startsWith("open:")) id.drop(5) else if (id == "common.folder" || id in OTHER) "" else null
        /** 앞에 어느 창이 올지 모르는 공통 동작 */
        val OTHER = setOf("windows", "last", "desktop", "spaceLeft", "spaceRight", "minimize", "emoji", "capture", "record", "search", "clipboard", "dictate", "lock").mapTo(HashSet()) { "common.$it" }
    }
}
