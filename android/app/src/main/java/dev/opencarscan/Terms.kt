package dev.opencarscan

import android.app.Activity
import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.widget.Toast

/** La manleva, da accettare una volta sola prima di usare l'app, e l'informativa sulla privacy. */
object Terms {
    private const val KEY = "terms_accepted"
    private const val PRIVACY = "https://github.com/jeko1975/OpenCarScan/blob/main/PRIVACY.md"

    fun accepted(context: Context) = AppPrefs.prefs(context).getBoolean(KEY, false)

    fun ask(a: Activity, onYes: () -> Unit) {
        AlertDialog.Builder(a).setTitle(R.string.terms_title).setMessage(R.string.terms_text).setCancelable(false)
            .setPositiveButton(R.string.terms_yes) { _, _ -> AppPrefs.prefs(a).edit().putBoolean(KEY, true).apply(); onYes() }
            .setNegativeButton(R.string.terms_no) { _, _ -> a.finish() }
            .show()
    }

    fun show(a: Activity) {
        AlertDialog.Builder(a).setTitle(R.string.terms_title).setMessage(R.string.terms_text).setPositiveButton(android.R.string.ok, null).show()
    }

    fun privacy(a: Activity) {
        try { a.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(PRIVACY))) }
        catch (e: ActivityNotFoundException) { Toast.makeText(a, PRIVACY, Toast.LENGTH_LONG).show() }
    }
}
