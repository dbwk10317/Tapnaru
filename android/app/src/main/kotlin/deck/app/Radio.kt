package deck.app

import android.content.Context
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.net.wifi.WifiManager
import java.net.Inet4Address
import javax.net.SocketFactory

/**
 * 컴퓨터와 만나는 네트워크(와이파이 또는 유선).
 *
 * 인터넷이 없는 공유기라도 놓지 않고, 셀룰러나 VPN이 켜져 있어도 집 안 네트워크로 바로 건다.
 * 화면이 켜진 동안에는 와이파이가 다음 신호까지 잠드는 절전을 끈다. 켜 두면 받는 쪽이 수십~수백 ms씩 늦는다.
 */
class Radio(context: Context, private val changed: (Boolean) -> Unit) {
    private val manager = context.getSystemService(ConnectivityManager::class.java)
    private val lock = context.getSystemService(WifiManager::class.java).createWifiLock(WifiManager.WIFI_MODE_FULL_LOW_LATENCY, "deck:link").apply { setReferenceCounted(false) }
    @Volatile private var network: Network? = null

    /** 태블릿이 직접 연 핫스팟에 컴퓨터가 붙어 있으면 이런 네트워크가 없다. 그때는 기기가 정한 길로 건다. */
    val sockets: SocketFactory get() = network?.socketFactory ?: SocketFactory.getDefault()

    fun start() {
        changed(false)
        val request = NetworkRequest.Builder().addTransportType(NetworkCapabilities.TRANSPORT_WIFI).addTransportType(NetworkCapabilities.TRANSPORT_ETHERNET).build()
        manager.requestNetwork(request, object : ConnectivityManager.NetworkCallback() {
            private var addresses = emptySet<Inet4Address>()
            override fun onAvailable(network: Network) { this@Radio.network = network; addresses = emptySet(); changed(true) }
            /** 같은 네트워크에서 주소만 바뀌어도 앞의 연결은 쓸 수 없다. 곧바로 다시 걸게 한다. 컴퓨터와는 IPv4로만 만난다. IPv6의 임시 주소는 때때로 저절로 바뀐다. */
            override fun onLinkPropertiesChanged(network: Network, properties: LinkProperties) {
                if (network != this@Radio.network) return
                val next = properties.linkAddresses.mapNotNullTo(HashSet()) { it.address as? Inet4Address }
                if (addresses.isNotEmpty() && next != addresses) changed(true)
                addresses = next
            }
            override fun onLost(network: Network) { if (network == this@Radio.network) { this@Radio.network = null; changed(false) } }
        })
    }

    fun awake(on: Boolean) { if (on) lock.acquire() else if (lock.isHeld) lock.release() }
}
