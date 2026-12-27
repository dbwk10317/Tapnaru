package deck.host

import deck.core.*
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.*
import java.io.File
import java.security.KeyFactory
import java.security.KeyPair
import java.security.KeyPairGenerator
import java.security.Signature
import java.security.spec.ECGenParameterSpec
import java.security.spec.PKCS8EncodedKeySpec
import java.security.spec.X509EncodedKeySpec
import kotlin.random.Random
import kotlin.test.*

/*
 * 기준 구현이 실제로 한 일의 기록. contract/vectors/host.json
 *
 * 입력(시각, 받은 글자, 운영체제의 상태, 사용자의 답)과 그때마다의 출력(보낸 메시지, 실행, 저장, 묻는 창, 창의 상태, 다음에 깨울 시각)을 순서대로 적는다.
 * C#과 Swift 구현은 같은 입력을 되풀이해 같은 출력을 내야 한다. 무작위 값은 r1, r2 … 순서로 정해져 있어 서명까지 그대로 다시 쓸 수 있다.
 */

private fun obj(vararg p: Pair<String, JsonElement?>) = JsonObject(p.mapNotNull { (k, v) -> v?.let { k to it } }.toMap())
private fun str(v: String?) = v?.let(::JsonPrimitive) ?: JsonNull

/** 기록 속의 운영체제. 상태는 JSON 하나이고 set으로만 바뀐다. */
internal class Stage(override val card: HostCard, first: JsonObject) : Machine {
    var at = 0L
    var state = first
    val out = ArrayList<JsonElement>()
    var asking: Ask? = null; private set
    private var count = 0
    private fun part(name: String) = state.getValue(name)
    private fun JsonObject.text(name: String) = get(name)?.jsonPrimitive?.contentOrNull
    private fun JsonObject.flag(name: String) = get(name)?.jsonPrimitive?.booleanOrNull == true

    override fun now() = at
    override fun wall() = 1_750_000_000_000 + at
    override fun lang() = part("lang").jsonPrimitive.content
    override fun network() = part("network").jsonPrimitive.content
    override fun random() = "r${++count}-${"x".repeat(12)}"
    override fun addresses() = part("addresses").jsonArray.map { it.jsonPrimitive.content }
    override fun features() = part("features").jsonArray.map { it.jsonPrimitive.content }
    override fun devices() = wire.decodeFromJsonElement(ListSerializer(UsbNode.serializer()), part("devices"))
    override fun screen() = part("screen").jsonPrimitive.content
    override fun front() = (part("front") as? JsonObject)?.let { f -> Front(f.text("window")!!, f.text("ref")!!, f.text("name")!!, f.text("pack"), f.text("link") ?: "none", f.text("mode"), f.text("root") ?: f.text("window")!!) }
    /** 문자 단축키를 보내기 직전에만 정확히 묻는지 본다. */
    override fun input(exact: Boolean): Input { if (exact) out += obj("exact" to JsonPrimitive(true)); return wire.decodeFromJsonElement(Input.serializer(), part("input")) }
    override fun held() = part("held").jsonArray.map { it.jsonPrimitive.content }
    override fun audio() = part("audio").jsonObject.let { a -> Heard(wire.decodeFromJsonElement(AudioReport.serializer(), a.getValue("report")), a.text("node"), a.getValue("nodes").jsonArray.mapTo(LinkedHashSet()) { it.jsonPrimitive.content }) }
    override fun apps() = part("apps").jsonArray.map { it.jsonObject }.map { a -> Seen(a.text("ref")!!, a.text("name")!!, a.text("pack"), a.flag("running"), a.flag("icon"), a.text("link")) }
    override fun icon(ref: String) = if (apps().any { it.ref == ref && it.icon }) "aWNvbg==" else null
    /** 찍고 있는 장면. picture 걸음이 순서대로 마친다. */
    val shooting = ArrayDeque<(String?) -> Unit>()
    override fun shot(pack: String, ref: String, done: (String?) -> Unit) { out += obj("shot" to obj("pack" to str(pack), "ref" to str(ref))); shooting += done }
    override fun metrics() = (part("metrics") as? JsonObject)?.let { wire.decodeFromJsonElement(Metrics.serializer(), it) }
    /** 앱이 나중에 답하는 실행. done 걸음이 순서대로 마친다. */
    val waiting = ArrayDeque<(Done) -> Unit>()
    override fun execute(how: Verdict.Run, a: ToHost.Action, done: (Done) -> Unit) {
        out += obj("run" to obj("via" to str(how.via), "chord" to how.chord?.let { str(it.text) }, "action" to str(a.action), "args" to a.args?.let { wire.encodeToJsonElement(Args.serializer(), it) }))
        val fault = part("fault").jsonPrimitive.contentOrNull
        if (fault == null && how.via == "link" && part("slow").jsonPrimitive.boolean) waiting += done else done(if (fault != null) Done("failed", fault) else Done(if (how.via == "keys") "sent" else "done"))
    }
    override fun ask(what: Ask?) {
        asking = what
        out += obj("ask" to when (what) {
            null -> JsonNull
            is Ask.Confirm -> obj("kind" to str("confirm"), "tablet" to str(what.tablet), "key" to str(what.key))
            is Ask.Record -> obj("kind" to str("record"), "app" to str(what.app), "label" to str(what.label))
            is Ask.Compare -> obj("kind" to str("compare"), "tablet" to str(what.tablet), "code" to str(what.code))
        })
    }
}

/** 기록 하나를 만들거나 되풀이한다. 한 걸음은 입력 하나와 그 출력이다. */
internal class Stand(head: JsonObject) {
    val stage = Stage(wire.decodeFromJsonElement(HostCard.serializer(), head.getValue("card")), head.getValue("state").jsonObject)
    val saves = ArrayList<HostSaved>()
    val host: Host
    private val screen: HostScreen
    /** 창을 처음 열었을 때의 상태 */
    val whole: JsonObject
    private val logged = HashMap<String, JsonElement>()
    val sessions = HashMap<Int, Host.Session>()
    val heard = HashMap<Int, ArrayList<FromHost>>()
    val closed = HashSet<Int>()

    init {
        stage.at = head.getValue("at").jsonPrimitive.long
        host = Host(stage, head.getValue("spki").jsonPrimitive.content, wire.decodeFromJsonElement(HostSaved.serializer(), head.getValue("saved"))) { saves += it; stage.out += obj("save" to wire.encodeToJsonElement(HostSaved.serializer(), it)) }
        screen = HostScreen(host, stage); whole = screen.whole(); val _ = screen.patch()
    }
    /** 기록 구획은 길다. 새로 생기거나 고친 줄만 적는다. */
    private fun ui(): JsonObject? = screen.patch()?.let { p ->
        val rows = p["log"]?.jsonArray?.filter { logged.put(it.jsonObject.getValue("id").jsonPrimitive.content, it) != it }
        JsonObject(if (rows == null) p else p + ("log" to JsonArray(rows)))
    }

