package dev.opencarscan.car

import android.content.Intent
import androidx.car.app.CarAppService
import androidx.car.app.Screen
import androidx.car.app.Session
import androidx.car.app.validation.HostValidator

/**
 * OpenCarScan su Android Auto. La categoria e' «navigazione» perche' e' l'unica che lascia disegnare il cruscotto
 * sullo schermo: l'app non naviga, e non dichiara mai una navigazione in corso, quindi non ferma quella delle mappe.
 */
class CarService : CarAppService() {
    // Android Auto e il simulatore da scrivania: l'app non da' all'auto nessun dato riservato.
    override fun createHostValidator(): HostValidator = HostValidator.ALLOW_ALL_HOSTS_VALIDATOR

    override fun onCreateSession(): Session = object : Session() {
        override fun onCreateScreen(intent: Intent): Screen = ClusterScreen(carContext)
    }
}
