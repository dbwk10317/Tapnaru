package deck.host

import deck.core.*
import kotlinx.serialization.json.*
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import org.junit.jupiter.api.AfterEach
import org.junit.jupiter.api.Tag
import org.junit.jupiter.api.io.TempDir
import org.junit.jupiter.api.parallel.Execution
import org.junit.jupiter.api.parallel.ExecutionMode
import java.io.File
import java.security.KeyPairGenerator
import java.security.Signature
import java.security.spec.ECGenParameterSpec
import java.util.concurrent.CompletableFuture
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.TimeUnit
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock
import kotlin.random.Random
import kotlin.test.*

/** 진짜 TLS 소켓, 진짜 스레드, 진짜 시간 위에서 같은 태블릿과 같은 컴퓨터를 잇는다. 실제로 기다리는 시간이 길어 함께 돌린다. timing이 붙은 것은 나머지가 끝난 뒤 혼자 돈다. */
@Execution(ExecutionMode.CONCURRENT)
class NetTest {
    @TempDir lateinit var dir: File
    private val open = ArrayList<AutoCloseable>()
    @AfterEach fun clean() = open.reversed().forEach { it.close() }

    private fun now() = System.nanoTime() / 1_000_000

    /** 시험이 부리는 컴퓨터. 기준 구현이거나, lab을 정하면 다른 언어로 만든 진짜 서버다. */
    private abstract inner class Computer(val id: String) : AutoCloseable {
        abstract val port: Int
        /** TLS와 웹소켓까지 이어진 횟수 */
        abstract val lines: Int
        abstract val executed: Int
        abstract fun invite(): String
        abstract fun hub(on: Boolean)
        abstract fun volume(value: Int)
        abstract fun blender()
        /** 끈 컴퓨터를 같은 주소에서 다시 켠다. same이 거짓이면 인증서만 다르고 나머지는 모두 아는 컴퓨터다. */
        abstract fun again(same: Boolean): Computer
    }
    private inner class Reference(id: String, private val os: String, private val name: String, private val certificate: HeldCertificate = HostServer.identity(), port: Int = 0, saved: HostSaved = HostSaved()) : Computer(id) {
        @Volatile private var saved = saved
        private val sim = SimPc(id, os, name, ::now, Random(1))
        private val server = HostServer(sim, certificate, port, saved) { this.saved = it }
        init { sim.addresses = listOf("127.0.0.1:${server.port}"); sim.touched = { server.changed() } }
        private fun change(work: SimPc.() -> Unit) = server.on { sim.work(); changed(); appsChanged() }
        override val port = server.port
        override val lines get() = server.lines
        override val executed get() = server.on { sim.executed.size }
        override fun invite() = server.on { openPairing() }
        override fun hub(on: Boolean) = change { hub = on; seenHub = on }
        override fun volume(value: Int) = change { volume = value }
        override fun blender() = change { val _ = open(SimPc.Window("$os:blender", "Blender", "blender")) }
        override fun again(same: Boolean) = Reference(id, os, name, if (same) certificate else HostServer.identity(), port, saved).also { open += it }
        override fun close() = server.close()
    }
    /** 프로그램 하나를 띄우고 한 줄씩 주고받는다. */
    private inner class Lab(private val exe: List<String>, id: String, private val os: String, private val name: String, private val key: String, private val folder: File, port: Int = 0) : Computer(id) {
        private val process: Process = ProcessBuilder(exe + listOf(id, os, name, folder.path, key, "$port")).redirectError(ProcessBuilder.Redirect.INHERIT).start()
        private val input = process.outputStream.bufferedWriter(); private val output = process.inputStream.bufferedReader()
        override val port = Json.parseToJsonElement(output.readLine()).jsonObject.getValue("port").jsonPrimitive.int
        private fun ask(what: String, vararg fields: Pair<String, JsonPrimitive>): JsonElement = synchronized(this) {
            input.write(buildJsonObject { put("do", what); for ((k, v) in fields) put(k, v) }.toString()); input.newLine(); input.flush()
            Json.parseToJsonElement(output.readLine()).jsonObject.getValue("r")
        }
        private fun tell(what: String, vararg fields: Pair<String, JsonPrimitive>) = assertEquals(JsonNull, ask(what, *fields))
        override val lines get() = ask("count").jsonObject.getValue("lines").jsonPrimitive.int
        override val executed get() = ask("executed").jsonArray.size
        override fun invite() = ask("pair").jsonPrimitive.content
        override fun hub(on: Boolean) = tell("hub", "on" to JsonPrimitive(on))
        override fun volume(value: Int) = tell("volume", "value" to JsonPrimitive(value))
        override fun blender() = tell("open", "ref" to JsonPrimitive("$os:blender"), "name" to JsonPrimitive("Blender"), "pack" to JsonPrimitive("blender"))
        override fun again(same: Boolean): Computer {
            val there = if (same) folder else File(dir, "copy${open.size}").also { folder.copyRecursively(it) }
            return Lab(exe, id, os, name, if (same) key else "$key-x", there, port).also { open += AutoCloseable(it::forget) }
        }
        override fun close() { if (process.isAlive) { input.close(); if (!process.waitFor(5, TimeUnit.SECONDS)) { val _ = process.destroyForcibly().waitFor() } } }
        fun forget() { close(); val _ = ProcessBuilder(exe + listOf("forget", key)).start().waitFor(5, TimeUnit.SECONDS) }
    }
    private fun computer(id: String, os: String, name: String): Computer = when (val exe = System.getProperty("lab")) {
        null -> Reference(id, os, name).also { open += it }
        else -> Lab(exe.split('|'), id, os, name, "deck-lab-${java.util.UUID.randomUUID()}", File(dir, id)).also { open += AutoCloseable(it::forget) }
    }

