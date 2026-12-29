"""Aggiunge a dtc.txt i codici standard di carrozzeria e telaio (B, C) e quelli dei costruttori, da Wal33D/dtc-database.

    python tools/codici.py <dtc_codes.db> [--prova]

Dagli elenchi si prende solo che parte riguarda il codice e che tipo di guasto e'; le descrizioni non si copiano.
Un testo che nessuna regola riconosce non entra: l'app dira' solo la famiglia. --prova: niente scrittura, controlla le
regole sui codici P e U che la tabella ha gia' e stampa un campione da rileggere.
Le parti nuove vanno anche in DtcTable.PARTS, con il testo nelle cinque lingue.
"""
import collections
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TABLE = ROOT / "android/app/src/main/resources/dev/opencarscan/obd/dtc.txt"

# Marche che dividono lo stesso elenco: nome dell'elenco -> marche dell'app (minuscole).
MAKES = {
    "VOLKSWAGEN": "volkswagen,audi,seat,škoda,skoda,cupra", "FORD": "ford,lincoln", "GM": "chevrolet,buick,cadillac,gmc,pontiac,saturn,hummer",
    "BMW": "bmw,mini,alpina", "MAZDA": "mazda", "JAGUAR": "jaguar", "CHRYSLER": "chrysler,dodge,jeep,ram", "HONDA": "honda,acura",
    "SUBARU": "subaru", "KIA": "kia", "NISSAN": "nissan,infiniti", "TOYOTA": "toyota", "LEXUS": "lexus", "MITSUBISHI": "mitsubishi",
    "MERCEDES": "mercedes-benz,mercedes", "SUZUKI": "suzuki",
}