    fun step(at: Long, input: JsonObject): JsonObject {
        stage.at = at; stage.out.clear()
        fun text(name: String) = input.getValue(name).jsonPrimitive.content
        fun num(name: String) = input.getValue(name).jsonPrimitive.int
        when (val what = text("do")) {
            "set" -> stage.state = JsonObject(stage.state + input.getValue("state").jsonObject)
            "changed" -> host.changed(input["replugged"]?.jsonArray?.mapTo(LinkedHashSet()) { it.jsonPrimitive.content } ?: emptySet())
            "apps" -> host.appsChanged()
            "observed" -> host.observed(wire.decodeFromJsonElement(ListSerializer(Job.serializer()), input.getValue("jobs")), wire.decodeFromJsonElement(ListSerializer(Node.serializer()), input.getValue("nodes")))
            "usage" -> host.usage(wire.decodeFromJsonElement(ListSerializer(Agent.serializer()), input.getValue("agents")))
            "live" -> host.live(wire.decodeFromJsonElement(FromHost.serializer(), input.getValue("m")) as FromHost.Live)
            "connect" -> {
                val id = num("id"); val list = ArrayList<FromHost>(); heard[id] = list
                sessions[id] = host.connect(object : Socket {
                    override fun send(text: String) { list += FromHost.read(text)!!; stage.out += obj("to" to JsonPrimitive(id), "m" to json.parseToJsonElement(text)) }
                    override fun close() { closed += id; stage.out += obj("close" to JsonPrimitive(id)) }
                })
            }
            "text" -> sessions.getValue(num("id")).text(text("text"))
            "closed" -> { closed += num("id"); sessions.getValue(num("id")).closed() }
            "intent" -> assertTrue(screen.intent(input.getValue("m").jsonObject))
            "tapped" -> host.tapped(input["place"]?.jsonPrimitive?.contentOrNull)
            "activity" -> host.activity()
            "captured" -> host.captured(text("chord"))
            "done" -> stage.waiting.removeFirst()(Done(text("state"), input["code"]?.jsonPrimitive?.contentOrNull))
            // 너무 큰 그림은 크기만 적는다.
            "picture" -> stage.shooting.removeFirst()(input["size"]?.jsonPrimitive?.int?.let("x"::repeat) ?: input["jpg"]?.jsonPrimitive?.contentOrNull)
            "keys" -> host.keys(input.getValue("changed").jsonObject.mapValues { it.value.jsonPrimitive.contentOrNull })
            "tick" -> host.tick()
            "shutdown" -> host.shutdown(text("code"))
            else -> error(what)
        }
        return obj("at" to JsonPrimitive(at), *input.entries.map { it.key to it.value }.toTypedArray(), "out" to JsonArray(stage.out.toList()).takeIf { it.isNotEmpty() }, "ui" to ui(), "wake" to (host.wakeAt?.let(::JsonPrimitive) ?: JsonNull),
            "typing" to JsonPrimitive(true).takeIf { host.typing }, "watching" to JsonPrimitive(true).takeIf { host.watching }, "measuring" to JsonPrimitive(true).takeIf { host.measuring })
    }
}

/** 규약을 아는 상대와 부산한 사용자. 대개 옳게, 가끔 틀리게 군다. */
internal class Bustle(seed: Int, private val os: String) {
    private val rng = Random(seed)
    private var now = 1000L + rng.nextLong(5000)
    private val names = listOf("blender" to "Blender", "chrome" to "Chrome", "notes" to "Notes 📝", "resolve" to "DaVinci Resolve", "affinity" to "Affinity", (if (os == "windows") "obs64" else "obs-studio") to "OBS Studio", if (os == "windows") "hwp" to "한글" else "word" to "Word", if (os == "windows") "explorer" to "파일 탐색기" else "finder" to "Finder")
    private fun packOf(ref: String) = when (ref) { "notes" -> null; "explorer", "finder" -> str("files"); "obs64", "obs-studio" -> str("obs"); else -> str(ref) }
    private var hub = false; private var receiver = true; private var port = "1-4"; private var gen = 1L
    private val spki = Proof.hash("host-$seed".toByteArray())
    private val id = "host-$seed-abc"
    private val head = obj(
        "name" to str("$os $seed"), "at" to JsonPrimitive(now), "spki" to str(spki),
        "card" to obj("id" to str(id), "name" to str(if (os == "windows") "책상 PC ~2호" else "맥북 & 1 (집)*!'"), "os" to str(os), "form" to str(if (os == "windows") "desktop" else "laptop"), "version" to str("1.0.0")),
        "saved" to wire.encodeToJsonElement(HostSaved.serializer(), HostSaved()),
        "state" to obj(
            "addresses" to JsonArray(listOf(str("192.168.0.10:47611"), str("10.0.0.3:47611"))), "features" to JsonArray(emptyList()), "devices" to devices(false, true), "screen" to str("ready"),
            "front" to front(0), "input" to input(), "held" to JsonArray(emptyList()), "audio" to audio(1, 40), "apps" to apps(0), "metrics" to obj("cpu" to JsonPrimitive(12)), "fault" to JsonNull, "slow" to JsonPrimitive(false), "lang" to str(if (seed % 3 == 0) "en" else "ko"), "network" to str("ready"),
        ),
    )
    private val stand = Stand(head)
    private val steps = ArrayList<JsonObject>()

    private fun <T> pick(vararg of: T) = of[rng.nextInt(of.size)]
    private fun chance(p: Double) = rng.nextDouble() < p

    // ── 운영체제 ──

    private fun node(id: String, parent: String?, vararg kinds: String) = UsbNode(id, parent, id.substringAfter(':'), kinds.toSet())
    private fun devices(hub: Boolean, receiver: Boolean, port: String = "1-4"): JsonElement = wire.encodeToJsonElement(ListSerializer(UsbNode.serializer()), listOf(node("1-9:IK", null, "keyboard"), node("1-7:CM", null)) + if (!hub) emptyList() else listOfNotNull(
        node("$port:HA", null, "hub"), node("$port.2:HB", "$port:HA", "hub"), node("$port.2.1:KB", "$port.2:HB", "keyboard", "mouse").takeIf { receiver }, node("$port.2.2:SP", "$port.2:HB", "speaker"), node("$port.2.3:TB", "$port.2:HB", "tablet"),
    ))
    private fun front(i: Int): JsonElement {
        val (ref, name) = names[i]; val link = if (ref == "blender") pick("on", "on", "none", "lost") else "none"
        // 창이 셋이다. 마지막 것은 첫 창에 딸린 대화상자다.
        val n = rng.nextInt(3)
        return obj("window" to str("w$n$i"), "root" to str("w0$i").takeIf { n == 2 }, "ref" to str("$os:$ref"), "name" to str(name), "pack" to if (ref == "notes" && os == "windows") str("chromium") else packOf(ref), "link" to str(link), "mode" to if (link == "on") str(pick("OBJECT", "EDIT_MESH", "SCULPT", "PAINT_VERTEX")) else null)
    }
    private fun input(text: Boolean = false, ime: Boolean = false, lock: String? = null) = obj("text" to JsonPrimitive(text), "ime" to JsonPrimitive(ime), "lock" to str(lock))
    /** 허브가 와 있으면 공유 스피커도 대개 함께 보인다. 지금 출력은 그것이거나 다른 것이다. */
    private fun audio(gen: Long, volume: Int?): JsonElement {
        val report = AudioReport(
            volume?.let { AudioReport.Output("o$gen", gen, "Speaker", "speaker", false, it, false, canVolume = gen % 3 != 0L, canMute = true) }, "none", listOf(AudioReport.Choice("o$gen", "Speaker", "speaker"), AudioReport.Choice("x", "HDMI", "display")), switchable = gen % 5 == 0L,
            if (gen % 7 == 0L) null else AudioReport.Mic("m", gen, "Mic", true, gen % 3 != 1L))
        val there = if (hub && gen % 4 != 0L) listOf("$port.2.2:SP") else emptyList()
        return obj("report" to wire.encodeToJsonElement(AudioReport.serializer(), report), "node" to str(there.firstOrNull().takeIf { gen % 6 != 0L }), "nodes" to JsonArray(there.map(::JsonPrimitive)))
    }
    private fun apps(running: Int): JsonElement = JsonArray(names.mapIndexed { i, (ref, name) -> obj("ref" to str("$os:$ref"), "name" to str(name), "pack" to packOf(ref), "running" to JsonPrimitive(running shr i and 1 == 1), "icon" to JsonPrimitive(i != 2), "link" to if (ref == "blender" || ref.startsWith("obs")) str(pick("on", "wait", "off", "setup")) else null) })

