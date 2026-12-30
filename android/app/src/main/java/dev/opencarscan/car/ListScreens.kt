package dev.opencarscan.car

import android.os.SystemClock
import androidx.car.app.CarContext
import androidx.car.app.Screen
import androidx.car.app.constraints.ConstraintManager
import androidx.car.app.model.Action
import androidx.car.app.model.ActionStrip
import androidx.car.app.model.ItemList
import androidx.car.app.model.ListTemplate
import androidx.car.app.model.Row
import androidx.car.app.model.Template
import androidx.lifecycle.DefaultLifecycleObserver
import androidx.lifecycle.LifecycleOwner
import dev.opencarscan.R
import dev.opencarscan.obd.Obd
import dev.opencarscan.obd.ObdDashStyle
import dev.opencarscan.obd.ObdDtcInfo
import dev.opencarscan.obd.ObdPid
import dev.opencarscan.obd.ObdUi
import dev.opencarscan.obd.ObdVehicle

/**
 * Elenco che segue i dati dell'OBD. Android Auto limita gli aggiornamenti e le righe: si rifa' al massimo una volta
 * ogni [PERIOD_MS] e si mostrano le prime voci che l'auto accetta. Titolo e righe non cambiano, solo il testo sotto:
 * cosi' vale come aggiornamento della stessa pagina.
 */
abstract class ObdListScreen(car: CarContext) : Screen(car), DefaultLifecycleObserver {

    private var at = 0L
    private var shown = ""
    private val tag = "auto@${System.identityHashCode(this)}"
    private val update: () -> Unit = {
        val now = SystemClock.elapsedRealtime()
        val key = key(Obd.state)
        if (key != shown && now - at >= PERIOD_MS) { at = now; shown = key; invalidate() }
    }

    init { lifecycle.addObserver(this) }

    protected abstract fun key(s: Obd.State): String

    override fun onStart(owner: LifecycleOwner) {
        Obd.addListener(update)
        Obd.acquire(tag, all = true)
    }

    override fun onStop(owner: LifecycleOwner) {
        Obd.removeListener(update)
        Obd.release(tag)
    }

    protected val limit: Int by lazy {
        runCatching { carContext.getCarService(ConstraintManager::class.java).getContentLimit(ConstraintManager.CONTENT_LIMIT_TYPE_LIST) }.getOrDefault(6)
    }

    protected fun row(title: String, text: String? = null): Row =
        Row.Builder().setTitle(title.ifEmpty { " " }).apply { if (!text.isNullOrEmpty()) addText(text) }.build()

    protected fun list(title: Int, rows: List<Row>, strip: ActionStrip? = null): Template = ListTemplate.Builder()
        .setTitle(carContext.getString(title))
        .setHeaderAction(Action.BACK)
        .setSingleList(ItemList.Builder().apply { rows.take(limit).forEach(::addItem) }.build())
        .apply { strip?.let(::setActionStrip) }
        .build()

    private companion object { const val PERIOD_MS = 2000L }
}

/** I valori che l'auto da', nell'ordine di [ObdPid]. */
class ValuesScreen(car: CarContext) : ObdListScreen(car) {
    private fun pids(s: Obd.State) = ObdPid.entries.filter { it.pid in s.supported.orEmpty() }.take(limit)

    override fun key(s: Obd.State) = s.status.name + pids(s).joinToString { ObdUi.valueText(s, it) }

    override fun onGetTemplate(): Template {
        val s = Obd.state
        val rows = pids(s).map { row(it.label, "${ObdUi.valueText(s, it)} ${it.unit}") }
        return list(R.string.obd_details_values, rows.ifEmpty { listOf(row(ObdUi.status(s).first)) })
    }
}

/** Spia e codici memorizzati, da leggere. Si cancellano solo dal telefono, ad auto ferma. */
class CodesScreen(car: CarContext) : ObdListScreen(car) {

    override fun key(s: Obd.State) = listOf(s.status, s.mil, s.dtcs, s.dtcReading, s.dtcFailed).joinToString("|")

    override fun onStart(owner: LifecycleOwner) {
        super.onStart(owner)
        if (Obd.state.status == Obd.Status.CONNECTED) Obd.requestDtcs()
    }

    override fun onGetTemplate(): Template {
        val s = Obd.state
        val rows = mutableListOf<Row>()
        if (s.status != Obd.Status.CONNECTED) rows += row(ObdUi.status(s).first)
        else {
            s.mil?.let { rows += row(carContext.getString(R.string.obd_mil), carContext.getString(if (it) R.string.obd_mil_on else R.string.obd_mil_off)) }
            val codes = s.dtcs
            val psa = ObdVehicle.isPsa(carContext, s)
            when {
                codes == null -> rows += row(carContext.getString(when {
                    s.dtcFailed -> R.string.obd_dtc_failed
                    s.dtcReading -> R.string.obd_dtc_reading
                    else -> R.string.obd_diag_no_answer
                }))
                codes.isEmpty() -> rows += row(carContext.getString(R.string.obd_dtc_none))
                else -> {
                    // L'ultima riga dice quanti restano fuori: gli altri si leggono sul telefono.
                    val room = limit - rows.size
                    val fit = if (codes.size <= room) codes else codes.take(room - 1)
                    fit.forEach { rows += row(it, ObdDtcInfo.describe(it, psa, ObdVehicle.effectiveMake(carContext))) }
                    if (fit.size < codes.size) rows += row(carContext.getString(R.string.app_more_on_phone, codes.size - fit.size))
                }
            }
        }
        val strip = ActionStrip.Builder().addAction(Action.Builder().setTitle(carContext.getString(R.string.obd_dtc_reread))
            .setOnClickListener { Obd.requestDtcs() }.build()).build()
        return list(R.string.app_codes_title, rows, strip)
    }
}

/** Gli stili del cruscotto, una pagina alla volta: si apre su quella dello stile in uso. */
class StyleScreen(car: CarContext) : Screen(car) {

    private val limit = runCatching { car.getCarService(ConstraintManager::class.java).getContentLimit(ConstraintManager.CONTENT_LIMIT_TYPE_LIST) }.getOrDefault(6)
    private val pages = ObdDashStyle.all.chunked(limit)
    private var page = pages.indexOfFirst { p -> p.any { it.id == ObdDashStyle.get(car) } }.coerceAtLeast(0)

    override fun onGetTemplate(): Template {
        val now = ObdDashStyle.get(carContext)
        val rows = ItemList.Builder()
        for (st in pages[page]) rows.addItem(Row.Builder().setTitle(if (st.id == now) "✓ ${st.label}" else st.label).addText(st.hint).setOnClickListener {
            ObdDashStyle.set(carContext, st.id)
            screenManager.pop()
        }.build())
        val t = ListTemplate.Builder().setTitle(carContext.getString(R.string.obd_dash_style_title)).setHeaderAction(Action.BACK).setSingleList(rows.build())
        if (pages.size > 1) t.setActionStrip(ActionStrip.Builder().addAction(Action.Builder().setTitle("${page + 1}/${pages.size}  ›").setOnClickListener {
            page = (page + 1) % pages.size
            invalidate()
        }.build()).build())
        return t.build()
    }
}
