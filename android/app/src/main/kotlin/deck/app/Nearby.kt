package deck.app

import android.content.Context
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.util.Log
import deck.core.Invite
import java.net.Inet4Address
import java.util.concurrent.ScheduledThreadPoolExecutor
import java.util.concurrent.TimeUnit

/**
 * 같은 네트워크에서 컴퓨터 프로그램을 찾는다(mDNS, _deckhost._tcp).
 *
 * 여기서 얻는 이름과 주소는 찾아가는 단서일 뿐이다. 누구나 흉내 낼 수 있으므로 신원은 연결한 뒤 지문과 여섯 자리로 확인한다.
 */
class Nearby(context: Context, private val found: (List<Invite>) -> Unit) {
    private val nsd = context.getSystemService(NsdManager::class.java)
    /** 아래의 모든 것을 차례로 처리한다. */
    private val queue = ScheduledThreadPoolExecutor(1) { Thread(it, "nearby") }
    private var search: Search? = null

    fun search(on: Boolean) = queue.execute { if (on != (search != null)) { search?.stop(); search = null; if (on) begin() } }
    private fun begin() { val s = Search(); search = s; s.start() }

    private inner class Search : NsdManager.DiscoveryListener {
        private val seen = LinkedHashMap<String, Watch>()
        private var last: List<Invite>? = null
        private val current get() = search === this

        /** 지난번에 찾은 것은 그 사이에 떠났을 수 있다. 비우고 시작한다. */
        fun start() {
            publish()
            try { nsd.discoverServices("_deckhost._tcp", NsdManager.PROTOCOL_DNS_SD, null, queue, this) } catch (e: RuntimeException) { failed(e) }
        }
        fun stop() {
            for (w in seen.values) w.stop()
            try { nsd.stopServiceDiscovery(this) } catch (_: IllegalArgumentException) {}          // 시작하지 못한 찾기는 멈출 것도 없다.
        }
        /** 기기의 찾기 기능이 바쁘거나 막 다시 시작했다. 잠시 뒤 새로 시작한다. */
        private fun failed(why: Any) {
            Log.w("Deck", "찾기를 시작하지 못했다: $why")
            val _ = queue.schedule({ if (current) { for (w in seen.values) w.stop(); begin() } }, 5, TimeUnit.SECONDS)
        }
        fun publish() {
            val list = seen.values.mapNotNull { it.invite }
            if (current && list != last) { last = list; found(list) }
        }

        override fun onDiscoveryStarted(serviceType: String) {}
        override fun onDiscoveryStopped(serviceType: String) {}
        override fun onStartDiscoveryFailed(serviceType: String, errorCode: Int) = failed(errorCode)
        override fun onStopDiscoveryFailed(serviceType: String, errorCode: Int) {}
        /** 와이파이와 유선에 함께 붙어 있으면 같은 이름이 네트워크마다 따로 온다. */
        private fun key(info: NsdServiceInfo) = "${info.serviceName}@${info.network}"
        override fun onServiceFound(serviceInfo: NsdServiceInfo) {
            val key = key(serviceInfo)
            if (current && seen.size < MOST && key !in seen) seen[key] = Watch(this).also { it.start(serviceInfo) }
        }
        override fun onServiceLost(serviceInfo: NsdServiceInfo) { seen.remove(key(serviceInfo))?.stop(); publish() }
    }

    /** 찾은 것 하나의 주소를 지켜본다. */
    private inner class Watch(private val search: Search) : NsdManager.ServiceInfoCallback {
        var invite: Invite? = null; private set
        private var on = false

        fun start(info: NsdServiceInfo) { on = true; try { nsd.registerServiceInfoCallback(info, queue, this) } catch (_: RuntimeException) { on = false } }
        fun stop() { if (on) { on = false; try { nsd.unregisterServiceInfoCallback(this) } catch (_: IllegalArgumentException) {} } }

        override fun onServiceInfoCallbackRegistrationFailed(errorCode: Int) { on = false }
        override fun onServiceInfoCallbackUnregistered() {}
        override fun onServiceUpdated(serviceInfo: NsdServiceInfo) {
            fun text(key: String) = serviceInfo.attributes[key]?.toString(Charsets.UTF_8).orEmpty()
            val host = text("h")
            val addresses = serviceInfo.hostAddresses.filterIsInstance<Inet4Address>().map { "${it.hostAddress}:${serviceInfo.port}" }
            invite = if (text("v") != "1" || host.isEmpty() || addresses.isEmpty()) null else Invite(host, text("n"), if (text("o") == "macos") "macos" else "windows", addresses, null, null)
            search.publish()
        }
        override fun onServiceLost() { invite = null; search.publish() }
    }

    /** 한 집에 이보다 많이 있을 일은 없다. 옆 기기가 이름을 쏟아 내도 여기까지만 본다. */
    private companion object { const val MOST = 32 }
}
