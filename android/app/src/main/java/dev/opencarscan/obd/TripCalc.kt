package dev.opencarscan.obd

import dev.opencarscan.R
import kotlin.math.max

/** Carburanti: aria per bruciarne un grammo e grammi in un litro. */
enum class Fuel(val key: String, val afr: Double, val density: Double, private vararg val sae: Int) {
    PETROL("petrol", 14.7, 745.0, 1, 9, 17),
    DIESEL("diesel", 14.5, 832.0, 4, 19, 23),
    LPG("lpg", 15.5, 540.0, 5, 7, 12, 14),
    ETHANOL("ethanol", 9.0, 789.0, 3, 11, 18);

    companion object {
        /** Anche di una doppia alimentazione ([CarFuel]): quello che si conta in litri. */
        fun of(key: String?): Fuel? = entries.firstOrNull { it.key == key } ?: CarFuel.entries.firstOrNull { it.key == key }?.fuel
        /** Dal codice che da' l'auto (PID 51). */
        fun of(code: Int?): Fuel? = entries.firstOrNull { code != null && code in it.sae }
    }
}

/** Cosa si sceglie per l'auto: un carburante, elettrica o due insieme. [fuel] e' quello che si conta in litri; a gas il gas, che si usa quasi sempre. */
enum class CarFuel(val key: String, val fuel: Fuel?, val label: Int) {
    PETROL("petrol", Fuel.PETROL, R.string.car_petrol),
    DIESEL("diesel", Fuel.DIESEL, R.string.car_diesel),
    LPG("lpg", Fuel.LPG, R.string.car_lpg),
    ETHANOL("ethanol", Fuel.ETHANOL, R.string.car_ethanol),
    ELECTRIC("electric", null, R.string.car_electric),
    PETROL_ELECTRIC("petrol+electric", Fuel.PETROL, R.string.car_petrol_electric),
    DIESEL_ELECTRIC("diesel+electric", Fuel.DIESEL, R.string.car_diesel_electric),
    PETROL_LPG("petrol+lpg", Fuel.LPG, R.string.car_petrol_lpg);

    companion object {
        fun of(key: String?): CarFuel? = entries.firstOrNull { it.key == key }
    }
}

/** I conti sul viaggio: strada, tempi, consumo. Gli stessi di windows/registra.py. */
object TripCalc {
    /** [energy] in kWh, null senza batteria di trazione; [litres] null se l'auto non da' di che calcolarlo; tempi in secondi; [to100] = secondi ed errore. */
    class Trip(val km: Double, val moving: Double, val still: Double, val max: Double, val litres: Double?, val to100: Pair<Double, Double>?, val energy: Double? = null) {
        /** kWh per 100 km. */
        val energyPer100: Double? get() = if (energy != null && km >= 0.5) energy / km * 100 else null
        val average: Double get() = if (moving > 0) km / moving * 3600 else 0.0
        /** Litri per 100 km; null su tratti troppo corti per dire qualcosa. */
        val per100: Double? get() = if (litres != null && km >= 0.5) litres / km * 100 else null
    }

    /** Dalla fonte migliore che c'e': consumo dichiarato, flusso d'aria, pressione nel collettore con la cilindrata. */
    fun litresPerHour(fuel: Fuel?, cc: Double, v: (ObdPid) -> Double?): Double? {
        val rpm = v(ObdPid.RPM)
        if (rpm != null && rpm < 1) return 0.0
        v(ObdPid.FUEL_RATE)?.let { return it }
        val f = fuel ?: Fuel.PETROL
        v(ObdPid.FUEL_MASS)?.let { return it / f.density * 3600 }
        val air = v(ObdPid.MAF) ?: run {
            val map = v(ObdPid.MAP)
            val intake = v(ObdPid.INTAKE)
            if (cc <= 0 || rpm == null || map == null || intake == null) return null
            map * 1000 * (cc / 1e6) * 0.85 * rpm / 120 / (287.05 * (intake + 273.15)) * 1000
        }
        val lambda = v(ObdPid.LAMBDA)?.takeIf { it in 0.5..4.0 } ?: 1.0
        return air / (f.afr * lambda) / f.density * 3600
    }