    /** 화면과 기기 노릇. 엔진의 스레드가 부르고 시험의 스레드가 읽는다. */
    private inner class Tablet(name: String = "t") : AutoCloseable {
        private val lock = ReentrantLock()
        private val shown = lock.newCondition()
        val screen = Screen(::now)
        val crashes = CopyOnWriteArrayList<Throwable>()
        /** 다음 그림에서 엔진을 망가뜨린다. */
        @Volatile var poison = false
        private val key = KeyPairGenerator.getInstance("EC").run { initialize(ECGenParameterSpec("secp256r1")); generateKeyPair() }
        private val me = object : Identity {
            override val id = "tablet-$name"; override val publicKey: ByteArray = key.public.encoded
            override fun sign(data: ByteArray): ByteArray = Signature.getInstance("SHA256withECDSA").run { initSign(key.private); update(data); sign() }
        }
        private val device = object : Device {
            override val meta = Meta("Deck", "1.0.0", "live", "Tablet", true, Insets())
            override fun now() = this@NetTest.now()
            override fun wall() = System.currentTimeMillis()
            override fun random() = java.util.UUID.randomUUID().toString()
            override fun show(message: String) { if (poison) { poison = false; error("일부러 낸 오류") }; lock.withLock { screen.receive(message); shown.signalAll() } }
            override fun prefs(prefs: Prefs) {}
            override fun linked(on: Boolean) {}
            override fun scan(on: Boolean) {}
            override fun search(on: Boolean) {}
            override fun exportFile(name: String) {}
            override fun importFile() {}
        }
        val runner = Runner(me, OkDialer(), Store(File(dir, name)), device, { Thread(it, "engine").apply { isDaemon = true } }, crashes::add)
        init { open += this; runner.start(); ui("ready") }
        override fun close() = runner.stop()

        fun ui(t: String, vararg fields: Pair<String, Any>) = runner.intent(buildJsonObject { put("t", t); for ((k, v) in fields) put(k, when (v) { is Boolean -> JsonPrimitive(v); is Number -> JsonPrimitive(v); else -> JsonPrimitive("$v") }) }.toString())
        fun <T> look(read: Screen.() -> T): T = lock.withLock { screen.read() }
        /** 얼마나 빨리 되는지는 timing이 따로 잰다. 다른 시험과 함께 돌아 붐비면 인사가 몇 초씩 늘어지므로 여기서는 넉넉히 기다린다. */
        fun wait(what: String, limit: Long = 25_000, done: Screen.() -> Boolean): Long {
            val from = System.nanoTime(); val end = from + limit * 1_000_000
            lock.withLock {
                while (!(try { screen.done() } catch (_: NoSuchElementException) { false })) {
                    val left = (end - System.nanoTime()) / 1_000_000
                    if (left <= 0) fail("$what: ${try { "${screen.route} ${screen.hosts} ${screen.setup.pairing}" } catch (_: NoSuchElementException) { "화면 없음" }}")
                    val _ = shown.await(left, TimeUnit.MILLISECONDS)
                }
            }
            return (System.nanoTime() - from) / 1_000_000
        }
        private var refs = 0
        fun press(action: String): Int { val ref = ++refs; val s = look { slot(action) }; ui("press", "ref" to ref, "cell" to s.cell, "token" to s.token, "gesture" to "tap"); return ref }
        fun result(ref: Int): Screen.Result { wait("결과") { ref in results }; return look { results.getValue(ref) } }
        /** 눌러서 실행한다. 시험 여럿이 함께 돌아 자격이 잠깐 끊기면 실행하지 않고 까닭을 말하는 것이 맞으므로 다시 누른다. */
        fun done(action: String): String {
            val end = now() + 8000
            while (true) {
                wait("누를 수 있음") { slot(action).state == "ready" }
                val r = result(press(action)); if (r.result != "cancelled") return r.result
                assertTrue(r.reason!!.code in setOf("lease_expired", "link_delayed", "route_lost", "settling", "link_lost", "expired") && now() < end, "${r.reason}")
            }
        }
        fun pair(c: Computer) {
            val invite = c.invite()
            ui("pair.scan"); runner.scanned(invite)
            wait("등록") { setup.pairing.step == "done" }; wait("연결") { hosts.any { it.id == c.id && it.link == "up" } }
        }
    }

