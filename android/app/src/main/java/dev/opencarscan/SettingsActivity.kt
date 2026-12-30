package dev.opencarscan

import android.app.Activity
import android.app.AlertDialog
import android.content.ClipData
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.provider.Settings
import android.text.format.Formatter
import android.view.View
import android.widget.ArrayAdapter
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.core.content.FileProvider
import dev.opencarscan.PhoneUi.dp
import dev.opencarscan.obd.Obd
import dev.opencarscan.obd.ObdBleScan
import dev.opencarscan.obd.ObdBluetooth
import dev.opencarscan.obd.ObdDashStyle
import dev.opencarscan.obd.ObdLog
import dev.opencarscan.obd.ObdPicker
import dev.opencarscan.obd.ObdPrefs
import dev.opencarscan.obd.ObdSource
import dev.opencarscan.obd.ObdUi
import dev.opencarscan.obd.ObdUsb
import dev.opencarscan.obd.CarFuel
import dev.opencarscan.obd.ObdVehicle
import dev.opencarscan.obd.Vin

/** Adattatore, auto, stile e registro. Finche' e' aperta l'adattatore si collega: si vede subito se risponde. */
class SettingsActivity : Activity() {

    private lateinit var page: LinearLayout
    private var deviceRow: PhoneUi.Row? = null
    private var statusRow: PhoneUi.Row? = null
    /** Auto mostrata: il telaio letto al collegamento la puo' cambiare. */
    private var shownCar: Garage.Car? = null
    private val update: () -> Unit = { if (Garage.current(this) != shownCar) build() else showStatus() }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        page = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            val p = dp(this@SettingsActivity, 16)
            setPadding(p, p, p, 2 * p)
        }
        setContentView(ScrollView(this).apply {
            fitsSystemWindows = true
            isVerticalScrollBarEnabled = false
            setBackgroundColor(PhoneUi.BG)
            addView(page)
        })
        build()
    }

    private fun hint(t: String) = page.addView(TextView(this).apply {
        text = t
        textSize = 12f
        setTextColor(PhoneUi.MUTED)
        setPadding(dp(this@SettingsActivity, 4), dp(this@SettingsActivity, 6), dp(this@SettingsActivity, 4), 0)
    })

    private fun build() {
        page.removeAllViews()
        page.addView(TextView(this).apply {
            text = getString(R.string.obd_settings_title)
            textSize = 24f
            setTextColor(PhoneUi.TEXT)
        })
        hint(getString(R.string.obd_settings_hint))

        val state = PhoneUi.section(this, getString(R.string.obd_section_status))
        statusRow = PhoneUi.row(state, R.drawable.ic_signal, ObdUi.OFF, "", null)
        PhoneUi.addSection(page, state)

        val adapter = PhoneUi.section(this, getString(R.string.obd_section_adapter))
        deviceRow = PhoneUi.row(adapter, R.drawable.ic_bluetooth, ObdUi.ACCENT, getString(R.string.obd_device_title), deviceLabel()) { chooseDevice() }
        PhoneUi.row(adapter, R.drawable.ic_wifi, PhoneUi.GREY, getString(R.string.obd_wifi_title), getString(R.string.obd_wifi_sub)) { chooseWifi() }
        PhoneUi.row(adapter, R.drawable.ic_settings, PhoneUi.GREY, getString(R.string.obd_pair_title), getString(R.string.obd_pair_sub)) { openBluetoothSettings() }
        PhoneUi.addSection(page, adapter)
        hint(listOf(R.string.obd_type_value, R.string.obd_adapter_notes, R.string.obd_wifi_limits).joinToString("\n\n") { getString(it) })

        buildCar()

        val look = PhoneUi.section(this, getString(R.string.app_section_look))
        var styleRow: PhoneUi.Row? = null
        styleRow = PhoneUi.row(look, R.drawable.ic_speed, PhoneUi.BLUE, getString(R.string.obd_dash_style_title), ObdDashStyle.style(this).label) {
            ObdUi.chooseDashStyle(this) { st -> styleRow?.subtitle?.text = st.label }
        }
        PhoneUi.row(look, R.drawable.ic_thermo, PhoneUi.CORAL, getString(R.string.temp_unit_title), Temperature.label(this)) {
            Temperature.choose(this) { build() }
        }
        PhoneUi.row(look, R.drawable.ic_speed, PhoneUi.LAVENDER, getString(R.string.units_title), Units.label(this)) { Units.choose(this) { build() } }
        PhoneUi.addSection(page, look)

        val log = PhoneUi.section(this, getString(R.string.app_section_help))
        PhoneUi.row(log, R.drawable.ic_backup, PhoneUi.GREY, getString(R.string.obd_log_title), getString(R.string.obd_log_sub)) { shareLog() }
        PhoneUi.row(log, R.drawable.ic_list, PhoneUi.GREY, getString(R.string.terms_title)) { Terms.show(this) }
        PhoneUi.row(log, R.drawable.ic_link, PhoneUi.GREY, getString(R.string.terms_privacy)) { Terms.privacy(this) }
        PhoneUi.addSection(page, log)
        hint(getString(R.string.app_about, BuildConfig.VERSION_NAME))
        showStatus()
    }

    override fun onResume() {
        super.onResume()
        deviceRow?.subtitle?.text = deviceLabel()
        Obd.addListener(update)
        Obd.acquire(TAG)
        update()
    }

    override fun onPause() {
        Obd.removeListener(update)
        Obd.release(TAG)
        super.onPause()
    }

    private fun showStatus() {
        val row = statusRow ?: return
        val s = Obd.state
        val (text, color) = ObdUi.status(s)
        row.title.text = text
        (row.view.getChildAt(0)?.background as? GradientDrawable)?.setColor(color)
        row.subtitle.text = listOfNotNull(s.adapter.takeIf { it.isNotEmpty() },
            s.protocol.takeIf { it.isNotEmpty() }?.let { ObdUi.protocol(it) }).joinToString(" · ")
        row.subtitle.visibility = if (row.subtitle.text.isEmpty()) View.GONE else View.VISIBLE
    }

    // ---- auto ----

    private fun buildCar() {
        val car = Garage.current(this)
        shownCar = car
        val cars = Garage.cars(this)
        val box = PhoneUi.section(this, getString(R.string.obd_section_car))
        if (cars.size > 1) PhoneUi.row(box, R.drawable.ic_car, PhoneUi.GREEN, car!!.title(this), getString(R.string.car_switch)) {
            AlertDialog.Builder(this).setTitle(R.string.car_switch)
                .setSingleChoiceItems(cars.map { it.title(this) }.toTypedArray(), cars.indexOfFirst { it.id == car.id }) { d, i ->
                    d.dismiss()
                    Garage.switchTo(this, cars[i].id)
                    build()
                }.setNegativeButton(R.string.obd_cancel, null).show()
        }
        val decoded = car?.vin?.let(Vin::decode)
        fun shown(value: String?, fromVin: String?) = value?.ifEmpty { null }
            ?: fromVin?.let { getString(R.string.obd_from_vin, it) } ?: getString(R.string.obd_not_chosen)
        PhoneUi.row(box, R.drawable.ic_car, PhoneUi.GREEN, getString(R.string.obd_make_title), shown(car?.make, decoded?.make)) { chooseMake() }
        PhoneUi.row(box, R.drawable.ic_car, PhoneUi.GREEN, getString(R.string.obd_model_title), shown(car?.model, null)) { chooseModel() }
        PhoneUi.row(box, R.drawable.ic_car, PhoneUi.GREEN, getString(R.string.obd_year_title),
            shown(car?.year?.takeIf { it > 0 }?.toString(), decoded?.year?.toString())) { chooseYear() }
        if (car != null) {
            PhoneUi.row(box, R.drawable.ic_list, PhoneUi.GREY, getString(R.string.car_name), car.name.ifEmpty { getString(R.string.obd_not_chosen) }) { askName(car) }
            if (car.vin.isNotEmpty()) PhoneUi.row(box, R.drawable.ic_list, PhoneUi.GREY, getString(R.string.obd_vin_title), car.vin)
            val fuels = CarFuel.entries.map { getString(it.label) }
            PhoneUi.row(box, R.drawable.ic_fuel, PhoneUi.AMBER, getString(R.string.car_fuel), CarFuel.of(car.fuel)?.let { getString(it.label) } ?: getString(R.string.car_fuel_auto)) {
                AlertDialog.Builder(this).setTitle(R.string.car_fuel).setItems((listOf(getString(R.string.car_fuel_auto)) + fuels).toTypedArray()) { _, i ->
                    Garage.put(this, car.copy(fuel = CarFuel.entries.getOrNull(i - 1)?.key.orEmpty()))
                    build()
                }.setNegativeButton(R.string.obd_cancel, null).show()
            }
            val gallon = if (Units.imperial) Units.LITRES_PER_GALLON else 1.0
            val price = getString(R.string.car_price, getString(if (Units.imperial) R.string.unit_gallon else R.string.unit_litre))
            fun number(title: String, now: Double, set: (Double) -> Garage.Car) = Forms.ask(this, title, listOf(Forms.Field(title, Forms.plain(now), Forms.NUMBER))) { v ->
                Garage.put(this, set(Forms.number(v!![0]) ?: 0.0))
                build()
            }
            PhoneUi.row(box, R.drawable.ic_settings, PhoneUi.AMBER, getString(R.string.car_cc), Forms.plain(car.cc).ifEmpty { "--" }) {
                number(getString(R.string.car_cc), car.cc) { car.copy(cc = it) }
            }
            PhoneUi.row(box, R.drawable.ic_fuel, PhoneUi.AMBER, price, Forms.plain(car.price * gallon).ifEmpty { "--" }) {
                number(price, car.price * gallon) { car.copy(price = it / gallon) }
            }
            PhoneUi.row(box, R.drawable.ic_car, PhoneUi.GREY, getString(R.string.car_add)) { Garage.put(this, Garage.Car(), use = true); build() }
            PhoneUi.row(box, R.drawable.ic_car, PhoneUi.CORAL, getString(R.string.car_remove)) {
                AlertDialog.Builder(this).setTitle(R.string.car_remove).setMessage(getString(R.string.car_remove_msg, car.title(this)))
                    .setPositiveButton(R.string.car_remove_go) { _, _ -> Garage.remove(this, car.id); build() }
                    .setNegativeButton(R.string.obd_cancel, null).show()
            }
        }
        PhoneUi.addSection(page, box)
        hint(getString(R.string.obd_car_hint))
    }

    private fun askName(car: Garage.Car) {
        val field = EditText(this).apply { setText(car.name); setSingleLine() }
        AlertDialog.Builder(this).setTitle(R.string.car_name)
            .setView(LinearLayout(this).apply { val p = dp(this@SettingsActivity, 20); setPadding(p, 0, p, 0); addView(field, LinearLayout.LayoutParams(-1, -2)) })
            .setPositiveButton(R.string.obd_save) { _, _ -> Garage.put(this, car.copy(name = field.text.toString().trim())); build() }
            .setNegativeButton(R.string.obd_cancel, null).show()
    }

    private fun chooseMake() {
        ObdPicker.show(this, getString(R.string.obd_make_title), ObdVehicle.MAKES, allowFree = true, none = getString(R.string.obd_make_none)) { make ->
            // Marca nuova: il modello di prima non vale piu'.
            Garage.updateCurrent(this) { if (it.make == make.orEmpty()) it else it.copy(make = make.orEmpty(), model = "") }
            build()
        }
    }

    private fun chooseModel() {
        val make = ObdVehicle.effectiveMake(this)
        val fetch = ObdVehicle.shouldFetch(this, make)
        val title = getString(R.string.obd_model_title)
        val dialog = ObdPicker.show(this, if (fetch) getString(R.string.obd_models_loading) else title, ObdVehicle.knownModels(this, make),
            allowFree = true, none = getString(R.string.obd_model_none)) { model ->
            Garage.updateCurrent(this) { it.copy(model = model.orEmpty()) }
            build()
        }
        if (fetch) Thread {
            runCatching { ObdVehicle.fetchModels(applicationContext, make) }.onFailure { Diag.error("modelli da vPIC", it) }
            runOnUiThread { if (!isDestroyed && dialog.isShowing()) { dialog.setTitle(title); dialog.setItems(ObdVehicle.knownModels(this, make)) } }
        }.start()
    }

    private fun chooseYear() {
        ObdPicker.show(this, getString(R.string.obd_year_title), ObdVehicle.years().map(Int::toString), allowFree = false,
            none = getString(R.string.obd_year_unknown)) { y ->
            Garage.updateCurrent(this) { it.copy(year = y?.toIntOrNull() ?: 0) }
            build()
        }
    }

    // ---- registro ----

    /** Prima cosa c'e' dentro, con la possibilita' di leggerlo; poi l'app a cui mandarlo. */
    private fun shareLog() = ObdLog.report(this) { text ->
        runOnUiThread {
            if (isDestroyed) return@runOnUiThread
            if (text.isEmpty()) {
                Toast.makeText(this, R.string.obd_log_empty, Toast.LENGTH_LONG).show()
                return@runOnUiThread
            }
            AlertDialog.Builder(this)
                .setTitle(R.string.obd_log_title)
                .setMessage(getString(R.string.obd_log_message, Formatter.formatShortFileSize(this, text.toByteArray().size.toLong())))
                .setPositiveButton(R.string.obd_log_share) { _, _ -> sendLog(text) }
                .setNeutralButton(R.string.obd_log_read) { _, _ -> readLog(text) }
                .setNegativeButton(R.string.obd_cancel, null)
                .show()
        }
    }

    private fun readLog(text: String) {
        val view = TextView(this).apply {
            // Le righe piu' recenti: un testo intero da mezzo MB blocca la finestra.
            this.text = text.takeLast(LOG_SHOWN)
            textSize = 11f
            typeface = Typeface.MONOSPACE
            setTextIsSelectable(true)
            val pad = dp(this@SettingsActivity, 16)
            setPadding(pad, pad, pad, pad)
        }
        AlertDialog.Builder(this)
            .setView(ScrollView(this).apply { addView(view) })
            .setPositiveButton(R.string.obd_log_share) { _, _ -> sendLog(text) }
            .setNegativeButton(R.string.obd_cancel, null)
            .show()
    }

    private fun sendLog(text: String) {
        runCatching {
            val uri = FileProvider.getUriForFile(this, "$packageName.share", ObdLog.shareFile(this, text))
            val send = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_STREAM, uri)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            send.clipData = ClipData.newRawUri(null, uri) // il permesso di lettura passa anche alla scelta dell'app
            startActivity(Intent.createChooser(send, getString(R.string.obd_log_title)))
        }.onFailure { Diag.error("condivisione del registro OBD", it) }
    }

    // ---- scelta dell'adattatore ----

    private fun deviceLabel(): String {
        val source = ObdPrefs.source(this)
        return when (source.kind) {
            ObdSource.Kind.NONE -> getString(R.string.obd_device_none)
            ObdSource.Kind.SIMULATOR -> getString(R.string.obd_simulator)
            ObdSource.Kind.BLUETOOTH -> "${ObdPrefs.sourceName(this).ifEmpty { source.address }} · ${source.address}"
            ObdSource.Kind.BLE -> "${ObdPrefs.sourceName(this).ifEmpty { source.address }} · BLE · ${source.address}"
            ObdSource.Kind.WIFI -> "Wi-Fi · ${source.address}"
            ObdSource.Kind.USB -> "${ObdPrefs.sourceName(this)} · USB"
        }
    }

    private fun chooseDevice() {
        // Senza Bluetooth restano il simulatore e il Wi-Fi: il permesso si chiede, ma non e' un muro.
        if (!ObdBluetooth.hasPermission(this) && !askedBluetooth) {
            askedBluetooth = true
            requestPermissions(arrayOf(ObdBluetooth.runtimePermission!!), REQ_BT)
            return
        }
        val bonded = ObdBluetooth.bonded(this).sortedWith(
            compareByDescending<ObdBluetooth.Device> { ObdBluetooth.looksLikeObd(it.name) }.thenBy { it.name.lowercase() })
        // fonte (null = cerca gli adattatori Bluetooth LE), nome, riga
        val choices = mutableListOf<Triple<ObdSource?, String, String>>()
        choices += Triple(null, "", getString(R.string.obd_ble_scan))
        bonded.forEach { d ->
            val kind = if (d.le) ObdSource.Kind.BLE else ObdSource.Kind.BLUETOOTH
            choices += Triple(ObdSource(kind, d.address), d.name, "${d.name}\n${d.address}${if (d.le) " · BLE" else ""}")
        }
        ObdUsb.list(this).forEach { choices += Triple(ObdSource(ObdSource.Kind.USB, it.address), it.name, "${it.name}\nUSB") }
        choices += Triple(ObdSource(ObdSource.Kind.SIMULATOR), "", getString(R.string.obd_simulator_choice))
        choices += Triple(ObdSource.NONE, "", getString(R.string.obd_device_none))
        val current = ObdPrefs.source(this).key
        AlertDialog.Builder(this)
            .setTitle(R.string.obd_device_choose)
            .setSingleChoiceItems(choices.map { it.third }.toTypedArray(), choices.indexOfFirst { it.first?.key == current }) { d, which ->
                d.dismiss()
                val (source, name) = choices[which]
                when {
                    source == null -> scanBle()
                    source.kind == ObdSource.Kind.USB -> ObdUsb.ask(this, source.address) { ok ->
                        if (ok) choose(source, name) else Toast.makeText(this, R.string.usb_denied, Toast.LENGTH_LONG).show()
                    }
                    else -> choose(source, name)
                }
            }
            .setNeutralButton(R.string.obd_pair_title) { _, _ -> openBluetoothSettings() }
            .setNegativeButton(R.string.obd_cancel, null)
            .show()
    }

    /** Indirizzo dell'adattatore Wi-Fi; salvato, si vede subito passo per passo se risponde. */
    private fun chooseWifi() = ObdWifiDialog.ask(this) { a ->
        choose(ObdSource(ObdSource.Kind.WIFI, a.toString()), getString(R.string.obd_wifi_name))
        ObdWifiDialog.test(this)
    }

    private fun choose(source: ObdSource, name: String) {
        ObdPrefs.setSource(this, source, name)
        Garage.onObdSourceChosen(this, source, name)
        Diag.log("OBD: adattatore scelto ${source.kind}")
        deviceRow?.subtitle?.text = deviceLabel()
    }

    /**
     * Ricerca degli adattatori Bluetooth LE: non si accoppiano nelle impostazioni di Android, si scelgono da qui.
     * Dieci secondi, i probabili adattatori in cima; il tocco sceglie e ferma la ricerca.
     */
    private fun scanBle() {
        if (!ObdBleScan.hasPermission(this)) {
            requestPermissions(ObdBleScan.permissions, REQ_SCAN)
            return
        }
        if (!ObdBluetooth.isEnabled(this)) {
            Toast.makeText(this, R.string.obd_status_bt_off, Toast.LENGTH_LONG).show()
            return
        }
        if (ObdBleScan.needsLocationOn(this)) {
            Toast.makeText(this, R.string.obd_ble_location_off, Toast.LENGTH_LONG).show()
            return
        }
        val found = mutableListOf<Pair<String, String>>() // indirizzo, nome
        val list = ArrayAdapter<String>(this, android.R.layout.simple_list_item_1, mutableListOf())
        var stop: () -> Unit = {}
        val dialog = AlertDialog.Builder(this)
            .setTitle(R.string.obd_ble_scanning)
            .setAdapter(list) { _, which ->
                stop()
                val (addr, name) = found[which]
                choose(ObdSource(ObdSource.Kind.BLE, addr), name)
            }
            .setNegativeButton(R.string.obd_cancel, null)
            .setOnDismissListener { stop() }
            .show()
        stop = ObdBleScan.scan(this, 10_000, onFound = { addr, name ->
            val pos = if (ObdBluetooth.looksLikeObd(name)) found.count { ObdBluetooth.looksLikeObd(it.second) } else found.size
            found.add(pos, addr to name)
            list.insert("$name\n$addr", pos)
        }, onDone = {
            if (!dialog.isShowing) return@scan
            dialog.setTitle(if (found.isEmpty()) R.string.obd_ble_none_found else R.string.obd_ble_found)
            if (found.isEmpty()) Toast.makeText(this, R.string.obd_ble_none_hint, Toast.LENGTH_LONG).show()
        })
    }

    private fun openBluetoothSettings() {
        runCatching { startActivity(Intent(Settings.ACTION_BLUETOOTH_SETTINGS)) }.onFailure { Diag.error("impostazioni Bluetooth", it) }
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        val granted = grantResults.isNotEmpty() && grantResults.all { it == PackageManager.PERMISSION_GRANTED }
        if (granted) Obd.sourceChanged()
        when (requestCode) {
            REQ_BT -> {
                if (!granted) Toast.makeText(this, R.string.obd_status_no_permission, Toast.LENGTH_SHORT).show()
                chooseDevice()
            }
            REQ_SCAN -> if (granted) scanBle() else Toast.makeText(this, R.string.obd_ble_scan_permission, Toast.LENGTH_SHORT).show()
        }
    }

    private var askedBluetooth = false

    private companion object {
        const val TAG = "impostazioni"
        /** Caratteri del registro mostrati sullo schermo. */
        const val LOG_SHOWN = 60_000
        const val REQ_BT = 1
        const val REQ_SCAN = 2
    }
}
