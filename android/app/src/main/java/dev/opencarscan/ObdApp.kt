package dev.opencarscan

import android.app.Application

class ObdApp : Application() {

    override fun onCreate() {
        super.onCreate()
        orNull = this
        Diag.log("OpenCarScan ${BuildConfig.VERSION_NAME}")
    }

    companion object {
        /** null solo nei test sul PC. */
        @Volatile var orNull: ObdApp? = null
            private set
        val instance: ObdApp get() = orNull ?: error("applicazione non avviata")
    }
}
