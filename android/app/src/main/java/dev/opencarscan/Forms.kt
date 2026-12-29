package dev.opencarscan

import android.app.Activity
import android.app.AlertDialog
import android.app.DatePickerDialog
import android.text.InputType
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import java.math.BigDecimal
import java.math.RoundingMode
import java.time.LocalDate

/** Finestra con qualche casella da riempire. */
object Forms {
    const val TEXT = 0
    const val NUMBER = 1
    const val DATE = 2

    class Field(val label: String, val value: String = "", val kind: Int = TEXT)

    /** [done] riceve i testi scritti, o null se si e' scelto di cancellare ([delete]). */
    fun ask(a: Activity, title: String, fields: List<Field>, delete: Boolean = false, done: (List<String>?) -> Unit) {
        val p = PhoneUi.dp(a, 20)
        val box = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL; setPadding(p, p / 2, p, 0) }
        val inputs = fields.map { f ->
            if (fields.size > 1) box.addView(TextView(a).apply { text = f.label; textSize = 13f; setTextColor(PhoneUi.MUTED) })
            EditText(a).apply {
                setText(f.value)
                setSingleLine()
                contentDescription = f.label
                when (f.kind) {
                    NUMBER -> inputType = InputType.TYPE_CLASS_PHONE // cifre, virgola, punto e meno: la tastiera dei numeri spesso non ha la virgola
                    DATE -> {
                        isFocusable = false
                        setOnClickListener {
                            val d = runCatching { LocalDate.parse(text) }.getOrDefault(LocalDate.now())
                            DatePickerDialog(a, { _, y, m, g -> setText(LocalDate.of(y, m + 1, g).toString()) }, d.year, d.monthValue - 1, d.dayOfMonth).show()
                        }
                    }
                    else -> inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
                }
                box.addView(this, LinearLayout.LayoutParams(-1, -2))
            }
        }
        AlertDialog.Builder(a).setTitle(title).setView(ScrollView(a).apply { addView(box) })
            .setPositiveButton(R.string.obd_save) { _, _ -> done(inputs.map { it.text.toString().trim() }) }
            .setNegativeButton(R.string.obd_cancel, null)
            .apply { if (delete) setNeutralButton(R.string.hist_delete) { _, _ -> done(null) } }
            .show()
    }

    /** Un numero scritto con la virgola o col punto; null se non c'e'. */
    fun number(s: String): Double? = s.trim().replace(',', '.').toDoubleOrNull()

    /** Da mettere in una casella: senza zeri inutili, "" per lo zero. */
    fun plain(v: Double): String = if (v == 0.0) "" else BigDecimal(v).setScale(3, RoundingMode.HALF_UP).stripTrailingZeros().toPlainString()
}
