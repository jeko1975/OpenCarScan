package dev.opencarscan

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.os.SystemClock
import android.text.TextUtils
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import dev.opencarscan.obd.Obd
import dev.opencarscan.obd.ObdDashStyle
import dev.opencarscan.obd.ObdDiagView
import dev.opencarscan.obd.ObdPid
import dev.opencarscan.obd.ObdPrefs
import dev.opencarscan.obd.ObdSource
import dev.opencarscan.obd.ObdUi
import dev.opencarscan.obd.ObdVehicle
import dev.opencarscan.obd.Psa
import dev.opencarscan.ui.ObdClusterView
import dev.opencarscan.ui.PaneSwipe
import kotlin.math.hypot
import kotlin.math.roundToInt

/**
 * La schermata del telefono. In verticale il cruscotto sta in alto e sotto scorrono valori, anomalie e funzioni; in
 * orizzontale il cruscotto e' a tutto schermo e i dettagli sono la seconda pagina, scorrendo a sinistra.
 *
 * I codici si cancellano solo da qui, ad auto ferma e con doppia conferma; [Obd] ricontrolla prima del mode 04.
 */
class MainActivity : Activity() {

    private lateinit var root: FrameLayout
    private lateinit var cluster: ObdClusterView
    private lateinit var details: FrameLayout
    private lateinit var dots: LinearLayout
    private lateinit var gear: ImageView
    private lateinit var name: TextView
    private var page = 0
    private val tag = "telefono@${System.identityHashCode(this)}"
    private val update: () -> Unit = { refresh() }

    private val density get() = resources.displayMetrics.density
    private val wide get() = root.width > root.height
    private var scale = 1f
    private fun px(v: Float) = (v * density * scale).roundToInt()