    /** 시험할 컴퓨터의 운영체제. 앱의 이름표에 들어간다. */
    private val os = System.getProperty("os") ?: "windows"
    private fun desk() = computer("host-desk", os, "작업실")

    @Tag("timing") @Test fun `진짜 소켓에서 등록하고 명령을 보내고 답을 받는다`() {
        val pc = desk(); val t = Tablet()
        t.pair(pc); pc.blender(); t.ui("app.add", "hostId" to "host-desk", "ref" to "$os:blender")
        t.wait("배열") { route.target == "host-desk" && deck.app?.name?.ko == "Blender" && deck.slots.any { it.actionId == "blender.move" && it.state == "ready" } }
        val took = ArrayList<Double>()
        repeat(120) {
            val from = System.nanoTime(); val r = t.press("blender.move")
            assertEquals("sent", t.result(r).result.let { if (it == "done") "sent" else it })
            took += (System.nanoTime() - from) / 1e6
            Thread.sleep(27)
        }
        assertEquals(120, pc.executed)
        took.sort()
        println("누름부터 결과까지(같은 PC의 TLS): p50 %.2f ms · p95 %.2f ms · 최대 %.2f ms".format(took[60], took[114], took.last()))
        assertTrue(took[114] < 20, "p95 ${took[114]} ms")
    }

    @Test fun `지문이 다른 컴퓨터와는 한 마디도 나누지 않는다`() {
        val pc = desk(); val t = Tablet(); t.pair(pc)
        pc.close(); t.wait("끊김") { hosts.single().link != "up" }
        // 같은 주소에 인증서가 다른 컴퓨터가 있다. 나머지 정보는 모두 안다.
        val fake = pc.again(same = false)
        Thread.sleep(2500)
        assertNotEquals("up", t.look { hosts.single().link }); assertNull(t.look { route.target }); assertEquals(0, fake.lines, "TLS에서 이미 끊긴다")
        fake.close()
        // 진짜가 돌아오면 저절로 이어진다.
        val real = pc.again(same = true)
        t.wait("다시 연결") { hosts.single().link == "up" }
        // 이 시험들은 함께 돌아 붐빈다. 제때 인사를 마치지 못한 줄은 접고 한두 번 더 걸 수 있다. 이어진 뒤에는 새로 걸지 않는다.
        val lines = real.lines; assertTrue(lines <= 3, "$lines"); Thread.sleep(1500); assertEquals(lines, real.lines); assertEquals("up", t.look { hosts.single().link })
    }

