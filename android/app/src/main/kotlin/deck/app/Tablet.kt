package deck.app

import android.app.Application
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.Process
import android.os.SystemClock
import android.os.VibratorManager
import android.provider.DocumentsContract
import android.provider.Settings
import android.util.Log
import android.view.accessibility.AccessibilityManager
import deck.core.Device
import deck.core.Insets
import deck.core.Meta
import deck.core.OkDialer
import deck.core.Prefs
import deck.core.Presentation
import deck.core.Runner
import deck.core.Store
import deck.core.Transfer
import java.io.File
import java.util.Locale
import java.util.UUID
import java.util.concurrent.Executors
import kotlin.concurrent.thread

/** 엔진의 부탁을 받는 화면. 모두 메인 스레드에서 부른다. */
interface Face {
    fun show(message: String)
    fun prefs(prefs: Prefs)
    fun linked(on: Boolean)
    fun scan(on: Boolean)
    fun save(name: String)
    fun pick()
}

/**
 * 엔진과 기기를 잇는다. 엔진은 제 스레드에서 돌고, 화면에 할 일은 메인 스레드로 옮긴다.
 *
 * 화면이 없는 사이에 온 말은 버린다. 화면은 다시 뜨면 전체 상태를 새로 받는다. 기기가 스스로 지켜야 하는 것만 기억해 두었다가 새 화면에 알린다.
 */
class Tablet(private val app: Application) : Device {
    /** 화면 갱신을 기다리지 않고 바로 처리되는 줄 */
    private val main = Handler.createAsync(Looper.getMainLooper())

    // 메인 스레드에서만 만진다.
    private var face: Face? = null
    /** 엔진이 아직 알리지 않았으면 null. 기본값을 먼저 알리면 켤 때마다 밝기가 뒤집혔다 돌아온다. */
    private var prefs: Prefs? = null
    private var linked = false
    private var scanning = false
    private var started = false

    private val reader = app.getSystemService(AccessibilityManager::class.java)
    @Volatile override var meta = Meta(
        product = app.getString(R.string.app_name),
        version = app.packageManager.getPackageInfo(app.packageName, 0).versionName ?: "",
        mode = "live",
        device = Settings.Global.getString(app.contentResolver, Settings.Global.DEVICE_NAME)?.takeIf(String::isNotBlank) ?: Build.MODEL,
        hasVibrator = app.getSystemService(VibratorManager::class.java).defaultVibrator.hasVibrator(),
        insets = Insets(), explore = reader.isTouchExplorationEnabled, dark = app.resources.configuration.isNightModeActive,
    )
        private set

    private val radio = Radio(app) { runner.network(it) }
    private val nearby = Nearby(app) { runner.found(it) }
    /** 처음에는 기기의 언어와 글자 크기를 따른다. */
    private val first = Prefs(lang = Presentation.language(Locale.getDefault().toLanguageTag()), textScale = Prefs.SCALES.lastOrNull { it <= app.resources.configuration.fontScale + .01 } ?: 1.0)
    val runner: Runner = Runner(
        KeyIdentity(), OkDialer { radio.sockets }, Store(File(app.filesDir, "deck"), first, Executors.newSingleThreadExecutor { Thread(it, "store") }), this,
        { work -> Thread({ Process.setThreadPriority(Process.THREAD_PRIORITY_URGENT_DISPLAY); work.run() }, "engine") },
        { Log.e("Deck", "엔진을 다시 시작한다", it) },
    )

    // ── 화면이 부르는 것. 메인 스레드 ──

    fun attach(face: Face) {
        this.face = face
        prefs?.let(face::prefs); face.linked(linked); face.scan(scanning)
        if (!started) { started = true; runner.start(); radio.start(); val _ = reader.addTouchExplorationStateChangeListener { retell(meta.copy(explore = it)) } }
    }
    /** 새 화면이 먼저 붙은 뒤에 옛 화면이 떠날 수도 있다. */
    fun detach(face: Face) { if (this.face === face) this.face = null }

    /** 떠난 화면이 뒤늦게 하는 말은 듣지 않는다. */
    fun visible(face: Face, on: Boolean) { if (this.face === face) { runner.visible(on); radio.awake(on) } }
    fun insets(next: Insets) = retell(meta.copy(insets = next))
    fun dark(on: Boolean) = retell(meta.copy(dark = on))
    private fun retell(next: Meta) { if (next != meta) { meta = next; runner.metaChanged() } }
    /** 카메라를 쓸 수 없다. denied면 사용자가 허락하지 않았다. */
    fun blind(denied: Boolean) { scanning = false; runner.scanClosed(denied) }

    /** 사용자가 고른 곳에 내보낸다. 글은 지금 엔진에서 받는다. 고르는 사이에 앱이 다시 시작했을 수도 있다. */
    fun saveTo(place: Uri) = runner.export { text -> val _ = thread(name = "files") { runner.exported(write(place, text)) } }
    fun loadFrom(place: Uri) { val _ = thread(name = "files") { runner.imported(read(place)) } }
    /** 다 썼으면 true. 다 쓰지 못했으면 방금 만든 빈 파일은 치운다. 전부터 있던 파일은 지우지 않는다. */
    private fun write(place: Uri, text: String?): Boolean {
        val fresh = try { app.contentResolver.query(place, arrayOf(DocumentsContract.Document.COLUMN_SIZE), null, null, null)?.use { it.moveToFirst() && !it.isNull(0) && it.getLong(0) == 0L } == true } catch (_: Exception) { false }
        try {
            checkNotNull(text)
            checkNotNull(app.contentResolver.openOutputStream(place, "wt")).use { it.write(text.toByteArray()) }
            return true
        } catch (_: Exception) {}
        if (fresh) try { val _ = DocumentsContract.deleteDocument(app.contentResolver, place) } catch (_: Exception) {}
        return false
    }
    /** 읽을 수 없으면 빈 글을 준다. 엔진이 읽을 수 없는 파일이라고 알린다. */
    private fun read(place: Uri): String = try {
        val bytes = checkNotNull(app.contentResolver.openInputStream(place)).use { it.readNBytes(Transfer.LARGEST + 1) }
        if (bytes.size > Transfer.LARGEST) "" else bytes.toString(Charsets.UTF_8)
    } catch (_: Exception) { "" }

    // ── 엔진이 부르는 것. 엔진의 스레드 ──

    override fun now() = SystemClock.elapsedRealtime()
    override fun wall() = System.currentTimeMillis()
    override fun random() = UUID.randomUUID().toString()
    override fun show(message: String) = post { face?.show(message) }
    override fun prefs(prefs: Prefs) = post { this.prefs = prefs; face?.prefs(prefs) }
    override fun linked(on: Boolean) = post { linked = on; face?.linked(on) }
    override fun scan(on: Boolean) = post { scanning = on; face?.scan(on) }
    override fun search(on: Boolean) = nearby.search(on)
    override fun exportFile(name: String) = post { face?.save(name) }
    override fun importFile() = post { face?.pick() }

    private fun post(work: () -> Unit) { val _ = main.post(work) }
}
