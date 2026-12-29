package dev.opencarscan.obd

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import dev.opencarscan.AppPrefs
import dev.opencarscan.Diag
import dev.opencarscan.Garage
import dev.opencarscan.ObdApp
import dev.opencarscan.RecordService
import java.io.BufferedOutputStream
import java.io.File
import java.io.IOException

/** Gli ultimi minuti di ogni valore, per il grafico dal vivo. Solo in memoria. */
object Recent {
    const val KEEP = 10 * 60_000L
    val data = Recording()
    private var news = NewReadings()
    private var base = 0L

    fun onState(s: Obd.State) {
        if (s.status != Obd.Status.CONNECTED) {
            if (data.start != 0L && data.gaps.lastOrNull() != data.ms) data.gaps += data.ms
            return
        }
        if (data.start == 0L) { data.start = System.currentTimeMillis(); base = SystemClock.elapsedRealtime() }
        for (r in news.of(s)) {
            val t = (r.at - base).coerceAtLeast(0)
            val one = data.series.getOrPut(r.pid) { Series() }
            one.add(t, r.value)
            if (one.n > 1000 && one.t[500] < t - KEEP) one.drop(500)
            data.ms = maxOf(data.ms, t)
        }
    }
}

/**
 * Registra ogni valore col suo orario: a mano o, se scelto, a ogni collegamento. Mentre registra tiene lui il
 * collegamento. Tutto sul thread principale; i file stanno fuori dal backup di Android, che ha poco posto.
 */
object Recorder {
    private const val KEY_AUTO = "record_auto"
    private const val TAG = "registrazione"
    /** Senza dati da cosi' tanto (auto spenta) la registrazione finisce. */
    private const val IDLE_MS = 3 * 60_000L
    private const val MIN_MS = 5000L
    const val LIMIT_MB = 200
    private const val MIN_FREE = 100L * 1024 * 1024
    const val SIM = "sim"
    private val NAME = Regex("[0-9]{1,15}\\.ocs")

    enum class Problem { NONE, SPACE, WRITE }

    var on = false
        private set
    var problem = Problem.NONE
        private set
    /** Quando e' cominciata (ora vera), 0 se non c'e' ancora niente di scritto. */
    val since: Long get() = out?.start ?: 0L
    private var out: RecFile.Writer? = null
    private var file: File? = null
    private var car = ""
    private var base = 0L
    private var count = 0
    private var known: Set<String>? = null
    private var flushed = 0L
    /** Fermata a mano: riparte da sola solo al prossimo collegamento. */
    private var byHand = false
    private var news = NewReadings()
    private val main by lazy { Handler(Looper.getMainLooper()) }
    private val idle = Runnable { stop() }

    fun auto(context: Context) = AppPrefs.prefs(context).getBoolean(KEY_AUTO, false)
    fun setAuto(context: Context, v: Boolean) { AppPrefs.prefs(context).edit().putBoolean(KEY_AUTO, v).apply(); byHand = false }

    fun start() {
        if (on) return
        on = true
        problem = Problem.NONE
        byHand = false
        news = NewReadings().also { it.of(Obd.state) } // quello che c'e' gia' e' di prima
        Obd.acquire(TAG, all = true, watch = Obd.Watch(emptyList(), faults = true))
        alive()
        ObdApp.orNull?.let(RecordService::start)
    }

    /** Se all'avvio Android non ha voluto il servizio in sottofondo, si riprova con l'app davanti. */
    fun onAppOpen(context: Context) { if (on) RecordService.start(context) }

    fun stop(hand: Boolean = false) {
        byHand = hand
        if (!on) return
        on = false
        main.removeCallbacks(idle)
        Obd.release(TAG)
        close()
        RecordService.stop()
    }

    private fun alive() { main.removeCallbacks(idle); main.postDelayed(idle, IDLE_MS) }

    fun onState(s: Obd.State) {
        val context = ObdApp.orNull ?: return
        if (s.status != Obd.Status.CONNECTED) {
            if (s.status != Obd.Status.IDLE) byHand = false // il prossimo collegamento e' un altro viaggio
            if (count > 0) runCatching { out?.let { it.gap(it.t) } }
            count = 0
            return
        }
        val sim = s.source == SIM
        if (!on) { if (auto(context) && !sim && !byHand) start() else return }
        val read = news.of(s)
        if (read.isEmpty()) return
        alive()
        val now = if (sim) SIM else Garage.current(context)?.id.orEmpty()
        if (out != null && now != car) close() // altra auto, altra registrazione
        try {
            val w = out ?: open(context, now, Fuel.of(s.fuelType)?.key.orEmpty(), read.first().at)
            for (r in read) w.value(r.at - base, r.pid.pid, r.value)
            count += read.size
            s.dtcs?.let { codes ->
                for (c in codes) if (c !in known.orEmpty()) w.code(read.last().at - base, c, known != null)
                known = known.orEmpty() + codes
            }
            if (SystemClock.elapsedRealtime() - flushed > 5000) {
                flushed = SystemClock.elapsedRealtime()
                w.flush()
                if (file!!.parentFile!!.usableSpace < MIN_FREE) { stop(hand = true); problem = Problem.SPACE }
            }
        } catch (e: IOException) {
            Diag.error("registrazione", e)
            stop(hand = true)
            problem = Problem.WRITE
        }
    }

