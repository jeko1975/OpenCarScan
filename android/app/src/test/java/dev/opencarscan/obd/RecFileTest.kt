package dev.opencarscan.obd

import dev.opencarscan.Upkeep
import dev.opencarscan.trForTests
import org.junit.Assert.*
import org.junit.Test
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.time.LocalDate

/** Le stesse prove di windows/test/test_registra.py. */
class RecFileTest {
    private class Row(val t: Long, val p: ObdPid, val v: Double)

    private fun bytes(rows: List<Row>, fuel: String = "petrol", codes: List<Recording.Code> = emptyList(), gaps: List<Long> = emptyList()): ByteArray {
        val out = ByteArrayOutputStream()
        val w = RecFile.Writer(out, 1_700_000_000_000, "auto", fuel)
        for (r in rows) w.value(r.t, r.p.pid, r.v)
        for (c in codes) w.code(c.t, c.code, c.fresh)
        for (g in gaps) w.gap(g)
        return out.toByteArray()
    }
    private fun rec(rows: List<Row>) = RecFile.read(bytes(rows))

    @Test fun andataERitorno() {
        val b = bytes(listOf(Row(0, ObdPid.SPEED, 0.0), Row(10, ObdPid.COOLANT, -12.0), Row(900, ObdPid.BOOST, 120.25), Row(1000, ObdPid.SPEED, 87.0)),
            codes = listOf(Recording.Code(1100, "P0420", true)), gaps = listOf(1200))
        val r = RecFile.read(b)
        assertEquals(listOf(ObdPid.SPEED, ObdPid.COOLANT, ObdPid.BOOST), r.series.keys.toList())
        assertEquals(87.0, r.series.getValue(ObdPid.SPEED).v[1], 0.0)
        assertEquals(-12.0, r.series.getValue(ObdPid.COOLANT).v[0], 0.0)
        assertEquals(120.25, r.series.getValue(ObdPid.BOOST).v[0], 0.0)
        assertEquals(listOf("P0420"), r.codes.map { it.code })
        assertEquals(listOf(1200L), r.gaps)
        assertEquals(listOf<Any>("auto", "petrol", 1_700_000_000_000, 1200L), listOf(r.car, r.fuel, r.start, r.ms))
        for (n in 15..b.size) RecFile.read(b.copyOf(n)) // interrotto in qualunque punto
        assertThrows(IOException::class.java) { RecFile.read("altro".toByteArray()) }
    }

    /** Gli stessi byte che scrive la versione Windows (vedi test_registra.py, test_same_bytes_as_android). */
    @Test fun stessiByteDiWindows() {
        val b = bytes(listOf(Row(0, ObdPid.SPEED, 50.0), Row(300, ObdPid.BOOST, 120.25)), codes = listOf(Recording.Code(400, "P0420", false)))
        assertEquals("4f435352010000018bcfe568000461757 46f06706574726f6c000d904eac02ef0170f2bb0164f00420".replace(" ", ""), b.joinToString("") { "%02x".format(it) })
    }

    /** Come test_car_fuel in test_registra.py. */
    @Test fun carburanteDellAuto() {
        val want = mapOf("petrol+electric" to Fuel.PETROL, "diesel+electric" to Fuel.DIESEL, "petrol+lpg" to Fuel.LPG, "electric" to null, "lpg" to Fuel.LPG, "" to null, "altro" to null)
        for ((k, f) in want) assertEquals(k, f, Fuel.of(k))
        assertEquals(CarFuel.entries.map { it.fuel }, CarFuel.entries.map { Fuel.of(it.key) })
    }

    @Test fun viaggio() {
        val t = TripCalc.of(rec((0..3600 step 5).flatMap { s -> listOf(Row(s * 1000L, ObdPid.SPEED, 100.0), Row(s * 1000L, ObdPid.RPM, 2500.0), Row(s * 1000L, ObdPid.MAF, 10.0)) }), null, 0.0)
        assertEquals(100.0, t.km, 0.001)
        assertEquals(3.287, t.litres!!, 0.01)
        assertEquals(100.0, t.average, 0.001)
        assertNull(TripCalc.of(rec(listOf(Row(0, ObdPid.SPEED, 10.0), Row(1000, ObdPid.SPEED, 10.0))), null, 0.0).litres)
        assertEquals(0.0, TripCalc.of(rec(listOf(Row(0, ObdPid.SPEED, 100.0), Row(60_000, ObdPid.SPEED, 100.0))), null, 0.0).km, 0.0)
        assertEquals(6.0, TripCalc.of(rec((0..3600 step 10).map { Row(it * 1000L, ObdPid.FUEL_RATE, 6.0) }), null, 0.0).litres!!, 0.001)
        assertEquals(0.0, TripCalc.litresPerHour(null, 0.0) { mapOf(ObdPid.RPM to 0.0, ObdPid.MAF to 3.0)[it] }!!, 0.0)
        assertNull(TripCalc.litresPerHour(null, 0.0) { mapOf(ObdPid.RPM to 800.0, ObdPid.MAP to 35.0, ObdPid.INTAKE to 25.0)[it] })
        assertEquals(1.05, TripCalc.litresPerHour(null, 1600.0) { mapOf(ObdPid.RPM to 800.0, ObdPid.MAP to 35.0, ObdPid.INTAKE to 25.0)[it] }!!, 0.2)
        val (s, e) = TripCalc.of(rec((0 until 40).map { Row(it * 500L, ObdPid.SPEED, if (it < 4) 0.0 else minOf(120, (it - 4) * 5).toDouble()) }), null, 0.0).to100!!
        assertEquals(10.0, s, 0.5)
        assertTrue(e < 2)
    }

