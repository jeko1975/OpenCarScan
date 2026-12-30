"""Tutte le centraline dell'auto e la batteria delle elettriche: le stesse tabelle e regole di Ecus.kt e Ev.kt.

Solo letture (servizi 19, 21 e 22), a una centralina per volta e nella sessione normale. Le tabelle stanno in comuni.json,
che tools/comuni.py prende da moduli.txt ed ev.txt.
"""
import re
from collections import namedtuple

Address = namedtuple("Address", "tx rx ext")
Slot = namedtuple("Slot", "address kind")
Field = namedtuple("Field", "id bit length scale add signed little")
Read = namedtuple("Read", "address cmd fields")
Cells = namedtuple("Cells", "makes address cmd first bit step count length scale add")  # celle di una risposta, una dopo l'altra
Car = namedtuple("Car", "names reads flags")  # flags: h = vale anche per le ibride, m = nome che hanno anche auto a benzina

FAULTS, MASK = "19020D", 0x0D  # presenti (01), in attesa (04), confermati (08)
INFO = (0xF187, 0xF191, 0xF189, 0xF195)  # ricambio, hardware, versione del software


def wide(a):
    return len(a.tx) == 8


def old(a):
    """Centralina di un'auto senza CAN: tre byte di intestazione ("8110F1": formato, centralina, noi)."""
    return len(a.tx) == 6


# Primo byte dell'intestazione, e quella delle richieste standard: per protocollo (1 J1850 PWM, 2 J1850 VPW, 3 ISO 9141, 4 e 5 KWP).
OLD_HEAD = {"1": "C4", "2": "6C", "3": "81", "4": "81", "5": "81"}
OLD_STANDARD = {"1": "616AF1", "2": "686AF1", "3": "686AF1", "4": "C233F1", "5": "C233F1"}
# Elenco dei guasti, sola lettura: KWP2000 per stato (18) e com'e' sulle Renault (17); J1850 delle Ford (13) e delle GM (19 con maschera e gruppo).
OLD_FAULTS = {"1": ("13",), "2": ("19FFFF00",), "3": ("1802FF00", "1800FF00", "17FF00")}
OLD_FAULTS |= {"4": OLD_FAULTS["3"], "5": OLD_FAULTS["3"]}
OLD_INFO = {"1A87": "F187", "1A91": "F191", "1A95": "F195"}  # ricambio, hardware, software: solo KWP
OLD_REQUESTS = {c for some in OLD_FAULTS.values() for c in some} | set(OLD_INFO)


def old_status(s):
    """Stato KWP2000 (bit 5 e 6) nei bit del servizio 19: presente adesso, memorizzato, non ancora confermato."""
    return {0x60: 0x01, 0x40: 0x04}.get(s & 0x60, 0x08)


def turn_on(a):
    """Comandi che indirizzano l'adattatore a questa centralina sola."""
    if old(a):
        return [f"ATSH{a.tx}"]
    return ([f"ATCP{a.tx[:2]}", f"ATSH{a.tx[2:]}"] if wide(a) else [f"ATSH{a.tx}"]) + [f"ATCRA{a.rx}"] + ([f"ATCEA{a.ext}"] if a.ext else [])


def flow(a):
    return [f"ATFCSH{a.tx}", f"ATFCSD{a.ext}30000A"]


def short(a):
    return a.tx[2:4] if old(a) else a.tx[4:6] if wide(a) and a.tx.startswith("18DA") else f"{a.tx}/{a.ext}" if a.ext else a.tx


def slot(text):
    address, _, kind = text.partition(":")
    way, _, ext = address.partition("/")
    tx, _, rx = way.partition(">")
    return Slot(Address(tx, rx or f"{int(tx, 16) + 8:03X}", ext), kind)


ENGINE = [slot(f"{i:03X}" + {0x7E0: ":engine", 0x7E1: ":transmission"}.get(i, "")) for i in range(0x7E0, 0x7E8)]
ALL11 = ENGINE + [slot(f"{i:03X}") for i in range(0x700, 0x7DF) if i != 0x740]  # la 740 delle MG puo' far suonare l'antifurto
NAMES29 = {0x10: "engine", 0x18: "transmission", 0x28: "abs", 0x30: "steering", 0x40: "body", 0x58: "airbag", 0x60: "cluster", 0x98: "hvac"}
ALL29 = [Slot(Address(f"18DA{i:02X}F1", f"18DAF1{i:02X}", ""), NAMES29.get(i, "")) for i in range(0x01, 0xF0)]


