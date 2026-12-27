package deck.app

import android.annotation.SuppressLint
import android.app.Application
import android.content.pm.PackageManager
import androidx.camera.camera2.Camera2Config
import androidx.camera.core.CameraSelector
import androidx.camera.core.CameraXConfig

/** 태블릿은 앱이 살아 있는 동안 하나다. 화면이 다시 만들어져도 연결과 배열은 그대로다. */
class DeckApp : Application(), CameraXConfig.Provider {
    val tablet by lazy { Tablet(this) }

    /** QR은 뒤 카메라로 읽는다. 쓰지 않을 카메라까지 찾으면 켜는 데 오래 걸리고, 하나가 고장 나면 몇 초를 기다린다. */
    @SuppressLint("UnsupportedChromeOsCameraSystemFeature")                    // 뒤 카메라가 없으면 앞 카메라로 읽는다.
    override fun getCameraXConfig(): CameraXConfig = CameraXConfig.Builder.fromConfig(Camera2Config.defaultConfig()).setAvailableCamerasLimiter(Scanner.side(packageManager.hasSystemFeature(PackageManager.FEATURE_CAMERA))).build()
}
