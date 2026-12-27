package deck.app

import android.util.Log
import android.util.Size
import androidx.activity.ComponentActivity
import androidx.camera.core.CameraSelector
import androidx.camera.core.CameraState
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.lifecycle.LiveData
import androidx.lifecycle.Observer
import com.google.zxing.BinaryBitmap
import com.google.zxing.DecodeHintType
import com.google.zxing.PlanarYUVLuminanceSource
import com.google.zxing.ReaderException
import com.google.zxing.common.GlobalHistogramBinarizer
import com.google.zxing.common.HybridBinarizer
import com.google.zxing.qrcode.QRCodeReader
import java.util.concurrent.Executors

/**
 * 카메라로 컴퓨터의 QR을 읽는다. 영상은 화면 뒤에 보이기만 하고 저장하거나 보내지 않는다. 한 번 쓰고 버린다.
 *
 * read는 읽을 때마다 부른다. 같은 QR을 여러 번 부를 수 있다. failed는 카메라를 열 수 없거나 기다려도 영상이 오지 않을 때 한 번 부른다.
 */
class Scanner(private val owner: ComponentActivity, private val view: PreviewView, private val read: (String) -> Unit, private val failed: () -> Unit) {
    private val queue = Executors.newSingleThreadExecutor { Thread(it, "scanner") }
    private var provider: ProcessCameraProvider? = null
    private var state: LiveData<CameraState>? = null
    private val watch = Observer<CameraState> { s -> s.error?.let { if (it.type != RECOVERS) fail(it.code) } }
    private var over = false
    @Volatile private var seen = false

    fun start() {
        val ready = ProcessCameraProvider.getInstance(owner)
        ready.addListener({ if (!over) try { bind(ready.get()) } catch (e: Exception) { fail(e) } }, owner.mainExecutor)
        val _ = view.postDelayed({ if (!seen) fail("영상이 오지 않는다") }, PATIENCE)
    }
    fun stop() { if (over) return; over = true; state?.removeObserver(watch); provider?.unbindAll(); queue.shutdown() }
    private fun fail(why: Any?) { if (over) return; Log.w("Deck", "카메라를 열 수 없다: $why"); stop(); failed() }

    private fun bind(p: ProcessCameraProvider) {
        provider = p
        val side = listOf(side(back = true), side(back = false)).firstOrNull(p::hasCamera) ?: return fail("카메라가 없다")
        val preview = Preview.Builder().build().also { it.surfaceProvider = view.surfaceProvider }
        // 이보다 크면 한 장을 읽는 데 오래 걸리고, 작으면 멀리서 읽지 못한다.
        val size = ResolutionSelector.Builder().setResolutionStrategy(ResolutionStrategy(Size(1280, 720), ResolutionStrategy.FALLBACK_RULE_CLOSEST_HIGHER_THEN_LOWER)).build()
        val analysis = ImageAnalysis.Builder().setResolutionSelector(size).setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST).build().also { it.setAnalyzer(queue, ::look) }
        p.unbindAll()
        state = p.bindToLifecycle(owner, side, preview, analysis).cameraInfo.cameraState.also { it.observe(owner, watch) }
    }

    // 아래는 queue에서만 만진다.
    private val reader = QRCodeReader()
    private var pixels = ByteArray(0)
    private var turn = false

    /** 모니터의 화면은 밝기가 고르지 않을 때와 물결무늬가 질 때 잘 읽히는 방법이 다르다. 번갈아 써 본다. */
    private fun look(image: ImageProxy) = image.use {
        seen = true
        val plane = image.planes[0]
        if (pixels.size != plane.buffer.remaining()) pixels = ByteArray(plane.buffer.remaining())
        val _ = plane.buffer.get(pixels)
        val source = PlanarYUVLuminanceSource(pixels, plane.rowStride, image.height, 0, 0, image.width, image.height, false)
        turn = !turn
        try { read(reader.decode(BinaryBitmap(if (turn) HybridBinarizer(source) else GlobalHistogramBinarizer(source)), HINTS).text) } catch (_: ReaderException) {}
    }

    companion object {
        fun side(back: Boolean): CameraSelector = if (back) CameraSelector.DEFAULT_BACK_CAMERA else CameraSelector.DEFAULT_FRONT_CAMERA

        private val HINTS = mapOf(DecodeHintType.TRY_HARDER to true, DecodeHintType.CHARACTER_SET to "UTF-8")
        /** 카메라가 켜지는 데는 1초쯤 걸린다. 이만큼 기다려도 없으면 다른 방법을 안내한다. */
        private const val PATIENCE = 8000L
        /** 다른 앱이 잠깐 쓰고 있다. 돌려받으면 저절로 이어진다. */
        private val RECOVERS = CameraState.ErrorType.RECOVERABLE
    }
}
