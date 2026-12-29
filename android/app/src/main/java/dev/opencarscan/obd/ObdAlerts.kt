package dev.opencarscan.obd

import android.content.Context
import android.media.AudioManager
import android.media.ToneGenerator
import dev.opencarscan.AppPrefs
import dev.opencarscan.Diag
import dev.opencarscan.ObdApp
import dev.opencarscan.R
import dev.opencarscan.tr
import org.json.JSONObject
import kotlin.math.abs

/** Le letture nuove rispetto all'ultima volta: gli stati ripetono anche i valori di prima. */
class NewReadings {
    class Reading(val pid: ObdPid, val at: Long, val value: Double)

    private val seen = HashMap<Int, Long>()

    fun of(s: Obd.State): List<Reading> = s.readAt.mapNotNull { (key, at) ->
        if (at <= (seen[key] ?: 0L)) return@mapNotNull null
        seen[key] = at
        s.values[key]?.let { v -> KEYS[key]?.let { Reading(it, at, v) } }
    }.sortedBy { it.at }

    private companion object { val KEYS = ObdPid.entries.associateBy { it.pid } }
}

/** Le stesse regole di windows/avvisi.py: tre letture di fila oltre il limite, poi di nuovo solo se il valore e' rientrato. */
class AlertGate {
    sealed interface Alert
    class Value(val pid: ObdPid, val value: Double, val limit: Double, val low: Boolean) : Alert
    class Code(val code: String) : Alert

    data class Limits(val low: Double? = null, val high: Double? = null)

    private val count = HashMap<Pair<ObdPid, Boolean>, Int>()
    private val spent = HashSet<Pair<ObdPid, Boolean>>()
    private var known: Set<String>? = null

    fun feed(read: List<NewReadings.Reading>, codes: List<String>?, limits: Map<ObdPid, Limits>): List<Alert> {
        val out = mutableListOf<Alert>()
        for (r in read) {
            val l = limits[r.pid] ?: continue
            for ((low, limit) in listOf(true to l.low, false to l.high)) {
                val k = r.pid to low
                if (limit == null) { count -= k; spent -= k; continue }
                val past = if (low) limit - r.value else r.value - limit
                if (past > 0) {
                    val n = (count[k] ?: 0) + 1
                    count[k] = n
                    if (n >= NEED && spent.add(k)) out += Value(r.pid, r.value, limit, low)
                } else {
                    count[k] = 0
                    if (-past >= abs(limit) * BACK) spent -= k
                }
            }
        }
        if (codes != null) {
            known?.let { old -> codes.filter { it !in old }.forEach { out += Code(it) } }
            known = known.orEmpty() + codes
        }
        return out
    }

    private companion object {
        const val NEED = 3
        const val BACK = 0.03
    }
}

/** Avvisi sui valori fuori dai limiti scelti e sui codici nuovi: suonano e chi e' in vista ([listeners]) li mostra. */
object ObdAlerts {
    private const val KEY = "alerts"
    private const val KEY_SOUND = "alerts_sound"
    private val DEFAULT = mapOf(ObdPid.COOLANT to AlertGate.Limits(high = 110.0), ObdPid.FUEL to AlertGate.Limits(low = 10.0))

    /** Chi mostra il testo: la schermata del telefono, quella dell'auto. */
    val listeners = mutableListOf<(String) -> Unit>()
    private var gate = AlertGate()
    private var news = NewReadings()
    @Volatile private var cached: Map<ObdPid, AlertGate.Limits>? = null

    fun limits(context: Context): Map<ObdPid, AlertGate.Limits> = cached ?: run {
        val raw = AppPrefs.prefs(context).getString(KEY, null)
        if (raw == null) DEFAULT else runCatching {
            val o = JSONObject(raw)
            o.keys().asSequence().mapNotNull { k ->
                val p = ObdPid.entries.firstOrNull { it.name == k } ?: return@mapNotNull null
                val l = o.getJSONObject(k)
                p to AlertGate.Limits(l.optDouble("low").takeIf { !it.isNaN() }, l.optDouble("high").takeIf { !it.isNaN() })
            }.toMap()
        }.getOrDefault(DEFAULT)
    }.also { cached = it }

    fun set(context: Context, pid: ObdPid, limits: AlertGate.Limits?) {
        val all = limits(context).toMutableMap()
        if (limits == null || limits.low == null && limits.high == null) all -= pid else all[pid] = limits
        cached = all
        AppPrefs.prefs(context).edit().putString(KEY, JSONObject().apply {
            for ((p, l) in all) put(p.name, JSONObject().apply { l.low?.let { put("low", it) }; l.high?.let { put("high", it) } })
        }.toString()).apply()
    }

    fun sound(context: Context) = AppPrefs.prefs(context).getBoolean(KEY_SOUND, true)
    fun setSound(context: Context, on: Boolean) = AppPrefs.prefs(context).edit().putBoolean(KEY_SOUND, on).apply()

    fun text(a: AlertGate.Alert): String = when (a) {
        is AlertGate.Code -> tr(R.string.alerts_code, a.code)
        is AlertGate.Value -> tr(if (a.low) R.string.alerts_low else R.string.alerts_high, a.pid.label, a.pid.text(a.value), a.pid.text(a.limit))
    }

    /** Dal thread principale, a ogni stato nuovo. */
    fun onState(s: Obd.State) {
        if (s.status != Obd.Status.CONNECTED) { gate = AlertGate(); news = NewReadings(); return }
        val context = ObdApp.orNull ?: return
        val alerts = gate.feed(news.of(s), s.dtcs, limits(context))
        if (alerts.isEmpty()) return
        val text = alerts.joinToString("\n") { text(it) }
        Diag.log("Avviso: $text")
        if (sound(context)) beep()
        listeners.toList().forEach { it(text) }
    }

    private fun beep() = runCatching {
        val tone = ToneGenerator(AudioManager.STREAM_MUSIC, 90)
        tone.startTone(ToneGenerator.TONE_PROP_BEEP2, 500)
        android.os.Handler(android.os.Looper.getMainLooper()).postDelayed({ tone.release() }, 800)
    }.onFailure { Diag.error("suono dell'avviso", it) }
}
