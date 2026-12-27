package deck.host

import deck.core.OkDialer
import deck.core.Proof
import deck.core.Socket
import mockwebserver3.Dispatcher
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import mockwebserver3.RecordedRequest
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import okio.ByteString
import java.net.InetAddress
import java.util.concurrent.Callable
import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.ScheduledFuture
import java.util.concurrent.ScheduledThreadPoolExecutor
import java.util.concurrent.TimeUnit
import java.util.logging.Level
import java.util.logging.Logger

/**
 * 기준 구현을 진짜 소켓에 올린다. TLS, 웹소켓, 스레드, 시간이 모두 실제와 같다. 시험과 개발에만 쓴다.
 * 상태는 [on]으로 이 컴퓨터의 스레드에서만 만진다.
 */
class HostServer(private val machine: Machine, private val certificate: HeldCertificate = identity(), port: Int = 0, saved: HostSaved = HostSaved(), save: (HostSaved) -> Unit = {}) : AutoCloseable {
    val spki = Proof.hash(certificate.keyPair.public.encoded)
    private val thread = ScheduledThreadPoolExecutor(1) { Thread(it, "host").apply { isDaemon = true } }.apply { removeOnCancelPolicy = true }
    private val server = MockWebServer()
    val port get() = server.port
    private val host = Host(machine, spki, saved, save)
    private var alarm: ScheduledFuture<*>? = null
    /** TLS와 웹소켓까지 이어진 횟수 */
    @Volatile var lines = 0; private set

    init {
        Logger.getLogger(MockWebServer::class.java.name).level = Level.WARNING
        server.useHttps(HandshakeCertificates.Builder().heldCertificate(certificate).build().sslSocketFactory())
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse = when {
                request.headers["Origin"] != null -> MockResponse(code = 403)
                request.url.encodedPath != "/v1" || request.headers["Sec-WebSocket-Protocol"] != OkDialer.PROTOCOL -> MockResponse(code = 404)
                else -> MockResponse.Builder().webSocketUpgrade(Line()).addHeader("Sec-WebSocket-Protocol", OkDialer.PROTOCOL).build()
            }
        }
        server.start(InetAddress.getByName("127.0.0.1"), port)
    }

    /** 이 컴퓨터의 스레드에서 하고 결과를 기다린다. */
    fun <T> on(work: Host.() -> T): T = thread.submit(Callable { host.work().also { plan() } }).get(10, TimeUnit.SECONDS)
    fun changed() = post { changed() }
    /** 이 컴퓨터의 스레드에서 하고 기다리지 않는다. 그 스레드에서 불러도 된다. */
    fun post(work: Host.() -> Unit) { try { thread.execute { host.work(); plan() } } catch (_: RejectedExecutionException) {} }
    private fun plan() {
        alarm?.cancel(false)
        alarm = host.wakeAt?.let { at -> thread.schedule({ host.tick(); plan() }, (at - machine.now()).coerceAtLeast(0), TimeUnit.MILLISECONDS) }
    }

    private inner class Line : WebSocketListener(), Socket {
        private lateinit var wire: WebSocket
        private var session: Host.Session? = null
        override fun onOpen(webSocket: WebSocket, response: Response) { wire = webSocket; post { lines++; session = connect(this@Line) } }
        override fun onMessage(webSocket: WebSocket, text: String) = post { session?.text(text) }
        override fun onMessage(webSocket: WebSocket, bytes: ByteString) = webSocket.cancel()
        override fun onClosing(webSocket: WebSocket, code: Int, reason: String) { val _ = webSocket.close(1000, null); post { session?.closed() } }
        override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) = post { session?.closed() }
        override fun send(text: String) { val _ = wire.send(text) }
        override fun close() { val _ = wire.close(1000, null) }
    }

    override fun close() { thread.shutdownNow(); server.close() }

    companion object { fun identity(): HeldCertificate = HeldCertificate.Builder().ecdsa256().commonName("deck").build() }
}
