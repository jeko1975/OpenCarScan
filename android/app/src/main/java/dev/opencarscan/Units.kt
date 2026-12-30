package dev.opencarscan

import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import androidx.annotation.StringRes
import java.util.Locale

/**
 * Miglia, psi e galloni al posto di km, kPa e litri. Dentro l'app i valori sono SEMPRE metrici (letture, soglie,
 * registrazioni, CSV): qui si converte solo per mostrarli. Le temperature hanno la loro scelta, [Temperature].
 */
object Units {
    const val KEY = "units"
    const val KM_PER_MILE = 1.609344
    const val LITRES_PER_GALLON = 3.785411784

    /** [more]: un decimale in piu', perche' l'unita' e' piu' grande. */
    class Other(@StringRes val unitRes: Int, val factor: Double, val more: Boolean = false)

    private val MPH = Other(R.string.val_unit_mph, 1 / KM_PER_MILE)
    private val MILES = Other(R.string.val_unit_mile, 1 / KM_PER_MILE)
    private val PSI = Other(R.string.val_unit_psi, 0.1450377, more = true)
    private val PSI_BAR = Other(R.string.val_unit_psi, 14.50377)
    private val GALLONS = Other(R.string.val_unit_galh, 1 / LITRES_PER_GALLON, more = true)

    fun of(@StringRes unit: Int): Other? = when (unit) {
        R.string.obd_unit_kmh -> MPH
        R.string.psa_unit_km -> MILES
        R.string.obd_unit_kpa -> PSI
        R.string.val_unit_bar -> PSI_BAR
        R.string.fuel_unit_lh -> GALLONS
        else -> null
    }

    private fun num(v: Double, d: Int) = String.format(Locale.getDefault(), "%.${d}f", v)

    /** "12,4 km" */
    fun far(km: Double): String = (if (imperial) km / KM_PER_MILE else km).let { num(it, if (it < 100) 1 else 0) } + " " + distance
    val distance: String get() = tr(if (imperial) R.string.val_unit_mile else R.string.psa_unit_km)
    fun volume(l: Double): String = if (imperial) "${num(l / LITRES_PER_GALLON, 2)} gal" else "${num(l, 2)} l"

    /** Da litri per 100 km, o in miglia per gallone americano. */
    fun use(per100: Double): String = if (imperial) "${num(100 / KM_PER_MILE * LITRES_PER_GALLON / per100, 1)} mpg (US)" else "${num(per100, 1)} l/100 km"

    /** Elettriche: kWh per 100 km, o per 100 miglia. */
    fun energyUse(per100: Double): String = String.format(Locale.getDefault(), "%.1f", if (imperial) per100 * KM_PER_MILE else per100) + if (imperial) " kWh/100 mi" else " kWh/100 km"

    /** "1 h 05 min", "3 min 20 s" */
    fun lasting(seconds: Double): String {
        val s = Math.round(seconds)
        return when {
            s >= 3600 -> "%d h %02d min".format(s / 3600, s / 60 % 60)
            s >= 60 -> "%d min %02d s".format(s / 60, s % 60)
            else -> "$s s"
        }
    }

    /** "03:20", "1:03:20" */
    fun clock(ms: Long): String = (ms / 1000).let { s -> if (s >= 3600) "%d:%02d:%02d".format(s / 3600, s / 60 % 60, s % 60) else "%02d:%02d".format(s / 60, s % 60) }

    enum class Choice(val key: String) { AUTO("auto"), METRIC("metric"), IMPERIAL("imperial") }

    @Volatile private var cached: Boolean? = null
    val imperial: Boolean get() = cached ?: (ObdApp.orNull?.let { imperial(it) } ?: false).also { if (ObdApp.orNull != null) cached = it }

    fun choice(context: Context): Choice =
        AppPrefs.prefs(context).getString(KEY, null).let { k -> Choice.entries.firstOrNull { it.key == k } } ?: Choice.AUTO

    private fun imperial(context: Context) = when (choice(context)) {
        Choice.AUTO -> automatic(context)
        Choice.METRIC -> false
        Choice.IMPERIAL -> true
    }

    /** Dove i cartelli sono in miglia. */
    private fun automatic(context: Context) = Temperature.phoneLocale(context).country.uppercase(Locale.ROOT) in setOf("US", "GB", "LR", "PR", "GU", "VI", "AS", "MP")

    fun label(context: Context, choice: Choice = choice(context)): String = context.getString(when (choice) {
        Choice.AUTO -> R.string.units_auto
        Choice.METRIC -> R.string.units_metric
        Choice.IMPERIAL -> R.string.units_imperial
    })

    fun choose(a: Activity, done: () -> Unit) {
        AlertDialog.Builder(a)
            .setTitle(R.string.units_title)
            .setSingleChoiceItems(Choice.entries.map { label(a, it) }.toTypedArray(), choice(a).ordinal) { d, which ->
                d.dismiss()
                AppPrefs.prefs(a).edit().putString(KEY, Choice.entries[which].key).apply()
                cached = null
                done()
            }
            .setNegativeButton(R.string.obd_cancel, null)
            .show()
    }
}