    /** 떨어져서 조종하는 앱의 모습. 켜고 끄는 동작은 off에 없으면 모두 꺼져 있고 아무 까닭도 없다. */
    private fun live(link: String, code: String? = null, scenes: Int = 3, now: String? = "sc0", next: String? = null, items: Map<String, FromHost.Live.Item> = emptyMap()): JsonElement = wire.encodeToJsonElement(FromHost.serializer(), FromHost.Live(
        "obs", link, code, if (link != "on") emptyMap() else LIT.associateWith { FromHost.Live.Item(false, null) } + items, if (link == "none") emptyList() else List(scenes) { FromHost.Live.Choice("sc$it", listOf("대기 화면", "게임", "  Cam 😀 ")[it % 3]) }, now.takeIf { link == "on" }, next.takeIf { link == "on" },
    ))
    private fun anyLive(): JsonElement = when (rng.nextInt(12)) {
        0 -> live("none", "link_off")
        1, 2 -> live("lost", pick("app_closed", "link_closed", "observing", null))
        else -> live("on", null, pick(0, 1, 3, 3, 3, 8), pick("sc0", "sc1", null), pick(null, null, "sc0", "sc2"), FAR.filter { chance(0.4) }.associateWith { FromHost.Live.Item(if (it in LIT) pick(true, true, false, null) else null, pick(null, null, null, "not_recording", "working", "replay_off")) })
    }

    // ── 한 걸음 ──

    /** 그 시각까지 기준 구현이 바란 때마다 깨운다. */
    private fun pass(ms: Long) {
        val end = now + ms
        while (true) {
            val w = stand.host.wakeAt ?: break
            if (w > end) break
            now = maxOf(now, w); put("tick")
            check(stand.host.wakeAt.let { it == null || it > now }) { "깨운 뒤에도 그때 다시 깨워 달라고 한다: $now" }
        }
        now = maxOf(now, end)
    }
    /** 붙어 있는 태블릿이 신호만 보내며 기다린다. */
    private fun linger(ms: Long) { repeat((ms / 900).toInt() + 1) { pass(900); for (l in lines) if (l.up && !l.over) { val c = l.got<FromHost.LeaseChallenge>(); if (c != null && c !in l.answered && l.held) { l.answered += c; l.say(ToHost.LeaseAnswer(c.epoch, c.nonce)) } else l.say(ToHost.Beat) } } }
    private fun put(what: String, vararg p: Pair<String, JsonElement?>) { steps += stand.step(now, obj("do" to str(what), *p)) }
    private fun want(t: String, vararg p: Pair<String, JsonElement?>) = put("intent", "m" to obj("t" to str(t), *p))
    private fun set(vararg p: Pair<String, JsonElement?>) = put("set", "state" to JsonObject(p.associate { it.first to (it.second ?: JsonNull) }))

    // ── 상대 ──

    private inner class Tablet(val id: String, val key: KeyPair, val name: String)
    private val tablets = keys.mapIndexed { i, k -> Tablet("tablet-$i", k, listOf("내 태블릿", "Tab 😀 with a very long name 이름", "\u0007Third  ")[i]) }
    private inner class Line(val id: Int, val tablet: Tablet) {
        val heard get() = stand.heard.getValue(id)
        val over get() = id in stand.closed
        val nonce get() = (heard.first() as FromHost.Challenge).nonce
        val up get() = heard.any { it is FromHost.Welcome }
        var greeted = false; var last = 0; var run = 0
        /** 답을 보낸 확인 요청. 마지막 것이 대개 살아 있다. */
        val answered = ArrayList<FromHost.LeaseChallenge>()
        /** 자격이 이어지고 있는가(받은 것만으로 아는 만큼) */
        val held get() = when (heard.lastOrNull { it is FromHost.LeaseChallenge || it is FromHost.LeaseConfirm || it is FromHost.LeaseEnded || it is FromHost.LeaseRefused }) { is FromHost.LeaseChallenge, is FromHost.LeaseConfirm -> true; else -> false }
        fun say(m: ToHost) = raw(ToHost.write(m))
        fun raw(text: String) = put("text", "id" to JsonPrimitive(id), "text" to str(text))
        fun sign(vararg lines: String) = Proof.encode(Signature.getInstance("SHA256withECDSA").run { initSign(tablet.key.private); update(lines.joinToString("\n").toByteArray()); sign() })
        inline fun <reified T : FromHost> got() = heard.filterIsInstance<T>().lastOrNull()
    }
    private val lines = ArrayList<Line>()
    private var ids = 0; private var epoch = 0
    private var token: String? = null

    private val known get() = stand.saves.lastOrNull()?.tablets.orEmpty().map { it.id }
    private fun connect() {
        val mine = tablets.filter { it.id in known }
        val who = if (mine.isEmpty() || token != null && chance(0.8) || chance(0.03)) pick(tablets[0], tablets[0], tablets[1], tablets[2]) else mine[rng.nextInt(mine.size)]
        val l = Line(++ids, who); put("connect", "id" to JsonPrimitive(l.id)); lines += l
    }
    private fun invite() { want("pair.open"); token = stand.host.link(stand.host.window!!).substringAfter("&t=") }

    private fun greet(l: Line) {
        l.greeted = true
        val good = !slip(0.12); val t = l.tablet
        if (token != null && chance(0.7)) {
            val quick = chance(0.6); val tok = if (quick) (if (good) token!! else "wrong-token") else null
            l.say(ToHost.Pair(listOf(1, 0), t.id, t.name, "1.0.0", Proof.encode(t.key.public.encoded), tok, l.sign("deck.1 pair", id, t.id, l.nonce, if (chance(0.93)) spki else "x".repeat(43), tok ?: "")))
        } else l.say(ToHost.Hello(listOf(if (slip(0.03)) 2 else 1, 3), t.id, t.name, "1.0.0", l.sign("deck.1 hello", id, t.id, if (good) l.nonce else "other", spki)))
    }

