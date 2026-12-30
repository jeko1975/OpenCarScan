"""Porta alla versione Windows cio' che sta gia' nell'app Android: testi nelle cinque lingue, valori e formule, tabelle dei codici.

Uso: python tools/comuni.py              riscrive windows/web/comuni.json
     python tools/comuni.py --controlla  esce con 1 se non e' aggiornato (lo fa la build)
"""
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).parent.parent
APP = ROOT / "android/app/src/main"
OBD = APP / "java/dev/opencarscan/obd"
OUT = ROOT / "windows/web/comuni.json"

# Solo su Windows, o diversi da Android.
EXTRA = {
    "en": {
        "app_hint_choose": "No adapter chosen. Click here to choose one or to try the simulator.",
        "obd_settings_hint": "Plug an ELM327 adapter into the car's OBD port and switch the ignition on. OpenCarScan only reads; it writes just once, when you ask it to clear the codes.",
        "obd_type_value": "USB or classic Bluetooth (they appear as a COM port), Bluetooth LE or Wi-Fi.",
        "obd_pair_sub": "Classic Bluetooth adapters only: pair them in the Windows Bluetooth settings (PIN usually 1234 or 0000), then choose their COM port here.",
        "obd_wifi_limits": "Wi-Fi adapters: the PC must join the adapter's network, which usually has no internet.",
        "obd_wifi_ask": "Join the adapter's Wi-Fi in the Windows settings. The address is in the adapter's manual: almost always the one shown here.",
        "obd_wifi_off": "The PC is not on the adapter's Wi-Fi",
        "obd_status_error_busy": "The port is in use by another program",
        "obd_car_hint": "Make and model give a meaning to the maker's own codes, and are added when you search for a code online. If you don't choose them, those read from the vehicle identification number are used; the number stays on this PC.",
        "obd_dtc_tap": "Click a code to search for it online",
        "obd_log_title": "OBD log", "obd_log_share": "Open the folder", "win_ports": "Ports of this PC", "win_no_ports": "No COM port found",
        "win_other": "Other", "win_close": "Close", "win_save_pdf": "Save the PDF", "win_save_text": "Save the values as text", "win_saved": "Saved in %1$s", "win_full": "Full screen",
        "win_adapter_volts": "%1$s V at the socket", "win_range": "%1$s–%2$s",
    },
    "it": {
        "app_hint_choose": "Nessun adattatore scelto. Fai clic qui per sceglierlo o per provare il simulatore.",
        "obd_settings_hint": "Inserisci un adattatore ELM327 nella presa OBD dell'auto e accendi il quadro. OpenCarScan legge soltanto; scrive in un solo caso, quando chiedi di cancellare i codici.",
        "obd_type_value": "USB o Bluetooth classico (compaiono come porta COM), Bluetooth LE o Wi-Fi.",
        "obd_pair_sub": "Solo per gli adattatori Bluetooth classico: si accoppiano nelle impostazioni Bluetooth di Windows (PIN di solito 1234 o 0000), poi qui si sceglie la loro porta COM.",
        "obd_wifi_limits": "Adattatori Wi-Fi: il PC deve collegarsi alla rete dell'adattatore, di solito senza Internet.",
        "obd_wifi_ask": "Collega il PC al Wi-Fi dell'adattatore dalle impostazioni di Windows. L'indirizzo è nel manuale dell'adattatore: quasi sempre è quello scritto qui.",
        "obd_wifi_off": "Il PC non è sul Wi-Fi dell'adattatore",
        "obd_status_error_busy": "La porta è usata da un altro programma",
        "obd_car_hint": "Marca e modello danno un senso ai codici del costruttore e si aggiungono quando cerchi un codice in rete. Se non li scegli si usano quelli letti dal telaio, che resta su questo PC.",
        "obd_dtc_tap": "Fai clic su un codice per cercarlo in rete",
        "obd_log_title": "Registro OBD", "obd_log_share": "Apri la cartella", "win_ports": "Porte di questo PC", "win_no_ports": "Nessuna porta COM trovata",
        "win_other": "Altro", "win_close": "Chiudi", "win_save_pdf": "Salva il PDF", "win_save_text": "Salva i valori come testo", "win_saved": "Salvato in %1$s", "win_full": "Schermo intero",
        "win_adapter_volts": "%1$s V alla presa", "win_range": "%1$s–%2$s",
    },
    "fr": {
        "app_hint_choose": "Aucun adaptateur choisi. Cliquez ici pour en choisir un ou essayer le simulateur.",
        "obd_settings_hint": "Branchez un adaptateur ELM327 sur la prise OBD de la voiture et mettez le contact. OpenCarScan lit seulement ; il n'écrit que lorsque vous demandez d'effacer les codes.",
        "obd_type_value": "USB ou Bluetooth classique (ils apparaissent comme port COM), Bluetooth LE ou Wi-Fi.",
        "obd_pair_sub": "Adaptateurs Bluetooth classique seulement : associez-les dans les paramètres Bluetooth de Windows (code PIN souvent 1234 ou 0000), puis choisissez ici leur port COM.",
        "obd_wifi_limits": "Adaptateurs Wi-Fi : le PC doit rejoindre le réseau de l'adaptateur, en général sans Internet.",
        "obd_wifi_ask": "Connectez le PC au Wi-Fi de l'adaptateur dans les paramètres de Windows. L'adresse est dans le manuel de l'adaptateur : presque toujours celle affichée ici.",
        "obd_wifi_off": "Le PC n'est pas sur le Wi-Fi de l'adaptateur",
        "obd_status_error_busy": "Le port est utilisé par un autre programme",
        "obd_car_hint": "La marque et le modèle donnent un sens aux codes du constructeur et s'ajoutent à la recherche d'un code en ligne. Sans choix, on utilise ceux lus dans le numéro de série, qui reste sur ce PC.",
        "obd_dtc_tap": "Cliquez sur un code pour le chercher en ligne",
        "obd_log_title": "Journal OBD", "obd_log_share": "Ouvrir le dossier", "win_ports": "Ports de ce PC", "win_no_ports": "Aucun port COM trouvé",
        "win_other": "Autre", "win_close": "Fermer", "win_save_pdf": "Enregistrer le PDF", "win_save_text": "Enregistrer les valeurs en texte", "win_saved": "Enregistré dans %1$s", "win_full": "Plein écran",
        "win_adapter_volts": "%1$s V à la prise", "win_range": "%1$s–%2$s",
    },
    "de": {
        "app_hint_choose": "Kein Adapter gewählt. Hier klicken, um einen zu wählen oder den Simulator auszuprobieren.",
        "obd_settings_hint": "Einen ELM327-Adapter in die OBD-Buchse des Autos stecken und die Zündung einschalten. OpenCarScan liest nur; geschrieben wird nur, wenn du die Codes löschen lässt.",
        "obd_type_value": "USB oder klassisches Bluetooth (erscheinen als COM-Anschluss), Bluetooth LE oder WLAN.",
        "obd_pair_sub": "Nur für Adapter mit klassischem Bluetooth: in den Bluetooth-Einstellungen von Windows koppeln (PIN meist 1234 oder 0000), dann hier den COM-Anschluss wählen.",
        "obd_wifi_limits": "WLAN-Adapter: Der PC muss mit dem Netz des Adapters verbunden sein, meist ohne Internet.",
        "obd_wifi_ask": "Den PC in den Windows-Einstellungen mit dem WLAN des Adapters verbinden. Die Adresse steht in der Anleitung des Adapters: fast immer die hier gezeigte.",
        "obd_wifi_off": "Der PC ist nicht im WLAN des Adapters",
        "obd_status_error_busy": "Der Anschluss wird von einem anderen Programm benutzt",
        "obd_car_hint": "Marke und Modell geben den Herstellercodes einen Sinn und werden bei der Suche im Internet angehängt. Ohne Auswahl gelten die aus der Fahrgestellnummer gelesenen; sie bleibt auf diesem PC.",
        "obd_dtc_tap": "Auf einen Code klicken, um ihn im Internet zu suchen",
        "obd_log_title": "OBD-Protokoll", "obd_log_share": "Ordner öffnen", "win_ports": "Anschlüsse dieses PCs", "win_no_ports": "Kein COM-Anschluss gefunden",
        "win_other": "Andere", "win_close": "Schließen", "win_save_pdf": "PDF speichern", "win_save_text": "Werte als Text speichern", "win_saved": "Gespeichert in %1$s", "win_full": "Vollbild",
        "win_adapter_volts": "%1$s V an der Buchse", "win_range": "%1$s–%2$s",
    },
    "es": {
        "app_hint_choose": "Ningún adaptador elegido. Haz clic aquí para elegirlo o probar el simulador.",
        "obd_settings_hint": "Conecta un adaptador ELM327 a la toma OBD del coche y da el contacto. OpenCarScan solo lee; escribe en un único caso, cuando pides borrar los códigos.",
        "obd_type_value": "USB o Bluetooth clásico (aparecen como puerto COM), Bluetooth LE o Wi-Fi.",
        "obd_pair_sub": "Solo para adaptadores Bluetooth clásico: se emparejan en los ajustes Bluetooth de Windows (PIN normalmente 1234 o 0000) y luego se elige aquí su puerto COM.",
        "obd_wifi_limits": "Adaptadores Wi-Fi: el PC debe conectarse a la red del adaptador, normalmente sin Internet.",
        "obd_wifi_ask": "Conecta el PC al Wi-Fi del adaptador en los ajustes de Windows. La dirección está en el manual del adaptador: casi siempre es la que ves aquí.",
        "obd_wifi_off": "El PC no está en el Wi-Fi del adaptador",
        "obd_status_error_busy": "Otro programa está usando el puerto",
        "obd_car_hint": "La marca y el modelo dan sentido a los códigos del fabricante y se añaden al buscar un código en la red. Si no los eliges se usan los leídos del bastidor, que se queda en este PC.",
        "obd_dtc_tap": "Haz clic en un código para buscarlo en la red",
        "obd_log_title": "Registro OBD", "obd_log_share": "Abrir la carpeta", "win_ports": "Puertos de este PC", "win_no_ports": "No se ha encontrado ningún puerto COM",
        "win_other": "Otro", "win_close": "Cerrar", "win_save_pdf": "Guardar el PDF", "win_save_text": "Guardar los valores como texto", "win_saved": "Guardado en %1$s", "win_full": "Pantalla completa",
        "win_adapter_volts": "%1$s V en la toma", "win_range": "%1$s–%2$s",
    },
}
# Testi che parlano del telefono o di Android Auto: qui non servono.
UNUSED = ("terms_", "app_more_on_phone", "obd_hint_", "obd_ble_location_off", "obd_ble_scan_permission", "obd_status_no_permission", "obd_log_message", "obd_log_sub", "rp_preview", "rp_no_app", "rp_share", "rp_print")
PHONE = re.compile(r"\b(?:(this) phone|(the) phone|(questo) telefono|(il) telefono|(ce) téléphone|(le) téléphone|(diesem) Telefon|das Telefon|(este) teléfono|(el) teléfono)\b")