    private fun open(context: Context, id: String, fuel: String, at: Long): RecFile.Writer {
        prune(context)
        val begin = System.currentTimeMillis() - (SystemClock.elapsedRealtime() - at)
        val f = File(folder(context).apply { mkdirs() }, "$begin.ocs")
        file = f
        car = id
        base = at
        count = 0
        known = null
        flushed = SystemClock.elapsedRealtime()
        return RecFile.Writer(BufferedOutputStream(f.outputStream(), 16 * 1024), begin, id, fuel).also { out = it }
    }

    private fun close() {
        val w = out ?: return
        out = null
        runCatching { w.close() }.onFailure { Diag.error("registrazione", it) }
        if (w.t < MIN_MS) file?.delete()
    }

    // ---- i file ----

    class Item(val file: File, val rec: Head, val trip: TripCalc.Trip, val price: Double) {
        val keep: Boolean get() = mark(file).exists()
        val cost: Double? get() = trip.litres?.times(price)?.takeIf { price > 0 }
    }
    class Head(val start: Long, val ms: Long, val car: String, val newCodes: Int)

    private fun folder(context: Context) = File(context.noBackupFilesDir, "registrazioni")
    private fun mark(f: File) = File(f.path.removeSuffix(".ocs") + ".tieni")
    private fun files(context: Context) = folder(context).listFiles { f -> NAME.matches(f.name) }.orEmpty().sortedByDescending { it.name.removeSuffix(".ocs").toLong() }

    /** Oltre il limite si cancellano le piu' vecchie non segnate «da tenere». */
    private fun prune(context: Context) {
        val all = files(context)
        var total = all.sumOf { it.length() }
        for (f in all.asReversed()) {
            if (total <= LIMIT_MB * 1024L * 1024) break
            if (!mark(f).exists()) { total -= f.length(); f.delete() }
        }
    }

    fun fuelOf(car: Garage.Car?): Fuel? = Fuel.of(car?.fuel)

    private val owners = HashMap<String, String>()
    private val summaries = HashMap<String, Item>()

    /** Fuori dal thread principale: legge i file, una volta sola finche' non cambiano i dati dell'auto da cui si fanno i conti. */
    @Synchronized
    fun list(context: Context): List<Item> {
        val cars = Garage.cars(context).associateBy { it.id }
        val writing = file.takeIf { out != null }
        fun sign(f: File, c: Garage.Car?) = "${f.name}|${c?.fuel}|${c?.cc}|${c?.price}"
        return files(context).filter { it != writing }.mapNotNull { f ->
            owners[f.name]?.let { summaries[sign(f, cars[it])] } ?: runCatching {
                val r = RecFile.read(f)
                val c = cars[r.car]
                owners[f.name] = r.car
                Item(f, Head(r.start, r.ms, r.car, r.codes.count { it.fresh }), TripCalc.of(r, fuelOf(c), c?.cc ?: 0.0), c?.price ?: 0.0).also { summaries[sign(f, c)] = it }
            }.onFailure { Diag.error("registrazione illeggibile", it) }.getOrNull()
        }
    }

    enum class Import { DONE, ALREADY, BAD }

    /** Un viaggio arrivato da un altro dispositivo. L'inizio, al millesimo, dice se c'e' gia'. */
    fun import(context: Context, bytes: ByteArray): Import {
        val r = runCatching { RecFile.read(bytes) }.getOrNull()
        if (r == null || r.series.isEmpty() || r.start !in 1..99_999_999_999_999L) return Import.BAD
        val f = File(folder(context).apply { mkdirs() }, "${r.start}.ocs")
        if (f.exists()) return Import.ALREADY
        val part = File(f.path + ".parte")
        return try {
            part.writeBytes(bytes)
            if (part.renameTo(f)) Import.DONE else Import.BAD
        } finally { part.delete() }
    }

    fun keep(f: File, on: Boolean) { if (on) mark(f).createNewFile() else mark(f).delete() }
    fun delete(f: File) { f.delete(); mark(f).delete() }
}

/** La registrazione che si sta rivedendo sul cruscotto. */
object Replay {
    var rec: Recording? = null
        private set
    var t = 0L
    var speed = 1
    var playing = false
        set(v) { field = v; last = SystemClock.elapsedRealtime() }
    private var last = 0L

    fun start(r: Recording, at: Long = 0) { rec = r; t = at; speed = 1; playing = true }
    fun stop() { rec = null; playing = false }

    /** Lo stato da mostrare adesso; null se non si riproduce niente. */
    fun state(): Obd.State? {
        val r = rec ?: return null
        val now = SystemClock.elapsedRealtime()
        if (playing) {
            t = minOf(r.ms, t + (now - last) * speed)
            if (t >= r.ms) playing = false
        }
        last = now
        val codes = r.codes.filter { it.t <= t }.map { it.code }.distinct()
        return Obd.State(Obd.Status.CONNECTED, supported = r.series.keys.mapTo(HashSet()) { it.pid }, values = r.at(t), mil = codes.isNotEmpty(), dtcs = codes)
    }
}
