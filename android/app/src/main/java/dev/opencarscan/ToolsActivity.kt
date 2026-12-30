package dev.opencarscan

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.ClipData
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Typeface
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputFilter
import android.text.InputType
import android.view.KeyEvent
import android.view.View
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.widget.EditText
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.core.content.FileProvider
import dev.opencarscan.PhoneUi.dp
import dev.opencarscan.obd.AlertGate
import dev.opencarscan.obd.Elm327
import dev.opencarscan.obd.Fuel
import dev.opencarscan.obd.Obd
import dev.opencarscan.obd.ObdAlerts
import dev.opencarscan.obd.ObdPicker
import dev.opencarscan.obd.ObdPid
import dev.opencarscan.obd.ObdHistory
import dev.opencarscan.obd.ObdUi
import dev.opencarscan.obd.RecFile
import dev.opencarscan.obd.Recent
import dev.opencarscan.obd.Recorder
import dev.opencarscan.obd.Recording
import dev.opencarscan.obd.Replay
import dev.opencarscan.obd.TripCalc
import dev.opencarscan.ui.StripsView
import java.io.ByteArrayOutputStream
import java.io.File
import java.text.DateFormat
import java.text.DecimalFormatSymbols
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle
import java.util.Date
import java.util.Locale

/** Viaggi, grafico dal vivo, avvisi, manutenzione, prezzi di ricarica e terminale: una pagina alla volta. */
class ToolsActivity : Activity() {

    private enum class Page { MENU, TRIPS, TRIP, CHART, ALERTS, UPKEEP, CHARGE, TERMINAL }

