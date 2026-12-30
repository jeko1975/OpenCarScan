package dev.opencarscan

import android.content.Context
import dev.opencarscan.obd.ObdPrefs
import dev.opencarscan.obd.ObdSource
import dev.opencarscan.obd.Vin
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

/**
 * Le auto dell'utente, una in uso: marca e modello danno un senso ai codici del costruttore, e ogni auto ricorda il
 * suo adattatore. Se l'adattatore legge il telaio di un'altra auto si passa a quella da soli. Il telaio resta sul
 * telefono. Tutto in un JSON nelle preferenze.
 */
object Garage {
    private const val KEY_CARS = "cars"
    private const val KEY_CURRENT = "car_current"

    data class Car(
        val id: String = UUID.randomUUID().toString(),
        val name: String = "",
        val make: String = "",
        val model: String = "",
        val year: Int = 0,
        val vin: String = "",
        /** Adattatore di quest'auto ([ObdSource.key]) e il suo nome; "" = quello attuale. */
        val obdSource: String = "",
        val obdName: String = "",
        /** Per il consumo: carburante ([dev.opencarscan.obd.CarFuel.key], "" = quello che dice l'auto), cilindrata in cm³, prezzo al litro. */
        val fuel: String = "",
        val cc: Double = 0.0,
        val price: Double = 0.0,
        /** Contachilometri: letto dall'auto quando lo da', se no scritto. */
        val km: Double = 0.0,
        /** Quando (0 = non si sa) e se li ha detti l'auto. */
        val kmAt: Long = 0,
        val kmRead: Boolean = false,
        val upkeep: List<Upkeep> = emptyList(),
    ) {
        /** Nome da mostrare: quello dato, se no marca e modello. */
        fun title(context: Context): String = name.ifBlank {
            listOf(effectiveMake, model).filter { it.isNotEmpty() }.joinToString(" ").ifEmpty { context.getString(R.string.car_unnamed) }
        }

        /** Marca e anno: quelli scritti, se no quelli del telaio. */
        val effectiveMake: String get() = make.ifEmpty { Vin.decode(vin)?.make.orEmpty() }
        val effectiveYear: Int get() = year.takeIf { it > 0 } ?: Vin.decode(vin)?.year ?: 0

        fun toJson(): JSONObject = JSONObject().put("id", id).put("name", name).put("make", make).put("model", model)
            .put("year", year).put("vin", vin).put("obd", obdSource).put("obdName", obdName)
            .put("fuel", fuel).put("cc", cc).put("price", price).put("km", km).put("kmAt", kmAt).put("kmRead", kmRead).put("upkeep", JSONArray().apply { upkeep.forEach { put(it.toJson()) } })

        companion object {
            fun fromJson(o: JSONObject) = Car(o.optString("id").ifEmpty { UUID.randomUUID().toString() }, o.optString("name"),
                o.optString("make"), o.optString("model"), o.optInt("year"), o.optString("vin"), o.optString("obd"), o.optString("obdName"),
                o.optString("fuel"), o.optDouble("cc", 0.0), o.optDouble("price", 0.0), o.optDouble("km", 0.0), o.optLong("kmAt"), o.optBoolean("kmRead"),
                o.optJSONArray("upkeep")?.let { a -> List(a.length()) { Upkeep.fromJson(a.getJSONObject(it)) } }.orEmpty())
        }
    }

    private fun prefs(context: Context) = AppPrefs.prefs(context)

    fun cars(context: Context): List<Car> {
        val raw = prefs(context).getString(KEY_CARS, null) ?: return emptyList()
        return runCatching {
            val a = JSONArray(raw)
            (0 until a.length()).mapNotNull { a.optJSONObject(it)?.let(Car::fromJson) }
        }.getOrElse { Diag.error("elenco delle auto illeggibile", it); emptyList() }
    }

    private fun save(context: Context, cars: List<Car>, current: String?) = prefs(context).edit()
        .putString(KEY_CARS, JSONArray().apply { cars.forEach { put(it.toJson()) } }.toString()).putString(KEY_CURRENT, current).apply()

    fun get(context: Context, id: String): Car? = cars(context).firstOrNull { it.id == id }

    fun current(context: Context): Car? {
        val all = cars(context)
        val id = prefs(context).getString(KEY_CURRENT, null)
        return all.firstOrNull { it.id == id } ?: all.firstOrNull()
    }

    /** Salva l'auto (nuova o cambiata); con [use] diventa quella in uso. La prima lo e' sempre. */
    fun put(context: Context, car: Car, use: Boolean = false) {
        val all = cars(context)
        save(context, if (all.any { it.id == car.id }) all.map { if (it.id == car.id) car else it } else all + car,
            if (use || all.isEmpty()) car.id else current(context)?.id)
    }

    fun remove(context: Context, id: String) {
        val list = cars(context).filter { it.id != id }
        save(context, list, current(context)?.id.takeIf { it != id } ?: list.firstOrNull()?.id)
        dev.opencarscan.obd.BatteryHistory.clear(context, id, sim = false)
        dev.opencarscan.obd.FaultHistory.clear(context, id, sim = false)
        Diag.log("Auto tolta, ne restano ${list.size}")
    }

    /** Cambia l'auto in uso; se ha un adattatore suo si passa a quello. */
    fun switchTo(context: Context, id: String) {
        val car = cars(context).firstOrNull { it.id == id } ?: return
        put(context, car, use = true)
        if (car.obdSource.isNotEmpty() && car.obdSource != ObdPrefs.source(context).key) {
            ObdPrefs.setSource(context, ObdSource.parse(car.obdSource), car.obdName)
        }
    }

    /** Cambia l'auto in uso, creandone una se non ce ne sono. */
    fun updateCurrent(context: Context, change: (Car) -> Car) =
        put(context, change(current(context) ?: Car(obdSource = ObdPrefs.source(context).key, obdName = ObdPrefs.sourceName(context))))

    /** Adattatore scelto nelle impostazioni: e' quello dell'auto in uso. Il simulatore no, e' solo una prova. */
    fun onObdSourceChosen(context: Context, source: ObdSource, name: String) {
        if (source.kind == ObdSource.Kind.SIMULATOR || current(context) == null) return
        updateCurrent(context) { it.copy(obdSource = source.key, obdName = name) }
    }

    /**
     * Telaio letto dall'adattatore: di un'altra auto nota, si passa a quella; se quella in uso non ne ha uno, e' il
     * suo; se no e' un'auto nuova. Quello del simulatore non entra: resterebbe sull'auto vera.
     */
    fun onVinRead(context: Context, vin: String, source: ObdSource) {
        if (source.kind == ObdSource.Kind.SIMULATOR) return
        val cur = current(context)
        val match = cars(context).firstOrNull { it.vin == vin }
        when {
            match != null -> if (match.id != cur?.id) put(context, match, use = true)
            cur != null && cur.vin.isEmpty() -> put(context, cur.copy(vin = vin))
            else -> {
                val d = Vin.decode(vin)
                put(context, Car(vin = vin, make = d?.make.orEmpty(), year = d?.year ?: 0,
                    obdSource = source.key, obdName = ObdPrefs.sourceName(context)), use = true)
                Diag.log("Auto nuova dal telaio (${d?.make ?: "costruttore ?"})")
            }
        }
    }
}