    private val swipe by lazy {
        PaneSwipe(60 * density, onLeft = { if (wide && page == 0) showPage(1) }, onRight = { if (wide && page == 1) showPage(0) })
    }
    private var downX = 0f
    private var downY = 0f
    private var downAt = 0L

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        page = savedInstanceState?.getInt("page") ?: 0
        root = FrameLayout(this).apply { setBackgroundColor(PhoneUi.BG) }
        cluster = ObdClusterView(this)
        details = FrameLayout(this).apply { setBackgroundColor(PhoneUi.BG) }
        dots = LinearLayout(this).apply { gravity = Gravity.CENTER }
        gear = ImageView(this).apply {
            setImageResource(R.drawable.ic_settings)
            contentDescription = getString(R.string.obd_settings_title)
            background = PhoneUi.rounded(0x66202833, 40 * density)
            val p = (11 * density).toInt()
            setPadding(p, p, p, p)
            setOnClickListener { openSettings() }
        }
        root.addView(cluster)
        root.addView(details)
        root.addView(dots, FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM))
        name = TextView(this).apply {
            setText(R.string.app_name)
            setTextColor(Color.WHITE)
            textSize = 18f
            typeface = Typeface.DEFAULT_BOLD
            gravity = Gravity.CENTER_VERTICAL
            setPadding((16 * density).toInt(), 0, 0, 0)
        }
        root.addView(name, FrameLayout.LayoutParams(-1, (46 * density).toInt(), Gravity.TOP))
        root.addView(gear, FrameLayout.LayoutParams((46 * density).toInt(), (46 * density).toInt(), Gravity.TOP or Gravity.END))
        setContentView(root)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        root.setOnApplyWindowInsetsListener { v, i ->
            @Suppress("DEPRECATION")
            v.setPadding(i.systemWindowInsetLeft, i.systemWindowInsetTop, i.systemWindowInsetRight, i.systemWindowInsetBottom)
            v.post { layoutPages() }
            i
        }
        root.addOnLayoutChangeListener { _, l, t, r, b, ol, ot, or_, ob ->
            if (r - l != or_ - ol || b - t != ob - ot) root.post { layoutPages() }
        }
        // La prima volta non c'e' niente da mostrare: si parte dalla scelta dell'adattatore.
        if (savedInstanceState == null && ObdPrefs.source(this).kind == ObdSource.Kind.NONE) openSettings()
    }

    override fun onSaveInstanceState(out: Bundle) {
        super.onSaveInstanceState(out)
        out.putInt("page", page)
    }

    override fun onResume() {
        super.onResume()
        cluster.style = ObdDashStyle.get(this)
        detailsKey = ""
        Obd.addListener(update)
        Obd.acquire(tag, all = true, fast = true)
        if (Obd.state.status == Obd.Status.CONNECTED) Obd.requestDtcs()
        cluster.selfTest()
        root.post { layoutPages() }
    }

    override fun onPause() {
        Obd.removeListener(update)
        Obd.release(tag)
        super.onPause()
    }

    private fun openSettings() = startActivity(Intent(this, SettingsActivity::class.java))

    override fun dispatchTouchEvent(ev: MotionEvent): Boolean {
        swipe.onTouch(ev)
        when (ev.actionMasked) {
            MotionEvent.ACTION_DOWN -> { downX = ev.x; downY = ev.y; downAt = SystemClock.uptimeMillis() }
            // Tocco sul cruscotto senza collegamento: il messaggio dice cosa manca, e si sistema nelle impostazioni.
            MotionEvent.ACTION_UP -> if (hypot(ev.x - downX, ev.y - downY) <= ViewConfiguration.get(this).scaledTouchSlop * 2 &&
                SystemClock.uptimeMillis() - downAt < 800 && Obd.state.status != Obd.Status.CONNECTED && inside(cluster, ev)) {
                openSettings()
                return true
            }
        }
        return super.dispatchTouchEvent(ev)
    }

    private fun inside(v: View, ev: MotionEvent): Boolean {
        val at = IntArray(2).also { v.getLocationInWindow(it) }
        return ev.x >= at[0] && ev.x < at[0] + v.width && ev.y >= at[1] && ev.y < at[1] + v.height
    }

    @Deprecated("Activity.onBackPressed")
    override fun onBackPressed() {
        @Suppress("DEPRECATION")
        if (wide && page == 1) showPage(0) else super.onBackPressed()
    }

    // ---- pagine ----

    private fun layoutPages() {
        val w = root.width - root.paddingLeft - root.paddingRight
        val h = root.height - root.paddingTop - root.paddingBottom
        if (w <= 0 || h <= 0) return
        detailsKey = ""
        if (wide) {
            scale = (h / density / 400f).coerceIn(0.9f, 1.4f)
            cluster.layoutParams = FrameLayout.LayoutParams(-1, -1)
            details.layoutParams = FrameLayout.LayoutParams(-1, -1)
            cluster.translationX = if (page == 1) -root.width.toFloat() else 0f
            details.translationX = if (page == 1) 0f else root.width.toFloat()
        } else {
            scale = (w / density / 400f).coerceIn(0.9f, 1.4f)
            val top = (w * 0.56f).toInt().coerceAtMost(h / 2)
            cluster.layoutParams = FrameLayout.LayoutParams(-1, top, Gravity.TOP).apply { topMargin = name.layoutParams.height }
            details.layoutParams = FrameLayout.LayoutParams(-1, h - top - name.layoutParams.height, Gravity.BOTTOM)
            cluster.translationX = 0f
            details.translationX = 0f
        }
        placeGear()
        refresh()
        askDiagnosis()
    }

    /** Nome e ingranaggio solo in verticale: in orizzontale coprirebbero il cruscotto, e il pulsante sta nella seconda pagina. */
    private fun placeGear() {
        gear.visibility = if (wide) View.GONE else View.VISIBLE
        name.visibility = gear.visibility
        dots.visibility = if (wide) View.VISIBLE else View.GONE
    }

    private fun showPage(p: Int) {
        if (p == page) return
        page = p
        val w = root.width.toFloat()
        cluster.animate().translationX(if (p == 1) -w else 0f).setDuration(220).start()
        details.animate().translationX(if (p == 1) 0f else w).setDuration(220).start()
        placeGear()
        drawDots()
        askDiagnosis()
    }

    private val detailsShown get() = !wide || page == 1

    /** La diagnosi si legge solo con i dettagli in vista. */
    private fun askDiagnosis() {
        val s = Obd.state
        if (detailsShown && s.status == Obd.Status.CONNECTED && s.diag == null && !diag.moving && !s.diagReading) Obd.requestDiagnosis()
    }

    private fun drawDots() {
        dots.removeAllViews()
        dots.setPadding(0, 0, 0, px(8f))
        for (k in 0..1) dots.addView(View(this).apply {
            background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(if (k == page) Color.WHITE else 0x66FFFFFF) }
        }, LinearLayout.LayoutParams(px(7f), px(7f)).apply { marginStart = px(4f); marginEnd = px(4f) })
    }

    private fun refresh() {
        val s = Obd.state
        cluster.update(s, when (s.status) {
            Obd.Status.CONNECTED -> null
            Obd.Status.NOT_SET -> getString(R.string.app_hint_choose)
            else -> ObdUi.status(s).first
        })
        diag.track(s, visible = detailsShown)
        fillDetails(s)
        drawDots()
    }

    // ---- dettagli ----

    /** Cosa c'e' nei dettagli: si ricostruiscono solo se cambia, se no si aggiornano i valori. */
    private var detailsKey = ""
    private val valueViews = mutableMapOf<ObdPid, TextView>()
    private val diag by lazy { ObdDiagView(this) { ObdUi.searchCode(this, it) } }
    private val scrolls = mutableListOf<ScrollView>()

    private fun fillDetails(s: Obd.State) {
        val key = listOf(diag.key(s), s.supported, s.clear, s.device, s.odometer, ObdDashStyle.get(this), ObdVehicle.describe(this),
            root.width, root.height).joinToString("|")
        if (key == detailsKey) {
            for ((p, tv) in valueViews) tv.text = "${ObdUi.valueText(s, p)} ${p.unit}"
            return
        }
        detailsKey = key
        valueViews.clear()
        val kept = scrolls.map { it.scrollY }
        scrolls.clear()
        details.removeAllViews()
        val values = column().also { fillValues(it, s) }
        val faults = column().also { fillFaults(it, s) }
        if (wide) {
            details.addView(LinearLayout(this).apply {
                setPadding(px(10f), px(6f), px(10f), px(22f))
                addView(scroll(values), LinearLayout.LayoutParams(0, -1, 1f))
                addView(scroll(faults), LinearLayout.LayoutParams(0, -1, 1.3f))
            }, FrameLayout.LayoutParams(-1, -1))
        } else {
            details.addView(scroll(column().apply { addView(values); addView(faults) }), FrameLayout.LayoutParams(-1, -1))
        }
        if (kept.size == scrolls.size) scrolls.forEachIndexed { i, v -> if (kept[i] > 0) v.post { v.scrollTo(0, kept[i]) } }
    }

    private fun scroll(v: View) = ScrollView(this).apply { addView(v); scrolls += this }

    private fun column() = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(px(8f), px(4f), px(8f), px(4f))
    }

    private fun label(t: String, color: Int = Color.WHITE, size: Float = 16f, bold: Boolean = false) = TextView(this).apply {
        text = t
        setTextColor(color)
        textSize = size * scale
        if (bold) typeface = Typeface.DEFAULT_BOLD
    }

    private fun heading(box: LinearLayout, t: String) = box.addView(label(t.uppercase(), ObdUi.ACCENT, 12f, true).apply {
        letterSpacing = 0.1f
        setPadding(0, px(12f), 0, px(4f))
    })

    private fun fillValues(box: LinearLayout, s: Obd.State) {
        val (statusText, statusColor) = ObdUi.status(s)
        box.addView(label("●  $statusText", statusColor, 16f).apply { maxLines = 2; ellipsize = TextUtils.TruncateAt.END })
        if (s.status == Obd.Status.CONNECTED) {
            val link = listOfNotNull(s.adapter.takeIf { it.isNotEmpty() }, s.protocol.takeIf { it.isNotEmpty() }?.let { ObdUi.protocol(it) })
            if (link.isNotEmpty()) box.addView(label(link.joinToString(" · "), ObdUi.OFF, 13f))
        }
        ObdVehicle.describe(this).takeIf { it.isNotEmpty() }?.let { box.addView(label(getString(R.string.obd_vehicle, it), ObdUi.OFF, 13f)) }
        heading(box, getString(R.string.obd_details_values))
        val sup = s.supported
        if (sup == null) {
            box.addView(label(getString(R.string.obd_values_wait), ObdUi.OFF, 15f))
            return
        }
        for (p in ObdPid.entries.filter { it.pid in sup }) {
            val v = label("${ObdUi.valueText(s, p)} ${p.unit}", Color.WHITE, 18f).apply { gravity = Gravity.END }
            valueViews[p] = v
            box.addView(pair(p.label, v))
        }
        if (s.odometer != null && ObdPid.PSA_ODOMETER.pid !in sup) box.addView(pair(ObdPid.PSA_ODOMETER.label,
            label("${ObdPid.PSA_ODOMETER.format(s.odometer)} ${ObdPid.PSA_ODOMETER.unit}", Color.WHITE, 18f)))
        if (Psa.PIDS.any { it.pid in sup }) box.addView(label(getString(R.string.psa_note), ObdUi.OFF, 12f))
    }

    private fun pair(name: String, value: View) = LinearLayout(this).apply {
        gravity = Gravity.CENTER_VERTICAL
        setPadding(0, px(3f), 0, px(3f))
        addView(label(name, ObdUi.OFF, 15f), LinearLayout.LayoutParams(0, -2, 1f))
        addView(value)
    }

    private fun fillFaults(box: LinearLayout, s: Obd.State) {
        val connected = s.status == Obd.Status.CONNECTED
        diag.scale = scale
        diag.fill(box, getString(R.string.obd_dash_faults), s) { detailsKey = ""; refresh() }

        heading(box, getString(R.string.obd_dash_functions))
        if (connected) box.addView(button(getString(R.string.obd_dtc_reread)) { diag.reread() })
        if (connected && !diag.moving && (!s.dtcs.isNullOrEmpty() || s.mil == true)) {
            box.addView(button(getString(R.string.obd_dtc_clear), 0xFF5A2621.toInt()) { askClear() })
            box.addView(label(getString(R.string.obd_dtc_clear_hint), ObdUi.OFF, 12f).apply { setPadding(0, px(2f), 0, px(4f)) })
        }
        clearText(s)?.let { (t, color) -> box.addView(label(t, color, 15f).apply { setPadding(0, px(4f), 0, px(4f)) }) }
        box.addView(button(getString(R.string.obd_dash_style_row, ObdDashStyle.style(this).label)) {
            ObdUi.chooseDashStyle(this) { st ->
                cluster.style = st.id
                detailsKey = ""
                refresh()
            }
        })
        box.addView(button(getString(R.string.obd_settings_title)) { openSettings() })
    }

    private fun clearText(s: Obd.State): Pair<String, Int>? = when (s.clear) {
        Obd.Clear.NONE -> null
        Obd.Clear.RUNNING -> getString(R.string.obd_dtc_clearing) to ObdUi.WAIT
        Obd.Clear.DONE -> getString(R.string.obd_dtc_cleared) to ObdUi.OK
        Obd.Clear.REFUSED -> getString(R.string.obd_dtc_clear_refused) to ObdUi.BAD
        Obd.Clear.FAILED -> getString(R.string.obd_dtc_clear_failed) to ObdUi.BAD
    }

    private fun button(t: String, bg: Int = 0xFF2A3340.toInt(), onClick: () -> Unit) = label(t).apply {
        gravity = Gravity.CENTER_VERTICAL
        setPadding(px(14f), px(12f), px(14f), px(12f))
        background = PhoneUi.rounded(bg, px(10f).toFloat())
        isFocusable = true
        setOnClickListener { onClick() }
        layoutParams = LinearLayout.LayoutParams(-1, -2).apply { topMargin = px(6f) }
    }

    /** Prima velocita' e giri, poi le conseguenze, poi la conferma con i codici. [Obd] rifa' il controllo. */
    private fun askClear() {
        val s = Obd.state
        val speed = s.values[ObdPid.SPEED.pid]
        val rpm = s.values[ObdPid.RPM.pid]
        if (speed == null || speed > 0.0 || (rpm != null && rpm > 1100.0)) {
            Diag.log("Cancellazione non permessa (velocita' ${speed?.toInt() ?: "?"}, giri ${rpm?.toInt() ?: "?"})")
            Toast.makeText(this, R.string.obd_dtc_clear_need_stop, Toast.LENGTH_LONG).show()
            return
        }
        AlertDialog.Builder(this)
            .setTitle(R.string.obd_dtc_clear_title)
            .setMessage(R.string.obd_dtc_clear_msg)
            .setNegativeButton(R.string.obd_cancel, null)
            .setPositiveButton(R.string.obd_continue) { _, _ ->
                AlertDialog.Builder(this)
                    .setTitle(R.string.obd_dtc_clear_confirm_title)
                    .setMessage(getString(R.string.obd_dtc_clear_confirm_msg, s.dtcs?.joinToString(", ")?.ifEmpty { null } ?: "—"))
                    .setNegativeButton(R.string.obd_cancel, null)
                    .setPositiveButton(R.string.obd_dtc_clear_go) { _, _ ->
                        Diag.log("Cancellazione dei codici confermata")
                        Obd.requestClear()
                    }
                    .show()
            }
            .show()
    }
}
