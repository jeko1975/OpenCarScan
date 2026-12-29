package dev.opencarscan.obd

import android.content.Context
import dev.opencarscan.AppPrefs

/** L'adattatore scelto ([ObdSource]), con il nome per mostrarlo. */
object ObdPrefs {
    const val KEY_SOURCE = "obd_source"
    const val KEY_NAME = "obd_source_name"

    private fun prefs(context: Context) = AppPrefs.prefs(context)

    fun source(context: Context): ObdSource = ObdSource.parse(prefs(context).getString(KEY_SOURCE, null))

    fun sourceName(context: Context): String = prefs(context).getString(KEY_NAME, null).orEmpty()

    fun setSource(context: Context, source: ObdSource, name: String) {
        prefs(context).edit().putString(KEY_SOURCE, source.key).putString(KEY_NAME, name).apply()
        Obd.sourceChanged()
    }
}
