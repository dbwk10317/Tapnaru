package deck.dev

import deck.core.*
import deck.host.HostServer
import deck.host.SimPc
import deck.host.Seen
import kotlinx.serialization.json.*
import mockwebserver3.Dispatcher
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import mockwebserver3.RecordedRequest
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.Buffer
import java.io.File
import java.net.InetAddress
import java.security.KeyFactory
import java.security.KeyPairGenerator
import java.security.PrivateKey
import java.security.Signature
import java.security.spec.ECGenParameterSpec
import java.security.spec.PKCS8EncodedKeySpec
import java.util.Base64
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CopyOnWriteArraySet
import java.util.concurrent.locks.ReentrantLock
import java.util.logging.Level
import java.util.logging.Logger
import kotlin.concurrent.withLock
import kotlin.random.Random

/**
 * 안드로이드 없이 도는 태블릿 한 대. 엔진, 저장, 통신이 모두 앱과 같은 코드다.
 *
 *     dev <자료 폴더> [화면 포트] [sim]
 *
 * 화면은 http://127.0.0.1:<포트>/index.html?dev=<포트> 에서 연다(ui/dist/dev/deck). sim을 주면 흉내 낸 두 컴퓨터를 함께 켠다.
 * 표준 입력의 한 줄이 부탁 하나(JSON)이고 표준 출력의 한 줄이 답이다. 이 PC 안의 컴퓨터에만 붙는다.
 */
