package dev.opencarscan

import android.content.Context
import android.content.SharedPreferences

/** Le preferenze dell'app, in un file solo. */
object AppPrefs {
    const val PREFS = "opencarscan"

    fun prefs(context: Context): SharedPreferences = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
}