    private fun talk(l: Line) {
        val f = l.heard.filterIsInstance<FromHost.Context>().mapNotNull { it.focus }.lastOrNull()
        val asked = l.got<FromHost.LeaseChallenge>()?.takeIf { it !in l.answered }
        if (l.held && asked != null && chance(0.8)) { l.answered += asked; l.say(ToHost.LeaseAnswer(asked.epoch, if (chance(0.98)) asked.nonce else "none")); return }
        if (!l.held && chance(0.75)) { if (chance(0.5)) request(l) else l.say(ToHost.Beat); return }
        when (rng.nextInt(100)) {
            0, 1 -> request(l)
            in 2..64 -> action(l, f)
            65 -> l.say(ToHost.LeaseRelease(l.answered.lastOrNull()?.epoch ?: 0))
            66 -> l.say(ToHost.Resync)
            67, 68, 69 -> l.say(ToHost.Probe("p${rng.nextInt(99)}"))
            70, 71 -> l.say(ToHost.Want(chance(0.5), chance(0.6)))
            72 -> l.say(ToHost.IconGet("$os:${names[rng.nextInt(names.size)].first}"))
            94, 95 -> repeat(pick(1, 1, 2)) { if (!l.over) l.say(ToHost.ShotGet(pick("obs", "obs", "obs", "blender"), pick("sc0", "sc1", "sc2", "sc9"))) }
            in 73..78 -> l.say(ToHost.AppSet("$os:${names[rng.nextInt(names.size)].first}", pick("active", "active", "active", "active", "excluded", "blocked", "available")))
            in 79..82 -> l.say(ToHost.Record(rng.nextInt(50), pick(null, "$os:notes", "$os:blender"), pick("새 키", "  long label with 이모지 😀😀😀 at the end", "\u0000")))
            83 -> l.say(ToHost.RecordCancel(l.got<FromHost.RecordState>()?.req ?: 0))
            84 -> want("shortcut.remove", "id" to str(stand.saves.lastOrNull()?.user?.keys?.firstOrNull() ?: "user.none"))
            85, 86 -> l.say(ToHost.ShortcutPropose(listOf(ToHost.ShortcutPropose.Item("user.imp${rng.nextInt(9)}a", null, pick(null, "$os:blender", "$os:gone"), pick("Shift+F5", "Alt+F4", "Cmd+Q", "Ctrl+Shift+9", "nope"), "가져온 키"), ToHost.ShortcutPropose.Item("blender.move", null, null, "F5", "x"))))
            in 87..90 -> calibrate(l)
            91 -> repeat(Limits.ACTIONS_PER_SECOND + 2) { if (!l.over) action(l, f, "common.save") }
            92 -> l.raw("""{"t":"later","x":{"y":[1,2]}}""")
            93 -> if (chance(0.2)) l.raw(pick("{", "[1]", "{\"t\":\"action\"}", "{\"t\":\"lease.request\",\"epoch\":{},\"basis\":\"auto\"}", "{\"x\":1}"))
            else -> l.say(ToHost.Beat)
        }
    }
    private fun request(l: Line) {
        if (chance(0.95)) epoch = maxOf(epoch, l.got<FromHost.Welcome>()!!.epoch) + 1
        l.say(ToHost.LeaseRequest(epoch, if (calibrated) pick("auto", "auto", "auto", "auto", "manual") else pick("auto", "single", "single", "single", "manual", "manual")))
    }

    /** 켜면 action이 일부러 틀리지 않는다. */
    private var careful = false
    private fun slip(p: Double) = !careful && chance(p)

    private fun action(l: Line, f: Focus?, what: String? = null, given: Args? = null) {
        val rev = f?.map
        val sheet = l.heard.filterIsInstance<FromHost.ActionMap>().lastOrNull { it.rev == rev }?.items.orEmpty()
        val odd = chance(0.07)
        val items = sheet.filterValues { (it.code != null) == odd }.keys.toList().ifEmpty { listOf("common.save") }
        val a = l.heard.filterIsInstance<FromHost.Context>().mapNotNull { it.audio }.lastOrNull()
        val name = what ?: if (chance(0.75)) items[rng.nextInt(items.size)] else if (chance(0.4)) "obs." + if (chance(0.4)) "scene" else pick(*FAR.toTypedArray()) else pick("host.volume", "host.volume", "host.mute", "host.mic", "host.output", "host.output.open", "host.open", "common.capture", "user.none", "blender.none", "nothing", "host.none", "affinity.brush")
        val o = a?.output; val m = a?.mic
        val args = given ?: if (name == "obs.scene") Args(ref = pick("sc0", "sc1", "sc2", "sc9", null), on = pick(true, true, false, null)) else if (name.removePrefix("obs.") in LIT) Args(on = pick(true, true, false, false, null)) else when (name) {
            "host.volume" -> Args(o?.ref, o?.gen, value = pick(0, 30, 100, 101)); "host.mute" -> Args(o?.ref, if (chance(0.8)) o?.gen else 0, on = pick(true, null)); "host.mic" -> Args(m?.ref, m?.gen, on = false)
            "host.output" -> Args(ref = pick("x", "none")); "host.open" -> Args(ref = "$os:${names[rng.nextInt(names.size)].first}"); else -> null
        }
        val number = if (l.last > 0 && slip(0.04)) l.last else ++l.last
        val with = l.answered.let { if (slip(0.04)) it.firstOrNull() else it.lastOrNull() }
        l.say(ToHost.Action(number, if (slip(0.02)) 1 else with?.epoch ?: 0, with?.nonce ?: "none", name, f?.epoch?.minus(if (slip(0.03)) 1 else 0), f?.modeEpoch?.minus(if (slip(0.04)) 1 else 0), rev?.minus(if (slip(0.03)) 1 else 0), args))
    }

