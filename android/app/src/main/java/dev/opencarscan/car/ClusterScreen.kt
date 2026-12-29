package dev.opencarscan.car

import android.app.Presentation
import android.graphics.Color
import android.graphics.Rect
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.view.ViewGroup
import android.widget.FrameLayout
import androidx.car.app.AppManager
import androidx.car.app.CarContext
import androidx.car.app.CarToast
import androidx.car.app.Screen
import androidx.car.app.SurfaceCallback
import androidx.car.app.SurfaceContainer
import androidx.car.app.model.Action
import androidx.car.app.model.ActionStrip
import androidx.car.app.model.Template
import androidx.car.app.navigation.model.NavigationTemplate
import androidx.lifecycle.DefaultLifecycleObserver
import androidx.lifecycle.LifecycleOwner
import dev.opencarscan.Diag
import dev.opencarscan.R
import dev.opencarscan.obd.Obd
import dev.opencarscan.obd.ObdAlerts
import dev.opencarscan.obd.ObdDashStyle
import dev.opencarscan.obd.ObdUi
import dev.opencarscan.obd.Recorder
import dev.opencarscan.ui.ObdClusterView

/**
 * Il cruscotto sullo schermo dell'auto: la stessa [ObdClusterView] del telefono, disegnata in un display virtuale
 * sulla superficie che da' Android Auto, dentro la parte che i pulsanti e le barre lasciano libera.
 */
class ClusterScreen(car: CarContext) : Screen(car), SurfaceCallback, DefaultLifecycleObserver {

    private var display: VirtualDisplay? = null
    private var window: Presentation? = null
    private var cluster: ObdClusterView? = null
    private var visible: Rect? = null
    private val update: () -> Unit = { refresh() }
    private val alert: (String) -> Unit = { CarToast.makeText(carContext, it, CarToast.LENGTH_LONG).show() }

    init {
        lifecycle.addObserver(this)
        car.getCarService(AppManager::class.java).setSurfaceCallback(this)
    }

    override fun onStart(owner: LifecycleOwner) {
        cluster?.style = ObdDashStyle.get(carContext)
        Obd.addListener(update)
        ObdAlerts.listeners += alert
        Obd.acquire(TAG, all = true, fast = true, watch = Obd.Watch(emptyList(), faults = true))
        refresh()
    }

    override fun onStop(owner: LifecycleOwner) {
        Obd.removeListener(update)
        ObdAlerts.listeners -= alert
        Obd.release(TAG)
    }

    override fun onDestroy(owner: LifecycleOwner) = close()

    override fun onGetTemplate(): Template = NavigationTemplate.Builder()
        .setActionStrip(ActionStrip.Builder()
            .addAction(action(R.string.app_codes) { screenManager.push(CodesScreen(carContext)) })
            .addAction(action(R.string.obd_details_values) { screenManager.push(ValuesScreen(carContext)) })
            .addAction(action(R.string.app_style) { screenManager.push(StyleScreen(carContext)) })
            .addAction(action(if (Recorder.on) R.string.rec_stop_short else R.string.rec_start_short) { if (Recorder.on) Recorder.stop(hand = true) else Recorder.start(); invalidate() })
            .build())
        .build()

    private fun action(title: Int, onClick: () -> Unit) =
        Action.Builder().setTitle(carContext.getString(title)).setOnClickListener(onClick).build()

    private var recording = false

    private fun refresh() {
        val s = Obd.state
        if (recording != Recorder.on) { recording = Recorder.on; invalidate() }
        cluster?.update(s, when (s.status) {
            Obd.Status.CONNECTED -> null
            Obd.Status.NOT_SET -> carContext.getString(R.string.obd_hint_choose_phone)
            Obd.Status.NO_PERMISSION -> carContext.getString(R.string.obd_hint_permission)
            else -> ObdUi.status(s).first
        })
    }

    // ---- superficie ----

    override fun onSurfaceAvailable(container: SurfaceContainer) {
        close()
        val surface = container.surface ?: return
        if (container.width <= 0 || container.height <= 0) return
        runCatching {
            val d = carContext.getSystemService(DisplayManager::class.java).createVirtualDisplay("OpenCarScan",
                container.width, container.height, container.dpi.coerceAtLeast(120), surface,
                DisplayManager.VIRTUAL_DISPLAY_FLAG_OWN_CONTENT_ONLY)
            display = d
            val view = ObdClusterView(carContext).apply { style = ObdDashStyle.get(carContext) }
            window = Presentation(carContext, d.display).apply {
                setContentView(FrameLayout(context).apply { setBackgroundColor(Color.BLACK); addView(view) })
                show()
            }
            cluster = view
            place()
            view.selfTest()
            refresh()
        }.onFailure { Diag.error("cruscotto su Android Auto", it); close() }
    }

    override fun onVisibleAreaChanged(visibleArea: Rect) {
        visible = Rect(visibleArea)
        place()
    }

    override fun onStableAreaChanged(stableArea: Rect) {
        // La parte sempre libera: con quella il cruscotto non cambia misura quando i pulsanti si nascondono.
        if (!stableArea.isEmpty) onVisibleAreaChanged(stableArea)
    }

    private fun place() {
        val view = cluster ?: return
        val r = visible?.takeIf { it.width() > 200 && it.height() > 120 }
        view.layoutParams = if (r == null) FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
            else FrameLayout.LayoutParams(r.width(), r.height()).apply { leftMargin = r.left; topMargin = r.top }
    }

    override fun onSurfaceDestroyed(container: SurfaceContainer) = close()

    private fun close() {
        runCatching { window?.dismiss() }
        runCatching { display?.release() }
        window = null
        display = null
        cluster = null
    }

    private companion object { const val TAG = "android-auto" }
}