# La prima regola che combacia vince: prima le parti precise, poi quelle generiche.
BODY = [
    ("restraint", r"restraint system|restraints disable"),
    ("seat_occupant", r"occupant|seat (track|recline)"),
    ("collision", r"restraints|roll ?over"),
    ("seat_belt", r"seat ?belt"),
    ("airbag", r"deployment"),
    ("washer", r"washer|cleaning air blower|fluid reservoir level"),
    ("camera", r"camera|night vision"),
    ("pedestrian", r"pedestrian alert"),
    ("outlet", r"power outlet"),
    ("ac", r"refrigerant|condenser|a/c system"),
    ("charger", r"battery charger"),
    ("aero", r"aerodynamic|air dam"),
]
CHASSIS = [
    ("mil", r"indicator"),
    ("stop_lamp", r"stop lamp"),
    ("fourwd", r"4wd|2/4 wheel drive|driveline control module|axle disconnect|half shaft|drive shaft"),
    ("config", r"\bvin\b"),
    ("park_brake", r"park brake"),
    ("steering_angle", r"steering wheel (angle|position)|steering angle"),
    ("steering", r"steering"),
    ("wheel_speed", r"wheel speed|tone wheel"),
    ("tyre", r"\btire\b"),
    ("acceleration", r"acceleration|yaw|roll rate"),
    ("abs_pump", r"abs pump"),
    ("abs_valves", r"abs valves|(inlet|outlet) control|hydraulic release|tcs control channel"),
    ("brake_booster", r"brake booster"),
    ("vacuum", r"vacuum"),
    ("brake_fluid", r"brake fluid"),
    ("brake_pads", r"lining"),
    ("brake_pedal", r"brake pedal"),
    ("brake_pressure", r"brake (system )?pressure"),
    ("abs", r"abs control module"),
    ("aero", r"air dam"),
    ("esp", r"stability|traction|\btcs\b|(delivered|requested) driving torque"),
    ("brakes", r"brake|master cylinder|hydraulic unit"),
]
ENGINE = [
    ("ac", r"evaporator"),
    ("evap", r"fuel tank press"),
    ("link_abs", r"\babs\b.*(communic|line|link)|(link|can).*\babs\b"),
    ("abs", r"\babs\b|traction control (?!fuel)"),
    ("fourwd", r"transfer case|\b4x4\b|\b4wd\b|all wheel drive"),
    ("engine_mount", r"engine mount"),
    ("additive_tank", r"additive pump"),
    ("fuel_high", r"inject(or|ion) control pressure"),
    ("shift_sol", r"brake band|2-4 brake|brake pressure solenoid"),
    ("gear_speed", r"pulse generator"),
    ("adblue_system", r"adblue|reductant"),
    ("nox", r"\bnox\b"),
    ("filter", r"particulate (filter|trap)"),
    ("crankcase", r"crankcase|\bpcv\b"),
    ("cac", r"charge air cooler|intercooler|\bcac\b"),
    ("brake_vacuum", r"brake booster"),
    ("misfire", r"misfire"),
    ("immobiliser", r"immobili[sz]er|anti-?theft|\bpats\b|\bskim\b|theft deterrent|vtd\b"),
    ("cruise", r"cruise|speed control (?!valve|solenoid)"),
    ("o2_heater", r"(o2|oxygen|ho2s\d*|air/fuel|a/f|af|lambda).*heat(er|ing)|heater.*(o2|oxygen) sensor"),
    ("mixture", r"fuel trim|adaptation (additive|multiplicative)|mixture|too (rich|lean)|(rich|lean)( bank| condition|$)|fuel (system|control) (rich|lean)|adaptive fuel"),
    ("o2", r"\bo2\b|oxygen|ho2s|air/fuel (ratio )?sensor|a/f sensor|lambda"),
    ("cat_temp", r"cataly.*temp"),
    ("catalyst", r"cataly"),
    ("egr_cooler", r"egr.*temp"),
    ("egr", r"\begrc?\b|exhaust gas recirc|\bdpfe\b|differential pressure feedback"),
    ("evap", r"\bevap|canister|purge|tank (ventilation|leak|vent)|leak(age)? d(etection|iagnos)|vapou?r|dm-tl|\bldp\b"),
    ("air_inj", r"secondary air|air injection|air pump|\bairb?\b.*bypass|\bair system|air (assist|management) (bypass|divert)"),
    ("exhaust_temp", r"exhaust.*temp"),
    ("exhaust_pressure", r"exhaust.*(press|flap|brake)"),
    ("fuel_level", r"fuel (level|gauge|tank level)"),
    ("fuel_pump", r"fuel pump|fuel lift pump"),
    ("fuel_temp", r"fuel temp|\bfts\b"),
    ("fuel_reg", r"fuel (pressure )?(regulator|quantity|metering)|pressure regulator control|injection pump (metering|regul)|quantity adjuster"),
    ("fuel_rail", r"fuel (rail )?press"),
    ("torque_conv", r"torque conv|\btcc\b|lock-?up"),
    ("gear_oil", r"(transmission|trans|a/t|atf|fluid|gearbox).*(temp|pressure sensor|oil|fluid)|line pressure|\btft\b"),
    ("shift_sol", r"pressure control sol|shift (sol|control sol|valve)|solenoid.*(shift|gear)|(shift|gear).*solenoid|linear (shift )?solenoid|clutch pressure control"),
    ("gear_speed", r"(turbine|input|output|countershaft|mainshaft|intermediate).{0,12}(speed|shaft)|\b(tss|oss)\b"),
    ("gear_ratio", r"gear.*ratio|incorrect gear|\bgear \d"),
    ("gear_lever", r"(park|neutral|gear|shift|range|selector|p/n).*(switch|position|lock|lever)|\btr (sensor|cir)|digital tr"),
    ("clutch", r"clutch"),
    ("gearbox", r"transmission|transaxle|\btcm\b|\btcu\b|\ba/t\b|gearbox"),
    ("turbo", r"turbo|supercharg|wastegate|waste gate"),
    ("boost", r"boost|charge(d)? (air )?press"),
    ("iat", r"manifold absolute temp|intake air temp|\biat\b|charge air temp"),
    ("airflow", r"mass air|air ?flow|\bmaf\b|volume air"),
    ("map", r"\bmap\b(?! cool)|manifold (abs|air )?.*press"),
    ("atmospheric", r"\bbaro\b|barometric|atmospheric|altitude"),
    ("tps", r"throttle/pedal"),
    ("brake_pedal", r"brake (pedal|switch|light|lamp|on/off)|\bboo\b"),
    ("accelerator", r"accelerator|pedal position|\bapp\b|pedal (value|travel|correlation|demand)"),
    ("idle", r"\bidle\b|\biac\b"),
    ("tps", r"throttle.*(position|sensor|potentiometer)|\btps?\b|\btp sensor"),
    ("throttle", r"throttle|\betcs?\b"),
    ("cam_sensor", r"camshaft position(?! (actuator|control))|\bcmp\b|cylinder identification"),
    ("camshaft", r"camshaft|\bvvt\b|\bvtec\b|\bvanos\b|\bocv\b|valve timing|timing belt|timing chain"),
    ("crank", r"crank|\btdc\d?\b|\bckp\b|engine speed|\brpm\b"),
    ("knock", r"knock"),
    ("coolant", r"thermostat|coolant (pump|valve|level|thermo|shut)|cooling system|cylinder head over"),
    ("ect", r"coolant temp|\bect\b|engine temp|cylinder head temp"),
    ("fan", r"\bfan\b"),
    ("ac", r"air con|\ba/?c\b|\bacp?\b (clutch|press|cycl)|refrigerant"),
    ("oil_temp", r"oil temp|\beot\b"),
    ("oil_pressure", r"oil press"),
    ("oil_level", r"oil level"),
    ("glow_plug", r"glow|preheat|preglow"),
    ("injector", r"injector"),
    ("injection", r"injection|\binj\b"),
    ("ignition", r"ignition (coil|circuit|timing|control|output|primary|system|module)|spark|igniter|\bdwell|\bdis\b"),
    ("ign_switch", r"ignition (switch|key)|key ?line"),
    ("manifold", r"intake manifold|\bimrc?\b|runner|tumble|swirl|resonance|\bdisa\b|changeover|\bvics\b"),
    ("brake_pedal", r"brake"),
    ("vss", r"vehicle speed|\bvss\b"),
    ("generator", r"generator|alternator"),
    ("starter", r"starter"),
    ("steering", r"power steering|\bpsp\b"),
    ("torque", r"torque"),
    ("mil", r"\bmil\b|warning (lamp|light)|check engine|malfunction indicator"),
    ("sensor_supply", r"reference volt|5.?v(olt)?|vref|sensor (supply|reference)"),
    ("battery12", r"battery|system voltage|charging system"),
    ("power", r"main relay|(control module|ecm|pcm|ecu).*(power|supply|relay)|power supply|power relay|voltage supply"),
    ("link_network", r"\bcan\b|data ?bus|communicat|\bbus\b|\bsci\b|serial (data|link)|\bccd\b"),
    ("config", r"not (coded|programmed)|coding|\bvin\b|programm"),
    ("ecu", r"control module|control unit|\becm\b|\bpcm\b|\becu\b|\bcpu\b|\brom\b|\bram\b|eeprom|kam\b"),
]

