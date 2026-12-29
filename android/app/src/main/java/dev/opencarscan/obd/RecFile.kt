package dev.opencarscan.obd

import java.io.ByteArrayOutputStream
import java.io.Closeable
import java.io.File
import java.io.IOException
import java.io.OutputStream
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.roundToLong

/** Le letture di un valore in ordine di tempo (ms dall'inizio). */
class Series {
    var t = LongArray(256)
        private set
    var v = DoubleArray(256)
        private set
    var n = 0
        private set

    fun add(time: Long, value: Double) {
        if (n == t.size) { t = t.copyOf(n * 2); v = v.copyOf(n * 2) }
        t[n] = time
        v[n++] = value
    }

    /** Toglie le prime [k]. */
    fun drop(k: Int) {
        t.copyInto(t, 0, k, n)
        v.copyInto(v, 0, k, n)
        n -= k
    }

    /** Posto dell'ultima lettura non dopo [time]; -1 se non ce n'e'. */
    fun upTo(time: Long): Int {
        var a = 0
        var b = n
        while (a < b) { val m = (a + b) ushr 1; if (t[m] <= time) a = m + 1 else b = m }
        return a - 1
    }
}

/** Una registrazione letta, o gli ultimi minuti in memoria. Tempi in ms da [start]. */
class Recording(var start: Long = 0, val car: String = "", val fuel: String = "") {
    class Code(val t: Long, val code: String, val fresh: Boolean)

    var ms = 0L
    var series: MutableMap<ObdPid, Series> = linkedMapOf()
    val codes = mutableListOf<Code>()
    /** Collegamento caduto: fra prima e dopo non si sa niente. */
    val gaps = mutableListOf<Long>()

    /** I valori all'istante [t]; quelli troppo vecchi mancano. */
    fun at(t: Long): Map<Int, Double> = buildMap {
        for ((p, s) in series) s.upTo(t).let { if (it >= 0 && t - s.t[it] < STEP) put(p.pid, s.v[it]) }
    }

    companion object {
        /** Due letture piu' lontane di cosi' non si uniscono. */
        const val STEP = 15_000L
    }
}

/**
 * File .ocs, lo stesso di windows/registra.py: "OCSR", versione, ora di inizio (ms, 8 byte), id dell'auto e carburante
 * (lunghezza e testo); poi un pezzo per lettura: ms dalla lettura prima (varint), numero del valore, differenza dal
 * valore prima in centesimi (varint zigzag). Un numero oltre 0xFF sta dopo il byte EF, in due byte; da F0 in su gli
 * eventi. Un viaggio di un'ora sta in poche centinaia di KB. Niente telaio ne' adattatore.
 */
object RecFile {
    private val MAGIC = "OCSR".toByteArray()
    private const val VERSION = 1
    private const val WIDE = 0xEF
    private const val CODE_OLD = 0xF0
    private const val CODE_NEW = 0xF1
    private const val GAP = 0xF2
    private val CODE = Regex("[PCBU][0-3][0-9A-F]{3}")
    private val BY_KEY = ObdPid.entries.associateBy { it.pid }

    class Writer(private val out: OutputStream, val start: Long, car: String, fuel: String) : Closeable {
        /** Tempo dell'ultima cosa scritta. */
        var t = 0L
            private set
        private val last = HashMap<Int, Long>()

        init {
            val b = ByteArrayOutputStream()
            b.write(MAGIC)
            b.write(VERSION)
            for (k in 7 downTo 0) b.write((start ushr (8 * k)).toInt() and 0xFF)
            for (s in listOf(car, fuel)) s.toByteArray().let { it.copyOf(minOf(255, it.size)) }.let { b.write(it.size); b.write(it) }
            out.write(b.toByteArray())
        }

        private fun ByteArrayOutputStream.varint(value: Long) {
            var n = value
            while (n > 0x7F) { write((n and 0x7F).toInt() or 0x80); n = n ushr 7 }
            write(n.toInt())
        }

        private fun piece(time: Long, fill: ByteArrayOutputStream.() -> Unit) {
            val b = ByteArrayOutputStream(12)
            b.varint((time - t).coerceAtLeast(0))
            t = maxOf(t, time)
            b.fill()
            out.write(b.toByteArray())
        }

        fun value(time: Long, pid: Int, v: Double) = piece(time) {
            val raw = (v * 100).roundToLong()
            val d = raw - (last.put(pid, raw) ?: 0L)
            if (pid > 0xFF) { write(WIDE); write(pid shr 8) }
            write(pid and 0xFF)
            varint(if (d >= 0) d * 2 else -d * 2 - 1)
        }

