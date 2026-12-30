"""Tabella dei dati di batteria delle auto elettriche (android/app/src/main/resources/dev/opencarscan/obd/ev.txt), dai file del progetto OBDb.

OBDb (https://github.com/OBDb), licenza CC BY-SA 4.0: la tabella che ne deriva ha la stessa licenza.
Uso: python tools/ev.py <cartella coi file <Marca-Modello>.json>   (signalsets/v3/default.json di ogni repository)

Formato: una riga "car" per gruppo di auto uguali (marca|parte del nome del modello), poi le sue letture:
  read|protocollo|richiesta|risposta|indirizzo esteso|comando|VALORE,bit,lunghezza,scala,aggiunta,segno,al contrario;...
"""
import json
import re
import sys
from pathlib import Path

OUT = Path(__file__).parent.parent / "android/app/src/main/resources/dev/opencarscan/obd/ev.txt"
# File -> marche e parti del nome del modello, in minuscolo; "=" davanti vuole il nome intero, "^" il suo inizio.
CARS = {
    "Hyundai-IONIQ-5": [("hyundai", "ioniq 5")], "Hyundai-IONIQ-6": [("hyundai", "ioniq 6")], "Hyundai-IONIQ-9": [("hyundai", "ioniq 9")],
    "Hyundai-IONIQ-Electric": [("hyundai", "ioniq")], "Hyundai-Kona-Electric": [("hyundai", "kona")],
    "Kia-EV3": [("kia", "ev3")], "Kia-EV6": [("kia", "ev6")], "Kia-EV9": [("kia", "ev9")], "Kia-Niro-EV": [("kia", "niro")],
    "Volkswagen-ID3": [("volkswagen", "id.3"), ("volkswagen", "id3")], "Volkswagen-ID.4": [("volkswagen", "id.4"), ("volkswagen", "id4")],
    "Volkswagen-ID5": [("volkswagen", "id.5"), ("volkswagen", "id5")], "Volkswagen-ID-Buzz": [("volkswagen", "buzz")],
    "Volkswagen-e-Golf": [("volkswagen", "golf")], "Volkswagen-e-Up": [("volkswagen", "up")],
    "Cupra-Born": [("cupra", "born"), ("seat", "born")], "Skoda-Enyaq": [("škoda", "enyaq"), ("skoda", "enyaq")], "Audi-Q4-e-tron": [("audi", "q4")],
    "Audi-e-tron-GT": [("audi", "e-tron gt")], "Audi-Q8-e-tron": [("audi", "q8 e-tron")], "Audi-e-tron": [("audi", "^e-tron")],
    "Porsche-Taycan": [("porsche", "taycan")],
    "BMW-i3": [("bmw", "i3")], "BMW-i4": [("bmw", "i4")], "BMW-iX1": [("bmw", "ix1")], "BMW-iX3": [("bmw", "ix3")], "BMW-iX": [("bmw", "=ix")],
    "BYD-Atto-3": [("byd", "atto 3"), ("byd", "yuan plus")], "Chevrolet-Bolt-EUV": [("chevrolet", "bolt euv")], "Chevrolet-Bolt-EV": [("chevrolet", "bolt")],
    "Dacia-Spring": [("dacia", "spring")], "Renault-ZOE": [("renault", "zoe")], "Nissan-Leaf": [("nissan", "leaf")], "Nissan-ARIYA": [("nissan", "ariya")],
    "FIAT-500e": [("fiat", "500")], "Ford-Mustang-Mach-E": [("ford", "mach-e")], "Ford-F-150-Lightning": [("ford", "lightning")],
    "MG-MG4": [("mg", "mg4")], "MG-MG5": [("mg", "mg5")], "MG-ZS-EV": [("mg", "zs")],
    "Peugeot-e-208": [("peugeot", "208")], "VauxhallOpel-Corsa-e": [("opel", "corsa"), ("vauxhall", "corsa")],
    "Polestar-2": [("polestar", "polestar 2")], "Volvo-XC40-Recharge": [("volvo", "xc40")],
    "Subaru-Solterra": [("subaru", "solterra")], "Toyota-bZ4X": [("toyota", "bz4x")],
}
BY_METRIC = {"stateOfCharge": "SOC", "stateOfHealth": "SOH", "tractionBatteryVoltage": "VOLTAGE", "tractionBatteryCurrent": "CURRENT",
             "electricRange": "RANGE", "speed": "SPEED", "odometer": "ODOMETER"}
