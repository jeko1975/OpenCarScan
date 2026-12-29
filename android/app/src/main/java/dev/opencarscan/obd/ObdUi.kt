package dev.opencarscan.obd

import android.app.Activity
import android.app.AlertDialog
import android.graphics.Color
import android.text.TextUtils
import android.view.Gravity
import android.view.View
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import dev.opencarscan.PhoneUi
import dev.opencarscan.ui.ObdClusterView
import dev.opencarscan.Diag
import dev.opencarscan.R
import dev.opencarscan.tr

/** Testi e finestre della scheda OBD, uguali su auto e telefono. */
object ObdUi {

    /** Colore della scheda OBD (arancio), titolo sull'auto e icona nel centro widget. */
    const val ACCENT = 0xFFFF9F43.toInt()
    const val OK = 0xFF5EE0A0.toInt()
    const val WAIT = 0xFFFFC857.toInt()
    const val BAD = 0xFFFF7A6B.toInt()
    const val OFF = 0xFF8C96A3.toInt()

    /** Testo e colore dello stato del collegamento. */
    fun status(s: Obd.State): Pair<String, Int> = when (s.status) {
        Obd.Status.IDLE -> tr(R.string.obd_status_idle) to OFF
        Obd.Status.NOT_SET -> tr(R.string.obd_status_not_set) to OFF
        Obd.Status.NO_PERMISSION -> tr(R.string.obd_status_no_permission) to WAIT
        Obd.Status.BT_OFF -> tr(R.string.obd_status_bt_off) to WAIT
        Obd.Status.WIFI_OFF -> tr(R.string.obd_wifi_off) to WAIT
        Obd.Status.CONNECTING -> tr(R.string.obd_status_connecting, s.device.ifEmpty { "OBD" }) to WAIT
        Obd.Status.SEARCHING -> tr(R.string.obd_status_searching) to WAIT
        Obd.Status.CONNECTED -> tr(R.string.obd_status_connected, s.device.ifEmpty { "OBD" }) to OK
        Obd.Status.NO_CAR -> tr(R.string.obd_status_no_car) to WAIT
        Obd.Status.ERROR -> tr(R.string.obd_status_error) to BAD
    }

    /** Il numero di protocollo dell'ELM327 (ATDPN, con una A davanti se trovato da solo) col suo nome. */
    fun protocol(number: String): String = when (number.removePrefix("A")) {
        "1" -> "J1850 PWM"
        "2" -> "J1850 VPW"
        "3" -> "ISO 9141-2"
        "4", "5" -> "KWP2000"
        "6" -> "CAN 11 bit, 500 kbit/s"
        "7" -> "CAN 29 bit, 500 kbit/s"
        "8" -> "CAN 11 bit, 250 kbit/s"
        "9" -> "CAN 29 bit, 250 kbit/s"
        else -> tr(R.string.obd_protocol, number)
    }

    fun valueText(s: Obd.State, pid: ObdPid): String =
        s.values[pid.pid]?.let { pid.format(it) } ?: "--"

    /**
     * Cerca il codice in rete con marca e modello (i codici del costruttore cambiano da marca a
     * marca). Il telaio non va nella ricerca.
     */
    fun searchCode(a: Activity, code: String, car: dev.opencarscan.Garage.Car? = dev.opencarscan.Garage.current(a)) {
        val query = listOf(code, car?.effectiveMake.orEmpty(), car?.model.orEmpty()).filter { it.isNotEmpty() }.joinToString(" ")
        Diag.log("OBD: ricerca in rete del codice $code")
        val web = android.content.Intent(android.content.Intent.ACTION_WEB_SEARCH)
            .putExtra(android.app.SearchManager.QUERY, query)
        val ok = runCatching { a.startActivity(web) }.isSuccess || runCatching {
            a.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW,
                android.net.Uri.parse("https://www.google.com/search?q=" + android.net.Uri.encode(query))))
        }.isSuccess
        if (!ok) Toast.makeText(a, query, Toast.LENGTH_LONG).show()
    }

    /** Stile del cruscotto: una griglia di cruscotti veri in piccolo, con valori finti. */
    fun chooseDashStyle(a: Activity, onChosen: (ObdDashStyle.Style) -> Unit) {
        val styles = ObdDashStyle.all
        val now = ObdDashStyle.get(a)
        val sample = Obd.State(status = Obd.Status.CONNECTED, supported = SAMPLE.keys.mapTo(mutableSetOf()) { it.pid }, values = SAMPLE.mapKeys { it.key.pid }, mil = false)
        fun dp(v: Int) = PhoneUi.dp(a, v)
        val cols = (a.resources.configuration.screenWidthDp / 190).coerceIn(2, 5)
        val grid = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(8), dp(8), dp(8), dp(8)) }
        lateinit var dialog: AlertDialog
        styles.chunked(cols).forEach { row ->
            val line = LinearLayout(a)
            for (i in 0 until cols) {
                val st = row.getOrNull(i)
                val tile = if (st == null) View(a) else LinearLayout(a).apply {
                    orientation = LinearLayout.VERTICAL
                    setPadding(dp(4), dp(4), dp(4), dp(4))
                    background = PhoneUi.rounded(if (st.id == now) PhoneUi.ACCENT else PhoneUi.SURFACE_2, dp(10).toFloat())
                    contentDescription = "${st.label}. ${st.hint}"
                    isFocusable = true
                    addView(object : ObdClusterView(a) {
                        override fun onMeasure(w: Int, h: Int) = MeasureSpec.getSize(w).let { setMeasuredDimension(it, it / 2) }
                    }.apply { style = st.id; update(sample, null) }, LinearLayout.LayoutParams(-1, -2))
                    addView(TextView(a).apply {
                        text = st.label
                        setTextColor(Color.WHITE)
                        gravity = Gravity.CENTER
                        maxLines = 1
                        setPadding(0, dp(5), 0, dp(2))
                    })
                    addView(TextView(a).apply {
                        text = st.hint
                        setTextColor(if (st.id == now) Color.WHITE else PhoneUi.MUTED)
                        textSize = 11f
                        gravity = Gravity.CENTER
                        minLines = 3
                        maxLines = 3
                        ellipsize = TextUtils.TruncateAt.END
                    })
                    setOnClickListener {
                        dialog.dismiss()
                        ObdDashStyle.set(a, st.id)
                        Diag.log("Cruscotto: stile ${st.id}")
                        onChosen(st)
                    }
                }
                line.addView(tile, LinearLayout.LayoutParams(0, -2, 1f).apply { setMargins(dp(4), dp(4), dp(4), dp(4)) })
            }
            grid.addView(line)
        }
        val scroll = ScrollView(a).apply { addView(grid) }
        dialog = AlertDialog.Builder(a).setTitle(R.string.obd_dash_style_title).setView(scroll).setNegativeButton(R.string.obd_cancel, null).show()
        dialog.window?.setLayout((a.resources.displayMetrics.widthPixels * 0.96f).toInt(), -2)
        grid.getChildAt(styles.indexOfFirst { it.id == now } / cols)?.let { row -> scroll.post { scroll.scrollTo(0, row.top) } }
    }

    private val SAMPLE = mapOf(ObdPid.SPEED to 87.0, ObdPid.RPM to 3240.0, ObdPid.COOLANT to 88.0, ObdPid.FUEL to 62.0, ObdPid.LOAD to 46.0, ObdPid.VOLTAGE to 14.1,
        ObdPid.OIL to 96.0, ObdPid.THROTTLE to 22.0, ObdPid.INTAKE to 31.0)
}
