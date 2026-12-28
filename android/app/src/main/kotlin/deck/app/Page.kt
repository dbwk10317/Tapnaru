package deck.app

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Color
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Log
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.webkit.JavascriptInterface
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.webkit.JavaScriptReplyProxy
import androidx.webkit.WebMessageCompat
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import androidx.webkit.WebViewRenderProcess
import androidx.webkit.WebViewRenderProcessClient

/**
 * 화면(ui/)을 그리는 WebView 하나. 앱에 든 파일만 연다.
 *
 * 그리는 프로세스는 기기가 메모리를 되찾으려고 없앨 수도 있고, 멎을 수도 있다. 그때는 새로 만든다. 연결과 배열은 엔진에 있어 그대로 이어진다.
 *
 * 화면이 한 말(said)은 메인 스레드에서도, 웹뷰의 뒤 스레드에서도 온다.
 */
class Page(private val frame: ViewGroup, private val site: Site, private val said: (String) -> Unit, private val drawn: () -> Unit) {
    private val main = Handler.createAsync(Looper.getMainLooper())
    private var view: WebView? = null
    private var reply: JavaScriptReplyProxy? = null
    private var ear: Ear? = null
    /** 첫 상태를 보냈다. */
    private var told = false
    /** 화면이 첫 모습을 정했다. 유리가 켜졌거나 평면으로 남는다. */
    private var settled = false
    private var shown = false
    private var paused = false
    private var ground = Color.TRANSPARENT
    private var clear = false
    private var falls = 0
    private var fellAt = 0L
    private val trails = Trails()

    fun open() { view = create().also { frame.addView(it, ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT); it.loadUrl(Site.START) } }
    fun close() { main.removeCallbacksAndMessages(null); drop() }
    private fun drop() { val old = view ?: return; view = null; reply = null; told = false; settled = false; ear?.close(); frame.removeView(old); old.destroy() }

    fun pause(on: Boolean) { paused = on; view?.let { if (on) it.onPause() else it.onResume() } }

    /** 아직 화면이 말을 걸지 않았으면 버린다. 화면은 뜨자마자 전체 상태를 달라고 한다. */
    @SuppressLint("RequiresFeature")                                           // 통로가 없는 WebView면 이 화면을 만들지 않는다. ready가 본다.
    fun show(message: String) {
        val to = reply ?: return
        to.postMessage(message)
        if (!told) { told = true; lift() }
    }
    fun settled() { settled = true; lift() }
    /** 유리까지 켜진 첫 화면이 실제로 그려지면 알린다. 평면에서 유리로 바뀌는 모습은 보이지 않는다. */
    private fun lift() {
        if (shown || !told || !settled) return
        shown = true
        view?.postVisualStateCallback(0, object : WebView.VisualStateCallback() { override fun onComplete(requestId: Long) = drawn() })
    }

    /** 화면 뒤에 보이는 바탕색. clear면 비워서 뒤의 카메라가 보이게 한다. */
    fun ground(color: Int, clear: Boolean) { ground = color; this.clear = clear; view?.setBackgroundColor(if (clear) Color.TRANSPARENT else color) }

    /** 뒤로 가기는 화면의 Escape와 같다. 열린 창을 하나 닫고, 닫을 것이 없으면 아무 일도 하지 않는다. */
    fun back() { view?.evaluateJavascript("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}))", null) }

    @SuppressLint("SetJavaScriptEnabled", "RequiresFeature")
    private fun create(): WebView = object : WebView(frame.context) {
        override fun dispatchTouchEvent(event: MotionEvent): Boolean { trace(event); return super.dispatchTouchEvent(event) }
    }.apply {
        // 오른쪽 손잡이(가운데 192dp)에서만 뒤로 가기 대신 공통 도구를 당긴다.
        addOnLayoutChangeListener { v, _, _, _, _, _, _, _, _ ->
            val dp = resources.displayMetrics.density
            val half = (96 * dp).toInt().coerceAtMost(v.height / 2)
            val middle = v.height / 2
            v.systemGestureExclusionRects = listOf(android.graphics.Rect(
                (v.width - (24 * dp).toInt()).coerceAtLeast(0), middle - half, v.width, middle + half,
            ))
        }
        setBackgroundColor(if (clear) Color.TRANSPARENT else ground)
        overScrollMode = View.OVER_SCROLL_NEVER
        isVerticalScrollBarEnabled = false; isHorizontalScrollBarEnabled = false
        isSoundEffectsEnabled = false                                          // 조작음은 Feel이 낸다.
        filterTouchesWhenObscured = true
        importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS
        with(settings) {
            javaScriptEnabled = true
            allowContentAccess = false
            allowFileAccess = false
            mixedContentMode = android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW
            javaScriptCanOpenWindowsAutomatically = false
            setGeolocationEnabled(false)
            setSupportZoom(false)
            textZoom = 100                                                     // 글자 크기는 앱의 설정으로 바꾼다. 기기의 글자 크기까지 곱하면 키 이름이 잘린다.
        }
        webViewClient = Client()
        val web = this
        WebViewCompat.addWebMessageListener(this, "deckNative", setOf(Site.ORIGIN)) { _, message, source, isMainFrame, proxy ->
            // 버린 화면이 앞서 한 말이 메인 스레드에 줄 서 있다가 새 화면이 뜬 뒤에 올 수 있다. 그 화면에 답할 길을 물려받으면 새 화면은 아무것도 받지 못한다.
            if (web === view && isMainFrame && Site.isOrigin(source) && message.type == WebMessageCompat.TYPE_STRING) {
                val text = message.data ?: return@addWebMessageListener
                if (text.length <= MAX_INTENT) { reply = proxy; said(text) }
            }
        }
        addJavascriptInterface(Ear().also { ear = it }, "deckFast")
        if (WebViewFeature.isFeatureSupported(WebViewFeature.WEB_VIEW_RENDERER_CLIENT_BASIC_USAGE)) WebViewCompat.setWebViewRenderProcessClient(this, Stuck())
        if (paused) onPause()
    }

