package dev.opencarscan

import androidx.annotation.PluralsRes
import androidx.annotation.StringRes

// Testi tradotti da qualunque punto del codice dell'app.
// La lingua e' quella del sistema Android se e' fra quelle dell'app (it, en, fr, de, es),
// altrimenti l'inglese (values/). NON usarli nel servizio (service/), che gira in un
// altro processo senza ObdApp.

/** Solo per i test sul PC, dove le risorse di Android non ci sono: da' il testo di un id. */
internal var trForTests: ((id: Int, args: Array<out Any>) -> String)? = null

/** Testo tradotto: `tr(R.string.x)` o, con segnaposto `%1$s`, `tr(R.string.x, valore)`. */
fun tr(@StringRes id: Int, vararg args: Any): String =
    trForTests?.invoke(id, args) ?: if (args.isEmpty()) ObdApp.instance.getString(id) else ObdApp.instance.getString(id, *args)

/** Plurale tradotto: `trn(R.plurals.x, n)`; il numero e' anche il primo segnaposto. */
fun trn(@PluralsRes id: Int, count: Int, vararg args: Any): String =
    (if (args.isEmpty()) arrayOf<Any>(count) else args).let { a ->
        trForTests?.invoke(id, a) ?: ObdApp.instance.resources.getQuantityString(id, count, *a)
    }
