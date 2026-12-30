# OpenCarScan – Privacy policy

*In italiano più sotto. Last updated: 30 December 2026.*

This policy covers the **OpenCarScan** app for Android (`dev.opencarscan`), Android Auto and Windows, published by the OpenCarScan project, <https://github.com/jeko1975/OpenCarScan>.

**We do not receive or keep any data about you or your car.** There is no account, no advertising, no analytics and no server of ours.

## What stays on your device

Everything the app reads from the car: values, trouble codes, vehicle identification number (VIN), odometer, recorded trips, fault and battery history. Also the garage (make, model, year, name you give the car, fuel price), the chosen adapter with its address, the settings and a technical log.

Trips contain engine and speed values with their time, never the route: the app does not read your position.

If Android's backup is on, Google may copy the app's data, VIN included, to your Google account, under [Google's privacy policy](https://policies.google.com/privacy). You can turn it off in Android's settings.

## Permissions

- **Nearby devices (Bluetooth):** to find and connect to the OBD adapter. It is not used to work out where you are.
- **Location, only on Android 8 to 11:** those versions require it to search for Bluetooth Low Energy adapters. The app does not read the position.
- **Notifications and background service:** to keep recording a trip with the screen off, with a notification that lets you stop it.
- **Network and Wi-Fi:** for Wi-Fi adapters and for the requests below.

## What goes over the internet

| To whom | When | What is sent |
|---|---|---|
| [vPIC](https://vpic.nhtsa.dot.gov/), public database of the US road safety agency NHTSA | You choose the model of a make whose models are not in the app | The name of the make, over HTTPS |
| [GitHub](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement), where the price list is kept | You open the charging prices page, at most once a day | Only the request for the file, the same for everyone: nothing about you or the car |
| Your search app or browser | You tap a trouble code to look it up | The code with the make and model of the car, never the VIN |

As with any connection, those services see your IP address and handle it under their own policies.

Reports, logs and recordings leave the device only when **you** share them, with whom you choose. The VIN goes into the PDF report only if you ask for it. Addresses and VIN are masked in the log; the adapter's name may remain.

## Keeping and deleting

We have nothing to delete. In the app you can delete histories, recordings and cars. To erase everything, clear the app's data in Android's settings or uninstall it; on Windows delete the OpenCarScan folder in `%LOCALAPPDATA%`.

## Children

The app is not directed at children.

## Changes and contact

Changes are published on this page, with their date and history. For questions, [open an issue](https://github.com/jeko1975/OpenCarScan/issues) (public: leave out personal details and the VIN) or write to the developer's email address shown on the app's Google Play page.

---

# OpenCarScan – Informativa sulla privacy

*Ultimo aggiornamento: 30 dicembre 2026.*

Questa informativa riguarda l'app **OpenCarScan** per Android (`dev.opencarscan`), Android Auto e Windows, pubblicata dal progetto OpenCarScan, <https://github.com/jeko1975/OpenCarScan>.

**Non riceviamo e non conserviamo nessun dato su di te o sulla tua auto.** Non ci sono registrazione, pubblicità, statistiche o server nostri.

## Che cosa resta sul dispositivo

Tutto quello che l'app legge dall'auto: valori, codici di errore, numero di telaio, contachilometri, viaggi registrati, storico dei guasti e della batteria. Poi il garage (marca, modello, anno, nome che dai all'auto, prezzo del carburante), l'adattatore scelto col suo indirizzo, le impostazioni e un registro tecnico.

I viaggi contengono i valori del motore e la velocità con l'ora, mai il percorso: l'app non legge la tua posizione.

Se il backup di Android è attivo, Google può copiare i dati dell'app, telaio compreso, nel tuo account Google, secondo le [norme sulla privacy di Google](https://policies.google.com/privacy). Si spegne nelle impostazioni di Android.

## Permessi

- **Dispositivi nelle vicinanze (Bluetooth):** per trovare l'adattatore OBD e collegarsi. Non serve a capire dove sei.
- **Posizione, solo da Android 8 a 11:** quelle versioni la chiedono per cercare gli adattatori Bluetooth Low Energy. L'app non legge la posizione.
- **Notifiche e servizio in sottofondo:** per continuare a registrare un viaggio a schermo spento, con una notifica per fermarlo.
- **Rete e Wi-Fi:** per gli adattatori Wi-Fi e per le richieste qui sotto.

## Che cosa va su internet

| A chi | Quando | Che cosa parte |
|---|---|---|
| [vPIC](https://vpic.nhtsa.dot.gov/), archivio pubblico dell'agenzia USA per la sicurezza stradale NHTSA | Scegli il modello di una marca i cui modelli non sono nell'app | Il nome della marca, in HTTPS |
| [GitHub](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement), dove sta il listino | Apri la pagina dei prezzi di ricarica, al massimo una volta al giorno | Solo la richiesta del file, uguale per tutti: niente su di te o sull'auto |
| La tua app di ricerca o il browser | Tocchi un codice di errore per cercarlo | Il codice con marca e modello dell'auto, mai il telaio |

Come in ogni collegamento, questi servizi vedono l'indirizzo IP e lo trattano secondo le proprie regole.

Rapporti, registri e registrazioni escono dal dispositivo solo quando li condividi **tu**, con chi vuoi. Il telaio entra nel rapporto PDF solo se lo chiedi. Nel registro indirizzi e telaio sono mascherati; può restare il nome dell'adattatore.

## Conservazione e cancellazione

Non abbiamo niente da cancellare. Nell'app puoi cancellare storici, registrazioni e auto. Per togliere tutto, cancella i dati dell'app dalle impostazioni di Android o disinstallala; su Windows elimina la cartella di OpenCarScan in `%LOCALAPPDATA%`.

## Minori

L'app non è rivolta ai bambini.

## Modifiche e contatti

Le modifiche si pubblicano in questa pagina, con data e cronologia. Per domande [apri una segnalazione](https://github.com/jeko1975/OpenCarScan/issues) (è pubblica: non scrivere dati personali né il telaio) o scrivi all'indirizzo email dello sviluppatore indicato nella pagina dell'app su Google Play.
