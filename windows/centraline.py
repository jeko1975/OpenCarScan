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
Car = namedtuple("Car", "names reads")

FAULTS, MASK = "19020D", 0x0D  # presenti (01), in attesa (04), confermati (08)
INFO = (0xF187, 0xF191, 0xF189, 0xF195)  # ricambio, hardware, versione del software


def wide(a):
    return len(a.tx) == 8


def turn_on(a):
    """Comandi che indirizzano l'adattatore a questa centralina sola."""
    return ([f"ATCP{a.tx[:2]}", f"ATSH{a.tx[2:]}"] if wide(a) else [f"ATSH{a.tx}"]) + [f"ATCRA{a.rx}"] + ([f"ATCEA{a.ext}"] if a.ext else [])


def flow(a):
    return [f"ATFCSH{a.tx}", f"ATFCSD{a.ext}30000A"]


def short(a):
    return a.tx[4:6] if wide(a) and a.tx.startswith("18DA") else f"{a.tx}/{a.ext}" if a.ext else a.tx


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
    def __init__(self, units, ev, pids):
        self.range = {p["id"]: p["range"] for p in pids if p["did"]} | {"SPEED": [0, 300], "ODOMETER": [1, 2_000_000]}
        self.makes, self.types, self.cars = {}, {}, []
        for l in units:
            kind, a, b = l.split("|")
            if kind == "make":
                self.makes |= dict.fromkeys(a.split(";"), once(s for t in b.split(" ") for s in (ALL11 if t == "*" else [slot(t)])))
            else:
                self.types |= {int(t, 16): b for t in a.split(" ")}
        for l in ev:
            p = l.split("|")
            if p[0] == "car":
                self.cars.append(Car([tuple(n.split(":", 1)) for n in p[1].split(";")], []))
            elif p[0] == "read":
                fields = [Field(n if n in ("SPEED", "ODOMETER") else "EV_" + n, int(b), int(size), float(scale), float(add), s == "1", little == "1")
                          for n, b, size, scale, add, s, little in (f.split(",") for f in p[6].split(";"))]
                self.cars[-1].reads.append(Read(Address(*p[2:5]), p[5], fields))
        self.requests = {f"22{d:04X}" for d in INFO} | {FAULTS} | {r.cmd for c in self.cars for r in c.reads}
        addresses = {s.address for some in (*self.makes.values(), ALL11, ALL29) for s in some} | {r.address for c in self.cars for r in c.reads}
        self.commands = {c for a in addresses for c in turn_on(a) + flow(a)} | {"ATCEA", "ATCP18", "ATSHDB33F1"}

    def slots(self, make, protocol):
        """Quali centraline cercare; niente se l'auto non usa il CAN."""
        p, own = protocol[-1:], self.makes.get(make.strip().lower())
        if p and p in "68":
            return own or ALL11
        # A 29 bit le marche con un elenco loro tengono spesso altre centraline a 11 (Nissan, Renault); con "*" sarebbero troppe.
        return once([s for s in own or [] if wide(s.address) or len(own) < len(ALL11)] + ALL29) if p and p in "79" else []

    def car(self, make, model):
        """La tabella dell'auto, o None. Molti nomi (Kona, 500, Corsa) sono anche di auto a benzina: li' nessuno risponde."""
        a, b = make.strip().lower(), model.strip().lower()
        return next((c for c in self.cars if a and b and any(m == a and matches(b, n) and (not HYBRID.search(b) or HYBRID.search(n)) for m, n in c.names)), None)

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


def matches(model, name):
    if name[0] == "=":
        return model == name[1:]
    if name[0] == "^":
        return model.startswith(name[1:])
    return re.search(r"(^|[^\w]|_)" + re.escape(name), model) is not None


# Un'ibrida non ha la batteria dell'elettrica con lo stesso nome: le vale solo una tabella da ibrida.
HYBRID = re.compile(r"[iy]brid|\bm?hev\b|phev|plug|\bgte\b|\bt[4-8]\b|\bem[- ]?i\b|starship")
SHARED = re.compile(r"(ioniq|kona|niro|golf|up!?|500|208|corsa|zs|xc40)( .*)?")
ELECTRIC = re.compile(r"elet?[ckt]|(^|[\W\d_])e([\W\d_]|$)|\bb?ev\b|recharge|phev|plug|500e|ioniq [569]")


def surely(model):
    """Il nome basta a dire che e' elettrica?"""
    m = model.strip().lower()
    return not SHARED.fullmatch(m) or ELECTRIC.search(m) is not None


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
