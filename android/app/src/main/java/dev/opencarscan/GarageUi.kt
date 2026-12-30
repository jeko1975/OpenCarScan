package dev.opencarscan

import android.app.Activity
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import dev.opencarscan.PhoneUi.dp

/** Pagine che scorrono, col titolo e le note: storici e rapporto. */
object GarageUi {

    fun page(a: Activity): LinearLayout {
        val page = LinearLayout(a).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(a, 16), dp(a, 16), dp(a, 16), dp(a, 32))
        }
        a.setContentView(ScrollView(a).apply {
            fitsSystemWindows = true
            isVerticalScrollBarEnabled = false
            setBackgroundColor(PhoneUi.BG)
            addView(page)
        })
        return page
    }

    fun header(page: LinearLayout, title: String, hint: String?) {
        val c = page.context
        page.addView(TextView(c).apply {
            text = title
            textSize = 24f
            setTextColor(PhoneUi.TEXT)
        })
        if (hint != null) page.addView(TextView(c).apply {
            text = hint
            textSize = 13f
            setTextColor(PhoneUi.MUTED)
            setPadding(0, dp(c, 4), 0, 0)
        })
    }

    fun hint(page: LinearLayout, text: String) {
        val c = page.context
        page.addView(TextView(c).apply {
            this.text = text
            textSize = 12f
            setTextColor(PhoneUi.MUTED)
            setPadding(dp(c, 4), dp(c, 6), dp(c, 4), 0)
        })
    }
}
