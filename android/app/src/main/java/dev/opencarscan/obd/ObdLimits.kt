package dev.opencarscan.obd

/**
 * Soglie: danno i colori della scheda e del cruscotto
 * ([level]).
 */
data class ObdLimits(
    val coolant: Double = 110.0,
    val voltLowOff: Double = 11.8,
    val voltLowOn: Double = 12.0,
    val voltHigh: Double = 15.2,
    val fuel: Double = 10.0,
) {
    enum class Level { NORMAL, ATTENTION, ALARM }

    /**
     * Stato del valore [v] di [p]; [rpm] = giri del motore, per la soglia della tensione. ALARM
     * e' la soglia dell'avviso; ATTENTION il tratto prima (per il carburante e' gia' la soglia:
     * la riserva e' ambra, non rossa). NORMAL per i valori senza avviso.
     */
    fun level(p: ObdPid, v: Double, rpm: Double?): Level = when (p) {
        ObdPid.COOLANT -> when {
            v >= coolant -> Level.ALARM
            v >= coolant - COOLANT_NEAR -> Level.ATTENTION
            else -> Level.NORMAL
        }
        ObdPid.VOLTAGE -> {
            val low = if (engineOn(rpm)) voltLowOn else voltLowOff
            when {
                v <= low || v >= voltHigh -> Level.ALARM
                v <= low + VOLT_NEAR -> Level.ATTENTION
                else -> Level.NORMAL
            }
        }
        ObdPid.FUEL -> if (v <= fuel) Level.ATTENTION else Level.NORMAL
        else -> Level.NORMAL
    }

    companion object {
        /** Ambra da qui in su prima della soglia del liquido. */
        const val COOLANT_NEAR = 5.0
        const val VOLT_NEAR = 0.3
        /** Giri da cui il motore gira da solo: sotto, e' spento o lo sta girando il motorino. */
        const val ENGINE_ON_RPM = 400.0

        fun engineOn(rpm: Double?) = rpm != null && rpm >= ENGINE_ON_RPM
    }
}