    /** 드문 이유를 하나씩 모두 지난다. */
    private fun tour(who: Tablet) {
        careful = true
        put("connect", "id" to JsonPrimitive(++ids)); val l = Line(ids, who); lines += l; greet(l); check(l.up)
        fun answer() { val c = l.got<FromHost.LeaseChallenge>(); if (c != null && c !in l.answered && l.held) { l.answered += c; l.say(ToHost.LeaseAnswer(c.epoch, c.nonce)) } }
        fun focus() = l.heard.filterIsInstance<FromHost.Context>().mapNotNull { it.focus }.last()
        fun sheet() = l.heard.filterIsInstance<FromHost.ActionMap>().last { it.rev == focus().map }.items
        fun press(name: String, args: Args? = null) { pass(120); answer(); if (!l.held) { epoch = maxOf(epoch, l.got<FromHost.Welcome>()!!.epoch) + 1; l.say(ToHost.LeaseRequest(epoch, "single")); answer() }; action(l, focus(), name, args) }
        fun now(vararg p: Pair<String, JsonElement?>) { set(*p); put("changed") }
        fun blender(link: String, mode: String?) = obj("window" to str("w1"), "ref" to str("$os:blender"), "name" to str("Blender"), "pack" to str("blender"), "link" to str(link), "mode" to mode?.let(::str))

        val files = str("$os:${names.last().first}")
        want("app.state", "ref" to str("$os:blender"), "state" to str("active"))
        now("front" to blender("none", null)); press("blender.move")
        now("input" to input(text = true)); press("blender.move"); press("common.save")
        now("input" to input(ime = true)); press("blender.move"); press("common.save")
        for (lock in listOf("elevated_window", "secure_input", "dialog_open", "app_busy")) { now("input" to input(lock = lock)); press("common.save"); press("host.output.open") }
        now("input" to input(), "held" to JsonArray(listOf(str("Shift")))); press("common.save"); set("held" to JsonArray(emptyList()))
        now("front" to blender("on", "OBJECT")); for (i in listOf(input(text = true), input(ime = true), input(lock = "dialog_open"), input())) { now("input" to i); press("blender.move"); press("blender.undo") }
        for (link in listOf("none", "on", "lost")) { now("front" to blender(link, if (link == "on") "OBJECT" else null)); for ((name, item) in sheet()) if (name == "blender.move" || item.code != null || item.via == "link" && chance(0.3)) press(name) }
        now("front" to blender("on", "EDIT_MESH")); careful = false; repeat(6) { press(sheet().keys.random(rng)) }; careful = true
        put("keys", "changed" to obj("blender.move" to str("Shift+W"), "blender.undo" to JsonNull, "common.paste" to JsonNull))
        for (link in listOf("on", "none")) { now("front" to blender(link, null)); for ((name, item) in sheet()) if (item.code != null || name == "blender.move") press(name) }
        // 떨어져서 조종하는 앱은 앞에 있는 앱, 쓰던 글자, 눌린 키와 상관없이 그 앱의 모습만 본다.
        fun item(on: Boolean?, code: String?) = FromHost.Live.Item(on, code)
        now("front" to front(1), "input" to input(text = true, ime = true, lock = "secure_input"), "held" to JsonArray(listOf(str("Shift"))))
        fun far() { press("obs.record", Args(on = true)); press("obs.scene", Args("sc1", on = true)); press("obs.transition"); l.say(ToHost.ShotGet("obs", "sc1")) }
        far()
        for ((link, code) in listOf("lost" to "app_closed", "lost" to "link_closed", "lost" to "observing", "none" to "link_off", "lost" to null)) { put("live", "m" to live(link, code)); far() }
        put("live", "m" to live("on", null, items = mapOf("transition" to item(null, "studio_off"), "pause" to item(false, "not_recording"), "hideCamera" to item(null, "no_camera"), "muteMic" to item(null, null))))
        for (name in FAR) press("obs.$name", if (name in LIT) Args(on = true) else null)
        press("obs.record", Args(on = null)); press("obs.record", null); press("obs.scene", Args(on = true)); press("obs.scene", Args("sc9", on = true)); press("obs.scene", Args("sc1", on = false)); press("obs.scene:sc1", Args("sc1", on = true))
        put("live", "m" to live("on", null, next = "sc1", items = mapOf("record" to item(true, null), "pause" to item(true, null), "chapter" to item(null, "record_paused"), "stream" to item(false, "working"))))
        press("obs.scene", Args("sc2", on = false)); press("obs.scene", Args("sc1", on = true)); press("obs.transition"); press("obs.record", Args(on = false)); press("obs.pause", Args(on = false)); press("obs.pause", Args(on = true)); press("obs.chapter"); press("obs.stream", Args(on = true))
        repeat(2) { put("live", "m" to live("on", null, next = "sc1")) }; put("live", "m" to JsonObject(live("on").jsonObject + ("pack" to str("blender"))))
        // 그림은 한 장씩만 찍는다. 찍는 동안 또 부탁하면 없다고 답한다. 너무 큰 그림은 보내지 않는다.
        l.say(ToHost.ShotGet("obs", "sc0")); l.say(ToHost.ShotGet("obs", "sc1")); put("picture", "jpg" to str("/9j/")); l.say(ToHost.ShotGet("obs", "sc1")); put("picture", "size" to JsonPrimitive(LiveLimits.SHOT + 1))
        l.say(ToHost.ShotGet("obs", "sc2")); put("picture"); l.say(ToHost.ShotGet("obs", "sc9")); l.say(ToHost.ShotGet("blender", "sc1")); l.say(ToHost.ShotGet("obs", "sc0"))
        now("input" to input(), "held" to JsonArray(emptyList()), "front" to front(5)); press("obs.fit"); want("app.state", "ref" to str("$os:${names[5].first}"), "state" to str("active")); press("obs.fit"); check(sheet().keys.none { it.removePrefix("obs.") in FAR + "scene" }); far()
        for ((state, name) in listOf("blocked" to "obs.record", "available" to "obs.record")) { want("app.state", "ref" to str("$os:${names[5].first}"), "state" to str(state)); press(name, Args(on = true)); press("common.copy") }
        now("front" to blender("on", null))
        // 읽은 사용량은 붙어 있는 태블릿에 바로, 나중에 붙는 태블릿에는 그동안 흐른 만큼 묵혀 준다. 없다는 말은 한 번만 한다.
        repeat(2) { usage() }; usage(Agent("claude", 0, listOf(Agent.Limit(300, null, 45, 50), Agent.Limit(10_080, "Fable", 100, 400_000_000))), Agent("codex", null, emptyList()))
        l.say(ToHost.Want(metrics = true, activity = true)); put("activity"); pass(400); put("activity"); pass(700); put("activity"); answer()
        l.say(ToHost.Record(1, "$os:blender", "새 키")); want("recorder.cancel"); l.say(ToHost.Record(2, null, "새 키"))
        for (chord in listOf("Ctrl", "Win", "Win+D", "Alt+F4", "Shift+F9")) put("captured", "chord" to str(chord))
        want("recorder.retry"); want("recorder.accept"); put("captured", "chord" to str("Shift+F9")); put("captured", "chord" to str("Enter")); press(stand.saves.last().user.keys.first())
        l.say(ToHost.Record(3, "$os:blender", "다시")); put("captured", "chord" to str("G")); want("recorder.accept"); l.say(ToHost.Record(4, null, "그만")); put("captured", "chord" to str("F6")); put("captured", "chord" to str("Esc"))
        l.say(ToHost.Record(5, null, "오래")); linger(Limits.RECORD)
        now("front" to blender("on", "OBJECT"), "slow" to JsonPrimitive(true)); val linked = sheet().entries.first { it.value.via == "link" }.key
        press(linked); val again = l.last; l.last--; press(linked); check(l.last == again); put("done", "state" to str("done")); l.last--; press(linked)
        press(linked); put("done", "state" to str("failed"), "code" to str("app_refused")); set("slow" to JsonPrimitive(false))
        for (g in 1L..12L) { now("audio" to audio(g, 40)); for (name in listOf("host.volume", "host.mute", "host.mic", "host.output")) press(name) }
        now("fault" to str("send_blocked")); press("common.save"); set("fault" to JsonNull)
        press("common.save"); repeat(Limits.ACTIONS_PER_SECOND) { action(l, focus(), "common.save") }; pass(900); answer(); pass(200); press("common.save")
        for (state in listOf("locked", "asleep")) { now("screen" to str(state)); press("common.save"); now("screen" to str("ready")); press("common.save") }
        // 파일 관리자는 처음부터 전용 배열을 쓴다. 바탕 화면만 보이면 앞에 앱이 없다.
        now("front" to front(names.lastIndex)); press("files.back"); want("app.state", "ref" to files, "state" to str("excluded")); press("files.back"); press("common.save"); want("app.state", "ref" to files, "state" to str("available")); press("files.back")
        now("front" to null); press("common.save"); press("common.play"); press("host.open")
        // 공통 동작의 조합이 다른 앱은 쓰기로 하기 전부터 제 표를 갖고, 쓰기로 했다가 물러도 그대로다.
        now("front" to front(names.lastIndex - 1)); val differs = focus().app!!.ref
        for (state in listOf(null, "active", "blocked", "available")) { if (state != null) want("app.state", "ref" to str(differs), "state" to str(state)); check(sheet().getValue("common.redo").chord != if (os == "windows") "Ctrl+Y" else "Shift+Cmd+Z"); press("common.redo"); press("common.copy") }
        now("front" to front(1)); press("common.save"); want("app.state", "ref" to str("$os:chrome"), "state" to str("blocked")); press("common.save"); press("host.open")
        // 창마다 처음 앞에 온 때를 번호로 삼는다. 대화상자는 딸린 창의 번호를 쓰고, 오래 쓰지 않은 창부터 잊는다.
        fun window(name: String?, root: String? = null): Focus { now("front" to name?.let { obj("window" to str(it), "root" to root?.let(::str), "ref" to str("$os:notes"), "name" to str("Notes 📝"), "pack" to null, "link" to str("none"), "mode" to null) }); return focus() }
        val first = List(Limits.WINDOWS + 8) { i -> window("z$i").also { check(it.window == it.epoch) } }
        check(window("z20").window == first[20].window); check(window("d1", "z20").let { it.window == first[20].window && it.epoch > first.last().epoch + 1 }); check(window("z5").let { it.window == it.epoch }); check(window(null).window == 0L); check(window("z39").window == first[39].window)
        now("front" to front(1)); press("common.save")
        calibrated = false; careful = true
        while (!calibrated) { if (!hub) swap(); calibrate(l) }
        epoch++; l.say(ToHost.LeaseRequest(epoch, "auto")); answer(); press("common.save"); swap(quiet = true); press("common.save")
        l.say(ToHost.ShortcutPropose(listOf("a", "b", "c").map { ToHost.ShortcutPropose.Item("user.kept-$it", null, if (it == "c") "$os:blender" else null, "Shift+F$it".replace("a", "2").replace("b", "3").replace("c", "4"), "가져온 $it") }))
        want("approval", "id" to str("user.kept-a"), "allow" to JsonPrimitive(false)); want("approval", "id" to str("user.kept-c"), "allow" to JsonPrimitive(true)); want("approval.all", "allow" to JsonPrimitive(true)); press("user.kept-b"); press("user.kept-a"); repeat(2) { want("shortcut.remove", "id" to str("user.kept-b")) }; press("user.kept-b")
        // 보기 전용이 된 태블릿은 다시 인사한 뒤에도 아무것도 바꾸지 못한다.
        for (role in listOf("observe", "observe", "control")) {
            want("tablet.role", "id" to str(who.id), "role" to str(role)); if (!l.over && role == "observe") continue
            put("connect", "id" to JsonPrimitive(++ids)); val n = Line(ids, who); lines += n; greet(n); n.say(ToHost.LeaseRequest(++epoch, "single")); n.say(ToHost.AppSet("$os:notes", "active")); action(n, null, "common.save")
        }
        careful = false
    }

