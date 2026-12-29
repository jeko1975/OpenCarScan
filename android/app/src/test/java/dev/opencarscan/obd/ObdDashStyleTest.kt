package dev.opencarscan.obd

import org.junit.Assert.assertEquals
import org.junit.Test

class ObdDashStyleTest {
    /** Ogni stile e' disegnato: sei in ObdClusterView, gli altri in cruscotti.json. */
    @Test fun everyStyleIsDrawn() {
        val json = ObdPid::class.java.getResourceAsStream("cruscotti.json")!!.bufferedReader().readText()
        val described = Regex("\"(\\w+)\":\\{\"bg\"").findAll(json).map { it.groupValues[1] }.toList()
        assertEquals(20, described.size)
        assertEquals(listOf("classic", "sport", "digital", "retro", "eighties", "night") + described, ObdDashStyle.all.map { it.id })
    }
}
