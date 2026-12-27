package deck.app

import android.content.Context
import android.media.AudioManager
import android.os.Handler
import android.os.Looper
import android.view.HapticFeedbackConstants
import android.view.View

/**
 * 손가락에 답하는 진동과 조작음. 통신을 기다리지 않고 닿은 순간 낸다. 소리는 안드로이드에 든 것만 쓴다.
 *
 * 아무 스레드에서나 부른다. 소리는 부른 자리에서 바로 내고, 창에 부탁하는 진동만 메인 스레드로 옮긴다.
 */
class Feel(context: Context, private val view: View) {
    private val main = Handler.createAsync(Looper.getMainLooper())
    private val audio = context.getSystemService(AudioManager::class.java)
    @Volatile var haptics = true
    /** 켤 때 미리 읽어 두어야 첫 소리가 늦지 않는다. 읽어 둔 소리는 다른 앱도 함께 쓰므로 끌 때 내리지 않는다. */
    @Volatile var sound = false
        set(on) { if (on != field) { field = on; if (on) audio.loadSoundEffects() } }

    /** 진짜 키처럼 누를 때 한 번, 뗄 때 한 번 */
    fun give(kind: String) {
        val (touch, tone) = when (kind) {
            "down" -> HapticFeedbackConstants.KEYBOARD_PRESS to AudioManager.FX_KEYPRESS_STANDARD
            "fire" -> HapticFeedbackConstants.KEYBOARD_RELEASE to null
            "deny" -> HapticFeedbackConstants.REJECT to AudioManager.FX_KEYPRESS_INVALID
            else -> return
        }
        if (sound && tone != null) audio.playSoundEffect(tone, DEFAULT)
        if (haptics) { val _ = main.post { view.performHapticFeedback(touch) } }
    }

    /** 조작음을 켜고 끄는 설정이 앱에 있으므로 기기의 설정과 관계없이 낸다. 크기는 기기의 기본값 */
    private companion object { const val DEFAULT = -1f }
}