FAULTS = [
    ("p", r"too low or too high|too high or too low"),
    ("t", r"too high|above threshold|over ?temperature|higher than|too long"), ("b", r"too low|below threshold"),
    ("c", r"circuit/open|open circuit|circuit open"),
    ("a", r"stuck open|stick open"), ("z", r"stuck closed|stick closed"), ("o", r"stuck on"), ("f", r"stuck off"),
    ("i", r"intermittent|erratic"),
    ("l", r"(circuit|signal|input|voltage|sensor|supply|monitor|control|output|switch|coil|line|level|heater)( [a-z0-9]+){0,2} (too )?low\b|\blow (input|voltage|signal|side)|short(ed)? to (ground|gnd)|low$"),
    ("h", r"(circuit|signal|input|voltage|sensor|supply|monitor|control|output|switch|coil|line|heater)( [a-z0-9]+){0,2} (too )?high\b|\bhigh (input|voltage|signal|side)|short(ed)? to (b\+|battery|power|positive|voltage|\+)|high$"),
    ("s", r"slow|response( time| malfunction| bank|$)"), ("k", r"stuck|jammed|sticking|\block(ed)?\b"),
    ("j", r"restrict|block(ed|age)|clog"), ("g", r"\bleak"),
    ("u", r"not learned|not programmed|not coded|adaptation (not|at) |missing calibration|exceeded learning limit|not carried out"),
    ("r", r"correlation|do not (match|agree)|mismatch|not plausible"),
    ("p", r"range|performance|plausib|implausib|out of"),
    ("e", r"efficiency|insufficient"), ("n", r"no response|lost communication|no communication"), ("q", r"no (activity|signal)|missing"),
    ("y", r"\bshort"), ("c", r"(?<!wide )\bopen\b|circuit|electrical|supply"),
]
PLACES = [(1, r"\bleft front\b|front left|\blf\b"), (2, r"\bright front\b|front right|\brf\b"), (3, r"left rear|rear left|\blr\b"),
          (4, r"right rear|rear right|\brr\b"), (5, r"^b?driver\b(?! monitor)"), (6, r"\bpassenger\b"), (7, r"\bleft\b"), (8, r"\bright\b")]


