package deck.app

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.graphics.text.LineBreakConfig
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.Button
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.core.graphics.ColorUtils
import androidx.core.net.toUri
import kotlin.math.roundToInt

/** WebView가 없거나 너무 오래되어 화면을 그릴 수 없을 때 보이는 안내. 웹 화면의 유리와 글꼴을 쓸 수 없어 안드로이드의 부품만으로 그린다. */
object Outdated {
    fun show(activity: Activity, root: FrameLayout) {
        val ink = activity.getColor(R.color.ink); val ground = activity.getColor(R.color.ground)
        fun px(dp: Int) = (dp * activity.resources.displayMetrics.density).roundToInt()
        fun TextView.write(text: Int, size: Float, weight: Int, color: Int) {
            setText(text); setTextSize(TypedValue.COMPLEX_UNIT_SP, size); setTextColor(color)
            typeface = Typeface.create(Typeface.DEFAULT, weight, false); gravity = Gravity.CENTER
            lineBreakWordStyle = LineBreakConfig.LINE_BREAK_WORD_STYLE_PHRASE                                      // 한글 낱말을 줄 끝에서 자르지 않는다.
        }
        fun LinearLayout.put(view: View, above: Int, width: Int = WRAP_CONTENT, height: Int = WRAP_CONTENT) =
            addView(view, LinearLayout.LayoutParams(width, height).apply { topMargin = px(above) })

        val column = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER; setPadding(px(40), px(32), px(40), px(32))
            put(ImageView(activity).apply { setImageDrawable(activity.applicationInfo.loadIcon(activity.packageManager)) }, 0, px(88), px(88))
            put(TextView(activity).apply { write(R.string.old_title, 28f, 700, ink) }, 28)
            put(TextView(activity).apply { write(R.string.old_body, 17f, 400, ColorUtils.setAlphaComponent(ink, 210)); maxWidth = px(760); setLineSpacing(0f, 1.3f) }, 14)
            put(Button(activity).apply {
                write(R.string.old_open, 17f, 600, ground); isAllCaps = false; stateListAnimator = null; minHeight = px(56); setPadding(px(30), 0, px(30), 0)
                val pill = GradientDrawable().apply { cornerRadius = px(28).toFloat(); setColor(ink) }
                background = RippleDrawable(ColorStateList.valueOf(ColorUtils.setAlphaComponent(ground, 70)), pill, null)
                setOnClickListener { open(activity) }
            }, 34)
        }
        root.setBackgroundColor(ground)
        root.addView(ScrollView(activity).apply { isFillViewport = true; addView(column, MATCH_PARENT, WRAP_CONTENT) }, MATCH_PARENT, MATCH_PARENT)
    }
    private fun open(activity: Activity) {
        for (address in listOf("market://details?id=com.google.android.webview", "https://play.google.com/store/apps/details?id=com.google.android.webview")) {
            try { activity.startActivity(Intent(Intent.ACTION_VIEW, address.toUri())); return } catch (_: ActivityNotFoundException) {}
        }
    }
}