    /** 교정 한 번. 사람이 단추를 두세 번 오간다. 가끔 서두르거나 그만둔다. */
    private var calibrated = false
    private fun calibrate(l: Line) {
        val run = "run${l.id}-${++l.run}"; val basis = pick("hub", "hub", "keyboard")
        l.say(ToHost.CalBegin(run))
        for (leg in 1..pick(1, 2, 2, 3)) {
            if (l.over || chance(0.04)) return
            pass(pick(20L, 200L)); l.say(ToHost.CalMark(run, leg)); pass(pick(60L, 300L)); swap(quiet = true); pass(pick(300L, 760L, 760L, 760L, 900L))
            // 기다리는 동안에도 다른 신호는 오간다.
            if (!l.over) l.say(ToHost.Beat)
        }
        if (l.over) return
        val saves = stand.saves.size
        l.say(ToHost.CalEnd(run, chance(0.93), basis))
        if (stand.saves.size > saves) calibrated = true
    }
    private fun swap(quiet: Boolean = false) {
        hub = !hub
        if (!quiet) { if (chance(0.04)) receiver = !receiver else if (chance(0.3)) receiver = true; if (chance(0.03)) port = pick("1-4", "2-3") }
        gen++; set("devices" to devices(hub, receiver, port), "audio" to audio(gen, if (gen % 9 == 0L) null else (gen * 7 % 100).toInt())); if (quiet || chance(0.9)) put("changed")
    }
    /** 어긋난 것 하나를 바로잡는다. 없으면 false */
    private fun mend(): Boolean {
        val s = stand.stage.state
        when {
            stand.host.paused -> want("control.pause", "on" to JsonPrimitive(false))
            s["screen"] != str("ready") -> set("screen" to str("ready"))
            s["front"] is JsonNull -> set("front" to front(0))
            s["held"] != JsonArray(emptyList()) -> set("held" to JsonArray(emptyList()))
            s["input"] != input() && chance(0.5) -> set("input" to input())
            s["fault"] !is JsonNull -> set("fault" to JsonNull)
            calibrated && !hub -> { swap(); return true }
            // 앞에 있는 앱을 대개 등록해 두고 쓴다.
            s["front"].let { f -> f is JsonObject && stand.saves.lastOrNull()?.apps?.get(f.getValue("ref").jsonPrimitive.content) == null } -> { want("app.state", "ref" to s.getValue("front").jsonObject["ref"], "state" to str("active")); return true }
            else -> return false
        }
        if (chance(0.9)) put("changed")
        return true
    }

    private fun usage(vararg agents: Agent) = put("usage", "agents" to wire.encodeToJsonElement(ListSerializer(Agent.serializer()), agents.toList()))
    private fun user() {
        when (rng.nextInt(29)) {
            in 25..28 -> put("live", "m" to anyLive())
            24 -> usage(*listOf("claude", "codex", "gemini").filter { chance(0.6) }.map { id ->
                if (chance(0.2)) Agent(id, null, emptyList()) else Agent(id, pick(0L, 90_000L), List(rng.nextInt(1, 4)) { Agent.Limit(pick(300, 10_080), pick(null, null, "Fable"), rng.nextInt(101), pick(null, 40L, 1500L, 9_000_000L)) })
            }.toTypedArray())
            0 -> invite()
            1, 2 -> put("activity")
            3 -> { want("pair.close"); token = null }
            in 4..8 -> want("pair.match", "same" to JsonPrimitive(!chance(0.15)))
            9 -> want("tablet.role", "id" to str(pick("tablet-0", "tablet-1")), "role" to str(pick("control", "control", "observe")))
            10 -> if (chance(0.4)) want("tablet.remove", "id" to str(pick("tablet-0", "tablet-1", "tablet-2")))
            11 -> want("control.pause", "on" to JsonPrimitive(chance(0.3)))
            in 12..14 -> tap()
            15 -> put("activity")
            16 -> want("app.state", "ref" to str("$os:${names[rng.nextInt(names.size)].first}"), "state" to str(pick("active", "active", "excluded", "blocked", "available")))
            17, 18 -> put("captured", "chord" to str(pick("F7", "Enter")))
            19 -> want(pick("recorder.accept", "recorder.retry", "recorder.cancel"))
            20 -> set("network" to str(pick("ready", "ready", "blocked", "offline")))
            21 -> if (chance(0.2)) want("approval.all", "allow" to JsonPrimitive(chance(0.5))) else want("approval", "id" to str(stand.host.proposals.keys.firstOrNull() ?: "none"), "allow" to JsonPrimitive(chance(0.7)))
            22 -> put("keys", "changed" to pick(obj(), obj("blender.move" to str("Shift+W"), "blender.undo" to JsonNull), obj("blender.scale" to str("Delete"))))
            else -> put("observed", "jobs" to wire.encodeToJsonElement(ListSerializer(Job.serializer()), if (chance(0.5)) emptyList() else listOf(Job("j1", "Blender", "render", "running", rng.nextInt(100), 240, "frame", 1200, 0))), "nodes" to wire.encodeToJsonElement(ListSerializer(Node.serializer()), if (chance(0.5)) emptyList() else listOf(Node("n1", "NAS", "ok", 61, Text("정상", "OK"), 20))))
        }
    }