    /** 출처를 확인할 수 없는 자바스크립트 인터페이스에는 읽기 전용 스크롤 보정만 남긴다. */
    inner class Ear {
        private var open = true
        @JavascriptInterface @Synchronized fun trail(finger: Int, lasted: Double, x: Double, y: Double): String =
            if (open && lasted.isFinite() && x.isFinite() && y.isFinite()) trails.of(finger, lasted, x, y) else ""
        @Synchronized internal fun close() { open = false }
    }

    private val spot = MotionEvent.PointerCoords()
    /** 손가락이 지나온 길을 적는다. 안드로이드가 프레임에 맞춰 짐작한 자리는 뺀다. */
    private fun trace(event: MotionEvent) {
        val at = event.actionIndex; val id = event.getPointerId(at); val now = event.eventTimeNanos
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> { trails.clear(); trails.down(id, now, event.getX(at), event.getY(at)) }
            MotionEvent.ACTION_POINTER_DOWN -> trails.down(id, now, event.getX(at), event.getY(at))
            MotionEvent.ACTION_POINTER_UP, MotionEvent.ACTION_UP -> trails.up(id, now)
            MotionEvent.ACTION_CANCEL -> trails.clear()
            MotionEvent.ACTION_MOVE -> for (i in 0 until event.pointerCount) for (h in 0..event.historySize) {
                val latest = h == event.historySize
                if (latest) event.getPointerCoords(i, spot) else event.getHistoricalPointerCoords(i, h, spot)
                if (Build.VERSION.SDK_INT >= 35 && spot.isResampled) continue
                trails.move(event.getPointerId(i), if (latest) now else event.getHistoricalEventTimeNanos(h), spot.x, spot.y)
            }
        }
    }

    private inner class Client : WebViewClient() {
        override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse = site.answer(request.url)
        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) = true
        override fun onRenderProcessGone(gone: WebView, detail: RenderProcessGoneDetail): Boolean {
            if (gone !== view) return true
            val now = SystemClock.elapsedRealtime()
            falls = if (now - fellAt < CALM) falls + 1 else 1
            fellAt = now
            Log.w("Deck", "화면을 다시 만든다. 멈춤 $falls, 오류 ${detail.didCrash()}")
            drop()
            // 되풀이되면 점점 늦게 만든다. 곧바로 되풀이하면 기기 전체가 버벅인다.
            val _ = main.postDelayed(::open, if (falls == 1) 0 else 250L shl (falls - 2).coerceAtMost(5))
            return true
        }
    }

    /** 손가락에 오래 답하지 않으면 그리는 프로세스를 끝낸다. 위의 [Client.onRenderProcessGone]이 새로 만든다. */
    private class Stuck : WebViewRenderProcessClient() {
        override fun onRenderProcessUnresponsive(view: WebView, renderer: WebViewRenderProcess?) { val _ = renderer?.terminate() }
        override fun onRenderProcessResponsive(view: WebView, renderer: WebViewRenderProcess?) {}
    }

    companion object {
        private const val MAX_INTENT = 262_144
        private const val CALM = 60_000L
        /** ui/build.mjs가 묶는 기준 */
        private const val OLDEST = 121

        /** 이 기기의 WebView로 화면을 그릴 수 있는가 */
        fun ready(context: Context): Boolean =
            (WebViewCompat.getCurrentWebViewPackage(context)?.versionName?.substringBefore('.')?.toIntOrNull() ?: 0) >= OLDEST && WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)
    }
}