def once(slots):
    """Ogni indirizzo una volta sola: vale il primo, che ha il nome."""
    out = {}
    for s in slots:
        out.setdefault(s.address, s)
    return list(out.values())


class Tables:
    def __init__(self, units, ev, extra, pids):
        self.range = {p["id"]: p["range"] for p in pids if p["did"]} | {"SPEED": [0, 300], "ODOMETER": [1, 2_000_000]}
        self.makes, self.types, self.cars, self.old = {}, {}, [], {}
        for l in units:
            kind, a, b = l.split("|")
            if kind == "make":
                self.makes |= dict.fromkeys(a.split(";"), once(s for t in b.split(" ") for s in (ALL11 if t == "*" else [slot(t)])))
            elif kind == "old":
                self.old |= dict.fromkeys(a.split(";"), [(s[:2], s[3:]) for s in b.split()])
            else:
                self.types |= {int(t, 16): b for t in a.split(" ")}
        # [extra]: cambio, gomme ed energia hanno una tabella per gruppo, che non dipende da quella della batteria; piu' le celle.
        self.extra, self.cells = [], []
        for l, cars in [(l, self.cars) for l in ev] + [(l, self.extra) for l in extra]:
            p = l.split("|")
            if p[0] == "cell":
                self.cells.append(Cells(p[1].split(";"), Address(*p[3:6]), p[6], *map(int, p[7:12]), float(p[12]), float(p[13])))
            elif p[0] == "car":
                cars.append(Car([tuple(n.split(":", 1)) for n in p[1].split(";")], [], p[2] if len(p) > 2 else ""))
            elif p[0] == "read":
                fields = [Field(n if n in ("SPEED", "ODOMETER") or n.startswith(("GEAR_", "TYRE_")) else "EV_" + n, int(b), int(size), float(scale), float(add), s == "1", little == "1")
                          for n, b, size, scale, add, s, little in (f.split(",") for f in p[6].split(";"))]
                cars[-1].reads.append(Read(Address(*p[2:5]), p[5], fields))
        self.requests = {f"22{d:04X}" for d in INFO} | {FAULTS} | {r.cmd for c in self.cars + self.extra for r in c.reads} | {c.cmd for c in self.cells}
        addresses = {s.address for some in (*self.makes.values(), ALL11, ALL29) for s in some} | {r.address for c in self.cars + self.extra for r in c.reads} | {c.address for c in self.cells}
        self.old_commands = {f"ATSH{h}{n}F1" for h in OLD_HEAD.values() for some in self.old.values() for n, _ in some} | \
            {f"ATIIA{n}" for some in self.old.values() for n, _ in some} | {f"ATSH{h}" for h in OLD_STANDARD.values()} | {"ATIIA33", "ATPC", "ATAL"}
        self.commands = {c for a in addresses for c in turn_on(a) + flow(a)} | {"ATCEA", "ATCP18", "ATSHDB33F1"}

    def slots(self, make, protocol):
        """Quali centraline cercare. Senza CAN serve la marca: certe hanno codici che si leggerebbero sbagliati ([old] vuoto)."""
        p, own = protocol[-1:], self.makes.get(make.strip().lower())
        if p in OLD_HEAD:
            m = make.strip().lower()
            return [Slot(Address(f"{OLD_HEAD[p]}{n}F1", "", ""), kind) for n, kind in self.old.get(m, self.old["*"])] if m else []
        if p and p in "68":
            return own or ALL11
        # A 29 bit le marche con un elenco loro tengono spesso altre centraline a 11 (Nissan, Renault); con "*" sarebbero troppe.
        return once([s for s in own or [] if wide(s.address) or len(own) < len(ALL11)] + ALL29) if p and p in "79" else []

    def car(self, make, model):
        """La tabella dell'auto: del suo modello, se no della sua marca, se no quella di tutte (l'ultima, il PID 9A)."""
        a, b = plain(make), plain(model)
        hybrid = HYBRID.search(b)
        return next(c for c in self.cars if any(plain(m) == a and (n == "*" or b and matches(b, plain(n))) and (not hybrid or "h" in c.flags or HYBRID.search(n)) or m == "*" for m, n in c.names))

    def others(self, make, model):
        """Letture di cambio, gomme ed energia: di ogni gruppo la tabella del modello, se no quella della marca."""
        a, b = plain(make), plain(model)
        out = {}
        for c in self.extra:
            if c.flags not in out and any(plain(m) == a and (n == "*" or b and matches(b, plain(n))) for m, n in c.names):
                out[c.flags] = c.reads
        return [r for some in out.values() for r in some]

    def cells_of(self, make):
        """Celle che le auto della marca possono dare, per centralina."""
        out = {}
        for c in self.cells:
            if plain(make) in map(plain, c.makes):
                out.setdefault((c.address, c.cmd[:2]), []).append(c)
        return list(out.values())

    @property
    def any_car(self):
        return self.cars[-1]

    def surely(self, make, model):
        """Marca e modello bastano a dire che e' elettrica o ibrida?"""
        m = model.strip().lower()
        # La «E» da sola vuol dire elettrica (e-208, Corsa-e), ma non sulla Classe E ne' sulla E-Pace.
        return "m" not in self.car(make, model).flags or ELECTRIC.search(m) is not None or not re.match("mercedes|jaguar", make.strip().lower()) and LONE_E.search(m) is not None

    def decode(self, f, data):
        """Il valore di [f] nei byte dopo servizio e DID; None se mancano byte o il numero non e' credibile."""
        if len(data) * 8 < f.bit + f.length:
            return None
        n = int.from_bytes(bytes(data[f.bit // 8:(f.bit + f.length) // 8]), "little") if f.little else \
            int.from_bytes(bytes(data), "big") >> len(data) * 8 - f.bit - f.length & (1 << f.length) - 1
        if f.length > 8 and not f.signed and n == (1 << f.length) - 1:
            return None
        if f.signed and n >> f.length - 1:
            n -= 1 << f.length
        v = n * f.scale + f.add
        low, high = self.range[f.id]
        return v if low <= v <= high else None


def plain(name):
    """Minuscolo e senza trattini: «CR-V» e «CR V» sono la stessa auto."""
    return re.sub(r"[\s-]+", " ", name.strip().lower())


def matches(model, name):
    if name[0] == "=":
        return model == name[1:]
    if name[0] == "^":
        return model.startswith(name[1:])
    return re.search(r"(^|[^\w]|_)" + re.escape(name), model) is not None


# Un'ibrida non ha la batteria dell'elettrica con lo stesso nome: le vale solo una tabella da ibrida.
HYBRID = re.compile(r"[iy]brid|\bm?hev\b|phev|plug|\bgte\b|\bt[4-8]\b|\bem[- ]?i\b|starship")
ELECTRIC = re.compile(r"elet?[ckt]|\bb?ev\b|recharge|phev|plug|500e|(?<!mild )(?<!mild-)\be?h?[iy]brid|\bhev\b|energi\b|\bgte\b|\bt8\b|4xe|tfsi ?e\b|[0-9]{2} ?d?x?e\b|[0-9]{3}h\b")
LONE_E = re.compile(r"(^|[\W\d_])e([\W\d_]|$)")
TRACTION = 100  # V: sotto e' la batteria di un'ibrida leggera, o un numero che non c'entra


def unproved(car):
    """Tabella di un modello, e non di una marca intera, senza la tensione: se l'auto non dice che carburante usa si prova lo stesso."""
    return not any(n == "*" for _, n in car.names) and not any(f.id == "EV_VOLTAGE" for r in car.reads for f in r.fields)


def electrified(fuel):
    """Il carburante dichiarato (PID 51) dice che una batteria di trazione c'e': elettrica o ibrida."""
    return fuel == 8 or fuel in range(15, 22)


def derive(values):
    """Quello che si ricava dagli altri: potenza e differenza fra le celle."""
    for out, a, b, f in (("EV_POWER", "EV_VOLTAGE", "EV_CURRENT", lambda v, i: v * i / 1000),
                         ("EV_CELL_DELTA", "EV_CELL_MAX", "EV_CELL_MIN", lambda x, n: max(0, x - n) * 1000)):
        if a in values and b in values:
            values[out] = f(values[a], values[b])
        else:
            values.pop(out, None)


def text(data):
    """Testo di un DID: solo caratteri leggibili; None se e' vuoto o non e' un testo."""
    b = bytes(data).rstrip(b"\0\xff \xaa\x55").lstrip(b"\0 ")
    s = b.decode("latin-1").strip()
    return s if len(s) >= 2 and all(0x20 <= c <= 0x7E for c in b) and any(c.isalnum() for c in s) else None