    private lateinit var scroll: ScrollView
    private lateinit var page: LinearLayout
    private var now = Page.MENU
    private var direct = false
    private var trip: Recorder.Item? = null
    /** Cosa rifare a ogni stato nuovo dell'OBD, nella pagina aperta. */
    private var tick: (() -> Unit)? = null
    private val update: () -> Unit = { tick?.invoke() }
    private val alert = AlertBar(this)
    private val main = Handler(Looper.getMainLooper())
    private val dates = DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT)

    override fun onCreate(saved: Bundle?) {
        super.onCreate(saved)
        page = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; val p = dp(this@ToolsActivity, 16); setPadding(p, p, p, 2 * p) }
        scroll = ScrollView(this).apply { fitsSystemWindows = true; isVerticalScrollBarEnabled = false; setBackgroundColor(PhoneUi.BG); addView(page) }
        setContentView(scroll)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        direct = intent.hasExtra(EXTRA_CHART)
        val first = if (direct) Page.CHART else saved?.getString("page")?.let { Page.valueOf(it) }?.takeIf { it != Page.TRIP } ?: Page.MENU
        intent.getStringExtra(EXTRA_CHART)?.let { id -> val c = chosen(); if (c.none { it.name == id }) choose((listOf(ObdPid.valueOf(id)) + c).take(MAX)) }
        open(first)
    }

    override fun onSaveInstanceState(out: Bundle) { super.onSaveInstanceState(out); out.putString("page", now.name) }

    override fun onResume() {
        super.onResume()
        Obd.addListener(update)
        ObdAlerts.listeners += alert
        Obd.acquire(TAG, all = true, fast = true, watch = Obd.Watch(emptyList(), faults = true))
        update()
    }

    override fun onPause() {
        Obd.removeListener(update)
        ObdAlerts.listeners -= alert
        Obd.release(TAG)
        super.onPause()
    }

    @Deprecated("Activity.onBackPressed")
    override fun onBackPressed() {
        @Suppress("DEPRECATION")
        when {
            now == Page.MENU || direct -> super.onBackPressed()
            now == Page.TRIP -> open(Page.TRIPS)
            else -> open(Page.MENU)
        }
    }

    // ---- pezzi ----

    private fun open(p: Page) {
        now = p
        tick = null
        page.removeAllViews()
        page.addView(TextView(this).apply {
            text = getString(when (p) {
                Page.MENU -> R.string.tools_title
                Page.TRIPS, Page.TRIP -> R.string.rec_title
                Page.CHART -> R.string.chart_title
                Page.ALERTS -> R.string.alerts_title
                Page.UPKEEP -> R.string.upkeep_title
                Page.CHARGE -> R.string.charge_title
                Page.TERMINAL -> R.string.terminal_title
            })
            textSize = 24f
            setTextColor(PhoneUi.TEXT)
        })
        when (p) {
            Page.MENU -> menu()
            Page.TRIPS -> trips()
            Page.TRIP -> trip?.let(::trip)
            Page.CHART -> chart()
            Page.ALERTS -> alerts()
            Page.UPKEEP -> upkeep()
            Page.CHARGE -> charge()
            Page.TERMINAL -> terminal()
        }
        scroll.scrollTo(0, 0)
    }

    private fun hint(t: String, color: Int = PhoneUi.MUTED) = TextView(this).apply {
        text = t
        textSize = 13f
        setTextColor(color)
        setPadding(dp(context, 4), dp(context, 6), dp(context, 4), dp(context, 2))
        page.addView(this)
    }

    private fun button(t: String, primary: Boolean = true, onClick: () -> Unit) = PhoneUi.button(this, t, primary, onClick).also {
        page.addView(it, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(this@ToolsActivity, 10) })
    }

    private fun group(s: LinearLayout) = page.addView(s, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(this@ToolsActivity, 12) })

    // ---- menu ----

    private fun menu() {
        val s = PhoneUi.section(this, null)
        fun item(icon: Int, color: Int, title: Int, sub: String, go: () -> Unit) = PhoneUi.row(s, icon, color, getString(title), sub, onClick = go)
        item(R.drawable.ic_list, PhoneUi.BLUE, R.string.rp_title, getString(R.string.rp_row)) { ReportActivity.open(this, ObdHistory.carKey(this, ObdHistory.simulated(this)), ObdHistory.simulated(this)) }
        item(R.drawable.ic_event, PhoneUi.AMBER, R.string.fh_title, getString(R.string.fh_row)) { FaultHistoryActivity.open(this) }
        item(R.drawable.ic_battery, PhoneUi.GREEN, R.string.bat_title, getString(R.string.bat_row)) { startActivity(Intent(this, BatteryHistoryActivity::class.java)) }
        val trips = item(R.drawable.ic_car, PhoneUi.GREEN, R.string.rec_title, getString(R.string.rec_hint)) { open(Page.TRIPS) }
        item(R.drawable.ic_chart, PhoneUi.BLUE, R.string.chart_title, ObdPid.entries.filter { it in chosen() }.joinToString(", ") { it.label }) { open(Page.CHART) }
        item(R.drawable.ic_obd, PhoneUi.CORAL, R.string.alerts_title, getString(R.string.alerts_hint)) { open(Page.ALERTS) }
        val car = Garage.current(this)
        val late = car?.upkeep.orEmpty().filter { it.due(car!!.km).over }
        val up = item(R.drawable.ic_settings, PhoneUi.AMBER, R.string.upkeep_title,
            if (late.isEmpty()) getString(R.string.upkeep_hint) else late.joinToString("\n") { "${it.name}: ${getString(R.string.upkeep_over)}" }) { open(Page.UPKEEP) }
        if (late.isNotEmpty()) up.subtitle.setTextColor(ObdUi.BAD)
        item(R.drawable.ic_power, PhoneUi.GREEN, R.string.charge_title, getString(R.string.charge_row)) { open(Page.CHARGE) }
        item(R.drawable.ic_list, PhoneUi.GREY, R.string.terminal_title, getString(R.string.terminal_hint)) { open(Page.TERMINAL) }
        item(R.drawable.ic_speed, PhoneUi.LAVENDER, R.string.hud_title, getString(R.string.hud_hint)) { back(EXTRA_HUD) }
        group(s)
        tick = { if (Recorder.on) { trips.subtitle.text = "● ${getString(R.string.rec_now)}"; trips.subtitle.setTextColor(ObdUi.BAD) } }
        tick?.invoke()
    }

    /** Torna al cruscotto con qualcosa da fare. */
    private fun back(extra: String) {
        startActivity(Intent(this, MainActivity::class.java).putExtra(extra, true).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP))
        finish()
    }

    // ---- prezzi di ricarica ----

    private fun charge() {
        hint(getString(R.string.charge_hint))
        val state = hint(getString(R.string.charge_wait))
        Thread {
            val rows = ChargePrices.load(applicationContext)
            main.post {
                if (isDestroyed || state.parent == null) return@post // nel frattempo si e' cambiata pagina
                if (rows == null) { state.text = getString(R.string.charge_none); return@post }
                page.removeView(state)
                val date = DateTimeFormatter.ofLocalizedDate(FormatStyle.SHORT)
                fun told(name: String, p: List<Pair<Double, Double>>) = ChargePrices.steps(p).map { (kw, v) ->
                    if (kw > 0) getString(R.string.charge_from, "%.0f".format(kw), price(v)) else "$name ${price(v)} €"
                }
                val s = PhoneUi.section(this, null)
                for (r in rows) PhoneUi.row(s, R.drawable.ic_power, PhoneUi.GREEN, r.name, (told("AC", r.ac) + told("DC", r.dc)).joinToString(" · ") + "\n" +
                    listOfNotNull(r.app.takeIf { it.isNotEmpty() }?.let { getString(R.string.charge_app, it) }, date.format(r.day)).joinToString(" · "))
                group(s)
            }
        }.start()
    }

    // ---- viaggi ----

    private fun price(v: Double) = String.format(Locale.getDefault(), "%.2f", v)

    private fun trips() {
        hint(getString(R.string.rec_hint))
        val go = button("") { if (Recorder.on) Recorder.stop(hand = true) else { Recorder.start(); askNotice() }; tick?.invoke() }
        val state = hint("")
        val s = PhoneUi.section(this, null)
        PhoneUi.switchRow(s, R.drawable.ic_car, PhoneUi.GREEN, getString(R.string.rec_auto), getString(R.string.rec_auto_sub), Recorder.auto(this)) { Recorder.setAuto(this, it); if (it) askNotice() }
        PhoneUi.row(s, R.drawable.ic_link, PhoneUi.BLUE, getString(R.string.rec_import), getString(R.string.rec_import_sub)) {
            @Suppress("DEPRECATION")
            startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true), REQ_IMPORT)
        }
        group(s)
        val list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        page.addView(list)
        hint(getString(R.string.rec_rule, Recorder.LIMIT_MB))
        var was: Boolean? = null
        tick = {
            go.text = getString(if (Recorder.on) R.string.rec_stop else R.string.rec_start)
            val bad = when (Recorder.problem) { Recorder.Problem.NONE -> 0; Recorder.Problem.SPACE -> R.string.rec_problem_space; Recorder.Problem.WRITE -> R.string.rec_problem_write }
            state.text = when {
                bad != 0 -> getString(bad)
                Recorder.on -> "● ${getString(R.string.rec_now)}" + if (Recorder.since > 0) " · ${Units.clock(System.currentTimeMillis() - Recorder.since)}" else ""
                else -> getString(R.string.rec_manual_hint)
            }
            state.setTextColor(if (bad != 0 || Recorder.on) ObdUi.BAD else PhoneUi.MUTED)
            if (was != Recorder.on) { was = Recorder.on; loadTrips(list) }
        }
        tick?.invoke()
    }

    /** Da Android 13 la notifica della registrazione vuole il permesso; senza, si registra lo stesso. */
    private fun askNotice() {
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
    }

    @Deprecated("Activity.onActivityResult")
    override fun onActivityResult(code: Int, result: Int, data: Intent?) {
        @Suppress("DEPRECATION")
        super.onActivityResult(code, result, data)
        if (code != REQ_IMPORT || result != RESULT_OK || data == null) return
        val files = data.clipData?.let { c -> List(c.itemCount) { c.getItemAt(it).uri } } ?: listOfNotNull(data.data)
        Thread {
            val got = files.map { u ->
                runCatching {
                    val b = contentResolver.openInputStream(u)!!.use { i -> ByteArrayOutputStream().also { o -> val buf = ByteArray(64 * 1024); while (o.size() <= MAX_FILE) { val n = i.read(buf); if (n < 0) break; o.write(buf, 0, n) } } }
                    if (b.size() > MAX_FILE) Recorder.Import.BAD else Recorder.import(applicationContext, b.toByteArray())
                }.onFailure { Diag.error("importazione", it) }.getOrDefault(Recorder.Import.BAD)
            }
            runOnUiThread {
                Toast.makeText(this, listOf(Recorder.Import.DONE to R.string.rec_imported, Recorder.Import.ALREADY to R.string.rec_import_dup, Recorder.Import.BAD to R.string.rec_import_bad)
                    .mapNotNull { (k, t) -> got.count { it == k }.takeIf { it > 0 }?.let { getString(t, it) } }.joinToString("\n"), Toast.LENGTH_LONG).show()
                if (!isDestroyed && now == Page.TRIPS) open(Page.TRIPS)
            }
        }.start()
    }

    private fun loadTrips(list: LinearLayout) = Thread {
        val all = Recorder.list(applicationContext)
        runOnUiThread {
            if (isDestroyed || now != Page.TRIPS) return@runOnUiThread
            list.removeAllViews()
            val real = all.filter { it.rec.car != Recorder.SIM }
            val s = PhoneUi.section(this, if (all.isEmpty()) getString(R.string.rec_none) else if (real.size > 1) getString(R.string.rec_total) else null)
            if (real.size > 1) PhoneUi.row(s, R.drawable.ic_fuel, PhoneUi.AMBER, listOfNotNull(Units.far(real.sumOf { it.trip.km }), Units.lasting(real.sumOf { it.trip.moving })).joinToString(" · "),
                listOfNotNull(real.mapNotNull { it.trip.litres }.takeIf { it.isNotEmpty() }?.let { Units.volume(it.sum()) },
                    real.mapNotNull { it.cost }.takeIf { it.isNotEmpty() }?.let { "${getString(R.string.trip_cost)} ${price(it.sum())}" }).joinToString(" · "))
            for (i in all) PhoneUi.row(s, R.drawable.ic_car, if (i.rec.newCodes > 0) PhoneUi.CORAL else PhoneUi.GREEN, dates.format(Date(i.rec.start)) + if (i.keep) " ★" else "",
                listOfNotNull(getString(R.string.rec_sim).takeIf { i.rec.car == Recorder.SIM }, Units.lasting(i.rec.ms / 1000.0), Units.far(i.trip.km), i.trip.per100?.let(Units::use),
                    i.cost?.let(::price), i.rec.newCodes.takeIf { it > 0 }?.let { "${getString(R.string.rec_codes)}: $it" }).joinToString(" · ")) { trip = i; open(Page.TRIP) }
            // Senza titolo le due schede si toccherebbero.
            if (all.isNotEmpty() && real.size <= 1) list.addView(View(this), LinearLayout.LayoutParams(1, dp(this, 12)))
            PhoneUi.addSection(list, s)
        }
    }.start()

    private fun trip(item: Recorder.Item) {
        hint(dates.format(Date(item.rec.start)))
        Thread {
            val r = runCatching { RecFile.read(item.file) }.onFailure { Diag.error("registrazione", it) }.getOrNull()
            runOnUiThread {
                if (isDestroyed || now != Page.TRIP || trip !== item) return@runOnUiThread
                if (r == null) hint(getString(R.string.rec_unreadable), ObdUi.BAD) else showTrip(item, r)
            }
        }.start()
    }

    private fun showTrip(item: Recorder.Item, r: Recording) {
        val t = item.trip
        val s = PhoneUi.section(this, null).apply { setPadding(0, dp(context, 6), 0, dp(context, 6)) }
        fun line(name: String, value: String?, color: Int = PhoneUi.TEXT) {
            if (value == null) return
            s.addView(LinearLayout(this).apply {
                setPadding(dp(context, 16), dp(context, 4), dp(context, 16), dp(context, 4))
                addView(TextView(context).apply { text = name; textSize = 15f; setTextColor(PhoneUi.MUTED) }, LinearLayout.LayoutParams(0, -2, 1f))
                addView(TextView(context).apply { text = value; textSize = 16f; setTextColor(color); typeface = Typeface.DEFAULT_BOLD })
            })
        }
        line(getString(R.string.trip_distance), Units.far(t.km))
        line(getString(R.string.trip_moving), Units.lasting(t.moving))
        line(getString(R.string.trip_still), if (t.still >= 1) Units.lasting(t.still) else null)
        line(getString(R.string.trip_average), ObdPid.SPEED.text(t.average))
        line(getString(R.string.trip_max), ObdPid.SPEED.text(t.max))
        line(getString(R.string.trip_fuel), t.litres?.let(Units::volume))
        line(getString(R.string.trip_use), t.per100?.let(Units::use))
        line(getString(R.string.trip_energy), t.energy?.takeIf { it >= 0.05 }?.let { "%.1f kWh".format(it) })
        line(getString(R.string.trip_energy_use), t.energyPer100?.takeIf { t.energy!! >= 0.05 }?.let(Units::energyUse))
        line(getString(R.string.trip_cost), item.cost?.let(::price))
        t.to100?.let { line(getString(R.string.rec_100), String.format(Locale.getDefault(), "%.1f s ± %.1f", it.first, it.second)) }
        for (c in r.codes) line(c.code, if (c.fresh) getString(R.string.rec_code_new, DateFormat.getTimeInstance(DateFormat.SHORT).format(Date(r.start + c.t))) else getString(R.string.rec_code_old), if (c.fresh) ObdUi.BAD else PhoneUi.TEXT)
        group(s)
        if (t.litres == null && t.energy != null) Unit else if (t.litres == null) hint(getString(R.string.trip_no_fuel)) else if (ObdPid.FUEL_RATE !in r.series && ObdPid.FUEL_MASS !in r.series) hint(getString(R.string.trip_estimate))
        button(getString(R.string.rec_play)) { Replay.start(r); back(EXTRA_REPLAY) }

        val all = r.series.keys.toList()
        charts(r, all) { at -> Replay.start(r, at); back(EXTRA_REPLAY) }

        val more = PhoneUi.section(this, null)
        PhoneUi.switchRow(more, R.drawable.ic_backup, PhoneUi.GREEN, "★ " + getString(R.string.rec_keep), null, item.keep) { Recorder.keep(item.file, it) }
        PhoneUi.row(more, R.drawable.ic_list, PhoneUi.BLUE, getString(R.string.rec_export), getString(R.string.rec_export_sub)) { export(r) }
        PhoneUi.row(more, R.drawable.ic_link, PhoneUi.LAVENDER, getString(R.string.rec_send), getString(R.string.rec_send_sub)) { share(r, "ocs", "application/octet-stream") { item.file.copyTo(it, overwrite = true) } }
        PhoneUi.row(more, R.drawable.ic_settings, PhoneUi.CORAL, getString(R.string.rec_delete)) {
            AlertDialog.Builder(this).setTitle(R.string.rec_delete).setMessage(R.string.rec_delete_ask)
                .setPositiveButton(R.string.hist_delete) { _, _ -> Recorder.delete(item.file); open(Page.TRIPS) }.setNegativeButton(R.string.obd_cancel, null).show()
        }
        group(more)
    }

    private fun export(r: Recording) = share(r, "csv", "text/csv") {
        val headers = listOf(R.string.rec_csv_date, R.string.rec_csv_time, R.string.rec_csv_sec, R.string.rec_codes).map { getString(it) }
        it.writeText(RecFile.csv(r, headers, DecimalFormatSymbols.getInstance().decimalSeparator == ','))
    }

    private fun share(r: Recording, end: String, type: String, write: (File) -> Unit) = Thread {
        runCatching {
            val f = File(File(cacheDir, "share").apply { mkdirs() }, "OpenCarScan-%tY-%<tm-%<td-%<tH%<tM.$end".format(Date(r.start)))
            write(f)
            runOnUiThread {
                val uri = FileProvider.getUriForFile(this, "$packageName.share", f)
                val send = Intent(Intent.ACTION_SEND).setType(type).putExtra(Intent.EXTRA_STREAM, uri).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                send.clipData = ClipData.newRawUri(null, uri)
                startActivity(Intent.createChooser(send, f.name))
            }
        }.onFailure { Diag.error("esportazione", it); runOnUiThread { Toast.makeText(this, R.string.rec_export_error, Toast.LENGTH_LONG).show() } }
    }.start()

    // ---- grafico ----

    private fun chosen(): List<ObdPid> = AppPrefs.prefs(this).getString(KEY_CHART, null)?.split(",")?.mapNotNull { n -> ObdPid.entries.firstOrNull { it.name == n } }?.ifEmpty { null }
        ?: listOf(ObdPid.SPEED, ObdPid.RPM, ObdPid.LOAD)
    private fun choose(p: List<ObdPid>) = AppPrefs.prefs(this).edit().putString(KEY_CHART, p.joinToString(",") { it.name }).apply()

    /** Il grafico con la scelta dei valori sotto. */
    private fun charts(data: Recording, all: List<ObdPid>, seek: ((Long) -> Unit)?): StripsView {
        val view = StripsView(this, data).apply {
            background = PhoneUi.rounded(PhoneUi.SURFACE, dp(context, 16).toFloat())
            onSeek = seek
            pids = chosen().filter { it in all }.ifEmpty { all.take(3) }
        }
        page.addView(view, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(this@ToolsActivity, 12) })
        button(getString(R.string.chart_choose), primary = false) {
            val on = BooleanArray(all.size) { all[it] in view.pids }
            AlertDialog.Builder(this).setTitle(R.string.chart_choose).setMultiChoiceItems(all.map { it.label }.toTypedArray(), on) { d, i, yes ->
                if (yes && on.count { it } > MAX) { on[i] = false; (d as AlertDialog).listView.setItemChecked(i, false) }
            }.setPositiveButton(R.string.obd_save) { _, _ ->
                val some = all.filterIndexed { i, _ -> on[i] }
                if (some.isNotEmpty()) { choose(some); view.pids = some }
            }.setNegativeButton(R.string.obd_cancel, null).show()
        }
        return view
    }

    private fun chart() {
        val times = LinearLayout(this)
        page.addView(HorizontalScrollView(this).apply { addView(times); isHorizontalScrollBarEnabled = false }, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(this@ToolsActivity, 8) })
        val sup = Obd.state.supported
        val all = ObdPid.entries.filter { if (sup != null) it.pid in sup else it in Recent.data.series }
        if (sup == null) hint(getString(R.string.obd_values_wait))
        val view = charts(Recent.data, all.ifEmpty { chosen() }, null)
        fun pick(min: Int) {
            view.window = min * 60_000L
            times.removeAllViews()
            for (m in listOf(1, 2, 5, 10)) times.addView(PhoneUi.button(this, getString(R.string.chart_minutes, m), m == min) { pick(m) }, LinearLayout.LayoutParams(-2, -2).apply { marginEnd = dp(this@ToolsActivity, 6) })
        }
        pick(2)
        var had = sup != null
        tick = { if (!had && Obd.state.supported != null) { had = true; open(Page.CHART) } else view.invalidate() }
    }

    // ---- avvisi ----

    private fun alerts() {
        hint(getString(R.string.alerts_hint))
        val limits = ObdAlerts.limits(this)
        val s = PhoneUi.section(this, null)
        for ((p, l) in limits.toSortedMap()) PhoneUi.row(s, R.drawable.ic_obd, PhoneUi.CORAL, p.label, listOfNotNull(l.low?.let { "${getString(R.string.alerts_min)} ${p.text(it)}" },
            l.high?.let { "${getString(R.string.alerts_max)} ${p.text(it)}" }).joinToString(" · ")) { editAlert(p) }
        PhoneUi.switchRow(s, R.drawable.ic_settings, PhoneUi.GREY, getString(R.string.alerts_sound), null, ObdAlerts.sound(this)) { ObdAlerts.setSound(this, it) }
        group(s)
        button(getString(R.string.alerts_add)) {
            val sup = Obd.state.supported
            val free = ObdPid.entries.filter { it !in limits && (sup == null || it.pid in sup) }
            ObdPicker.show(this, getString(R.string.alerts_add), free.map { it.label }, allowFree = false, none = null) { v -> free.firstOrNull { it.label == v }?.let(::editAlert) }
        }
    }

    private fun editAlert(p: ObdPid) {
        val l = ObdAlerts.limits(this)[p]
        fun text(v: Double?) = v?.let { p.format(it) }.orEmpty()
        Forms.ask(this, p.label, listOf(Forms.Field("${getString(R.string.alerts_min)} (${p.unit})", text(l?.low), Forms.NUMBER),
            Forms.Field("${getString(R.string.alerts_max)} (${p.unit})", text(l?.high), Forms.NUMBER)), delete = l != null) { v ->
            ObdAlerts.set(this, p, v?.map { Forms.number(it)?.let { n -> p.stored(n) } }?.let { AlertGate.Limits(it[0], it[1]) })
            open(Page.ALERTS)
        }
    }

    // ---- manutenzione ----

    private fun upkeep() {
        hint(getString(R.string.upkeep_hint))
        val car = Garage.current(this)
        val k = if (Units.imperial) Units.KM_PER_MILE else 1.0
        val unit = Units.distance
        fun shown(km: Double) = if (km == 0.0) "" else Math.round(km / k).toString()
        fun save(change: (Garage.Car) -> Garage.Car) { Garage.updateCurrent(this, change); open(Page.UPKEEP) }
        fun edit(i: Int?) {
            val u = i?.let { car!!.upkeep[it] }
            Forms.ask(this, u?.name ?: getString(R.string.upkeep_add), listOf(Forms.Field(getString(R.string.upkeep_name), u?.name.orEmpty()),
                Forms.Field(getString(R.string.upkeep_every_km, unit), shown(u?.everyKm ?: 0.0), Forms.NUMBER),
                Forms.Field(getString(R.string.upkeep_every_months), u?.everyMonths?.takeIf { it > 0 }?.toString().orEmpty(), Forms.NUMBER),
                Forms.Field(getString(R.string.upkeep_last_km, unit), shown(u?.lastKm ?: car?.km ?: 0.0), Forms.NUMBER),
                Forms.Field(getString(R.string.upkeep_last_date), u?.lastDate ?: LocalDate.now().toString(), Forms.DATE)), delete = u != null) { v ->
                val all = car?.upkeep.orEmpty().toMutableList()
                if (v == null) all.removeAt(i!!) else {
                    if (v[0].isEmpty()) return@ask
                    val n = Upkeep(v[0], (Forms.number(v[1]) ?: 0.0) * k, Forms.number(v[2])?.toInt() ?: 0, (Forms.number(v[3]) ?: 0.0) * k, v[4])
                    if (i == null) all += n else all[i] = n
                }
                save { it.copy(upkeep = all) }
            }
        }
        val s = PhoneUi.section(this, null)
        val title = getString(R.string.upkeep_km, unit)
        PhoneUi.row(s, R.drawable.ic_speed, PhoneUi.BLUE, title, shown(car?.km ?: 0.0).ifEmpty { "--" }) {
            Forms.ask(this, title, listOf(Forms.Field(title, shown(car?.km ?: 0.0), Forms.NUMBER))) { v -> save { it.copy(km = (Forms.number(v!![0]) ?: 0.0) * k, kmAt = System.currentTimeMillis(), kmRead = false) } }
        }
        car?.upkeep?.forEachIndexed { i, u ->
            val d = u.due(car.km)
            val text = if (d.over) getString(R.string.upkeep_over) else listOfNotNull(d.km?.let { getString(R.string.upkeep_left, Units.far(it)) },
                d.date?.let { getString(R.string.upkeep_by, it.format(DateTimeFormatter.ofLocalizedDate(FormatStyle.MEDIUM))) }).joinToString(" · ").ifEmpty { getString(R.string.upkeep_unknown) }
            PhoneUi.row(s, R.drawable.ic_settings, if (d.over) PhoneUi.CORAL else if (d.near) PhoneUi.AMBER else PhoneUi.GREEN, u.name, text) { edit(i) }
        }
        group(s)
        button(getString(R.string.upkeep_add)) { edit(null) }
    }

    // ---- terminale: solo richieste che leggono ----

    private fun terminal() {
        hint(getString(R.string.terminal_hint))
        val log = TextView(this).apply {
            typeface = Typeface.MONOSPACE
            textSize = 14f
            setTextColor(PhoneUi.TEXT)
            setTextIsSelectable(true)
            val p = dp(context, 12)
            setPadding(p, p, p, p)
            background = PhoneUi.rounded(PhoneUi.SURFACE, p.toFloat())
            minLines = 8
            text = said
        }
        val field = EditText(this).apply {
            hint = "010C"
            setSingleLine()
            typeface = Typeface.MONOSPACE
            filters = arrayOf(InputFilter.AllCaps(), InputFilter.LengthFilter(12))
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS or InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS
            imeOptions = EditorInfo.IME_ACTION_SEND
        }
        fun say(cmd: String, answer: String) { said = (said + "> $cmd\n$answer\n\n").takeLast(20_000); log.text = said; scroll.post { scroll.fullScroll(View.FOCUS_DOWN); field.requestFocus() } }
        fun send() {
            val cmd = field.text.toString().replace(" ", "").uppercase()
            if (cmd.isEmpty()) return
            field.selectAll()
            if (!Elm327.ReadOnly.typed(cmd)) return say(cmd, getString(R.string.terminal_refused))
            Obd.request(cmd) { lines -> say(cmd, lines?.joinToString("\n")?.ifEmpty { null } ?: getString(R.string.terminal_none)) }
        }
        // Una tastiera vera chiama due volte: quando si preme e quando si lascia.
        field.setOnEditorActionListener { _, _, e -> if (e == null || e.action == KeyEvent.ACTION_DOWN) send(); true }
        page.addView(log, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(this@ToolsActivity, 8) })
        page.addView(field, LinearLayout.LayoutParams(-1, -2))
        button(getString(R.string.terminal_send)) { send() }
    }

    companion object {
        const val EXTRA_CHART = "chart"
        const val EXTRA_HUD = "hud"
        const val EXTRA_REPLAY = "replay"
        private const val TAG = "strumenti"
        private const val KEY_CHART = "chart"
        private const val MAX = 6
        private const val REQ_IMPORT = 5
        /** Un viaggio di un giorno intero ci sta comodo. */
        private const val MAX_FILE = 64 * 1024 * 1024
        private var said = ""
    }
}
