package dev.opencarscan

import org.json.JSONObject
import java.time.LocalDate

/** Una manutenzione: ogni quanto (km, mesi o tutti e due) e quando si e' fatta l'ultima volta. Distanze in km. */
data class Upkeep(val name: String, val everyKm: Double = 0.0, val everyMonths: Int = 0, val lastKm: Double = 0.0, val lastDate: String = "") {

    /** Quanto manca: null dove non si puo' dire. */
    class Due(val km: Double?, val date: LocalDate?, today: LocalDate) {
        val over = km != null && km <= 0 || date != null && !date.isAfter(today)
        val near = km != null && km < 1500 || date != null && date.isBefore(today.plusDays(30))
    }

    fun due(carKm: Double, today: LocalDate = LocalDate.now()) = Due(
        if (everyKm > 0 && carKm > 0) lastKm + everyKm - carKm else null,
        if (everyMonths > 0) runCatching { LocalDate.parse(lastDate).plusMonths(everyMonths.toLong()) }.getOrNull() else null, today)

    fun toJson(): JSONObject = JSONObject().put("name", name).put("everyKm", everyKm).put("everyMonths", everyMonths).put("lastKm", lastKm).put("lastDate", lastDate)

    companion object {
        fun fromJson(o: JSONObject) = Upkeep(o.optString("name"), o.optDouble("everyKm", 0.0), o.optInt("everyMonths"), o.optDouble("lastKm", 0.0), o.optString("lastDate"))
    }
}