    @Test fun foglioDiCalcolo() {
        trForTests = { id, _ -> "n$id" }
        try {
            val r = RecFile.read(bytes(listOf(Row(0, ObdPid.SPEED, 50.0), Row(100, ObdPid.VOLTAGE, 14.1), Row(500, ObdPid.SPEED, 51.0)), codes = listOf(Recording.Code(600, "P0420", true))))
            val rows = RecFile.csv(r, listOf("Data", "Ora", "Secondi", "Codici"), true).lines()
            assertTrue(rows[0].startsWith("\uFEFFData;Ora;Secondi;") && rows[0].endsWith(";Codici"))
            assertTrue(rows[1], rows[1].endsWith(";0,00;50;14,1;"))
            assertTrue(rows[2], rows[2].endsWith(";0,50;51;;P0420"))
        } finally { trForTests = null }
    }

    @Test fun avvisi() {
        val g = AlertGate()
        val limits = mapOf(ObdPid.COOLANT to AlertGate.Limits(high = 110.0), ObdPid.VOLTAGE to AlertGate.Limits(12.0, 15.0))
        fun say(p: ObdPid, vararg v: Int) = v.sumOf { g.feed(listOf(NewReadings.Reading(p, 0, it.toDouble())), null, limits).size }
        assertEquals(0, say(ObdPid.COOLANT, 111, 111, 90, 111, 112))
        assertEquals(1, say(ObdPid.COOLANT, 113, 114, 115))
        assertEquals(0, say(ObdPid.COOLANT, 109, 111, 111, 111)) // appena sotto non si riarma
        assertEquals(1, say(ObdPid.COOLANT, 100, 111, 111, 111))
        assertEquals(1, say(ObdPid.VOLTAGE, 11, 11, 11, 11))
        assertEquals(0, g.feed(emptyList(), listOf("P0133"), limits).size)
        assertEquals("P0420", (g.feed(emptyList(), listOf("P0133", "P0420"), limits).single() as AlertGate.Code).code)
    }

    @Test fun lettureNuove() {
        val n = NewReadings()
        val s = Obd.State(values = mapOf(0x0D to 10.0, 0x0C to 800.0), readAt = mapOf(0x0D to 5L, 0x0C to 3L))
        assertEquals(listOf(ObdPid.RPM, ObdPid.SPEED), n.of(s).map { it.pid })
        assertEquals(0, n.of(s).size)
        assertEquals(listOf(ObdPid.SPEED), n.of(s.copy(readAt = mapOf(0x0D to 9L, 0x0C to 3L))).map { it.pid })
    }

    @Test fun manutenzione() {
        val u = Upkeep("Olio", 15_000.0, 12, 34_000.0, "2026-01-31")
        val d = u.due(48_200.0, LocalDate.of(2026, 12, 29))
        assertEquals(800.0, d.km!!, 0.0)
        assertEquals(LocalDate.of(2027, 1, 31), d.date)
        assertTrue(d.near && !d.over)
        assertTrue(u.due(49_000.0, LocalDate.of(2026, 12, 29)).over)
        assertNull(u.due(0.0).km)
        assertEquals(u, Upkeep.fromJson(u.toJson()))
    }

    @Test fun terminaleSoloLettura() {
        for (c in listOf("010C", "0902", "03", "ATRV", "020C00")) assertTrue(c, Elm327.ReadOnly.typed(c))
        for (c in listOf("04", "ATZ", "ATSP0", "ATSH6A8", "22D467", "2EF190", "010C\r04", "", "08")) assertFalse(c, Elm327.ReadOnly.typed(c))
    }

    @Test fun adattatoreUsb() = assertEquals(ObdSource(ObdSource.Kind.USB, "1a86:7523"), ObdSource.parse("usb:1a86:7523").also { assertEquals("usb:1a86:7523", it.key) })
}
