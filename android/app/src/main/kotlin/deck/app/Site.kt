package deck.app

import android.content.res.AssetManager
import android.net.Uri
import android.webkit.WebResourceResponse
import java.io.ByteArrayInputStream
import java.io.IOException
import java.io.InputStream

/**
 * 앱에 든 화면 파일과 컴퓨터가 보낸 그림을 https 주소로 내어 준다. 화면이 부르는 모든 주소가 여기로 오고, 여기에 없는 것은 없다고 답한다.
 * 그래서 화면에서는 어떤 말도 네트워크로 나가지 않는다. 여러 스레드에서 부른다.
 */
class Site(private val assets: AssetManager, private val picture: (String) -> ByteArray?) {
    fun answer(url: Uri): WebResourceResponse {
        val path = url.path?.removePrefix("/").orEmpty()
        if (url.scheme == "https" && url.encodedAuthority == HOST && url.encodedQuery == null && url.encodedFragment == null &&
            path.isNotEmpty() && '\\' !in path && path.split('/').none { it.isEmpty() || it == "." || it == ".." }) {
            val sent = SENT[path.substringBefore('/')]
            if (sent != null) picture(path)?.let { return found(sent, null, ByteArrayInputStream(it)) }
            else TYPES[path.substringAfterLast('.')]?.let { type ->
                try { return found(type, "utf-8".takeIf { type.startsWith("text/") }, assets.open("ui/$path")) } catch (_: IOException) {}
            }
        }
        return WebResourceResponse("text/plain", "utf-8", 404, "Not Found", emptyMap(), ByteArrayInputStream(ByteArray(0)))
    }
    private fun found(type: String, encoding: String?, body: InputStream) = WebResourceResponse(type, encoding, 200, "OK", mapOf("X-Content-Type-Options" to "nosniff", "Cache-Control" to "no-store"), body)

    companion object {
        /** 구글이 앱 안의 화면에 쓰라고 비워 둔 이름. 실제 서버가 없다. */
        private const val HOST = "appassets.androidplatform.net"
        const val ORIGIN = "https://$HOST"
        const val START = "$ORIGIN/index.html"
        fun isOrigin(uri: Uri) = uri.scheme == "https" && uri.encodedAuthority == HOST &&
            uri.encodedQuery == null && uri.encodedFragment == null && (uri.encodedPath.isNullOrEmpty() || uri.encodedPath == "/")
        /** 앱 그림과 장면 그림 */
        private val SENT = mapOf("icon" to "image/png", "shot" to "image/jpeg")
        private val TYPES = mapOf("html" to "text/html", "js" to "text/javascript", "css" to "text/css", "otf" to "font/otf", "webp" to "image/webp")
    }
}