        fun code(time: Long, code: String, fresh: Boolean) {
            if (!CODE.matches(code)) return
            val n = ("PCBU".indexOf(code[0]) shl 14) or (code[1].digitToInt() shl 12) or code.substring(2).toInt(16)
            piece(time) { write(if (fresh) CODE_NEW else CODE_OLD); write(n shr 8); write(n and 0xFF) }
        }

        fun gap(time: Long) = piece(time) { write(GAP) }
        fun flush() = out.flush()
        override fun close() = out.close()
    }

    /** Un file interrotto vale fin dove e' intero. */
    @Throws(IOException::class)
    fun read(file: File): Recording = read(file.readBytes())

    fun read(d: ByteArray): Recording {
        if (d.size < 15 || !d.copyOf(4).contentEquals(MAGIC) || d[4].toInt() != VERSION) throw IOException("non e' una registrazione")
        var i = 13
        fun byte(): Int { if (i >= d.size) throw EndOfFile(); return d[i++].toInt() and 0xFF }
        fun varint(): Long {
            var n = 0L
            var shift = 0
            while (true) { val b = byte(); n = n or ((b and 0x7F).toLong() shl shift); shift += 7; if (b < 0x80) return n; if (shift > 63) throw EndOfFile() }
        }
        val series = HashMap<ObdPid, Series>()
        var r = Recording()
        try {
            val names = List(2) { val n = byte(); if (i + n > d.size) throw EndOfFile(); String(d, i, n).also { i += n } }
            r = Recording((0..7).fold(0L) { a, k -> (a shl 8) or (d[5 + k].toLong() and 0xFF) }, names[0], names[1])
            var t = 0L
            val raw = HashMap<Int, Long>()
            while (i < d.size) {
                t += varint()
                var kind = byte()
                when {
                    kind == GAP -> r.gaps += t
                    kind == CODE_OLD || kind == CODE_NEW -> { val a = byte(); r.codes += Recording.Code(t, Dtc.decode(a, byte()) ?: continue, kind == CODE_NEW) }
                    kind > WIDE -> break // file rovinato: vale fin qui
                    else -> {
                        if (kind == WIDE) kind = (byte() shl 8) or byte()
                        val z = varint()
                        val now = (raw[kind] ?: 0L) + ((z ushr 1) xor -(z and 1))
                        raw[kind] = now
                        BY_KEY[kind]?.let { series.getOrPut(it) { Series() }.add(t, now / 100.0) }
                    }
                }
                r.ms = t
            }
        } catch (_: EndOfFile) {}
        r.series = series.toSortedMap()
        return r
    }

    private class EndOfFile : IOException()

    /**
     * Per il foglio di calcolo: una riga per giro di letture, vuoto dove in quel giro il valore non si e' letto. Con la
     * virgola decimale ([comma]) il separatore e' il punto e virgola. [headers]: data, ora, secondi, codici.
     */
    fun csv(r: Recording, headers: List<String>, comma: Boolean): String {
        val sep = if (comma) ";" else ","
        fun text(s: String) = if (sep in s || '"' in s) "\"" + s.replace("\"", "\"\"") + "\"" else s
        fun num(x: Double, d: Int) = String.format(Locale.US, "%.${d}f", x).let { if (comma) it.replace('.', ',') else it }
        class Event(val t: Long, val column: Int, val text: String)
        val pids = r.series.keys.toList()
        val events = (r.codes.map { Event(it.t, -1, it.code) } + pids.flatMapIndexed { c, p ->
            val s = r.series.getValue(p)
            val d = if (p == ObdPid.SPEED || p == ObdPid.COOLANT) p.decimals else maxOf(1, p.decimals)
            List(s.n) { Event(s.t[it], c, num(s.v[it], d)) }
        }).sortedBy { it.t }
        val day = SimpleDateFormat(if (comma) "dd/MM/yyyy" else "yyyy-MM-dd", Locale.US)
        val hour = SimpleDateFormat("HH:mm:ss", Locale.US)
        val out = StringBuilder("\uFEFF").append((headers.take(3) + pids.map { it.fileLabel } + headers.drop(3)).joinToString(sep) { text(it) }).append('\n')
        var row = arrayOfNulls<String>(pids.size)
        val codes = mutableListOf<String>()
        var begin = -1L
        fun flush() {
            if (begin < 0) return
            val w = Date(r.start + begin)
            out.append((listOf(day.format(w), hour.format(w), num(begin / 1000.0, 2)) + row.map { it.orEmpty() } + codes.joinToString(" ")).joinToString(sep)).append('\n')
            row = arrayOfNulls(pids.size)
            codes.clear()
            begin = -1
        }
        for (e in events) {
            if (begin >= 0 && (e.t - begin > 1000 || e.column >= 0 && row[e.column] != null)) flush()
            if (begin < 0) begin = e.t
            if (e.column >= 0) row[e.column] = e.text else codes += e.text
        }
        flush()
        return out.toString()
    }
}
