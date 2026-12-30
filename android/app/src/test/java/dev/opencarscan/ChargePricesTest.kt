package dev.opencarscan

import java.time.LocalDate
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ChargePricesTest {
    private val file = """
        #chargerprices	1	IT	2026-12-30
        #read	https://a	2026-12-30
        enel|ewiva	Enel		0.73	0.79;100:0.82	2026-12-01		https://e
        neogy	Neogy (Alto Adige)	46.5,10.4,47.1,12	0.45	0.55	2026-12-30		https://n
        ionity	Ionity			0.85;100:0.85	2026-12-01	Enel On Your Way	https://e
        rotta	x	1,2	a	b	c	d	e
    """.trimIndent()

    @Test fun listino() {
        val day = LocalDate.of(2026, 12, 31)
        val rows = ChargePrices.parse(file, day)!!
        assertEquals(listOf("Neogy (Alto Adige)", "Enel", "Ionity"), rows.map { it.name }) // chi non ha l'alternata in fondo
        assertEquals(listOf(0.0 to 0.79, 100.0 to 0.82), rows[1].dc)
        assertEquals(1, ChargePrices.steps(rows[2].dc).size) // stesso prezzo: uno scaglione solo
        assertEquals("Enel On Your Way", rows[2].app)
        assertNull(ChargePrices.parse("<html>", day))
        assertNull(ChargePrices.parse(file, day.plusDays(90)))
    }
}