UNITS = {"SOC": {"percent": 1}, "SOH": {"percent": 1}, "VOLTAGE": {"volts": 1}, "CURRENT": {"amps": 1}, "TEMP": {"celsius": 1}, "TEMP_MAX": {"celsius": 1},
         "TEMP_MIN": {"celsius": 1}, "CELL_MAX": {"volts": 1}, "CELL_MIN": {"volts": 1}, "RANGE": {"kilometers": 1, "miles": 1.609344},
         "SPEED": {"kilometersPerHour": 1, "milesPerHour": 1.609344}, "ODOMETER": {"kilometers": 1, "miles": 1.609344}}
# Formule che non tornano o valori che non sono quello che dice il nome.
SKIP = {"51E0", "1802", "4803", "9284"}
ORDER = list(UNITS)
# Correzioni alle formule di OBDb: (richiesta, valore) -> file, riga. L'autonomia di 2AB6 e' nell'unita' del quadro (lo dice OBDb per la Born e
# lo usa cosi' WiCAN): qui km. La temperatura massima delle elettriche Volvo e Polestar e' un byte solo: letta su due dava -49,6 °C in tutte le
# 24 risposte registrate (SenseiIssei/Caruspex, tools/gen_obdb.py).
FIX = {("2AB6", "RANGE"): (None, "RANGE,{bix},16,1,0,0,0"), ("4945", "TEMP_MAX"): (("Polestar-2", "Volvo-XC40-Recharge"), "TEMP_MAX,16,8,1,-40,0,0")}
# Ibride con gli stessi nomi delle elettriche ma i dati in altri punti: vanno prima. Dai file OBDb Hyundai-IONIQ-Hybrid, -PlugIn-Hybrid e Volvo-XC40.
FIRST = """car|hyundai:ioniq plug;hyundai:ioniq phev;hyundai:ioniq hybrid;hyundai:ioniq hev;kia:niro plug;kia:niro phev
read|6|7E4|7EC||2101|CURRENT,80,16,0.1,0,1,0;VOLTAGE,96,16,0.1,0,0,0;TEMP_MAX,112,8,1,0,1,0;TEMP_MIN,120,8,1,0,1,0;CELL_MAX,184,8,0.02,0,0,0;CELL_MIN,200,8,0.02,0,0,0
read|6|7E4|7EC||2105|SOC,304,8,0.5,0,0,0;SOH,280,16,0.1,0,0,0
car|volvo:xc40 t4;volvo:xc40 t5
read|7|1DD01635|1EC6AE80||224801|SOC,0,16,0.002,0,0,0
read|7|1DD01635|1EC6AE80||224802|CURRENT,0,16,0.02,0,1,0
read|7|1DD01635|1EC6AE80||224803|VOLTAGE,0,16,0.01,0,0,0
read|7|1DD01635|1EC6AE80||22491B|TEMP,0,16,0.01,-50,0,0
read|7|1DD01635|1EC6AE80||224945|TEMP_MAX,8,16,0.01,-50,0,0
"""
# Auto che OBDb non ha. Gruppo Geely: la centralina della batteria (BECM) sta a 1DD01635 anche su Volvo e Polestar. Formule da
# aciseau/geely-ex5-obd-mqtt-gateway (EX5) e ifmeidan/ex-30-driver-display (EX30), tutti e due MIT, d'accordo fra loro su 4801-4803.
# Sulle ibride EM-i nessuno le ha ancora verificate: lo stesso indirizzo risponde sulla Volvo XC60 plug-in (meatpiHQ/wican-fw).
BECM = "read|7|1DD01635|1EC6AE80||22"
# La Starray EM-i in altri mercati e' la EX5 o E5 EM-i, la (Galaxy) Starship 7 EM-i o la Proton e.MAS 7 PHEV; EX5, E5 ed e.MAS 7 da sole sono l'elettrica. "Starray" da sola no: c'e' anche a benzina.
EXTRA = "car|geely:em-i;geely:em i;geely:emi;geely:starship 7;geely:starray phev;geely:starray hybrid;geely:ex5 phev;geely:ex5 hybrid;geely:e5 phev;geely:e5 hybrid;geely:ex5;geely:e5;geely galaxy:em-i;geely galaxy:starship 7;geely galaxy:e5;proton:e.mas 7 phev;proton:emas 7 phev;proton:e.mas 7;proton:emas 7;volvo:ex30\n" + "".join(BECM + r + "\n" for r in (
    "4801|SOC,0,16,0.002,0,0,0", "4802|CURRENT,0,16,0.1,-1638.4,0,0", "4803|VOLTAGE,0,16,0.01,0,0,0", "4907|CELL_MAX,8,16,0.001,0,0,0",
    "4908|CELL_MIN,8,16,0.001,0,0,0", "491B|TEMP,0,16,0.01,-50,0,0", "4945|TEMP_MAX,8,16,0.01,-50,0,0", "DD01|ODOMETER,0,24,1,0,0,0", "EE06|SOH,0,16,0.02,0,0,0"))