def kotlin(name):
    return (OBD / f"{name}.kt").read_text(encoding="utf-8")


def between(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


def texts(folder):
    clean = lambda s: re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), s).replace("\\'", "'").replace('\\"', '"').replace("\\n", "\n")
    out = {}
    for f in sorted((APP / f"res/{folder}").glob("strings*.xml")):
        for e in ET.parse(f).getroot():
            if e.tag == "string":
                out[e.get("name")] = clean(e.text or "")
            elif e.tag == "plurals":
                out |= {f"{e.get('name')}_{i.get('quantity')}": clean(i.text or "") for i in e if i.get("quantity") != "many"}
    return {k: v for k, v in out.items() if not k.startswith(UNUSED)}


def formula(code, size):
    """Le formule di Kotlin sono tutte «numero di [size] byte × scala + base»: si ricavano provandole."""
    big = lambda b: int.from_bytes(bytes(b), "big")
    signed = "signed(" in code.replace("unsigned(", "")
    f = lambda it: eval(code.replace("Psa.unsigned(", "big(").replace("Psa.signed(", "big(").replace(".toDouble()", "").replace("trim", ""),
                        {"it": it, "big": big})
    zero, one = [0] * size, [0] * (size - 1) + [1]
    offset = f(zero)
    scale = f([0] * (size - 1) + [128]) - offset
    assert abs(f(one) - offset - scale / 128) < 1e-9, code
    return {"signed": signed, "scale": scale / 128, "offset": offset}