    fun of(r: Recording, fuel: Fuel?, cc: Double): Trip {
        val s = r.series[ObdPid.SPEED] ?: Series()
        fun broken(a: Long, b: Long) = b - a > Recording.STEP || r.gaps.any { it in a until b }
        var km = 0.0
        var moving = 0.0
        var still = 0.0
        var top = 0.0
        for (i in 0 until s.n) {
            top = max(top, s.v[i])
            if (i == 0 || broken(s.t[i - 1], s.t[i])) continue
            val dt = (s.t[i] - s.t[i - 1]) / 1000.0
            val mean = (s.v[i] + s.v[i - 1]) / 2
            km += mean * dt / 3600
            if (mean > 1) moving += dt else still += dt
        }
        // Elettriche e ibride: uscita dalla batteria meno rientrata. Il segno cambia da un'auto all'altra, il totale di un viaggio no.
        val p = r.series[ObdPid.EV_POWER]
        var energy: Double? = null
        if (p != null && p.n > 1) {
            var sum = 0.0
            for (i in 1 until p.n) if (!broken(p.t[i - 1], p.t[i])) sum += (p.v[i] + p.v[i - 1]) / 2 * (p.t[i] - p.t[i - 1])
            energy = kotlin.math.abs(sum) / 3_600_000
        }
        return Trip(km, moving, still, top, litres(r, fuel ?: Fuel.of(r.fuel), cc, ::broken), to100(s, r.gaps), energy)
    }

    private fun litres(r: Recording, fuel: Fuel?, cc: Double, broken: (Long, Long) -> Boolean): Double? {
        val source = listOf(ObdPid.FUEL_RATE, ObdPid.FUEL_MASS, ObdPid.MAF, ObdPid.MAP).firstOrNull { it in r.series } ?: return null
        val s = r.series.getValue(source)
        val others = listOf(ObdPid.RPM, ObdPid.LAMBDA, ObdPid.INTAKE).mapNotNull { p -> r.series[p]?.let { p to it } }.toMap()
        val at = others.keys.associateWithTo(HashMap()) { -1 }
        var out: Double? = null
        var beforeT = -1L
        var before = 0.0
        for (i in 0 until s.n) {
            val t = s.t[i]
            for ((p, o) in others) { var k = at.getValue(p); while (k + 1 < o.n && o.t[k + 1] <= t) k++; at[p] = k }
            val rate = litresPerHour(fuel, cc) { p -> if (p == source) s.v[i] else at[p]?.takeIf { it >= 0 }?.let { others.getValue(p).v[it] } }
            if (rate == null) { beforeT = -1; continue }
            out = out ?: 0.0
            if (beforeT >= 0 && !broken(beforeT, t)) out += (rate + before) / 2 * (t - beforeT) / 3_600_000
            beforeT = t
            before = rate
        }
        return out
    }

    /** Il miglior tempo da fermo a 100 km/h: la velocita' OBD e' un numero intero letto poche volte al secondo, da qui l'errore. */
    private fun to100(s: Series, gaps: List<Long>): Pair<Double, Double>? {
        val t = s.t
        val v = s.v
        var best: Pair<Double, Double>? = null
        var stop = -1
        var top = 0.0
        for (i in 0 until s.n) {
            if (v[i] <= 0) { stop = i; top = 0.0; continue }
            if (stop < 0) continue
            if (t[i] - t[i - 1] > 2500 || v[i] < top - 4 || gaps.any { it >= t[i - 1] && it < t[i] }) { stop = -1; continue }
            top = max(top, v[i])
            if (v[i] < 100) continue
            val a = stop + 1
            if (i - stop >= 3) {
                fun slope(j: Int) = (v[j] - v[j - 1]) / max(1L, t[j] - t[j - 1])
                val s0 = slope(a + 1)
                val s1 = slope(i)
                val begin = (if (s0 > 0) t[a] - v[a] / s0 else (t[stop] + t[a]) / 2.0).coerceIn(t[stop].toDouble(), t[a].toDouble())
                val est = t[i - 1] + (100 - v[i - 1]) / s1 - begin
                val err = max(est - (t[i - 1] - t[a]), t[i] - t[stop] - est) + 1 / s1 + 1 / (if (s0 > 0) s0 else s1)
                if (est <= 60_000 && err <= est / 2 && (best == null || est / 1000 < best.first)) best = est / 1000 to err / 1000
            }
            stop = -1
        }
        return best
    }
}
