<p align="center"><img src="branding/logo.svg" width="420" alt="OpenCarScan"></p>

<p align="center"><b>Cruscotto e diagnosi OBD-II per Android, Android Auto e Windows.</b> Gratis, senza pubblicità né account. · <a href="README.md">English</a></p>

<p align="center"><a href="https://github.com/jeko1975/OpenCarScan/releases/latest"><b>Scarica per Android e Windows</b></a></p>

<p align="center"><img src="docs/demo/opencarscan-demo.webp" width="800" alt="Dimostrazione: cruscotto, codici di errore, stili, grafici, viaggi, avvisi, Android Auto e telefono"><br><a href="https://github.com/jeko1975/OpenCarScan/raw/main/docs/demo/opencarscan-demo.mp4">Scarica il video</a> (MP4, senza audio, testi in inglese)</p>

> ⚠️ **Si usa a proprio rischio.** Gli autori non rispondono di eventuali danni all'auto, a persone o a cose. Leggi l'[esclusione di responsabilità](#esclusione-di-responsabilità) prima di collegare l'app a un'auto.

Con un adattatore ELM327 nella presa OBD dell'auto mostra i valori del motore e spiega perché è accesa la spia.

- **Codici di errore spiegati** in italiano: memorizzati, in attesa e permanenti, i valori salvati al momento del guasto, i controlli sulle emissioni e i test interni della centralina.
- **Tutte le centraline**, non solo il motore: ABS, airbag, sterzo, quadro, carrozzeria e altre, ognuna coi suoi guasti, che tipo di guasto è, se c'è adesso e il codice del ricambio.
- **Auto elettriche**: carica, salute, tensione, corrente, potenza, temperature e celle della batteria di trazione, su circa 300 nomi di modello di 50 marche, elettriche e ibride.
- **26 cruscotti animati**, dieci ispirati ad auto famose, sul telefono, in auto e sul PC.
- **Tutti i valori standard** di cui abbiamo trovato una formula verificata, più di 140, e il consumo del momento.
- **Viaggi**: registra ogni valore col suo orario, poi mostra strada, tempi, carburante, costo e 0-100 km/h, rivede il viaggio sul cruscotto, lo esporta in CSV o lo passa a un altro telefono o PC. Su Android registra anche a schermo spento.
- **Grafici** fino a sei valori, dal vivo o da una registrazione.
- **Avvisi**: un suono e un messaggio quando un valore supera i limiti che scegli o compare un codice nuovo.
- **Prezzi di ricarica** in Italia: quanto chiede ogni gestore al kWh, in AC e in DC, dai listini dei loro siti, letti ogni giorno da [OpenBoxAuto](https://github.com/jeko1975/OpenBoxAuto/tree/main/data/chargers).
- **Manutenzione** a chilometri o a tempo, **terminale di sola lettura** e **cruscotto allo specchio** da riflettere di notte nel parabrezza.
- **Adattatori** Bluetooth, Bluetooth LE, Wi-Fi e USB; su Android l'USB vuole un cavo OTG. [Quali riconosce](#adattatori).
- **Storico dei guasti**, **batteria nel tempo** e **rapporto in PDF** per il meccanico.
- **Simulatore** incluso: si prova tutto senza auto.
- Italiano, inglese, francese, tedesco, spagnolo; km o miglia, °C o °F.

**Sola lettura.** Alla centralina arrivano solo richieste di lettura. L'unica eccezione è la cancellazione dei codici di errore, che chiedi tu, con due conferme e ad auto ferma.

> **Prima versione, provata solo col simulatore e con un adattatore finto.** Con adattatori veri, cavi USB e in un'auto vera non ancora: se la provi, [racconta com'è andata](https://github.com/jeko1975/OpenCarScan/issues), allegando il registro OBD che l'app può condividere.

## Adattatori

Serve un adattatore ELM327 o compatibile (anche STN). Questi li riconosce dal nome o dal canale che usano:

| Collegamento | Adattatori |
|---|---|
| Bluetooth classico | ELM327 e copie, OBDLink LX e MX+, vLinker, Vgate iCar, Veepeak, Konnwei, BAFX, Viecar, Kiwi, Panlong, Nexas, Tonwon, Foseal, Kobra |
| Bluetooth LE | Veepeak OBDCheck BLE e BLE+, Vgate iCar Pro, vLinker, OBDLink CX, Viecar, UniCarScan, Carista, FIXD, LELink, FasLink, V-checker, Kiwi 3, iOBD2 mini, TOPDON, DODYMPS, WiCAN, moduli HM-10, Microchip e Nordic |
| Wi-Fi | gli ELM327 comuni (`192.168.0.10:35000`), OBDLink MX e WiFi, WiCAN (`192.168.80.1:3333`) e WiCAN PRO, altri indirizzi a mano |
| USB | cavi con chip FTDI, CH340, CP210x, PL2303 o CDC: OBDLink SX ed EX, vLinker FS, ELM327 |

- Un nome che non è qui si può scegliere lo stesso: l'app cerca da sola il canale giusto.
- OBDLink CX e WiCAN in Bluetooth LE vogliono l'accoppiamento; il WiCAN va messo prima sul protocollo elm327.
- Gli adattatori che parlano solo con la loro app, come BlueDriver, non funzionano. Certi modelli di Carista, FIXD, Carly e TOPDON potrebbero fare lo stesso.
- I nomi e i canali vengono da altri progetti aperti e dallo studio [DongleScope](https://github.com/OSUSecLab/DongleScope): **non li abbiamo provati uno per uno**.

## I cruscotti

<img src="docs/stili.png" width="800" alt="I 26 stili del cruscotto">

Stoccarda, Maranello, Torino, Oxford, Monaco, Dearborn, Kentucky, Suzuka, Parigi e Chivasso ricordano auto famose, senza marchi né disegni dei costruttori.

## Android e Android Auto

<img src="docs/telefono.png" height="400" alt="OpenCarScan sul telefono: cruscotto in radica con i valori, codici di errore, scelta dello stile">

<img src="docs/auto.png" width="640" alt="Il cruscotto sullo schermo di Android Auto, coi tasti Codici, Valori e Stile">

Da Android 8. Si sceglie l'adattatore dall'ingranaggio; sull'auto si apre OpenCarScan e il cruscotto occupa lo schermo, coi tasti *Codici*, *Valori*, *Stile* e *Registra*.

<img src="docs/strumenti.png" height="400" alt="Gli strumenti sul telefono e un viaggio registrato coi suoi grafici">

L'icona del grafico apre gli strumenti; toccando un valore si vede il suo grafico. Le registrazioni restano sul dispositivo e sono lo stesso file su Android e Windows: *Passa a un altro dispositivo* dentro il viaggio, *Importa un viaggio* dall'altra parte.

Android Auto nasconde le app che non vengono dal Play Store. Per vederla: impostazioni di Android Auto → dieci tocchi su *Versione* → ⋮ →
*Impostazioni sviluppatore* → *Origini sconosciute*, poi accenderla in *Personalizza Avvio app*. Su certi telefoni non basta: `tools/installa.ps1` la installa dal PC dichiarando il Play Store come provenienza. In certe auto Android Auto la nasconde lo stesso, perché chiede al Play Store se l'app arriva davvero da lì (visto su un Pixel 7).

Con un adattatore Wi-Fi il telefono sta sulla rete dell'adattatore: usa Android Auto col cavo.

Si compila con `android/build.ps1` (JDK 21, Android SDK 35, Gradle 8.14), oppure con `gradle assembleDebug` dentro `android`.

## Windows

<img src="docs/windows-it.png" width="800" alt="OpenCarScan su Windows: cruscotto col contagiri giallo, valori dell'auto e codici di errore spiegati">

Un file solo, `OpenCarScan.exe`, niente da installare: Windows 10 o 11 con WebView2, che c'è già. Gli adattatori USB e Bluetooth classico si
vedono come porte COM (quelli Bluetooth vanno prima associati in Windows), quelli Bluetooth LE si cercano dal programma, quelli Wi-Fi si raggiungono per indirizzo. Le impostazioni stanno in
`%LOCALAPPDATA%\OpenCarScan`. Il programma non è firmato: al primo avvio SmartScreen può avvisare.

Si compila con `windows/build.ps1` (Python 3.14). La finestra è una pagina che il programma serve a se stesso su `127.0.0.1`, dietro una chiave casuale.

## Cosa sa dei codici

- I codici standard P0, P2, P3, B, C e U più comuni sono spiegati; gli altri dicono almeno il sistema interessato.
- 2.146 codici P1 dei costruttori sono riconosciuti in 16 elenchi, scelti con la marca dell'auto. Per Fiat, Renault, Geely e le Opel prima di PSA non abbiamo trovato elenchi liberi.
- Su Peugeot, Citroën, DS e Opel recenti prova a leggere anche i codici della centralina motore fuori dallo standard OBD. Mai provato su un'auto.

## Tutte le centraline e auto elettriche

- **Cerca in tutte le centraline** interroga gli indirizzi usati dalla marca dell'auto; se per la marca non abbiamo un elenco prova tutti quelli soliti. Dura da pochi secondi a qualche minuto, ad auto ferma.
- Alcune centraline non rispondono: stanno su pin della presa che un normale ELM327 non raggiunge, dietro un gateway che le blocca, o vogliono una sessione di diagnosi, che l'app non apre mai.
- La cancellazione resta quella dello standard OBD: i guasti delle altre centraline si vedono, non si cancellano.
- **Batteria di trazione**: circa 300 nomi di modello di 50 marche, elettriche, plug-in e ibride, scelte con marca e modello nel garage; per gli altri modelli c'è una tabella della marca intera e, per qualsiasi auto che lo dichiara, il valore standard (PID 9A). Se il nome è anche di un'auto a benzina, la batteria compare solo quando risponde con almeno 100 V. I valori vengono dai dati aperti del progetto [OBDb](https://github.com/OBDb) e sono stati confrontati con le risposte registrate lì su auto vere. Smart, Xpeng, Zeekr, Lynk & Co, Ora, KGM, Maxus, Leapmotor, Fisker e parte delle elettriche Geely, GM e Audi vengono solo da quanto riportano altri progetti: non le ha ancora verificate nessuno. Per Tesla, NIO e VinFast non c'è niente di utilizzabile. Ci sono anche le ibride Geely EM-i e la EX5 (da [geely-ex5-obd-mqtt-gateway](https://github.com/aciseau/geely-ex5-obd-mqtt-gateway) e [ex-30-driver-display](https://github.com/ifmeidan/ex-30-driver-display), MIT); sulle ibride non li ha ancora verificati nessuno.
- Provate solo col simulatore: su un'auto vera non le ha ancora controllate nessuno.

Un codice dice la parte interessata, non la causa: prima di cambiare un pezzo, falla controllare.

**Auto senza CAN** (circa fino al 2008): le centraline si cercano anche sulla linea K (KWP2000) e sul J1850 di Ford e GM, una per volta e solo in lettura. Serve la marca nel garage. Restano fuori quelle di quegli anni del gruppo Volkswagen, BMW e Mini, che usano un protocollo loro. **Provato solo col simulatore**, mai su un'auto di quell'età.

## Esclusione di responsabilità

**Chi installa o usa OpenCarScan lo fa interamente a proprio rischio, e lo accetta.**

- **Nessuna garanzia.** OpenCarScan è un progetto amatoriale e gratuito, fornito «così com'è». Valori, codici di errore, descrizioni e avvisi possono essere sbagliati, in ritardo, incompleti o mancare. L'app non è uno strumento di diagnosi professionale ed è stata provata su pochissime auto vere.
- **Nessuna responsabilità.** Nei limiti massimi consentiti dalla legge, gli autori e chi collabora al progetto non rispondono di alcun danno o costo che derivi dall'uso dell'app, dal non poterla usare o dall'essersi fidati di quello che mostra. Sono compresi i danni all'auto, alle sue centraline, alla batteria, all'antifurto, all'adattatore, al telefono o al PC, e poi guasti, riparazioni, perdita di dati o della garanzia, multe, incidenti e danni a persone o cose.
- **La tua auto, il tuo adattatore.** L'app parla con le centraline attraverso un adattatore che non produciamo e non controlliamo. Certe auto reagiscono male anche alle sole letture. Se succede qualcosa di strano (spie, clacson, antifurto, comportamenti insoliti) stacca subito l'adattatore. Non lasciarlo collegato ad auto parcheggiata: può scaricare la batteria.
- **Cancellare i codici di errore** elimina dati che al meccanico possono servire e azzera i controlli sulle emissioni. Non ripara il guasto. Non cancellarli senza conoscerne la causa.
- **In strada.** Non usare mai l'app mentre guidi e rispetta le leggi del tuo paese. Non affidarle mai la sicurezza: gli strumenti e le spie dell'auto vengono sempre prima.
- **Prima di riparare o sostituire qualcosa** fai controllare l'auto da un meccanico qualificato.

Se non accetti, non usare l'app. Queste condizioni si aggiungono alle sezioni 15 e 16 della [licenza GPL-3.0](LICENSE) e non limitano i diritti e le responsabilità che la legge non permette di escludere.

## Riservatezza

Testo completo: [informativa sulla privacy](PRIVACY.md).

Nessuna statistica e nessun nostro server. Il telaio (VIN) resta sul dispositivo. In rete va solo il nome della marca, al database pubblico americano
[vPIC](https://vpic.nhtsa.dot.gov/) quando scegli il modello. Il listino della ricarica si scarica da GitHub quando apri la sua pagina, e la ricerca di un codice si apre nel browser quando la chiedi tu.

## Cartelle

| Cartella | |
|---|---|
| `android/` | L'app Android (Kotlin) |
| `windows/` | L'app Windows (Python, WebView2) e le sue prove |
| `tools/stili.py` | I cruscotti: si disegnano qui, una volta per tutte le versioni |
| `tools/codici.py` | L'elenco dei codici dei costruttori |
| `tools/ev.py` | La tabella dei valori della batteria delle elettriche, dai dati OBDb |
| `tools/comuni.py` | Prende testi, valori e descrizioni dai sorgenti Android per Windows, così restano uguali |
| `branding/` | Logo e icone; li disegna tutti `genera.py` |

La parte OBD è nata dentro [OpenBoxAuto](https://github.com/jeko1975/OpenBoxAuto). Licenza: [GPL-3.0](LICENSE); le fonti dei codici sono in
[NOTICE-dtc.txt](android/app/src/main/resources/dev/opencarscan/obd/NOTICE-dtc.txt). I dati delle auto elettriche in `ev.txt` vengono da [OBDb](https://github.com/OBDb), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.it), ridotti a tabella da `tools/ev.py`. Gli indirizzi delle centraline sono stati confrontati con quelli raccolti da [Caruspex](https://github.com/SenseiIssei/Caruspex) (MIT). Altri dati di elettriche vengono dai profili di [WiCAN](https://github.com/meatpiHQ/wican-fw) (GPL-3.0) e dai fatti pubblicati dagli autori di LeapBat-SOH ed esp32-obd2-phev. L'USB su Android usa [usb-serial-for-android](https://github.com/mik3y/usb-serial-for-android) (MIT). OpenCarScan non è legato a nessun costruttore di auto o di adattatori: nomi e marchi sono dei rispettivi proprietari.