def pids():
    src = between(kotlin("ObdPid"), "    SPEED(0x0D", "val label")
    unit = lambda u: "" if u == "DEGREES" else u.removeprefix("R.string.")
    out = []
    row = r"^    (\w+)\((0x\w+), R\.string\.(\w+), ([\w.]+), (\d), (\d), \{ (.*?) \}(?:, (0x\w+), ([-\d_.]+)\.\.([\d_.]+))?" \
          r"(?:, at = (\d+))?(?:, bit = (\d+))?(?:, args = listOf\((.*?)\))?\)[,;]"
    for m in re.finditer(row, src, re.M):
        name, pid, label, u, size, decimals, code, did, low, high, at, bit, args = m.groups()
        out.append({"id": name, "pid": int(pid, 16), "label": label, "unit": unit(u), "bytes": int(size), "decimals": int(decimals)} |
                   formula(code, int(size)) | {"did": int(did or "0", 16)} | ({"at": int(at)} if at else {}) | ({"bit": int(bit)} if bit else {}) | ({"args": quoted(args)} if args else {}) |
                   ({"range": [float(low.replace("_", "")), float(high.replace("_", ""))]} if did else {}))
    assert len(out) == len(re.findall(r"^    \w+\(0x", src, re.M)) > 150, len(out)
    return out


def quoted(text):
    return re.findall(r'"([^"]*)"', text)


