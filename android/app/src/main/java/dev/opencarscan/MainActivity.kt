package dev.opencarscan

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.content.pm.ActivityInfo
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.os.Handler
import android.os.Looper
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
import android.widget.SeekBar
import android.widget.TextView
import android.widget.Toast
import dev.opencarscan.obd.Ev
import dev.opencarscan.obd.Fuel
import dev.opencarscan.obd.Obd
import dev.opencarscan.obd.ObdAlerts
import dev.opencarscan.obd.ObdDashStyle
import dev.opencarscan.obd.ObdDiagView
import dev.opencarscan.obd.ObdPid
import dev.opencarscan.obd.ObdPrefs
import dev.opencarscan.obd.ObdSource
import dev.opencarscan.obd.ObdUi
import dev.opencarscan.obd.ObdVehicle
import dev.opencarscan.obd.Psa
import dev.opencarscan.obd.Recorder
import dev.opencarscan.obd.Replay
import dev.opencarscan.obd.TripCalc
import dev.opencarscan.ui.ObdClusterView
import dev.opencarscan.ui.PaneSwipe
import java.text.DateFormat
import java.util.Date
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
    private lateinit var toolbox: ImageView
    private lateinit var name: TextView
    private var page = 0
    private val tag = "telefono@${System.identityHashCode(this)}"
    private val update: () -> Unit = { if (Replay.rec == null) refresh() }
    private val alert = AlertBar(this)
    private lateinit var player: LinearLayout
    /** Il cruscotto allo specchio, da riflettere nel parabrezza. */
    private var hud = false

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
        fun round(icon: Int, title: Int, onClick: () -> Unit) = ImageView(this).apply {
            setImageResource(icon)
            contentDescription = getString(title)
            background = PhoneUi.rounded(0x66202833, 40 * density)
            val p = (11 * density).toInt()
            setPadding(p, p, p, p)
            setOnClickListener { onClick() }
        }
        gear = round(R.drawable.ic_settings, R.string.obd_settings_title) { openSettings() }
        toolbox = round(R.drawable.ic_chart, R.string.tools_title) { openTools() }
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
        root.addView(toolbox, FrameLayout.LayoutParams((46 * density).toInt(), (46 * density).toInt(), Gravity.TOP or Gravity.END).apply { rightMargin = (52 * density).toInt() })
        player = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; background = PhoneUi.rounded(0xFF161B22.toInt(), 14 * density); visibility = View.GONE }
        root.addView(player, FrameLayout.LayoutParams(-1, -2, Gravity.TOP))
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
        val first = savedInstanceState == null && ObdPrefs.source(this).kind == ObdSource.Kind.NONE
        if (!Terms.accepted(this)) Terms.ask(this) { if (first) openSettings() } else if (first) openSettings()
    }

    override fun onNewIntent(i: Intent) {
        super.onNewIntent(i)
        if (i.getBooleanExtra(ToolsActivity.EXTRA_HUD, false)) setHud(true)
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
        ObdAlerts.listeners += alert
        Recorder.onAppOpen(this)
        Obd.acquire(tag, all = true, fast = true, watch = Obd.Watch(emptyList(), faults = true))
        startReplay()
        if (Obd.state.status == Obd.Status.CONNECTED) Obd.requestDtcs()
        cluster.selfTest()
        root.post { layoutPages() }
    }

    override fun onPause() {
        Obd.removeListener(update)
        ObdAlerts.listeners -= alert
        main.removeCallbacks(frame)
        Replay.playing = false
        Obd.release(tag)
        super.onPause()
    }

    private fun openTools() = startActivity(Intent(this, ToolsActivity::class.java))

    // ---- riflesso sul parabrezza ----

    @Suppress("DEPRECATION")
    private fun setHud(on: Boolean) {
        if (hud == on) return
        hud = on
        if (on) Toast.makeText(this, R.string.hud_hint, Toast.LENGTH_LONG).show()
        requestedOrientation = if (on) ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE else ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
        window.attributes = window.attributes.apply { screenBrightness = if (on) 1f else -1f }
        root.systemUiVisibility = if (on) View.SYSTEM_UI_FLAG_FULLSCREEN or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY else 0
        cluster.scaleX = if (on) -1f else 1f
        page = 0
        layoutPages()
    }

    // ---- riproduzione ----

    private val main = Handler(Looper.getMainLooper())
    private var seek: SeekBar? = null
    private var time: TextView? = null
    private var play: TextView? = null
    private val frame = object : Runnable {
        override fun run() {
            refresh()
            if (Replay.rec != null) main.postDelayed(this, if (Replay.playing) 40 else 250)
        }
    }

    private fun startReplay() {
        main.removeCallbacks(frame)
        val r = Replay.rec
        player.visibility = if (r == null) View.GONE else View.VISIBLE
        if (r == null) return
        player.removeAllViews()
        val pad = (8 * density).toInt()
        fun text(t: String, onClick: (() -> Unit)? = null) = TextView(this).apply {
            text = t
            textSize = 15f
            setTextColor(Color.WHITE)
            gravity = Gravity.CENTER
            minimumHeight = (46 * density).toInt()
            setPadding(pad, 0, pad, 0)
            onClick?.let { f -> minimumWidth = minimumHeight; setOnClickListener { f() } }
            player.addView(this)
        }
        play = text("") { if (!Replay.playing && Replay.t >= r.ms) Replay.t = 0; Replay.playing = !Replay.playing; main.removeCallbacks(frame); frame.run() }
        seek = SeekBar(this).apply {
            max = (r.ms / 100).toInt()
            contentDescription = getString(R.string.rec_play)
            setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
                override fun onProgressChanged(b: SeekBar, v: Int, hand: Boolean) { if (hand) Replay.t = v * 100L }
                override fun onStartTrackingTouch(b: SeekBar) {}
                override fun onStopTrackingTouch(b: SeekBar) {}
            })
            player.addView(this, LinearLayout.LayoutParams(0, -2, 1f))
        }
        time = text("")
        lateinit var speed: TextView
        speed = text("1×") { Replay.speed = when (Replay.speed) { 1 -> 2; 2 -> 5; 5 -> 20; else -> 1 }; speed.text = "${Replay.speed}×" }
        speed.text = "${Replay.speed}×"
        text("✕") { Replay.stop(); startReplay(); detailsKey = ""; refresh() }.contentDescription = getString(R.string.rec_close)
        frame.run()
    }

    private fun openSettings() = startActivity(Intent(this, SettingsActivity::class.java))

    override fun dispatchTouchEvent(ev: MotionEvent): Boolean {
        swipe.onTouch(ev)
        when (ev.actionMasked) {
            MotionEvent.ACTION_DOWN -> { downX = ev.x; downY = ev.y; downAt = SystemClock.uptimeMillis() }
            // Tocco sul cruscotto senza collegamento: il messaggio dice cosa manca, e si sistema nelle impostazioni.
            MotionEvent.ACTION_UP -> if (hypot(ev.x - downX, ev.y - downY) <= ViewConfiguration.get(this).scaledTouchSlop * 2 &&
                SystemClock.uptimeMillis() - downAt < 800 && (hud || Replay.rec == null && Obd.state.status != Obd.Status.CONNECTED && inside(cluster, ev))) {
                if (hud) setHud(false) else openSettings()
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
        if (hud) setHud(false) else if (wide && page == 1) showPage(0) else super.onBackPressed()
    }

    // ---- pagine ----

    private fun layoutPages() {
        val w = root.width - root.paddingLeft - root.paddingRight
        val h = root.height - root.paddingTop - root.paddingBottom
        if (w <= 0 || h <= 0) return
        detailsKey = ""
        if (hud) {
            cluster.layoutParams = FrameLayout.LayoutParams(-1, -1)
            cluster.translationX = 0f
            details.translationX = 10_000f
        } else if (wide) {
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
        gear.visibility = if (wide || hud) View.GONE else View.VISIBLE
        name.visibility = gear.visibility
        toolbox.visibility = gear.visibility
        dots.visibility = if (wide && !hud) View.VISIBLE else View.GONE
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
        if (Replay.rec == null && !hud && detailsShown && s.status == Obd.Status.CONNECTED && s.diag == null && !diag.moving && !s.diagReading) Obd.requestDiagnosis()
    }

    private fun drawDots() {
        dots.removeAllViews()
        dots.setPadding(0, 0, 0, px(8f))
        for (k in 0..1) dots.addView(View(this).apply {
            background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(if (k == page) Color.WHITE else 0x66FFFFFF) }
        }, LinearLayout.LayoutParams(px(7f), px(7f)).apply { marginStart = px(4f); marginEnd = px(4f) })
    }

    private fun refresh() {
        val replay = Replay.state()
        val s = replay ?: Obd.state
        Replay.rec?.let { r ->
            seek?.progress = (Replay.t / 100).toInt()
            time?.text = "${Units.clock(Replay.t)} / ${Units.clock(r.ms)}"
            play?.showPlaying(Replay.playing)
        }
        cluster.update(s, when (s.status) {
            Obd.Status.CONNECTED -> null
            Obd.Status.NOT_SET -> getString(R.string.app_hint_choose)
            else -> ObdUi.status(s).first
        })
        if (replay == null) diag.track(s, visible = detailsShown && !hud)
        fillDetails(s)
        drawDots()
        toolbox.background.setTint(if (Recorder.on) 0xFFB3261E.toInt() else 0x66202833)
    }

    // ---- dettagli ----

    /** Cosa c'e' nei dettagli: si ricostruiscono solo se cambia, se no si aggiornano i valori. */
    private var detailsKey = ""
    private val valueViews = mutableMapOf<ObdPid, TextView>()
    private var useView: TextView? = null

    /** Il consumo di adesso, da fermo all'ora e in viaggio per strada fatta; null se non si puo' calcolare. */
    private fun useNow(s: Obd.State): String? {
        if (s.status != Obd.Status.CONNECTED || Replay.rec != null) return null
        val car = Garage.current(this)
        val litres = TripCalc.litresPerHour(Fuel.of(car?.fuel) ?: Fuel.of(s.fuelType), car?.cc ?: 0.0) { s.values[it.pid] } ?: return null
        val speed = s.values[ObdPid.SPEED.pid] ?: 0.0
        return if (speed >= 5 && litres > 0) Units.use(litres / speed * 100) else ObdPid.FUEL_RATE.text(litres)
    }
    private val diag by lazy { ObdDiagView(this, onHistory = { FaultHistoryActivity.open(this) }) { ObdUi.searchCode(this, it) } }
    private val scrolls = mutableListOf<ScrollView>()

    private fun fillDetails(s: Obd.State) {
        val key = listOf(diag.key(s), s.supported, s.clear, s.device, s.odometer, ObdDashStyle.get(this), ObdVehicle.describe(this), Replay.rec != null, useNow(s) == null, Recorder.on,
            root.width, root.height).joinToString("|")
        if (key == detailsKey) {
            for ((p, tv) in valueViews) tv.text = "${ObdUi.valueText(s, p)} ${p.unit}"
            useView?.text = useNow(s)
            return
        }
        detailsKey = key
        valueViews.clear()
        useView = null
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
        val (statusText, statusColor) = Replay.rec?.let { getString(R.string.rec_of, DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT).format(Date(it.start))) to ObdUi.ACCENT } ?: ObdUi.status(s)
        box.addView(label("●  $statusText", statusColor, 16f).apply { maxLines = 2; ellipsize = TextUtils.TruncateAt.END })
        if (s.status == Obd.Status.CONNECTED) {
            val link = listOfNotNull(s.adapter.takeIf { it.isNotEmpty() }, s.protocol.takeIf { it.isNotEmpty() }?.let { ObdUi.protocol(it) })
            if (link.isNotEmpty()) box.addView(label(link.joinToString(" · "), ObdUi.OFF, 13f))
        }
        ObdVehicle.describe(this).takeIf { it.isNotEmpty() }?.let { box.addView(label(getString(R.string.obd_vehicle, it), ObdUi.OFF, 13f)) }
        heading(box, getString(R.string.obd_details_values))
        useNow(s)?.let { t -> useView = label(t, Color.WHITE, 18f).also { box.addView(pair(getString(R.string.trip_now), it)) } }
        val sup = s.supported
        if (sup == null) {
            box.addView(label(getString(R.string.obd_values_wait), ObdUi.OFF, 15f))
            return
        }
        for (p in ObdPid.entries.filter { it.pid in sup }) {
            val v = label("${ObdUi.valueText(s, p)} ${p.unit}", Color.WHITE, 18f).apply { gravity = Gravity.END }
            valueViews[p] = v
            box.addView(pair(p.label, v).apply { if (Replay.rec == null) setOnClickListener { startActivity(Intent(this@MainActivity, ToolsActivity::class.java).putExtra(ToolsActivity.EXTRA_CHART, p.name)) } })
        }
        if (s.odometer != null && ObdPid.PSA_ODOMETER.pid !in sup) box.addView(pair(ObdPid.PSA_ODOMETER.label,
            label("${ObdPid.PSA_ODOMETER.format(s.odometer)} ${ObdPid.PSA_ODOMETER.unit}", Color.WHITE, 18f)))
        if (Psa.PIDS.any { it.pid in sup }) box.addView(label(getString(R.string.psa_note), ObdUi.OFF, 12f))
        if (Ev.PIDS.any { it.pid in sup }) box.addView(label(getString(R.string.ev_note), ObdUi.OFF, 12f))
    }

    private fun pair(name: String, value: View) = LinearLayout(this).apply {
        gravity = Gravity.CENTER_VERTICAL
        setPadding(0, px(3f), 0, px(3f))
        addView(label(name, ObdUi.OFF, 15f), LinearLayout.LayoutParams(0, -2, 1f))
        addView(value)
    }

    private fun fillFaults(box: LinearLayout, s: Obd.State) {
        if (Replay.rec != null) return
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
        box.addView(button((if (Recorder.on) "● " else "") + getString(R.string.tools_title), if (Recorder.on) 0xFF7A1F1A.toInt() else 0xFF2A3340.toInt()) { openTools() })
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

/** Triangolo o due barre, disegnati: dei caratteri qualche telefono fa faccine colorate. */
private fun TextView.showPlaying(on: Boolean) {
    if (tag == on) return
    tag = on
    setCompoundDrawablesWithIntrinsicBounds(if (on) R.drawable.ic_pause else R.drawable.ic_play, 0, 0, 0)
    contentDescription = context.getString(if (on) R.string.rec_pause else R.string.rec_play)
}
