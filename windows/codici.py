"""Significato dei codici di errore e del numero di telaio: le stesse regole di ObdDtcInfo.kt, DtcTable.kt, PsaDtc.kt e Vin."""
import re
import time

from elm import COMMON

DTC = COMMON["dtc"]
OPEL = {"crossland": 0, "grandland": 0, "zafira life": 0, "combo": 2019, "corsa": 2020, "vivaro": 2020, "mokka": 2021, "astra": 2022, "frontera": 2024}


def _tables():
    standard, psa, makers, into = {}, {}, {}, None
    for line in DTC["table"]:
        if line[0] == "[":
            section = line[1:-1]
            if section.startswith("marca "):
                into = {}
                makers |= dict.fromkeys(section[6:].split(","), into)
            else:
                into = psa if section == "psa" else standard
            continue
        part, _, codes = line.partition("|")
        into |= {c[:5]: (part, c[5:]) for c in codes.split(" ")}
    return standard, {c: p.split(" ") for c, (p, _) in psa.items()}, makers


STANDARD, PSA, MAKERS = _tables()


def fill(text, *args):
    """"%1$s", "%d", "%s" coi valori."""
    n = iter(args)
    return re.sub(r"%(?:(\d)\$)?[sd]", lambda m: str(args[int(m[1]) - 1] if m[1] else next(n)), text)


def generic(code):
    """Codice standard, uguale per tutte le marche."""
    s = code[1]
    return s in "02" or s == "3" and code[2] >= "4" if code[0] == "P" else s in "03"


def psa_car(make, model, year):
    """Le descrizioni PSA valgono per l'auto? Di una Opel senza modello o anno non si sa: no."""
    m = make.strip().lower()
    if m in ("peugeot", "citroën", "citroen", "ds"):
        return True
    name = model.strip().lower()
    start = next((y for k, y in OPEL.items() if name == k or name.startswith(k + " ")), None) if m in ("opel", "vauxhall") else None
    return start is not None and (not start or year >= start)


def _entry(t, part, s):
    out = [t[DTC["parts"][part]]] if part in DTC["parts"] else []
    for key, name in (("W", "dtc_at_place"), ("C", "dtc_at_cylinder"), ("B", "dtc_at_bank"), ("S", "dtc_at_sensor")):
        m = re.search(key + r"(\d+)", s)
        if m and int(m[1]):
            out.append(t[name + m[1]] if key == "W" else fill(t[name], m[1]))
    if s[:1] in DTC["faults"]:
        out.append(t[DTC["faults"][s[0]]])
    return ", ".join(out)


def _in_sentence(text, lang):
    """Minuscola a meta' frase, tranne in tedesco, nelle sigle e nei nomi propri."""
    return text if lang == "de" or text.startswith("AdBlue") or not text[1:2].islower() else text[0].lower() + text[1:]


def _family(t, code):
    kind = {"U": "network", "B": "body", "C": "chassis"}.get(code[0]) or {
        "0": "fuel", "1": "fuel", "2": "injector", "3": "ignition", "4": "emission", "5": "idle", "6": "computer",
        "7": "transmission", "8": "transmission", "9": "transmission"}.get(code[2], "hybrid")
    return t["obd_dtc_cat_" + kind]


def describe(code, lang, psa=False, make=""):
    t = COMMON["texts"][lang]
    if psa and code in DTC["psa"]:
        key = DTC["psa"][code]
        return fill(t[key], int(code[3:]) // 3 + 1) if key == "psa_dtc_coil" else t[key]
    if psa and code in PSA:
        parts = [t[DTC["parts"][p]] for p in PSA[code] if p in DTC["parts"]]
        if len(parts) > 1:
            parts = [parts[0]] + [_in_sentence(p, lang) for p in parts[1:]]
            return fill(t["dtc_at_either"], ", ".join(parts[:-1]), parts[-1])
        if parts:
            return parts[0]
    if not generic(code):
        entry = MAKERS.get(make.strip().lower(), {}).get(code)
        return fill(t["obd_dtc_maker_list"], _entry(t, *entry), make.strip()) if entry else fill(t["obd_dtc_maker"], _family(t, code))
    if code in DTC["specific"]:
        return t[DTC["specific"][code]]
    if code in STANDARD:
        return _entry(t, *STANDARD[code])
    return fill(t["obd_dtc_generic"], _family(t, code))


YEARS = "ABCDEFGHJKLMNPRSTVWXY123456789"


def vin_make(vin):
    return COMMON["wmi"].get(vin[:3], "")


def vin_year(vin):
    """L'anno del modello dal decimo carattere; in Europa non e' per forza l'anno e non si usa."""
    if len(vin) != 17 or vin[9] not in YEARS:
        return 0
    if re.match(r"S[A-M]|T[A-HJ-PR-V]|U[U56]|V[A-X]|W|X[L-R]|Y[A-KS-W]|Z[A-R]|6|9[A-E]|JMZ|NM0", vin):  # e Mazda e Ford Turchia per l'Europa
        return 0
    limit, y = time.localtime().tm_year + 1, 1980 + YEARS.index(vin[9])
    return y + (limit - y) // 30 * 30
