package deck.app

import android.Manifest
import android.annotation.SuppressLint
import android.app.UiModeManager
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.provider.Settings
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager.LayoutParams
import android.widget.FrameLayout
import android.window.SplashScreenView
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.view.PreviewView
import androidx.core.graphics.toColorInt
import androidx.core.content.edit
import androidx.core.graphics.drawable.toDrawable
import androidx.core.view.WindowCompat
import deck.core.Prefs
import deck.core.Presentation
import android.graphics.Insets as Edges
import deck.core.Insets as Margins

/** 태블릿에 보이는 단 하나의 화면. 화면은 [Page]가 그리고, 여기서는 창, 손길, 권한, 파일 고르기를 맡는다. */
class MainActivity : ComponentActivity(), Face {
    private val tablet by lazy { (application as DeckApp).tablet }
    private val main = Handler(Looper.getMainLooper())
    private val rest = Rest()
    private lateinit var feel: Feel
    private lateinit var camera: PreviewView
    private lateinit var cover: View
    private var page: Page? = null
    private var ground = 0
    private var theme = ""
    private var look: Prefs? = null

    private fun now() = SystemClock.elapsedRealtime()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // 등록 번호와 실행 중인 앱 목록을 최근 앱 미리보기에 남기지 않는다.
        setRecentsScreenshotEnabled(false)
        val root = FrameLayout(this)
        feel = Feel(this, root)
        if (!Page.ready(this)) { setContentView(root); Outdated.show(this, root); return }