def build():
    table, info, psa, vehicle, diag = kotlin("DtcTable"), kotlin("ObdDtcInfo"), kotlin("PsaDtc"), kotlin("ObdVehicle"), kotlin("ObdDiag")
    string = lambda t: dict(re.findall(r'"?\'?(\w+)\'?"? to R\.string\.(\w+)', t))
    parts = string(between(table, "val PARTS", "val FAULTS"))
    faults = string(between(table, "val FAULTS", "\n}"))
    specific = string(between(info, "val SPECIFIC", "\n}"))
    joined = re.sub(r'" \+\s*"', "", between(psa, "val GROUPS", "/** Codice"))
    groups = {c: t for t, codes in re.findall(r'R\.string\.(\w+) to "([^"]+)"', joined) for c in codes.split()}
    models = {k: quoted(v) for k, v in re.findall(r'"([^"]+)" to listOf\(([^)]*)\)', between(vehicle, "val KNOWN_MODELS", "/**\n     * Modelli gia'"))}
    makes = sorted(quoted(between(vehicle, "val MAKES", ").sortedBy")), key=str.lower)
    wmi = dict(re.findall(r'"(\w{3})" to "([^"]+)"', between(vehicle, "val WMI", "/** Paese")))
    uas = {int(i, 16): [float(s), "°C" if u.startswith("Temp") else u.strip('"'), float(o or 0)] for i, s, u, o in
           re.findall(r'(0x\w\w) to Uas\(([\d.]+), ("[^"]*"|TempUnit\.CELSIUS\.symbol)(?:, (-?[\d.]+))?\)', between(diag, "val TABLE", "fun of("))}
    styles = [{"id": i, "label": a, "hint": b} for i, a, b in re.findall(r'Style\("(\w+)", R\.string\.(\w+), R\.string\.(\w+)\)', kotlin("ObdDashStyle"))]
    names = quoted(between(kotlin("ObdTransport"), "fun looksLikeObd", ".any"))
    dtc = [l for l in (APP / "resources/dev/opencarscan/obd/dtc.txt").read_text(encoding="utf-8").splitlines() if l and l[0] != "#"]
    lines = lambda f: [l for l in (APP / f"resources/dev/opencarscan/obd/{f}").read_text(encoding="utf-8").splitlines() if l and l[0] != "#"]
    ev, units = lines("ev.txt"), lines("moduli.txt")
    kinds = {s.partition(":")[2] for l in units if l.startswith(("make", "old")) for s in l.split("|")[2].split(" ")} - {""}
    places = re.findall(r'"([\d.]+:\d+)" to "([^"]+)"', between(kotlin("ObdWifi"), "val PLACES", "/** Da proporre"))
    names2 = {f"ecu_{k}" for k in kinds} | {"fault_" + l.split("|")[2] for l in units if l.startswith("fault")}
    assert len(parts) > 140 and len(faults) == 25 and len(specific) > 60 and len(groups) > 180 and len(models) > 20 and len(makes) > 120
    assert len(wmi) > 90 and len(uas) == diag.count(" to Uas(") and len(styles) == 26 and "ELM" in names
    langs = {"en": texts("values")} | {l: texts(f"values-{l}") for l in ("it", "fr", "de", "es")}
    for l, t in langs.items():
        # Un testo che non cambia da lingua a lingua sta solo in values.
        t |= {k: v for k, v in langs["en"].items() if k not in t} | EXTRA[l]
        t |= {k: PHONE.sub(lambda m: (next(filter(None, m.groups()), "der")) + " PC", t[k]) for k in ("fh_how_text", "bat_how_text")}
        assert t.keys() == langs["en"].keys() | EXTRA["en"].keys() and EXTRA[l].keys() == EXTRA["en"].keys(), l
        missing = names2 - t.keys()
        assert not missing, (l, missing)
        missing = {*parts.values(), *faults.values(), *specific.values(), *groups.values()} - t.keys()
        assert not missing, (l, missing)
    return json.dumps({
        "version": re.search(r'versionName = "([^"]+)"', (ROOT / "android/app/build.gradle.kts").read_text(encoding="utf-8"))[1],
        "texts": langs, "pids": pids(), "uas": uas, "styles": styles, "names": names, "places": places,
        "ev": ev, "extra": lines("valori.txt"), "units": units, "faultTypes": {int(t, 16): l.split("|")[2] for l in units if l.startswith("fault") for t in l.split("|")[1].split(" ")},
        "makes": makes, "models": models, "wmi": wmi,
        "dtc": {"parts": parts, "faults": faults, "specific": specific, "psa": groups, "table": dtc},
    }, ensure_ascii=False, indent=1) + "\n"


if __name__ == "__main__":
    new = build()
    if "--controlla" in sys.argv:
        sys.exit(0 if OUT.exists() and OUT.read_text(encoding="utf-8") == new else "windows/web/comuni.json non e' aggiornato: python tools/comuni.py")
    OUT.write_text(new, encoding="utf-8", newline="\n")