    /** 규약을 모르는 상대. 인증서는 가리지 않는다. */
    private fun knock(pc: Computer, path: String = "/v1", vararg headers: Pair<String, String>, say: List<String> = emptyList()): Pair<Int, List<String>> {
        val trust = HandshakeCertificates.Builder().addInsecureHost("127.0.0.1").build()
        val client = OkHttpClient.Builder().sslSocketFactory(trust.sslSocketFactory(), trust.trustManager).hostnameVerifier { _, _ -> true }.build()
        val heard = CopyOnWriteArrayList<String>(); val code = CompletableFuture<Int>()
        val request = Request.Builder().url("https://127.0.0.1:${pc.port}$path").apply { for ((k, v) in headers) header(k, v) }.build()
        val _ = client.newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) { say.forEach { val _ = webSocket.send(it) } }
            override fun onMessage(webSocket: WebSocket, text: String) { heard += text }
            override fun onClosing(webSocket: WebSocket, code: Int, reason: String) { val _ = webSocket.close(1000, null) }
            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) { val _ = result(101) }
            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) { val _ = result(response?.code ?: 0) }
            private fun result(n: Int) = code.complete(n)
        })
        return code.get(8, TimeUnit.SECONDS) to heard
    }

    @Test fun `웹 페이지와 모르는 길은 받지 않고 형식이 틀리면 끊는다`() {
        val pc = desk(); val ours = "Sec-WebSocket-Protocol" to "deck.1"
        assertEquals(403, knock(pc, headers = arrayOf(ours, "Origin" to "https://example.com")).first)
        assertEquals(404, knock(pc, path = "/", ours).first); assertEquals(404, knock(pc).first)
        for (bad in listOf("[]", "{", "{\"t\":\"hello\"}", "{\"t\":7}", "x".repeat(5000))) {
            val (code, heard) = knock(pc, headers = arrayOf(ours), say = listOf(bad))
            assertEquals(101, code, bad.take(20)); assertEquals(1, heard.size, "challenge만 준다: $heard")
        }
        val (_, heard) = knock(pc, headers = arrayOf(ours), say = listOf("{\"t\":\"whatever\"}", "{\"t\":\"hello\",\"v\":[1,0],\"tablet\":\"tablet-t\",\"name\":\"x\",\"app\":\"1\",\"proof\":\"AAAA\"}"))
        assertTrue("\"unpaired\"" in heard.last(), "$heard")
    }

    @Tag("timing") @Test fun `컴퓨터를 고르면 1초 안에 새 컴퓨터를 제어한다`() {
        val a = desk(); val b = computer("host-mac0", "macos", "MacBook"); val t = Tablet()
        t.pair(a); t.pair(b)
        var here = a
        t.ui("route.pick", "hostId" to a.id)
        t.wait("제어") { route.target == "host-desk" }
        val took = ArrayList<Long>()
        repeat(System.getProperty("hops")?.toInt() ?: 8) {
            val to = if (here === a) b else a
            t.ui("route.pick", "hostId" to to.id)
            took += t.wait("이동", 3000) { route.target == to.id && deck.hostId == to.id }; here = to
        }
        println("컴퓨터를 고른 뒤 새 배열까지(실시간): ${took.sorted()}")
        assertTrue(took.max() < 1000, "$took")
    }

    @Test fun `엔진이 오류로 멈추면 연결을 모두 끊고 새로 시작한다`() {
        val pc = desk(); val t = Tablet(); t.pair(pc); pc.blender()
        t.wait("앱 목록") { library.hostId == "host-desk" && library.apps.any { it.ref == "$os:blender" } }
        t.ui("app.add", "hostId" to "host-desk", "ref" to "$os:blender")
        t.wait("배열") { route.target == "host-desk" && deck.app?.name?.ko == "Blender" && slot("blender.move").state == "ready" }
        t.poison = true
        pc.volume(61)
        val end = now() + 3000; while (t.crashes.isEmpty() && now() < end) Thread.sleep(5)
        assertEquals("일부러 낸 오류", t.crashes.single().message)
        t.wait("다시 제어") { route.target == "host-desk" && audio.output.volume == 61 && deck.app?.name?.ko == "Blender" }
        assertTrue(t.done("blender.move") in setOf("done", "sent"))
        assertEquals(1, pc.executed)
    }

    @Test fun `화면을 끄면 제어를 놓고 켜면 바로 돌아온다`() {
        val pc = desk(); val t = Tablet(); t.pair(pc); t.wait("제어") { route.target == "host-desk" }
        t.runner.visible(false); t.wait("놓음") { route.target == null }
        t.runner.visible(true); val back = t.wait("돌아옴") { route.target == "host-desk" }
        println("화면을 켠 뒤 제어까지: $back ms")
    }
}
