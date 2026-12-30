package dev.opencarscan

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Path
import android.view.MotionEvent
import android.view.View
import dev.opencarscan.PhoneUi.dp
import dev.opencarscan.obd.BatteryDay
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.floor

/** Colori delle serie della batteria: distinguibili anche da chi confonde rosso e verde. */
object ChartColors {
    val SERIES = intArrayOf(0xFF338CED.toInt(), 0xFFE76624.toInt(), 0xFF00A888.toInt(), 0xFFD28E05.toInt())
    const val GRID = 0x1FFFFFFF
    const val CURSOR = 0x99FFFFFF.toInt()
}

/**
 * Tensioni della batteria giorno per giorno, stessa scala in volt per tutte e due le serie. Un tocco
 * sceglie il giorno piu' vicino e lo passa a [onDay]; i giorni senza misura restano vuoti.
 */
@SuppressLint("ViewConstructor")
class BatteryChartView(context: Context, private val onDay: (BatteryDay?) -> Unit) : View(context) {

    private var days: List<BatteryDay> = emptyList()
    private var from = 0L
    private var to = 1L
    private var low = 12.0
    private var high = 15.0
    private var selected: BatteryDay? = null

    private val line = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; strokeWidth = dp(context, 2).toFloat(); strokeJoin = Paint.Join.ROUND }
    private val dot = Paint(Paint.ANTI_ALIAS_FLAG)
    private val grid = Paint().apply { color = ChartColors.GRID; strokeWidth = 1f }
    private val text = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = PhoneUi.MUTED; textSize = 11 * resources.displayMetrics.scaledDensity }
    private val left get() = text.measureText("00,0") + dp(context, 10)
    private val right get() = width - dp(context, 12).toFloat()
    private val bottom get() = height - dp(context, 26).toFloat()
    private val top get() = dp(context, 12).toFloat()

    fun set(list: List<BatteryDay>, from: Long, to: Long) {
        days = list.filter { it.day in from..to }
        this.from = from
        this.to = maxOf(to, from + 1)
        val v = days.flatMap { listOfNotNull(it.rest, it.charge) }
        // Mezzo volt di margine almeno: un'oscillazione di pochi centesimi non deve sembrare un crollo.
        low = floor(((v.minOrNull() ?: 12.0) - 0.2) * 2) / 2
        high = ceil(((v.maxOrNull() ?: 14.5) + 0.2) * 2) / 2
        if (high - low < 1.5) low = high - 1.5
        selected = null
        onDay(null)
        invalidate()
    }

    private fun x(day: Long) = left + dp(context, 4) + (right - left - dp(context, 4)) * (day - from) / (to - from)
    private fun y(v: Double) = (bottom - (bottom - top) * (v - low) / (high - low)).toFloat()

    override fun onDraw(c: Canvas) {
        text.textAlign = Paint.Align.RIGHT
        val step = if (high - low > 3) 1.0 else 0.5
        var g = low
        while (g <= high + 1e-6) {
            c.drawLine(left, y(g), right, y(g), grid)
            c.drawText("%.1f".format(Locale.getDefault(), g), left - dp(context, 6), y(g) + text.textSize / 3, text)
            g += step
        }
        text.textAlign = Paint.Align.LEFT
        c.drawText(label(from), left, height - dp(context, 6).toFloat(), text)
        text.textAlign = Paint.Align.RIGHT
        c.drawText(label(to), right, height - dp(context, 6).toFloat(), text)
        selected?.let { d ->
            line.color = ChartColors.CURSOR
            line.strokeWidth = 1f * resources.displayMetrics.density
            c.drawLine(x(d.day), top, x(d.day), bottom, line)
            line.strokeWidth = dp(context, 2).toFloat()
        }
        series(c, ChartColors.SERIES[1]) { it.charge }
        series(c, ChartColors.SERIES[0]) { it.rest }
    }

    private fun series(c: Canvas, color: Int, value: (BatteryDay) -> Double?) {
        val p = days.mapNotNull { d -> value(d)?.let { d.day to it } }
        line.color = color
        dot.color = color
        val path = Path()
        p.forEachIndexed { i, (day, v) ->
            // Un vuoto di piu' di due settimane non si unisce: in mezzo non si sa.
            if (i == 0 || day - p[i - 1].first > 14) path.moveTo(x(day), y(v)) else path.lineTo(x(day), y(v))
        }
        c.drawPath(path, line)
        val r = dp(context, if (p.size > 60) 2 else 4).toFloat()
        for ((day, v) in p) c.drawCircle(x(day), y(v), if (day == selected?.day) r * 1.6f else r, dot)
    }

    private fun label(day: Long): String = LocalDate.ofEpochDay(day).format(
        DateTimeFormatter.ofPattern(android.text.format.DateFormat.getBestDateTimePattern(Locale.getDefault(), "dMMM"), Locale.getDefault()))

    @SuppressLint("ClickableViewAccessibility")
    override fun onTouchEvent(e: MotionEvent): Boolean {
        if (days.isEmpty()) return false
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN, MotionEvent.ACTION_MOVE -> {
                if (e.actionMasked == MotionEvent.ACTION_MOVE && abs(e.x - downX) > dp(context, 8)) parent.requestDisallowInterceptTouchEvent(true)
                if (e.actionMasked == MotionEvent.ACTION_DOWN) downX = e.x
                selected = days.minByOrNull { abs(x(it.day) - e.x) }
                onDay(selected)
                invalidate()
            }
        }
        return true
    }
    private var downX = 0f
}
