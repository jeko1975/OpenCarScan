<p align="center"><img src="branding/logo.svg" width="420" alt="OpenCarScan"></p>

<p align="center"><b>OBD-II dashboard and diagnostics for Android, Android Auto and Windows.</b> Free, no ads, no account. · <a href="README.it.md">Italiano</a></p>

<p align="center"><a href="https://github.com/jeko1975/OpenCarScan/releases/latest"><b>Download for Android and Windows</b></a></p>

<p align="center"><img src="docs/demo/opencarscan-demo.webp" width="800" alt="Demo: dashboard, trouble codes, styles, charts, trips, alerts, Android Auto and phone"><br><a href="https://github.com/jeko1975/OpenCarScan/raw/main/docs/demo/opencarscan-demo.mp4">Download the video</a> (MP4, no sound)</p>

> ⚠️ **Use at your own risk.** The authors are not liable for any damage to the car, to people or to property. Read the [disclaimer](#disclaimer) before connecting the app to a car.

With an ELM327 adapter in the car's OBD socket it shows the engine values and explains why the warning light is on.

- **Trouble codes explained**: stored, pending and permanent, the values saved when the fault happened, emission readiness checks and the control unit's own tests.
- **All the control units**, not just the engine: ABS, airbag, steering, dashboard, body and more, each with its faults, what kind of fault it is, whether it is there now, and its part number.
- **Electric cars**: charge, health, voltage, current, power, temperatures and cell voltages of the traction battery, on about 300 model names of 50 makes, electric and hybrid.
- **26 animated dashboards**, ten of them inspired by famous cars, on the phone, in the car and on the PC.
- **Every standard value** we could find a verified formula for, more than 140, plus the consumption right now.
- **Trips**: record every value with its time, then see distance, times, fuel, cost and 0 to 100 km/h, play the trip back on the dashboard, export it as CSV, or send it to another phone or PC. Android keeps recording with the screen off.
- **Charts** of up to six values, live or from a recording.
- **Alerts**: a sound and a message when a value goes past the limits you choose or a new trouble code appears.
- **Charging prices** in Italy: what each operator asks per kWh, AC and DC, from the lists on their sites, read every day by [OpenBoxAuto](https://github.com/jeko1975/OpenBoxAuto/tree/main/data/chargers).
- **Maintenance** by distance or time, a **read-only terminal**, and the **dashboard mirrored** to be reflected in the windscreen at night.
- **Bluetooth, Bluetooth LE, Wi-Fi and USB adapters**; on Android, USB needs an OTG cable. [Which ones it recognises](#adapters).
- **Fault history**, **battery over time** and a **PDF report** for the mechanic.
- **Built-in simulator**: try everything without a car.
- English, Italian, French, German, Spanish; km or miles, °C or °F.

**Read-only.** The car only ever receives read requests. The one exception is clearing trouble codes, which you ask for, confirm twice, and can only do with the car standing still.

> **First version, tested only with the simulator and a fake adapter.** Not yet with real adapters, USB cables or in a real car: if you try it, [tell us how it went](https://github.com/jeko1975/OpenCarScan/issues) and attach the OBD log the app can share.

## Adapters

You need an ELM327 adapter or a compatible one (STN too). These are recognised by their name or by the channel they use:

| Link | Adapters |
|---|---|
| Classic Bluetooth | ELM327 and clones, OBDLink LX and MX+, vLinker, Vgate iCar, Veepeak, Konnwei, BAFX, Viecar, Kiwi, Panlong, Nexas, Tonwon, Foseal, Kobra |
| Bluetooth LE | Veepeak OBDCheck BLE and BLE+, Vgate iCar Pro, vLinker, OBDLink CX, Viecar, UniCarScan, Carista, FIXD, LELink, FasLink, V-checker, Kiwi 3, iOBD2 mini, TOPDON, DODYMPS, WiCAN, HM-10, Microchip and Nordic modules |
| Wi-Fi | common ELM327 (`192.168.0.10:35000`), OBDLink MX and WiFi, WiCAN (`192.168.80.1:3333`) and WiCAN PRO, any other address by hand |
| USB | cables with an FTDI, CH340, CP210x, PL2303 or CDC chip: OBDLink SX and EX, vLinker FS, ELM327 |

- An adapter with another name can still be chosen: the app looks for the right channel by itself.
- OBDLink CX and WiCAN want to be paired over Bluetooth LE; set a WiCAN to the elm327 protocol first.
- Adapters that only talk to their own app, such as BlueDriver, do not work. Some Carista, FIXD, Carly and TOPDON models may do the same.
- Names and channels come from other open projects and from the [DongleScope](https://github.com/OSUSecLab/DongleScope) study: **we have not tried them one by one**.

## The dashboards

<img src="docs/stili.png" width="800" alt="The 26 dashboard styles">

Stuttgart, Maranello, Turin, Oxford, Munich, Dearborn, Kentucky, Suzuka, Paris and Chivasso recall famous cars, with no maker's logos or artwork.

## Android and Android Auto

<img src="docs/telefono.png" height="400" alt="OpenCarScan on the phone: walnut dashboard with live values, trouble codes, style picker">

<img src="docs/auto.png" width="640" alt="The dashboard on the Android Auto screen, with the Codes, Values and Style buttons">

Android 8 or later. Pick the adapter from the gear icon; in the car open OpenCarScan and the dashboard fills the screen, with *Codes*, *Values*, *Style* and *Record* buttons.

<img src="docs/strumenti.png" height="400" alt="The tools on the phone, and a recorded trip with its charts">

The chart icon opens the tools; tap a value to see its chart. Recordings stay on the device and are the same file on Android and Windows: *Send to another device* in a trip, *Import a trip* on the other side.

Android Auto hides apps that do not come from the Play Store. To see it: Android Auto settings → tap *Version* ten times → ⋮ → *Developer
settings* → *Unknown sources*, then enable it in *Customize launcher*. On some phones this is not enough: `tools/installa.ps1` installs it from the PC declaring the Play Store as its source. In some cars Android Auto hides it even so, because it asks the Play Store whether the app really came from there (seen on a Pixel 7).

With a Wi-Fi adapter the phone joins the adapter's own network: use Android Auto over the cable.

Build with `android/build.ps1` (JDK 21, Android SDK 35, Gradle 8.14), or `gradle assembleDebug` inside `android`.

## Windows

<img src="docs/windows.png" width="800" alt="OpenCarScan on Windows: dashboard with a yellow rev counter, live values and explained trouble codes">

A single file, `OpenCarScan.exe`, nothing to install: Windows 10 or 11 with WebView2, which is already there. USB and classic Bluetooth adapters
show up as COM ports (pair Bluetooth ones in Windows first), Bluetooth LE ones are found by the program, Wi-Fi ones are reached by address. Settings are kept in
`%LOCALAPPDATA%\OpenCarScan`. The program is not signed: SmartScreen may warn the first time.

Build with `windows/build.ps1` (Python 3.14). The window is a page the program serves to itself on `127.0.0.1`, behind a random key.

## What it knows about codes

- The most common standard P0, P2, P3, B, C and U codes are explained; the others at least name the system involved.
- 2,146 maker-specific P1 codes are recognised in 16 lists, chosen by the make of the car. We found no free lists for Fiat, Renault, Geely and pre-PSA Opel.
- On Peugeot, Citroën, DS and recent Opel it also tries to read the engine control unit's codes that are outside standard OBD. Never tried on a car.

## All control units and electric cars

- **Scan all control units** asks each address used by the make of the car; when we have no list for the make it tries all the usual ones. It takes from a few seconds to a few minutes, with the car standing still.
- Some units won't answer: they may be on pins of the socket an ordinary ELM327 can't reach, behind a gateway that blocks them, or want a diagnostic session, which the app never opens.
- Clearing codes still works only through standard OBD: faults of the other units are shown, not cleared.
- **Traction battery**: about 300 model names of 50 makes, electric, plug-in and hybrid, chosen by make and model in the garage; for the other models there is a table for the whole make, and for any car that declares it the standard value (PID 9A). When the name also belongs to a petrol car, the battery is shown only if it answers with at least 100 V. The values come from the open data of the [OBDb](https://github.com/OBDb) project and were compared with the answers recorded there on real cars. Smart, Xpeng, Zeekr, Lynk & Co, Ora, KGM, Maxus, Leapmotor, Fisker and part of the Geely, GM and Audi electrics come only from other projects' reports: nobody has checked them yet. Tesla, NIO and VinFast publish nothing usable. Geely EM-i hybrids and EX5 (from [geely-ex5-obd-mqtt-gateway](https://github.com/aciseau/geely-ex5-obd-mqtt-gateway) and [ex-30-driver-display](https://github.com/ifmeidan/ex-30-driver-display), MIT) are there too; on the hybrids nobody has checked them yet.
- Tried only with the simulator: nobody has checked them on a real car yet.

A code names the part involved, not the cause: have it checked before replacing anything.

**Cars without CAN** (roughly up to 2008): control units are also searched on the K-line (KWP2000) and on Ford's and GM's J1850, one at a time and read-only. Choose the make in the garage first. Volkswagen group, BMW and Mini cars of that age are left out, as they use a protocol of their own. **Tested with the simulator only**, never on a car that old.

## Disclaimer

**By installing or using OpenCarScan, you accept that you do so entirely at your own risk.**

- **No warranty.** OpenCarScan is a free hobby project, provided "as is". Values, trouble codes, descriptions and alerts can be wrong, late, incomplete or missing. The app is not a professional diagnostic tool and has been tried on very few real cars.
- **No liability.** To the fullest extent permitted by law, the authors and contributors are not liable for any damage or cost arising from the use of the app, from being unable to use it, or from trusting what it shows. This includes damage to the car, its control units, battery, alarm or adapter, to the phone or PC, breakdowns, repairs, loss of data or warranty, fines, accidents, and harm to people or property.
- **Your car, your adapter.** The app talks to the car's control units through an adapter we neither make nor check. Some cars react badly even to read requests. If anything unusual happens (warning lights, horn, alarm, odd behaviour), unplug the adapter at once. Don't leave it plugged in with the car parked: it can drain the battery.
- **Clearing trouble codes** erases data a mechanic may need and resets the emission readiness checks. It does not repair the fault. Don't clear codes without knowing the cause.
- **On the road.** Never operate the app while driving, and follow the law of your country. Never rely on it for safety: the car's own instruments and warning lights always come first.
- **Before repairing or replacing anything**, have the car checked by a qualified mechanic.

If you don't accept this, don't use the app. These terms add to sections 15 and 16 of the [GPL-3.0 licence](LICENSE), and do not limit rights or liability that the law does not allow to be excluded.

## Privacy

Full text: [privacy policy](PRIVACY.md).

No statistics and no server of ours. The VIN stays on the device. Only the name of the make goes online, to the public US database
[vPIC](https://vpic.nhtsa.dot.gov/) when you choose the model. The charging price list is downloaded from GitHub when you open its page, and a web search for a code opens in the browser when you ask for one.

## Folders

| Folder | |
|---|---|
| `android/` | The Android app (Kotlin) |
| `windows/` | The Windows app (Python, WebView2) and its tests |
| `tools/stili.py` | The dashboards: drawn here once for every version |
| `tools/codici.py` | The list of maker-specific codes |
| `tools/ev.py` | The table of the electric cars' battery values, from the OBDb data |
| `tools/comuni.py` | Takes texts, values and descriptions from the Android sources for Windows, so they stay the same |
| `branding/` | Logo and icons; `genera.py` draws them all |

The OBD part was born inside [OpenBoxAuto](https://github.com/jeko1975/OpenBoxAuto). Licence: [GPL-3.0](LICENSE); the sources of the codes are in
[NOTICE-dtc.txt](android/app/src/main/resources/dev/opencarscan/obd/NOTICE-dtc.txt). The electric cars' data in `ev.txt` come from [OBDb](https://github.com/OBDb), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), reduced to a table by `tools/ev.py`. The control unit addresses were checked against those collected by [Caruspex](https://github.com/SenseiIssei/Caruspex) (MIT). Other electric car data come from the [WiCAN](https://github.com/meatpiHQ/wican-fw) vehicle profiles (GPL-3.0), and facts published by the authors of LeapBat-SOH and esp32-obd2-phev. USB on Android uses [usb-serial-for-android](https://github.com/mik3y/usb-serial-for-android) (MIT). OpenCarScan is not affiliated with any car or adapter maker: names and trademarks belong to their owners.