        asking = savedInstanceState?.getBoolean(ASKING) == true; explained = savedInstanceState?.getBoolean(EXPLAINED) == true
        camera = PreviewView(this).apply { implementationMode = PreviewView.ImplementationMode.COMPATIBLE; visibility = View.GONE }
        val frame = FrameLayout(this)
        cover = View(this).apply { isClickable = true; importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO; visibility = View.GONE }
        root.addView(camera); root.addView(frame); root.addView(cover)
        setContentView(root)
        WindowCompat.enableEdgeToEdge(window)
        window.attributes = window.attributes.apply { preferredRefreshRate = fastest() }
        full(); light()
        root.setOnApplyWindowInsetsListener { _, insets -> fit(frame, insets) }
        splashScreen.setOnExitAnimationListener { splash = it; if (drawn) reveal() else main.postDelayed(::reveal, PATIENCE) }
        // 가장자리를 스친 손가락이 앱을 닫지 않게 한다. 나갈 때는 홈으로 간다.
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) { override fun handleOnBackPressed() { page?.back() } })

        page = Page(frame, Site(assets, tablet.runner::picture), ::said) { drawn = true; reveal() }.also { it.ground(ground, scanning); it.open() }
        tablet.attach(this)
    }
    override fun onDestroy() {
        scanner?.stop(); page?.close(); tablet.detach(this)
        main.removeCallbacksAndMessages(null)
        super.onDestroy()
    }
    override fun onSaveInstanceState(outState: Bundle) { super.onSaveInstanceState(outState); outState.putBoolean(ASKING, asking); outState.putBoolean(EXPLAINED, explained) }
    override fun onStart() {
        super.onStart()
        val p = page ?: return
        p.pause(false); tablet.visible(this, true)
    }
    /** WebView를 새로 받고 돌아왔으면 안내를 걷고 처음부터 만든다. 금방 돌아오면 onStart를 거치지 않으므로 여기서 본다. */
    override fun onResume() {
        super.onResume()
        if (page == null) { if (Page.ready(this)) recreate(); return }
        rest.update(now(), visible = true); settle()
    }
    override fun onPause() {
        if (page != null) { rest.update(now(), visible = false); settle() }
        super.onPause()
    }
    override fun onStop() { page?.let { tablet.visible(this, false); it.pause(true) }; super.onStop() }
    override fun onWindowFocusChanged(hasFocus: Boolean) { super.onWindowFocusChanged(hasFocus); if (hasFocus) full() }
    /** 화면이 돌아가거나 크기가 달라졌을 수 있다. 가장자리의 여백을 다시 잰다. 안내만 떠 있으면 끊길 것이 없으니 새 색과 글로 다시 만든다. */
    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        if (page == null) { recreate(); return }
        window.decorView.requestApplyInsets(); light()
    }

    // ── 창 ──

    private fun full() = window.insetsController?.run { systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE; hide(WindowInsets.Type.systemBars()) }
    private fun fastest() = display.mode.let { now -> display.supportedModes.filter { it.physicalWidth == now.physicalWidth && it.physicalHeight == now.physicalHeight }.maxOf { it.refreshRate } }

    /** 자판이 올라오면 화면을 그만큼 줄인다. 카메라 구멍처럼 피해야 할 가장자리는 화면이 스스로 비운다. */
    private fun fit(frame: View, insets: WindowInsets): WindowInsets {
        val handled = WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout()
        val edge = insets.getInsets(handled); val dp = resources.displayMetrics.density; val keyboard = insets.getInsets(WindowInsets.Type.ime()).bottom
        // 자판과 함께 나타나는 아래 막대는 자판의 높이에 이미 들어 있다.
        tablet.insets(Margins(edge.top / dp, edge.right / dp, if (keyboard > 0) 0f else edge.bottom / dp, edge.left / dp))
        frame.setPadding(0, 0, 0, keyboard)
        return WindowInsets.Builder(insets).setInsets(handled, Edges.NONE).setInsets(WindowInsets.Type.ime(), Edges.NONE).build()
    }

    private var splash: SplashScreenView? = null
    private var drawn = false
    /** 첫 화면이 다 그려진 뒤에 시작 화면을 걷는다. */
    private fun reveal() { splash?.let { splash = null; it.animate().alpha(0f).setDuration(120).withEndAction(it::remove) } }

    // ── 손길과 화면 밝기 ──

    private var dim = false
    private val settle = Runnable { settle() }
    /** 화면을 보지 못하고 누른 키. 뗄 때까지 전하지 않는다. */
    private val unseen = HashSet<Int>()

    private fun touched() { rest.touch(now()); if (dim) settle() }
    /**
     * 다른 손가락이 닿아 있는 동안 터치 칩이 손바닥이라고 알려 온 접촉은 '취소'가 아니라 표시([MotionEvent.FLAG_CANCELED])가 붙은 '뗌'으로 온다.
     * 웹뷰는 그 표시를 모르고 뗀 것으로만 전하므로 키가 눌린다. 떼기 바로 앞에 그 접촉을 화면보다 크게 키워 보낸다. 화면은 크기로 손바닥을 안다(palm.ts).
     */
    override fun dispatchTouchEvent(event: MotionEvent): Boolean {
        touched()
        if (event.actionMasked == MotionEvent.ACTION_POINTER_UP && event.flags and MotionEvent.FLAG_CANCELED != 0) {
            val palm = event.widened()
            super.dispatchTouchEvent(palm)
            palm.recycle()
        }
        return super.dispatchTouchEvent(event)
    }

    private fun MotionEvent.widened(): MotionEvent {
        val who = Array(pointerCount) { i -> MotionEvent.PointerProperties().also { getPointerProperties(i, it) } }
        val at = Array(pointerCount) { i -> MotionEvent.PointerCoords().also { getPointerCoords(i, it) } }
        with(at[actionIndex]) { touchMajor = PALM; touchMinor = PALM }
        return MotionEvent.obtain(downTime, eventTime, MotionEvent.ACTION_MOVE, pointerCount, who, at, metaState, buttonState, xPrecision, yPrecision,
            deviceId, edgeFlags, source, 0)
    }
    /** 마우스를 움직이거나 화면 읽기 프로그램으로 짚어 볼 때 */
    override fun dispatchGenericMotionEvent(event: MotionEvent): Boolean { touched(); return super.dispatchGenericMotionEvent(event) }
    @SuppressLint("RestrictedApi")                                             // 안드로이드의 공개 함수다. 라이브러리가 저만 쓰라고 표시한 것은 그 안의 구현이다.
    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        val key = event.keyCode
        if (event.action == KeyEvent.ACTION_DOWN && event.repeatCount == 0) { if (rest.blind(now())) unseen += key else unseen -= key }
        touched()
        return (if (event.action == KeyEvent.ACTION_UP) unseen.remove(key) else key in unseen) || super.dispatchKeyEvent(event)
    }

    /**
     * 화면을 볼 수 없는 동안에는 투명한 덮개를 씌운다. 그때 닿은 손가락은 덮개를 걷은 뒤에도 뗄 때까지 덮개의 것이고, 다른 손가락은 아래로 간다.
     * 어느 손가락이 누구의 것인지는 안드로이드가 지킨다.
     */
    private fun settle() {
        val now = now()
        cover.visibility = if (rest.blind(now)) View.VISIBLE else View.GONE
        if (rest.dim(now) != dim) {
            dim = !dim
            window.attributes = window.attributes.apply { screenBrightness = if (dim) LayoutParams.BRIGHTNESS_OVERRIDE_OFF else LayoutParams.BRIGHTNESS_OVERRIDE_NONE }
        }
        if (rest.keep) window.addFlags(LayoutParams.FLAG_KEEP_SCREEN_ON) else window.clearFlags(LayoutParams.FLAG_KEEP_SCREEN_ON)
        main.removeCallbacks(settle)
        rest.next(now)?.let { val _ = main.postDelayed(settle, it) }
    }

    /** 화면이 한 말. 아무 스레드에서나 온다. 손가락에 답하는 것은 엔진을 거치지 않고 여기서 바로 낸다. */
    private fun said(text: String) = when {
        text.startsWith(FEEL) -> feel.give(text.substringAfter("\"kind\":\"").substringBefore('"'))
        text == DRAWN -> { val _ = main.post { page?.settled() } }
        else -> tablet.runner.intent(text)
    }

    // ── 엔진의 부탁 ──

    override fun show(message: String) { page?.show(message) }
    override fun linked(on: Boolean) { rest.update(now(), linked = on); settle() }
    override fun prefs(prefs: Prefs) {
        feel.haptics = prefs.haptics; feel.sound = prefs.clickSound
        rest.after = prefs.dimAfterMin * 60_000L; settle()
        if (look?.skin != prefs.skin || theme != prefs.appearance) { look = prefs; paintGround() }
        if (prefs.appearance == theme) return
        theme = prefs.appearance
        // 안드로이드가 기억해 두고 다음에 켤 때 시작 화면부터 따른다. AUTO는 이 앱만의 선택을 거두고 기기를 따른다는 뜻이다.
        getSystemService(UiModeManager::class.java).setApplicationNightMode(when (theme) { "light" -> UiModeManager.MODE_NIGHT_NO; "dark" -> UiModeManager.MODE_NIGHT_YES; else -> UiModeManager.MODE_NIGHT_AUTO })
    }
    /** 밝은 화면과 어두운 화면 가운데 지금 것에 맞춘다. */
    private fun light() {
        paintGround()
        tablet.dark(resources.configuration.isNightModeActive)
    }
    private fun paintGround() {
        ground = look?.let { Presentation.paper(it.skin, it.dark(resources.configuration.isNightModeActive)).toColorInt() }
            ?: getColor(R.color.ground)
        window.setBackgroundDrawable(ground.toDrawable())
        page?.ground(ground, scanning)
    }

    // ── 카메라 ──

    private var scanning = false
    private var scanner: Scanner? = null
    /** 권한을 묻는 창이 떠 있다. 그 사이에 이 화면이 다시 만들어져도 두 번 묻지 않는다. 두 번째 물음은 기기가 묻지 않고 거절한다. */
    private var asking = false
    private var askedAt = 0L
    /** 묻기 직전에 기기가 까닭을 보일 때라고 했는가. 한 번 거절한 뒤에만 그렇다. */
    private var explained = false
    /** 기기가 더는 묻지 않는다. 그것을 알려 주는 곳이 없어서 두 번째로 거절한 것을 적어 둔다. */
    private var refused: Boolean
        get() = getPreferences(MODE_PRIVATE).getBoolean(REFUSED, false)
        set(on) { if (on != refused) getPreferences(MODE_PRIVATE).edit { putBoolean(REFUSED, on) } }
    private val permit = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        asking = false
        val explains = shouldShowRequestPermissionRationale(Manifest.permission.CAMERA)
        if (granted || explains) refused = false else if (explained) refused = true
        if (!scanning) return@registerForActivityResult
        if (granted) { look(); return@registerForActivityResult }
        // 두 번 거절한 뒤에는 기기가 묻지도 않고 거절한다. 그때는 사용자가 직접 바꿀 수 있는 곳을 연다. 적어 둔 것이 없으면 걸린 시간으로 짐작한다.
        val silent = !explained && !explains && (refused || now() - askedAt < UNASKED)
        blind(denied = true)
        if (silent) try { startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", packageName, null))) } catch (_: ActivityNotFoundException) {}
    }
    override fun scan(on: Boolean) {
        if (on == scanning) return
        scanning = on
        page?.ground(ground, on)
        if (!on) { scanner?.stop(); scanner = null; camera.visibility = View.GONE; return }
        if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) { refused = false; look(); return }
        if (asking) return
        asking = true; askedAt = now(); explained = shouldShowRequestPermissionRationale(Manifest.permission.CAMERA)
        permit.launch(Manifest.permission.CAMERA)
    }
    private fun look() { camera.visibility = View.VISIBLE; scanner = Scanner(this, camera, tablet.runner::scanned) { blind(denied = false) }.also { it.start() } }
    private fun blind(denied: Boolean) { scan(false); tablet.blind(denied) }

    // ── 파일 ──

    private val saver = registerForActivityResult(ActivityResultContracts.CreateDocument(JSON)) { if (it != null) tablet.saveTo(it) }
    private val picker = registerForActivityResult(ActivityResultContracts.OpenDocument()) { if (it != null) tablet.loadFrom(it) }
    override fun save(name: String) = try { saver.launch(name) } catch (_: ActivityNotFoundException) { tablet.runner.exported(false) }
    override fun pick() = try { picker.launch(arrayOf(JSON, "text/plain", "application/octet-stream")) } catch (_: ActivityNotFoundException) {}

    private companion object {
        const val FEEL = "{\"t\":\"feel\""
        const val DRAWN = "{\"t\":\"drawn\"}"
        const val JSON = "application/json"
        const val ASKING = "asking"
        const val EXPLAINED = "explained"
        const val REFUSED = "refused"

        /** 어떤 화면보다도 큰 접촉(px) */
        const val PALM = 20_000f
        /** 화면이 끝내 그려지지 않아도 이만큼만 기다린다. 화면은 유리가 늦으면 이보다 먼저 평면으로 정한다. */
        const val PATIENCE = 3000L
        /** 묻는 창이 뜨고 사람이 거절하기에는 너무 짧은 시간 */
        const val UNASKED = 700L
    }
}
