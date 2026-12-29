package dev.opencarscan

import android.app.Activity
import android.view.Gravity
import android.view.View
import android.widget.FrameLayout
import android.widget.TextView

/** Avviso rosso in cima alla schermata: resta finche' non si tocca, un messaggio che sparisce da solo guidando si perde. */
class AlertBar(private val activity: Activity) : (String) -> Unit {
    private var view: TextView? = null

    override fun invoke(text: String) {
        val v = view ?: TextView(activity).apply {
            val p = PhoneUi.dp(context, 16)
            setPadding(p, p, p, p)
            textSize = 18f
            setTextColor(0xFFFFFFFF.toInt())
            background = PhoneUi.rounded(0xFFB3261E.toInt(), p.toFloat())
            elevation = p.toFloat()
            isClickable = true
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_ASSERTIVE
            setOnClickListener { hide() }
            view = this
            val at = activity.findViewById<FrameLayout>(android.R.id.content)
            at.addView(this, FrameLayout.LayoutParams(-1, -2, Gravity.TOP).apply { setMargins(p / 2, p / 2, p / 2, 0) })
        }
        // Piu' avvisi insieme: l'ultimo in cima, al massimo tre.
        v.text = (listOf("⚠\uFE0E $text") + v.text.split("\n").filter { it.isNotEmpty() && !it.endsWith(text) }).take(3).joinToString("\n")
    }

    private fun hide() { view?.let { (it.parent as? FrameLayout)?.removeView(it) }; view = null }
}
