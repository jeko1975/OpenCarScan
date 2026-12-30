package dev.opencarscan

import android.content.Context
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.time.LocalDate

/**
 * Listini della ricarica pubblica in Italia: quelli dei siti dei gestori, che il progetto OpenBoxAuto rilegge ogni giorno
 * (formato in tools/charger_prices.py di quel progetto). Si scaricano solo aprendo la pagina, al massimo una volta al giorno.
 */
object ChargePrices {
    /** [ac] e [dc]: da quanti kW vale e quanti euro al kWh. [app]: con quale app si paga, vuoto = quella del gestore. */
    data class Row(val name: String, val ac: List<Pair<Double, Double>>, val dc: List<Pair<Double, Double>>, val day: LocalDate, val app: String)

    private const val FILE = "https://raw.githubusercontent.com/jeko1975/OpenBoxAuto/main/data/chargers/prices_IT.tsv"
    private const val DAY_MS = 24 * 3_600_000L
    private const val MAX_CHARS = 200_000
    /** Un listino cosi' vecchio non dice piu' niente. */
    private const val MAX_DAYS = 60L

    /** Dal meno caro in alternata. Null se il file non e' un listino, o e' troppo vecchio; righe rovinate saltate. */
    fun parse(text: String, today: LocalDate): List<Row>? {
        val all = text.lines()
        val head = all.first().split('\t')
        if (head.size != 4 || head[0] != "#chargerprices" || head[1] != "1") return null
        val day = runCatching { LocalDate.parse(head[3]) }.getOrNull() ?: return null
        if (day.plusDays(MAX_DAYS) < today) return null
        fun tiers(s: String) = s.split(';').filter { it.isNotEmpty() }.map { t -> t.split(':').map { it.toDouble() }.let { (if (it.size > 1) it[0] else 0.0) to it.last() } }
        return all.mapNotNull { l ->
            val f = l.split('\t')
            if (l.startsWith("#") || f.size != 8) null
            else runCatching { Row(f[1], tiers(f[3]), tiers(f[4]), LocalDate.parse(f[5]), f[6]) }.getOrNull()?.takeIf { it.ac.isNotEmpty() || it.dc.isNotEmpty() }
        }.sortedWith(compareBy({ it.ac.firstOrNull()?.second ?: 9.0 }, { it.dc.firstOrNull()?.second ?: 9.0 }, { it.name })).ifEmpty { null }
    }

    /** Gli scaglioni che costano come quello prima non si ripetono. */
    fun steps(p: List<Pair<Double, Double>>) = p.filterIndexed { i, t -> i == 0 || t.second != p[i - 1].second }

    /** La copia di oggi, o quella nuova; senza rete quella che c'e'. Null se non c'e' niente. Bloccante. */
    fun load(context: Context): List<Row>? {
        val f = File(context.noBackupFilesDir, "charge_prices.tsv")
        val saved = runCatching { parse(f.readText(), LocalDate.now()) }.getOrNull()
        if (saved != null && System.currentTimeMillis() - f.lastModified() in 0..DAY_MS) return saved
        return try {
            val c = URL(FILE).openConnection() as HttpURLConnection
            val text = try {
                c.connectTimeout = 8000
                c.readTimeout = 10_000
                if (c.responseCode != 200) throw IOException("risposta ${c.responseCode}")
                c.inputStream.bufferedReader().use { r ->
                    val buf = CharArray(MAX_CHARS)
                    var n = 0
                    while (n < MAX_CHARS) { val k = r.read(buf, n, MAX_CHARS - n); if (k < 0) break; n += k }
                    String(buf, 0, n)
                }
            } finally {
                c.disconnect()
            }
            val rows = parse(text, LocalDate.now()) ?: throw IOException("file non riconosciuto")
            f.writeText(text)
            rows
        } catch (e: IOException) {
            Diag.log("Listini di ricarica: non scaricati (${e.javaClass.simpleName}: ${e.message})")
            saved
        }
    }
}