def part(text, rules):
    return next((p for p, r in rules if re.search(r, text, re.I)), None)


def fault(text):
    t = re.sub(r"\((.*?)\)", r"\1", text).strip()
    return next((f for f, r in FAULTS if re.search(r, t, re.I)), "")


def details(text, place=False):
    out = ""
    if m := re.search(r"\bcyl(?:inder)?\.? ?#?(\d{1,2})\b|\binjector #?(\d{1,2})\b", text, re.I):
        if 1 <= int(m[1] or m[2]) <= 12:
            out += f"C{int(m[1] or m[2])}"
    if m := re.search(r"\bbank ?#?([12])[ ,]*sensor ?#?([1-4])\b", text, re.I) or re.search(r"\bHO2S([12])([1-3])\b", text):
        return f"{out}B{m[1]}S{m[2]}"
    if m := re.search(r"\bbank ?#?([12])\b", text, re.I):
        out += f"B{m[1]}"
    if m := re.search(r"\bsensor ?#?([1-4])\b(?!/| or)", text, re.I):
        out += f"S{m[1]}"
    if place and (w := next((w for w, r in PLACES if re.search(r, text, re.I)), 0)):
        out += f"W{w}"
    return out


def lines(rows):
    group = collections.defaultdict(list)
    for code, p, rest in sorted(rows):
        group[p].append(code + rest)
    return "".join(f"{p}|{' '.join(c)}\n" for p, c in sorted(group.items()))


def load():
    """Le sezioni di dtc.txt: intestazione, poi (nome, righe)."""
    head, *rest = re.split(r"(?m)^\[(.+)\]\n", TABLE.read_text(encoding="utf-8"))
    return head, dict(zip(rest[::2], rest[1::2]))


def main():
    c = sqlite3.connect(sys.argv[1])
    head, sections = load()
    known = {}
    for line in sections["standard"].splitlines():
        p, codes = line.split("|")
        known.update({x[:5]: (p, x[5:]) for x in codes.split()})
    generic = dict(c.execute("select code,description from dtc_definitions where manufacturer='GENERIC' and locale='en'"))

    # Carrozzeria e telaio: dentro [standard].
    body, lost = [], []
    for code, text in generic.items():
        if code[0] in "BC":
            p = part(text, BODY if code[0] == "B" else CHASSIS)
            body.append((code, p, fault(text) + details(text, place=True))) if p else lost.append((code, text))
    makers, missed = {}, collections.Counter()
    for m, names in MAKES.items():
        rows = []
        for code, text in c.execute("select code,description from dtc_definitions where manufacturer=? and code like 'P1%'", (m,)):
            p = part(text, ENGINE)
            rows.append((code, p, fault(text) + details(text))) if p else missed.update([(m, code, text)])
        makers[names] = rows

    if "--prova" in sys.argv:
        both = [(k, *known[k], generic[k]) for k in known if k in generic and k[:2] in ("P0",) and k[2] not in "ABCDEF"]
        pok = [x for x in both if part(x[3], ENGINE)]
        same = sum(part(x[3], ENGINE) == x[1] for x in pok)
        fok = sum(fault(x[3]) == re.sub(r"[A-Z].*", "", x[2]) for x in both)
        print(f"P0: riconosciuti {len(pok)}/{len(both)}, parte uguale {same}, guasto uguale {fok}")
        print(collections.Counter((x[1], part(x[3], ENGINE)) for x in pok if part(x[3], ENGINE) != x[1]).most_common(45))
        print(collections.Counter((re.sub(r"[A-Z].*", "", x[2]), fault(x[3])) for x in both if fault(x[3]) != re.sub(r"[A-Z].*", "", x[2])).most_common(25))
        print("B e C:", len(body), "non riconosciuti:", lost)
        print("costruttori:", {k: len(v) for k, v in makers.items()}, "non riconosciuti", len(missed))
        return missed, makers, c

    sections["standard"] = lines([(k, *v) for k, v in known.items() if k[0] not in "BC"] + body)
    for k in [k for k in sections if k.startswith("marca ")]:
        del sections[k]
    sections.update({f"marca {k}": lines(v) for k, v in makers.items()})
    TABLE.write_text(head + "".join(f"[{k}]\n{v}" for k, v in sections.items()), encoding="utf-8", newline="\n")
    print("scritti", len(body), "codici B e C,", sum(map(len, makers.values())), "dei costruttori")


if __name__ == "__main__":
    main()