def kind(s):
    n = s["name"].lower()
    k = BY_METRIC.get(s.get("suggestedMetric"))
    if k:
        return None if k == "RANGE" and "reserve" in n else k
    if re.search(r"\bid\b|number|sensor|module|coolant|inlet|intake|sum|limit|stop|deviation|difference|position|index|time", n):
        return None
    high, low = re.search(r"max|highest", n), re.search(r"min|lowest", n)
    if re.search(r"cell", n) and "volt" in n:
        return "CELL_MAX" if high else "CELL_MIN" if low else None
    if "temp" in n and re.search(r"batter|cell|\bhv\b", n) and not re.search(r"12.?v|auxiliary|starter", n):
        return "TEMP_MAX" if high else "TEMP_MIN" if low else "TEMP" if "average" in n else None


def address(c):
    """(protocollo, richiesta, risposta, indirizzo esteso) nel formato dell'ELM327: CAN a 11 bit o a 29."""
    h, r = c["hdr"], c.get("rax", "")
    if h == "7DF":  # a tutte: qui solo a quella che risponde
        h = f"{int(r, 16) - 8:03X}"
    if len(h) == 3:
        if not r and h.startswith("7E"):
            r = f"{int(h, 16) + 8:03X}"
        return ("6", h, r, c.get("eax", "")) if len(r) == 3 else None
    if h.startswith("DA"):
        return "7", f"18{h}F1", f"18DAF1{h[2:]}", ""
    if len(h) == 4 and "tst" in c and len(r) >= 6:
        pri = c.get("pri", "17")
        return "7", pri + h + c["tst"], (r if len(r) == 8 else pri + r), ""


def reads(file):
    best = {}
    for i, c in enumerate(json.loads(file.read_text(encoding="utf-8"))["commands"]):
        (service, what), = c["cmd"].items()
        a = address(c)
        if not a or service not in ("21", "22") or what in SKIP:
            continue
        for s in c["signals"]:
            k, f = kind(s), s["fmt"]
            if not k or f.get("unit") not in UNITS[k] or "map" in f or f["len"] > 32:
                continue
            to = UNITS[k][f["unit"]]
            scale, add = f.get("mul", 1) / f.get("div", 1) * to, f.get("add", 0) * to
            if abs(add) > 2000 or k == "ODOMETER" and scale < 0.01:
                continue
            n = s["name"].lower()
            # Prima quelli confermati, la carica che si legge sul quadro, la centralina della batteria.
            score = (c.get("dbg") is True, k == "SOC" and not re.search("display|dash", n), "alternate" in n or "motor electronics" in n, "calculated" in n, i)
            line = f"{k},{f.get('bix', 0)},{f['len']},{scale:.10g},{add:.10g},{int(f.get('sign', False))},{int(f.get('blsb', False))}"
            files, fixed = FIX.get((what, k), ((), ""))
            if files is None or file.stem in files:
                line = fixed.format(bix=f.get("bix", 0))
            if k not in best or score < best[k][0]:
                best[k] = score, a, service + what, line
    out = {}
    for k in ORDER:
        if k in best:
            out.setdefault((best[k][1], best[k][2]), []).append(best[k][3])
    if not {"SOC", "VOLTAGE"} & set(best):
        return None
    return [f"read|{'|'.join(a)}|{cmd}|{';'.join(v)}" for (a, cmd), v in sorted(out.items(), key=lambda x: x[0])]


def main(folder):
    groups = {}
    for name, cars in CARS.items():
        r = reads(folder / f"{name}.json")
        print(f"{name:26}", " ".join(v.split(",")[0] for l in r or [] for v in l.split("|")[-1].split(";")) or "niente")
        if r:
            groups.setdefault(tuple(r), []).extend(cars)
    text = "# Generato da tools/ev.py dai dati di OBDb (https://github.com/OBDb), CC BY-SA 4.0; piu' le auto di FIRST e EXTRA. Non modificare a mano.\n"
    text += FIRST
    for r, cars in groups.items():
        text += "car|" + ";".join(f"{a}:{b}" for a, b in cars) + "\n" + "\n".join(r) + "\n"
    text += EXTRA
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(len(groups), "gruppi,", len(text), "byte")


main(Path(sys.argv[1]))