    /** 확인하는 키. 대개 공유 키보드로 누르고 가끔 노트북 자체 키보드나 알 수 없는 키보드로 누른다. */
    private fun tap() = put("tapped", "place" to if (chance(0.75)) str("$port.2.1:KB") else if (chance(0.7)) str("1-9:IK") else null)
    private fun system() {
        when (rng.nextInt(16)) {
            in 0..5 -> set("front" to if (chance(0.06)) JsonNull else front(rng.nextInt(names.size)))
            6, 7, 15 -> set("input" to input(text = chance(0.4), ime = chance(0.4), lock = if (chance(0.4)) pick("elevated_window", "secure_input", "dialog_open", "app_busy") else null))
            8 -> set("held" to JsonArray(if (chance(0.8)) listOf(str("Shift")) else emptyList()))
            9 -> set("screen" to str(pick("ready", "ready", "locked", "asleep")))
            10 -> { gen++; set("audio" to audio(gen, rng.nextInt(101))) }
            11 -> { set("apps" to apps(rng.nextInt(1 shl names.size))); if (chance(0.8)) put("apps") }
            12 -> { set("fault" to if (chance(0.4)) str("send_blocked") else JsonNull, "slow" to JsonPrimitive(chance(0.6))); return }
            13 -> set("metrics" to if (chance(0.3)) JsonNull else obj("cpu" to JsonPrimitive(rng.nextInt(100)), "gpu" to JsonPrimitive(50), "ram" to JsonArray(listOf(JsonPrimitive(7.5), JsonPrimitive(32)))))
            else -> { swap(); return }
        }
        if (chance(0.85)) put("changed", "replugged" to if (chance(0.05)) JsonArray(listOf(str("$port:HA"))) else null)
    }

    fun make(count: Int, tour: Boolean = false): JsonObject {
        // 빈손으로 시작하면 대부분의 시간을 문 앞에서 보낸다. 절반은 첫 태블릿을 등록하고 시작한다.
        if (tour || chance(0.7)) { invite(); connect(); val l = lines.last(); val t = l.tablet
            l.say(ToHost.Pair(listOf(1, 0), t.id, t.name, "1.0.0", Proof.encode(t.key.public.encoded), token, l.sign("deck.1 pair", id, t.id, l.nonce, spki, token!!))); l.greeted = true; token = null }
        if (tour) tour(lines.last().tablet)
        while (!tour && steps.size < count) {
            if (chance(0.02)) pass(pick(3100L, 6000L, 21_000L, 121_000L)) else pass(pick(0L, 3L, 20L, 90L, 180L, 260L))
            lines.removeAll { it.over }
            val up = lines.filter { it.up }; val waiting = lines.filter { !it.greeted }
            when {
                waiting.isNotEmpty() && chance(0.8) -> greet(waiting.first())
                lines.isEmpty() && known.isEmpty() && !stand.host.pairing && chance(0.9) -> invite()
                lines.isEmpty() || lines.size < 3 && chance(0.03) || chance(0.004) -> connect()
                chance(0.02) -> { val l = lines[rng.nextInt(lines.size)]; put("closed", "id" to JsonPrimitive(l.id)) }
                lines.any { !it.up } && chance(0.35) -> { val l = lines.first { !it.up }
                    if (l.heard.any { it is FromHost.PairReveal }) l.say(ToHost.PairAccept) else if (l.heard.any { it is FromHost.PairCommit }) l.say(ToHost.PairNonce("nonce-of-tablet-${l.id}")) else user() }
                chance(0.08) -> user()
                stand.stage.asking is Ask.Confirm && chance(0.3) -> if (chance(0.75)) tap() else want("confirm.deny")
                stand.stage.waiting.isNotEmpty() && chance(0.4) -> if (chance(0.7)) put("done", "state" to str("done")) else put("done", "state" to str("failed"), "code" to str("app_refused"))
                stand.stage.shooting.isNotEmpty() && chance(0.3) -> put("picture", "jpg" to pick("/9j/", "/9j/4A==", null)?.let(::str))
                stand.stage.asking is Ask.Confirm && chance(0.05) -> linger(Limits.CONFIRM)
                stand.stage.asking is Ask.Record && chance(0.4) -> when (rng.nextInt(10)) {
                    in 0..5 -> put("captured", "chord" to str(pick("F7", if (os == "windows") "Ctrl+Shift+J" else "Shift+Cmd+J", "Alt+F4", "Ctrl", "K", "Enter", "Esc")))
                    6, 7, 8 -> want("recorder.accept"); else -> want(pick("recorder.retry", "recorder.cancel"))
                }
                chance(0.1) -> system()
                chance(0.12) && mend() -> Unit
                up.isNotEmpty() -> talk(up[rng.nextInt(up.size)])
                else -> user()
            }
        }
        if (chance(0.5)) put("shutdown", "code" to str(pick("shutdown", "asleep")))
        return JsonObject(head + ("ui" to stand.whole) + ("steps" to JsonArray(steps)))
    }

    companion object {
        /** 떨어져서 조종하는 동작에서 장면을 뺀 것과 그 가운데 켜고 끄는 것 */
        private val FAR = Packs.all.getValue("obs").actions.filterValues { it.far && !it.list }.keys.toList()
        private val LIT = FAR.filter { Packs.all.getValue("obs").actions.getValue(it).lit != null }
        /** 시험에만 쓰는 열쇠. 어디에도 등록되지 않는다. */
        private val keys: List<KeyPair> by lazy {
            val file = File(System.getProperty("contract"), "vectors/host.json")
            val old = if (file.exists()) json.parseToJsonElement(file.readText()).jsonObject["keys"]?.jsonArray else null
            val f = KeyFactory.getInstance("EC")
            old?.map { k -> k.jsonObject.let { KeyPair(f.generatePublic(X509EncodedKeySpec(Proof.decode(it.getValue("public").jsonPrimitive.content))), f.generatePrivate(PKCS8EncodedKeySpec(Proof.decode(it.getValue("private").jsonPrimitive.content)))) } }
                ?: List(3) { KeyPairGenerator.getInstance("EC").run { initialize(ECGenParameterSpec("secp256r1")); generateKeyPair() } }
        }
        fun keyList() = JsonArray(keys.map { obj("public" to str(Proof.encode(it.public.encoded)), "private" to str(Proof.encode(it.private.encoded))) })
    }
}

