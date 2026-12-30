package dev.opencarscan.obd

import android.content.Context
import android.os.SystemClock
import dev.opencarscan.Diag
import dev.opencarscan.Garage
import dev.opencarscan.AppPrefs
import dev.opencarscan.ObdApp
import java.io.File
import java.util.concurrent.Executors
import java.util.concurrent.ExecutorService

/**
 * Dati OBD conservati nel tempo: storico della batteria ([BatteryHistory]) e dei guasti ([FaultHistory]). [Obd] passa qui ogni stato pubblicato: si mette solo in coda, conti e scritture
 * li fa un thread suo, cosi' la lettura dell'adattatore e le lancette non aspettano il disco.
 *
 * I dati del simulatore stanno in una cartella a parte ([SIM]) e non si mescolano mai con quelli
 * dell'auto vera. Restano sul telefono.
 */
object ObdHistory {
    const val SIM = "sim"
    private const val REAL = "auto"

    internal val io: ExecutorService = Executors.newSingleThreadExecutor { r ->
        Thread(r, "OBD-storia").apply { isDaemon = true; priority = Thread.MIN_PRIORITY + 1 }
    }

    internal fun run(what: String, block: () -> Unit) {
        io.execute { runCatching(block).onFailure { Diag.error(what, it) } }
    }

    fun root(context: Context, sim: Boolean): File =
        File(context.noBackupFilesDir, "obd_history/" + if (sim) SIM else REAL)

    /** La sorgente scelta adesso e' il simulatore: le schermate mostrano i suoi dati, non quelli veri. */
    fun simulated(context: Context): Boolean = ObdPrefs.source(context).kind == ObdSource.Kind.SIMULATOR

    /** Chiave dell'auto: id del garage, "sim" per il simulatore, "none" senza garage. */
    fun carKey(context: Context, sim: Boolean): String =
        if (sim) SIM else Garage.current(context)?.id ?: "none"

    /** Da [Obd], su qualunque thread, a ogni pubblicazione. */
    fun onState(s: Obd.State) {
        val context = ObdApp.instance
        if (!BatteryHistory.enabled(context)) return
        // L'ora di sistema delle letture si ricava qui: in coda potrebbe passare del tempo.
        val clock = System.currentTimeMillis() - SystemClock.elapsedRealtime()
        run("dati OBD") {
            val sim = s.source == ObdSource(ObdSource.Kind.SIMULATOR).key
            BatteryHistory.onState(context, s, sim, clock)
        }
    }

    internal fun prefs(context: Context) = AppPrefs.prefs(context)
}