fun main(args: Array<String>) {
    val folder = File(args[0]).also { it.mkdirs() }
    val lock = ReentrantLock()
    val state = LinkedHashMap<String, JsonElement>()
    val results = LinkedHashMap<String, JsonElement>()
    val pages = CopyOnWriteArraySet<WebSocket>()
    val key = key(File(folder, "key"))
    val me = object : Identity {
        override val id = "tablet-dev"; override val publicKey: ByteArray = key.second
        override fun sign(data: ByteArray): ByteArray = Signature.getInstance("SHA256withECDSA").run { initSign(key.first); update(data); sign() }
    }
    lateinit var runner: Runner
    val device = object : Device {
        @Volatile var explore = false
        override val meta get() = Meta("Deck", "1.0.0", "live", "Tablet", true, Insets(), explore)
        override fun now() = System.nanoTime() / 1_000_000
        override fun wall() = System.currentTimeMillis()
        override fun random() = java.util.UUID.randomUUID().toString()
        override fun show(message: String) {
            val o = Json.parseToJsonElement(message).jsonObject
            lock.withLock {
                when (o["m"]?.jsonPrimitive?.content) { "state" -> state.putAll(o.getValue("patch").jsonObject); "result" -> results[o.getValue("ref").jsonPrimitive.content] = o }
            }
            pages.forEach { val _ = it.send(message) }
        }
        override fun prefs(prefs: Prefs) {}
        override fun linked(on: Boolean) {}
        override fun scan(on: Boolean) {}
        override fun search(on: Boolean) {}
        override fun exportFile(name: String) = runner.export { text -> if (text != null) { File(folder, name).writeText(text); runner.exported(true) } }
        override fun importFile() {}
    }
    runner = Runner(me, OkDialer(), Store(File(folder, "store")), device, { Thread(it, "engine").apply { isDaemon = true } }, { it.printStackTrace() })
    runner.start()

    // 화면은 개발용으로 묶은 것(ui/dist/dev)을 그대로 준다.
    Logger.getLogger(MockWebServer::class.java.name).level = Level.WARNING
    val ui = File(System.getProperty("ui") ?: "../ui/dist/dev/deck")
    val server = MockWebServer()
    server.dispatcher = object : Dispatcher() {
        override fun dispatch(request: RecordedRequest): MockResponse {
            val path = request.url.encodedPath.removePrefix("/")
            if (path == "deck") return MockResponse.Builder().webSocketUpgrade(object : WebSocketListener() {
                override fun onOpen(webSocket: WebSocket, response: Response) { pages += webSocket }
                override fun onMessage(webSocket: WebSocket, text: String) = runner.intent(text)
                override fun onClosing(webSocket: WebSocket, code: Int, reason: String) { pages -= webSocket; val _ = webSocket.close(1000, null) }
                override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) { pages -= webSocket }
            }).build()
            if (path.startsWith("icon/") || path.startsWith("shot/")) return runner.picture(path)?.let { MockResponse.Builder().body(Buffer().write(it)).addHeader("Content-Type", if (path.endsWith(".png")) "image/png" else "image/jpeg").build() } ?: MockResponse(code = 404)
            val file = File(ui, path).canonicalFile
            if (!file.path.startsWith(ui.canonicalPath) || !file.isFile) return MockResponse(code = 404)
            val type = mapOf("html" to "text/html; charset=utf-8", "js" to "text/javascript; charset=utf-8", "css" to "text/css; charset=utf-8", "otf" to "font/otf", "webp" to "image/webp")[file.extension] ?: "text/plain"
            return MockResponse.Builder().body(Buffer().write(file.readBytes())).addHeader("Content-Type", type).build()
        }
    }
    server.start(InetAddress.getByName("127.0.0.1"), args.getOrNull(1)?.toInt() ?: 0)

    /** 녹화 말고도 그 컴퓨터가 하고 있는 일 */
    val work = ConcurrentHashMap<String, List<Job>>()
    fun sim(id: String, os: String, name: String): Pair<SimPc, HostServer> {
        val pc = SimPc(id, os, name, device::now, Random(1)).apply { desktopSpeaker = true }; val host = HostServer(pc)
        pc.addresses = listOf("127.0.0.1:${host.port}")
        // 녹화를 켜면 진짜 연동처럼 작업으로도 알린다.
        var since: Long? = null
        pc.touched = { host.post {
            val on = pc.live.items["record"]?.on == true; if (!on) since = null else if (since == null) since = device.now()
            val recording = since?.let { listOf(Job("obs:record", "OBS Studio", "record", if (pc.live.items["pause"]?.on == true) "paused" else "running", null, null, "percent", device.now() - it, 0)) }
            live(pc.live); changed(); observed(recording.orEmpty() + work[os].orEmpty(), emptyList())
        } }
        // 지어낸 사용량
        host.on { usage(listOf(
            Agent("claude", 40_000, listOf(Agent.Limit(300, null, 45, 9_600_000), Agent.Limit(10_080, null, 6, 540_000_000))), Agent("codex", 60_000, listOf(Agent.Limit(10_080, null, 10, 590_000_000))),
            Agent("gemini", 50_000, listOf(Agent.Limit(300, null, 88, 4_300_000), Agent.Limit(10_080, null, 3, 500_000_000))),
        )) }
        return pc to host
    }
    val computers = if (args.getOrNull(2) == "sim") mapOf("windows" to sim("host-desk", "windows", "작업실 PC"), "macos" to sim("host-book", "macos", "MacBook")) else emptyMap()
    val named = HashMap<String, SimPc.Window>()
    println(buildJsonObject { put("port", server.port) })

    while (true) {
        val o = Json.parseToJsonElement(readlnOrNull() ?: break).jsonObject
        fun text(name: String) = o.getValue(name).jsonPrimitive.content
        val on = computers[o["os"]?.jsonPrimitive?.content]
        val answer: JsonElement = when (text("do")) {
            "ui" -> { runner.intent(o.getValue("intent").toString()); JsonNull }
            "scan" -> { runner.scanned(text("text")); JsonNull }
            // 같은 네트워크에서 찾은 것처럼 건넨다. QR의 비밀은 빼고 준다.
            "found" -> { runner.found(listOfNotNull(Invite.parse(text("text"))?.copy(spki = null, token = null))); JsonNull }
            "state" -> lock.withLock { JsonObject(state.toMap()) }
            "results" -> lock.withLock { JsonObject(results.toMap()) }
            "invite" -> JsonPrimitive(on!!.second.on { openPairing() })
            "match" -> { on!!.second.on { match(true) }; JsonNull }
            // 흉내 낸 컴퓨터의 맨 앞 앱을 바꾼다. link가 on이고 mode가 없으면 연동은 됐지만 모드를 아직 모르는 때다. window로 이름을 붙인 창은 다시 부르면 그 창이 다시 온다.
            "app" -> {
                fun may(name: String) = o[name]?.jsonPrimitive?.contentOrNull
                fun make() = SimPc.Window(text("ref"), text("name"), may("pack"))
                val w = may("window")?.let { named.getOrPut("${text("os")} ${text("ref")} $it", ::make) } ?: make()
                on!!.second.on {
                    if (o["install"]?.jsonPrimitive?.boolean == true && on.first.installed.none { it.ref == w.ref }) {
                        on.first.installed += Seen(w.ref, w.name, w.pack, false)
                        appsChanged()
                    }
                    w.link = may("link") ?: "none"; w.mode = may("mode"); val _ = on.first.open(w); changed()
                }; JsonNull
            }
            // 흉내 낸 OBS. scenes를 주면 그 장면들로 켜고, running이 false면 꺼진 OBS다. pictures는 장면마다 보일 그림 파일이다.
            "obs" -> {
                val names = o["scenes"]?.jsonArray?.map { it.jsonPrimitive.content }; val files = o["pictures"]?.jsonArray?.map { Base64.getEncoder().encodeToString(File(it.jsonPrimitive.content).readBytes()) }
                on!!.second.on {
                    val pc = on.first
                    if (names != null) pc.obs(*names.toTypedArray(), running = o["running"]?.jsonPrimitive?.booleanOrNull != false)
                    if (files != null) pc.scenery = { ref -> pc.live.list.indexOfFirst { it.ref == ref }.takeIf { it >= 0 && files.isNotEmpty() }?.let { files[it % files.size] } }
                    live(pc.live); changed(); appsChanged()
                }; JsonNull
            }
            // 흉내 낸 컴퓨터가 실제로 실행한 것
            "sent" -> on!!.second.on { JsonArray(on.first.executed.map { e -> buildJsonObject { put("action", e.action); put("via", e.via); put("chord", e.chord); put("app", e.app); e.args?.let { a -> put("ref", a.ref); put("on", a.on) } } }) }
            // 흉내 낸 컴퓨터의 사정. 적은 것만 바꾼다. front가 null이면 앞에 창이 없고, text면 글자를 적는 중이고, slow면 답을 모아 두었다가 false가 될 때 한꺼번에 준다.
            "pc" -> on!!.second.on {
                val pc = on.first; fun flag(name: String) = o[name]?.jsonPrimitive?.boolean
                if ("front" in o) pc.front = null
                flag("text")?.let { pc.text = it }; flag("ime")?.let { pc.ime = it }; flag("refuse")?.let { pc.refuse = it }; flag("stuck")?.let { pc.stuck = it }; flag("receiver")?.let { pc.receiver = it }
                if ("lock" in o) pc.lock = o.getValue("lock").jsonPrimitive.contentOrNull
                o["held"]?.jsonArray?.let { keys -> pc.held = keys.map { it.jsonPrimitive.content } }
                o["screen"]?.jsonPrimitive?.content?.let { pc.screenState = it }
                flag("slow")?.let { pc.slow = it; if (!it) { val late = pc.late.toList(); pc.late.clear(); late.forEach { done -> done() } } }
                changed(); JsonNull
            }
            // 그 컴퓨터에서 직접 바꾼 소리. 적은 것만 바꾼다. silent면 정해진 기본 출력이 없고, switchable이면 태블릿에서 고를 수 있다.
            "sound" -> on!!.second.on {
                val pc = on.first; fun flag(name: String) = o[name]?.jsonPrimitive?.boolean
                o["volume"]?.jsonPrimitive?.int?.let { pc.volume = it }; flag("muted")?.let { pc.muted = it }; flag("mic")?.let { pc.micLive = it }; flag("silent")?.let { pc.silent = it }; flag("switchable")?.let { pc.switchable = it }; flag("headset")?.let { pc.headset = it }; o["output"]?.jsonPrimitive?.content?.let(pc::pick)
                changed(); JsonNull
            }
            // 에이전트의 사용량과 하고 있는 일. 모양은 protocol.ts의 Agent, Job과 같다.
            "usage" -> { val agents = Json.decodeFromJsonElement<List<Agent>>(o.getValue("agents")); on!!.second.on { usage(agents) }; JsonNull }
            "jobs" -> { work[text("os")] = Json.decodeFromJsonElement<List<Job>>(o.getValue("jobs")); on!!.first.touched(); JsonNull }
            // 사용자가 그 컴퓨터의 키보드로 누른 단축키. 기록하는 중이 아니면 아무 일도 없다. chord가 null이면 거절이다.
            "recorded" -> on!!.second.on { val chord = o["chord"]?.jsonPrimitive?.contentOrNull; if (chord == null) { recordDenied(); JsonNull } else JsonPrimitive(recorded(chord)) }
            // 태블릿의 사정. 네트워크, 화면 읽기 프로그램, 사용자가 고른 파일의 글
            "net" -> { runner.network(o.getValue("on").jsonPrimitive.boolean); JsonNull }
            "explore" -> { device.explore = o.getValue("on").jsonPrimitive.boolean; runner.metaChanged(); JsonNull }
            "import" -> { runner.imported(text("text")); JsonNull }
            else -> JsonPrimitive("모르는 부탁")
        }
        println(buildJsonObject { put("r", answer) })
    }
    runner.stop(); computers.values.forEach { it.second.close() }; server.close()
}

private fun key(file: File): Pair<PrivateKey, ByteArray> {
    if (!file.exists()) {
        val k = KeyPairGenerator.getInstance("EC").run { initialize(ECGenParameterSpec("secp256r1")); generateKeyPair() }
        file.writeBytes(k.private.encoded); File(file.path + ".pub").writeBytes(k.public.encoded)
    }
    return KeyFactory.getInstance("EC").generatePrivate(PKCS8EncodedKeySpec(file.readBytes())) to File(file.path + ".pub").readBytes()
}
