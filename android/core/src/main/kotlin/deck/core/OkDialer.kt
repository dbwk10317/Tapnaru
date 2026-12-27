package deck.core

import okhttp3.ConnectionSpec
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import java.net.InetAddress
import java.net.Proxy
import java.net.SocketException
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import javax.net.SocketFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager

/**
 * 실제 연결. 상대는 등록할 때 받은 공개키 지문(pin)으로만 믿는다. 인증 기관, 이름, 유효 기간은 보지 않는다.
 * 사건은 통신 스레드에서 온 순서대로 알린다. 엔진의 스레드로 옮기는 일은 [Runner]가 맡는다.
 *
 * sockets는 걸 때마다 부른다. 안드로이드는 와이파이에 묶인 것을 준다. 인터넷이 없는 와이파이에서도 셀룰러로 새지 않는다.
 */
class OkDialer(private val sockets: () -> SocketFactory = { SocketFactory.getDefault() }) : Dialer {
    private val base = OkHttpClient.Builder()
        .protocols(listOf(Protocol.HTTP_1_1)).proxy(Proxy.NO_PROXY)
        .connectionSpecs(listOf(ConnectionSpec.RESTRICTED_TLS))
        .followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)
        .connectTimeout(TIMEOUT, TimeUnit.MILLISECONDS).readTimeout(PATIENCE, TimeUnit.MILLISECONDS).writeTimeout(TIMEOUT, TimeUnit.MILLISECONDS)
        .webSocketCloseTimeout(1, TimeUnit.SECONDS)
        .hostnameVerifier { _, _ -> true }                       // 신원은 이름이 아니라 지문이다. [Pin]이 본다.
        .build()

    override fun dial(address: String, pin: String?, events: SocketEvents): Socket {
        val trust = Pin(pin)
        // 걸 때마다 새로 만든다. 앞 연결의 TLS 세션을 이어 쓰면 인증서 확인을 건너뛰기 때문이다.
        val tls = SSLContext.getInstance("TLS").apply { init(null, arrayOf(trust), null) }
        val client = base.newBuilder().socketFactory(Quick(sockets())).sslSocketFactory(tls.socketFactory, trust).build()
        val request = Request.Builder().url("https://$address/v1").header("Sec-WebSocket-Protocol", PROTOCOL).build()
        return Line(trust, events).also { it.wire = client.newWebSocket(request, it) }
    }

    /** 인증서의 공개키 지문이 pin과 같을 때만 믿는다. pin이 없으면 지문을 적어 두기만 한다. */
    private class Pin(private val pin: String?) : X509TrustManager {
        @Volatile var seen: String? = null
        override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
            val spki = Proof.hash(chain?.firstOrNull()?.publicKey?.encoded ?: throw CertificateException("인증서가 없다"))
            if (pin != null && pin != spki) throw CertificateException("등록한 컴퓨터가 아니다")
            seen = spki
        }
        override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) = throw CertificateException()
        override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
    }

    private class Line(private val trust: Pin, private val events: SocketEvents) : WebSocketListener(), Socket {
        lateinit var wire: WebSocket
        private val over = AtomicBoolean()
        @Volatile private var open = false

        override fun onOpen(webSocket: WebSocket, response: Response) {
            val spki = trust.seen
            if (spki == null || response.header("Sec-WebSocket-Protocol") != PROTOCOL) { webSocket.cancel(); end(); return }
            open = true
            if (!over.get()) events.opened(spki)
        }
        override fun onMessage(webSocket: WebSocket, text: String) { if (!over.get()) events.text(text) }
        /** 이진 프레임은 규약에 없다. */
        override fun onMessage(webSocket: WebSocket, bytes: ByteString) { webSocket.cancel(); end() }
        override fun onClosing(webSocket: WebSocket, code: Int, reason: String) { val _ = webSocket.close(1000, null); end() }
        override fun onClosed(webSocket: WebSocket, code: Int, reason: String) = end()
        override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) = end()
        private fun end() { if (!over.getAndSet(true)) events.closed() }

        override fun send(text: String) { val _ = wire.send(text) }
        /** 이미 보낸 말은 마저 보내고 닫는다. 아직 잇는 중이면 그만둔다. */
        override fun close() { over.set(true); if (open) { val _ = wire.close(1000, null) } else wire.cancel() }
    }

    /** 모으지 않고 바로 보내는 소켓. 공유기가 급한 묶음으로 다루도록 표시한다. */
    private class Quick(private val plain: SocketFactory) : SocketFactory() {
        override fun createSocket(): java.net.Socket = plain.createSocket().apply {
            tcpNoDelay = true
            try { trafficClass = URGENT } catch (_: SocketException) {}
        }
        override fun createSocket(host: String?, port: Int) = throw UnsupportedOperationException()
        override fun createSocket(host: String?, port: Int, localHost: InetAddress?, localPort: Int) = throw UnsupportedOperationException()
        override fun createSocket(host: InetAddress?, port: Int) = throw UnsupportedOperationException()
        override fun createSocket(address: InetAddress?, port: Int, localAddress: InetAddress?, localPort: Int) = throw UnsupportedOperationException()
    }

    companion object {
        const val PROTOCOL = "deck.1"
        private const val TIMEOUT = 2000L
        /** 받아 준 컴퓨터의 답을 기다리는 시간. 언제 접을지는 [Peer]와 [Pairing]이 정한다. 그보다 먼저 끊지 않을 만큼 길다. */
        private const val PATIENCE = 15_000L
        /** DSCP EF. 와이파이에서 영상·음성과 같은 줄에 선다. */
        private const val URGENT = 0xB8
    }
}