class HostTraceTest {
    private val file = File(System.getProperty("contract"), "vectors/host.json")

    /** 기준 구현을 고쳤으면 -Dtraces=write로 기록을 다시 만든다. 그 뒤 C#과 Swift 시험이 새 기록과 어긋나는 곳을 알려 준다. */
    @Test fun `기준 구현이 기록과 같게 움직인다`() {
        if (System.getProperty("traces") == "write") write()
        val all = json.parseToJsonElement(file.readText()).jsonObject
        val runs = all.getValue("runs").jsonArray.map { it.jsonObject }
        val maps = all.getValue("maps").jsonObject
        for (run in runs) {
            val stand = Stand(run); assertEquals(run["ui"], stand.whole)
            for ((i, want) in run.getValue("steps").jsonArray.map { it.jsonObject }.withIndex()) {
                val got = stand.step(want.getValue("at").jsonPrimitive.long, JsonObject(want.filterKeys { it !in RESULT }))
                assertEquals<JsonObject>(swapMaps(want) { maps.getValue(it.jsonPrimitive.content) }, got, "${run.getValue("name")} · $i")
            }
        }
        val out = runs.flatMap { it.getValue("steps").jsonArray }.flatMap { it.jsonObject["out"]?.jsonArray ?: emptyList() }.map { it.jsonObject }
        val kinds = out.mapNotNull { it["m"]?.jsonObject?.getValue("t")?.jsonPrimitive?.content }.toSet()
        val ui = runs.flatMap { it.getValue("steps").jsonArray }.mapNotNull { it.jsonObject["ui"]?.jsonObject }
        val codes = out.mapNotNull { it["m"]?.jsonObject?.get("code")?.jsonPrimitive?.contentOrNull }.toSet() + ui.mapNotNull { ((it["recorder"] as? JsonObject)?.get("reason") as? JsonObject)?.getValue("code")?.jsonPrimitive?.content }
        val logs = ui.flatMap { it["log"]?.jsonArray.orEmpty() }.map { it.jsonObject.getValue("text").jsonObject.getValue("ko").jsonPrimitive.content }.toSet()
        println("기록 ${runs.size}편 · 걸음 ${runs.sumOf { it.getValue("steps").jsonArray.size }} · 출력 ${out.size} · 실행 ${out.count { "run" in it }} · ${file.length() / 1024} KiB")
        println("종류 ${kinds.sorted()}\n코드 ${codes.sorted()}")
        assertEquals(emptySet(), KINDS - kinds, "기록에 없는 메시지"); assertEquals(emptySet(), CODES - codes, "기록에 없는 이유")
        val speakers = out.mapNotNull { ((it["m"] as? JsonObject)?.get("audio") as? JsonObject)?.getValue("speaker")?.jsonPrimitive?.content }.toSet()
        assertEquals(setOf("none", "here", "pending", "absent"), speakers)
        assertEquals(emptySet(), setOf("open", "compare", "done", "failed", "closed") - ui.mapNotNull { it["pairing"]?.jsonObject?.getValue("step")?.jsonPrimitive?.content }.toSet())
        assertEquals(emptySet(), setOf("here", "manual", "elsewhere", "none", "paused") - ui.mapNotNull { it["status"]?.jsonObject?.getValue("control")?.jsonPrimitive?.content }.toSet())
        val lines = json.parseToJsonElement(File(System.getProperty("contract"), "host-text.json").readText()).jsonObject.getValue("log").jsonObject.values.map { it.jsonObject.getValue("ko").jsonPrimitive.content }
        assertEquals(emptyList(), lines.filter { t -> logs.none { l -> t.split("{name}").all { it in l } } }, "기록에 없는 기록 문구")
    }

    /** 같은 단축키 표가 수백 번 나온다. 한 번만 적고 이름으로 가리킨다. */
    private fun swapMaps(step: JsonObject, name: (JsonElement) -> JsonElement): JsonObject {
        val out = step["out"]?.jsonArray ?: return step
        return JsonObject(step + ("out" to JsonArray(out.map { o -> val m = o.jsonObject["m"]?.jsonObject; if (m == null || m["t"] != str("map")) o else JsonObject(o.jsonObject + ("m" to JsonObject(m + ("items" to name(m.getValue("items")))))) })))
    }
    private fun write() {
        val maps = LinkedHashMap<JsonElement, String>()
        val runs = (1..RUNS).map { n -> Bustle(n, if (n % 2 == 0) "macos" else "windows").make(STEPS, tour = n <= 2).let { r -> JsonObject(r + ("steps" to JsonArray(r.getValue("steps").jsonArray.map { s -> swapMaps(s.jsonObject) { str(maps.getOrPut(it) { "m${maps.size + 1}" }) } }))) } }
        val text = StringBuilder("{\"note\":\"기준 구현의 기록. HostTrace.kt가 만든다. 손으로 고치지 않는다. keys는 이 시험에만 쓰는 열쇠다. map의 items는 maps의 이름으로 적었다.\",\"keys\":${Bustle.keyList()},\"maps\":{\n")
        text.append(maps.entries.joinToString(",\n") { "\"${it.value}\":${it.key}" }).append("},\"runs\":[\n")
        runs.forEachIndexed { i, r ->
            text.append(JsonObject(r - "steps").toString().dropLast(1)).append(",\"steps\":[\n")
            r.getValue("steps").jsonArray.forEachIndexed { n, s -> if (n > 0) text.append(",\n"); text.append(s) }
            text.append(if (i < runs.size - 1) "]},\n" else "]}\n")
        }
        file.writeText(text.append("]}\n").toString())
    }

    private companion object {
        val RESULT = setOf("at", "out", "ui", "wake", "typing", "watching", "measuring")
        const val RUNS = 36
        const val STEPS = 240
        val KINDS = setOf("challenge", "reject", "pair.commit", "pair.reveal", "paired", "welcome", "live", "shot", "context", "map", "info", "apps", "icon", "lease.confirm", "lease.challenge", "lease.refused", "lease.ended", "result", "record.state", "cal.report", "activity", "beat", "bye")
        val CODES = setOf(
            "unpaired", "update_host", "pair_expired", "pair_denied", "replaced", "observe_only", "stale_session", "released", "lease_expired", "hub_left", "not_calibrated", "host_paused", "host_locked", "host_asleep",
            "pick_denied", "pick_expired", "manual_device_changed", "route_lost", "expired", "not_approved", "focus_changed", "app_blocked", "keys_changed", "mode_changed", "link_lost", "unsupported_os",
            "elevated_window", "secure_input", "dialog_open", "app_busy", "text_input", "ime_active", "modifiers_held", "endpoint_changed", "output_no_volume", "output_switch_unsupported", "mic_unreadable", "duplicate_mismatch", "send_blocked",
            "rec_denied", "rec_timeout", "rec_os_combo", "rec_modifier_only", "rate_limited", "link_needed",
            "link_off", "app_closed", "link_closed", "observing", "studio_off", "not_recording", "no_camera", "record_paused", "working", "choice_gone",
        )
    }
}
