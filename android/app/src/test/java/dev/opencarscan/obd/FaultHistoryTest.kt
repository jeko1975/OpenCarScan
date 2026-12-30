package dev.opencarscan.obd

import dev.opencarscan.FakeContext
import dev.opencarscan.Garage
import dev.opencarscan.trForTests
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

/** File dello storico dei guasti: piu' auto, simulatore a parte, backup. Targa e telaio inventati. */
class FaultHistoryTest {

    @get:Rule val tmp = TemporaryFolder()
    private lateinit var c: FakeContext

    @Before fun prima() {
        trForTests = { id, _ -> "testo $id" }
        c = FakeContext(tmp.newFolder("telefono"))
        Garage.put(c, Garage.Car(id = "auto-a", name = "A", vin = "L6T000000S0000001"))
        Garage.put(c, Garage.Car(id = "auto-b", name = "B"))
    }

    @After fun dopo() { trForTests = null }

    private fun read(car: String, vararg codes: String, sim: Boolean = false, context: FakeContext = c) =
        FaultHistory.onRead(context, car, sim, mapOf(FaultKind.STORED to CodeList(Outcome.OK, codes.map { EcuCode(it, "7E8") }, ecus = setOf("7E8"))))

    /** Le auto con uno storico su disco, a scritture finite. */
    private fun files(): Set<String> { load("auto-b"); return File(c.noBackupFilesDir, "obd_history/auto/faults").list().orEmpty().map { it.removeSuffix(".json") }.toSet() }

    private fun load(car: String, sim: Boolean = false, context: FakeContext = c): FaultLog {
        var out: FaultLog? = null
        val done = CountDownLatch(1)
        FaultHistory.load(context, car, sim) { out = it; done.countDown() }
        assertTrue(done.await(60, TimeUnit.SECONDS))
        return out!!
    }

    @Test fun ogniAutoHaIlSuo() {
        read("auto-a", "P0420")
        read("auto-b", "P1435")
        read("auto-a")
        assertEquals(setOf("P0420"), load("auto-a").faults.keys)
        assertFalse(load("auto-a").faults.getValue("P0420").active)
        assertEquals(setOf("P1435"), load("auto-b").faults.keys)
        assertTrue(load("auto-b").faults.getValue("P1435").active)
    }

    @Test fun ilSimulatoreStaAParte() {
        read(ObdHistory.SIM, "P0133", sim = true)
        read("auto-a", "P0420")
        assertEquals(setOf("P0133"), load(ObdHistory.SIM, sim = true).faults.keys)
        assertEquals(setOf("auto-a"), files())
        assertTrue(File(c.noBackupFilesDir, "obd_history/sim/faults/sim.json").exists())
        assertEquals(listOf("auto-a.json"), File(c.noBackupFilesDir, "obd_history/auto/faults").list()?.toList())
    }

    @Test fun spentoNonAggiunge() {
        FaultHistory.setEnabled(c, false)
        read("auto-a", "P0420")
        assertEquals(FaultLog(), load("auto-a"))
        FaultHistory.setEnabled(c, true)
    }

    @Test fun autoToltaDalGarage() {
        read("auto-a", "P0420")
        read("auto-b", "P1435")
        Garage.remove(c, "auto-a")
        assertEquals(setOf("auto-b"), files())
    }

    @Test fun nomeDiFileMaiFuoriDallaCartella() {
        read("../../fuori", "P0420")
        assertTrue(files().isEmpty())
        assertFalse(File(c.noBackupFilesDir, "fuori.json").exists())
    }
}
