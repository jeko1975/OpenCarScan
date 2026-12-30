package dev.opencarscan

import android.content.Context
import java.text.NumberFormat
import kotlin.math.roundToLong

/** Chilometri di un'auto del [Garage] per lo storico e il rapporto: quanti, chi li ha detti e quando. */
object CarKm {
    const val SIM = "sim"

    enum class Origin { CAR, MANUAL }

    /** [at] 0 = scritti prima che si tenesse la data. */
    class Value(val km: Double, val at: Long, val origin: Origin)

    fun of(context: Context, car: String): Value? =
        Garage.get(context, car)?.takeIf { it.km > 0 }?.let { Value(it.km, it.kmAt, if (it.kmRead) Origin.CAR else Origin.MANUAL) }

    /** "98.765 km" o "61.370 mi", secondo l'unita' dell'app. */
    fun label(@Suppress("UNUSED_PARAMETER") context: Context, km: Double): String =
        NumberFormat.getIntegerInstance().format((if (Units.imperial) km / Units.KM_PER_MILE else km).roundToLong()) + if (Units.imperial) " mi" else " km"
}
