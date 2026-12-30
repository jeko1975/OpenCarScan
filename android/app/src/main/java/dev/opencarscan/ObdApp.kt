package dev.opencarscan

import android.app.Application

class ObdApp : Application() {

    override fun onCreate() {
        super.onCreate()
        orNull = this
        dev.opencarscan.obd.Obd.addListener {
            val s = dev.opencarscan.obd.Obd.state
            dev.opencarscan.obd.Recent.onState(s)
            dev.opencarscan.obd.Recorder.onState(s)
            dev.opencarscan.obd.ObdAlerts.onState(s)
            readOdometer(s)
        }
        Diag.log("OpenCarScan ${BuildConfig.VERSION_NAME}")
    }

    private var odometer: Double? = null

    /** Il contachilometri letto dall'auto vale piu' di quello scritto a mano. */
    private fun readOdometer(s: dev.opencarscan.obd.Obd.State) {
        val km = s.odometer
        if (km == odometer) return
        odometer = km
        val car = Garage.current(this) ?: return
        if (km != null && s.source != dev.opencarscan.obd.Recorder.SIM && (km > car.km + 1 || km >= car.km - 1 && !car.kmRead)) Garage.put(this, car.copy(km = km, kmAt = System.currentTimeMillis(), kmRead = true))
    }

    companion object {
        /** null solo nei test sul PC. */
        @Volatile var orNull: ObdApp? = null
            private set
        val instance: ObdApp get() = orNull ?: error("applicazione non avviata")
    }
}
