"""Il protocollo dell'ELM327 e la decodifica delle risposte: le stesse regole di Elm327.kt, ObdDiag.kt e Psa.kt dell'app Android.

SOLA LETTURA: ogni comando passa da `allowed`, un elenco chiuso. Il mode 04 (cancella i codici) sta solo in `clear_codes`;
quelli che scrivono nella centralina o comandano attuatori non sono nel codice.
"""
import json
import re
import sys
import time
from collections import namedtuple
from pathlib import Path

import centraline

HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
COMMON = json.loads((HERE / "web/comuni.json").read_text(encoding="utf-8"))

PIDS = COMMON["pids"]
BY_ID = {p["id"]: p for p in PIDS}
STANDARD = [p for p in PIDS if not p["did"]]
EV_DID = 0x10000  # non e' un DID: valori della batteria di trazione, che si leggono con le tabelle di centraline.py
PSA_PIDS = [p for p in PIDS if 0 < p["did"] < EV_DID]
EV_PIDS = [p for p in PIDS if p["did"] == EV_DID]
TABLES = centraline.Tables(COMMON["units"], COMMON["ev"], COMMON["extra"], PIDS)
FAST = ("SPEED", "RPM", "LOAD", "THROTTLE", "MAP")
FREEZE = {p["pid"] & 0xFF: p for p in STANDARD}
# PID con piu' valori in una risposta: il primo ha il numero del PID, gli altri lo stesso piu' 0x100, 0x200...
SHARED = {r: [p for p in STANDARD if p["pid"] & 0xFF == r] for r in {p["pid"] & 0xFF for p in STANDARD if "bit" in p or p["pid"] > 0xFF}}
MONITOR_STATUS, MONITOR_TRIP, FUEL_TYPE, ODOMETER = 0x01, 0x41, 0x51, 0xA6

# ---- dati PSA ----
DID_RPM, DID_COOLANT = 0xD400, 0xD40A
LOG_ONLY = (0xD47D, 0xD429, 0xD521, 0xD43D, 0xD54B, 0xD526, 0xD422)
FAULTS, FAULT_MASK = "190209", 0x09
PSA_REQUESTS = {f"22{d:04X}" for d in (DID_RPM, DID_COOLANT, *LOG_ONLY, *(p["did"] for p in PSA_PIDS))} | {FAULTS}
PSA_MAKES = ("peugeot", "citroën", "citroen", "ds", "opel", "vauxhall")

# ---- comandi ammessi ----
PROTOCOLS = "687954321"  # CAN a 500 e 250 kbit, poi KWP, ISO 9141 e J1850
AT = {"ATZ", "ATE0", "ATL0", "ATS0", "ATH0", "ATH1", "ATSP0", "ATDPN", "ATDP", "ATRV", "ATSH6A8", "ATCRA688", "ATSH7DF", "ATAR", "ATCRA",
      "ATFCSH6A8", "ATFCSD30000A", "ATFCSM1", "ATFCSM0"} | {"ATTP" + p for p in PROTOCOLS}
# Quelle che si possono scrivere a mano nel terminale: solo letture, e niente che cambi le impostazioni dell'adattatore.
TERMINAL = {"ATRV", "ATDPN"}
READS = re.compile(r"01[0-9A-F]{2}|02[0-9A-F]{2}00|06[0-9A-F]{2}|03|07|0A|0902")


# Byte di risposta dei valori che si possono chiedere insieme (SAE J1979). Quelli di cui la lunghezza cambia da un'auto all'altra non ci sono.
SIZE = {**dict.fromkeys([*range(0x04, 0x0C), 0x0D, 0x0E, 0x0F, 0x11, *range(0x2C, 0x31), 0x33, *range(0x45, 0x4D), 0x52, 0x5A, 0x5B, 0x5C, 0x61, 0x62, 0x84, 0x8D, 0x8E], 1),
        **dict.fromkeys([0x0C, 0x10, *range(0x14, 0x1C), 0x1F, 0x21, 0x22, 0x23, 0x31, 0x32, *range(0x3C, 0x40), 0x42, 0x43, 0x44, 0x4D, 0x4E, 0x53, 0x54, 0x59, 0x5D, 0x5E, 0x63, 0x9E, 0xA2], 2),
        **dict.fromkeys([*range(0x24, 0x2C), *range(0x34, 0x3C), 0x9D], 4)}
GROUP = re.compile("01([0-9A-F]{2}){2,6}")
TOGETHER = 6  # quanti ne ammette la norma in una richiesta


def bare(cmd):
    return cmd.replace(" ", "").upper()


def allowed(cmd):
    c = bare(cmd)
    return c in AT or c in PSA_REQUESTS or READS.fullmatch(c) is not None or \
        GROUP.fullmatch(c) is not None and all(b in SIZE for b in hex_bytes(c[2:]))


def allowed_at(cmd, old=False):
    """In piu', ma solo mentre si parla a una centralina sola (Elm.at): indirizzi e letture delle tabelle."""
    if old:  # auto senza CAN: le sue richieste, e solo quelle
        return bare(cmd) in centraline.OLD_REQUESTS or bare(cmd) in TABLES.old_commands
    return bare(cmd) in TABLES.requests or bare(cmd) in TABLES.commands


class NoCar(OSError):
    """L'adattatore risponde, l'auto no."""


class AdapterState(Exception):
    """L'adattatore non conferma un'impostazione: non si sa piu' come risponde, si ricomincia da capo."""


# ---- esiti ----
OK, UNSUPPORTED, NO_ANSWER, FAILED = "ok", "unsupported", "no_answer", "failed"
Message = namedtuple("Message", "ecu bytes")
Reply = namedtuple("Reply", "messages outcome garbled refused", defaults=(False, False))

HEX = re.compile(r"[0-9A-F]+")
FRAME = re.compile(r"([0-9A-F]):([0-9A-F]+)")
SERVICE = re.compile(r"^(SEARCHING\.*|BUSINIT:?\.*(OK|ERROR)?)")
VOLTS = re.compile(r"([0-9]{1,2}\.[0-9]{1,2})V?")
VIN = re.compile(r"[A-HJ-NPR-Z0-9]{17}")
HEADER = {"CAN11": re.compile(r"7E[89A-F]([0-9A-F]{2})+"), "CAN29": re.compile(r"18DAF1([0-9A-F]{2})+")}


def hex_bytes(s):
    return [int(s[i:i + 2], 16) for i in range(0, len(s) // 2 * 2, 2)]


def number(data, signed=False):
    return int.from_bytes(bytes(data), "big", signed=signed)


def present(p, data):
    """Il primo byte dice quali sensori ci sono."""
    return "bit" not in p or bool(data and data[0] & p["bit"])


def value(p, data):
    """Il valore di [p] dai byte della risposta. I dati PSA usano tutti i byte che ci sono; «tutti FF» o fuori misura = non c'e'."""
    at = p.get("at", 0)
    if len(data) < at + p["bytes"] or not present(p, data):
        return None
    if not p.get("did"):
        data = data[at:at + p["bytes"]]
    elif all(b == 0xFF for b in data):
        return None
    if p["pid"] & 0xFF == 0x83 and all(b == 0xFF for b in data):  # NOx: sonda ancora fredda
        return None
    v = number(data, p["signed"]) * p["scale"] + p["offset"]
    return v if "range" not in p or p["range"][0] <= v <= p["range"][1] else None


def scales(limits, air):
    """Quanto moltiplicare certi valori: l'auto puo' dichiarare un massimo suo (PID 4F e 50; 0 = quello solito)."""
    out = {}
    if len(limits) >= 4:
        ratio, volts, current, pressure = limits[:4]
        for p in STANDARD:
            r, second = p["pid"] & 0xFF, p.get("at", 0) == 2
            top, usual = (pressure * 10, 255) if r == 0x0B else \
                (volts, 8) if 0x24 <= r <= 0x2B and second else (current, 128) if 0x34 <= r <= 0x3B and second else \
                (ratio, 2) if 0x24 <= r <= 0x2B or 0x34 <= r <= 0x3B else (0, 1)
            if top:
                out[p["id"]] = top / usual
    if air and air[0]:
        out["MAF"] = air[0] * 1000 / 65535
    return out


def split(text, asked):
    """{richiesta: byte} da "410D32 0C0BE0...", la risposta a piu' valori insieme; None se non torna tutto fino all'ultimo byte."""
    b, out = hex_bytes(text), {}
    i = 1
    while i < len(b):
        n = SIZE[b[i]] if b[i] in asked and b[i] not in out else 0
        if not n or i + 1 + n > len(b):
            return None
        out[b[i]] = b[i + 1:i + 1 + n]
        i += 1 + n
    return out if b[:1] == [0x41] and len(out) > 1 else None


def credible(p, v):
    """Falso per i numeri con cui una centralina dice «non lo so» senza usare tutti FF."""
    i = p["id"]
    if i == "SPEED":
        return v not in (192, 255)
    if i == "RPM":
        return v < 16000
    if i == "VOLTAGE":
        return 6 <= v <= 16.5
    return -40 < v < 200 if i in ("COOLANT", "INTAKE", "OIL", "AMBIENT") else True


def dtc(b1, b2):
    return f"{'PCBU'[b1 >> 6]}{b1 >> 4 & 3}{b1 & 15:X}{b2:02X}" if b1 or b2 else None


def bitmap(base, data):
    """PID presenti in una bitmap di 32 bit: il bit piu' alto e' base + 1."""
    return {base + i + 1 for i in range(32) if data[i // 8] & 0x80 >> i % 8} if len(data) >= 4 else set()


def has_header(line, kind):
    if kind in HEADER:
        return len(line) >= (7 if kind == "CAN11" else 12) and HEADER[kind].fullmatch(line) is not None
    if len(line) < 10 or not HEX.fullmatch(line):
        return False
    a, b = hex_bytes(line[:4])
    return b == 0x6B and a in (0x48, 0x41) or b == 0xF1 and a >= 0x80


def refusal(mode, b):
    """7F <mode> <motivo>: 78 = «aspetta»; 10-12, 31, 7E e 7F = non previsto."""
    if len(b) < 3 or b[0] != 0x7F or b[1] != mode:
        return None
    # A una centralina sola anche 13, 14, 33 e 80: c'e', ma cosi' non risponde (accesso protetto). Il 22 (condizioni) e' passeggero.
    return "no" if b[2] in (0x10, 0x11, 0x12, 0x31, 0x7E, 0x7F) or mode >= 0x19 and b[2] in (0x13, 0x14, 0x33, 0x80) else "wait" if b[2] == 0x78 else "other"


def reply(messages, garbled, refused, no_data, can):
    outcome = (OK if messages else FAILED if garbled else UNSUPPORTED if refused else (UNSUPPORTED if can else NO_ANSWER) if no_data else FAILED)
    return Reply(messages, outcome, bool(garbled and messages), refused)


def parse_headers(mode, lines, kind):
    """Righe con le intestazioni: ogni frame dice di che centralina e', anche se i messaggi arrivano intrecciati."""
    whole, open_, no_data, error = [], {}, False, False
    for line in lines:
        if line.startswith("NODATA"):
            no_data = True
            continue
        if not has_header(line, kind):
            error = True
            continue
        if kind == "BUS":
            b = hex_bytes(line)
            kwp = b[1] == 0xF1  # la lunghezza sta nei 6 bit bassi del primo byte, o a zero nel byte dopo
            start = 4 if kwp and b[0] & 0x3F == 0 else 3
            length = len(b) - 4 if not kwp else b[3] if start == 4 else b[0] & 0x3F
            if length < 1 or len(b) < start + length:
                error = True
            else:
                whole.append(Message(f"{b[2]:02X}", b[start:start + length]))
            continue
        ecu, b = (line[:3], hex_bytes(line[3:])) if kind == "CAN11" else (line[6:8], hex_bytes(line[8:]))
        what = b[0] >> 4
        if what == 0:
            if b[0] == 0 or len(b) < b[0] + 1:
                error = True
            else:
                whole.append(Message(ecu, b[1:b[0] + 1]))
        elif what == 1:
            if len(b) < 3:
                error = True
                continue
            if open_.pop(ecu, None):
                error = True  # il messaggio prima non e' mai finito
            open_[ecu] = {"length": (b[0] & 15) * 256 + b[1], "bytes": b[2:], "next": 1}
        elif what == 2:
            o = open_.get(ecu)
            if o is None or o["next"] % 16 != b[0] & 15:  # un frame perso: il messaggio non vale
                error = True
                open_.pop(ecu, None)
                continue
            o["bytes"] += b[1:]
            o["next"] += 1
            if len(o["bytes"]) >= o["length"]:
                whole.append(Message(ecu, o["bytes"][:o["length"]]))
                del open_[ecu]
        elif what != 3:  # 3 = controllo di flusso
            error = True
    error = error or bool(open_)
    refused, messages = False, []
    for m in whole:
        r = refusal(mode, m.bytes)
        if r is None:
            if m.bytes[0] == mode + 0x40:
                messages.append(m)
        refused |= r == "no"
        error |= r == "other"
    return reply(messages, error, refused, no_data, kind != "BUS")


def parse(mode, lines, can):
    """Righe senza intestazioni. Con due centraline che aspettano lo stesso frame non si sa di chi e': quei messaggi si scartano."""
    single, open_, lengths = [], [], []
    refused = no_data = error = False
    full = lambda o: o["length"] is not None and len(o["bytes"]) >= o["length"]
    for line in lines:
        if line.startswith("NODATA"):
            no_data = True
            continue
        f = FRAME.fullmatch(line)
        if f:
            index, b = int(f[1], 16), hex_bytes(f[2])
            waiting = [o for o in open_ if not full(o) and o["frames"] % 16 == index]
            if index == 0 and b[:1] == [mode + 0x40] and not waiting:
                open_.append({"length": lengths.pop(0) if lengths else None, "bytes": b, "frames": 1, "bad": False})
                continue
            if not waiting:
                error = True
                continue
            if len(waiting) > 1:
                for o in waiting:
                    o["bad"] = True
            waiting[0]["bytes"] += b
            waiting[0]["frames"] += 1
            continue
        if not HEX.fullmatch(line):  # "CANERROR", "BUFFERFULL", "?"...
            error = True
            continue
        if len(line) == 3:
            lengths.append(int(line, 16))
            continue
        b = hex_bytes(line)
        if b[:1] == [mode + 0x40]:
            single.append(Message("", b))
        else:
            r = refusal(mode, b)
            refused |= r == "no"
            error |= r == "other"
    good = [o for o in open_ if not o["bad"] and (o["length"] is None or full(o))]
    messages = single + [Message("", o["bytes"][:o["length"]]) for o in good]
    return reply(messages, len(good) < len(open_) or error, refused, no_data, can)


def code_list(outcome, codes=(), partial=False, ecus=()):
    """[ecus]: chi ha risposto, anche senza codici; con lo storico serve a dire che un codice non c'e' piu'."""
    return {"outcome": outcome, "codes": list(dict.fromkeys(codes)), "partial": partial, "ecus": sorted(set(ecus))}


def decode_codes(r, can):
    """Mode 03, 07 e 0A. CAN: dopo il mode c'e' quanti sono; altri protocolli: tre per messaggio, i posti vuoti a 0000."""
    if r.outcome != OK:
        return code_list(r.outcome)
    out, short = [], False
    for m in r.messages:
        data = m.bytes[1:]
        if can:
            count, data = (data[0] if data else 0) * 2, data[1:]
            short |= len(data) < count
            data = data[:count]
        out += [(c, m.ecu) for c in (dtc(*data[i:i + 2]) for i in range(0, len(data) // 2 * 2, 2)) if c]
    return code_list(OK, out, r.garbled or short, [m.ecu for m in r.messages])


UDS_WAIT = "7F1978"


def uds_codes(lines):
    """Servizio 19, tipo 02: 59 02, maschera, poi codice (2), tipo di guasto, stato. Restituisce elenco e dettaglio per il registro."""
    r = parse(0x19, lines, True)
    out, detail, short = [], [], r.garbled
    for m in r.messages:
        if len(m.bytes) < 3 or m.bytes[1] != 2:
            short = True
            continue
        rest = m.bytes[3:]
        for i in range(0, len(rest), 4):
            b = rest[i:i + 4]
            if len(b) < 4:
                short = True
                continue
            code = dtc(b[0], b[1])
            if code:
                detail.append(f"{code}-{b[2]:02X}/{b[3]:02X}")
                if b[3] & FAULT_MASK:
                    out.append((code, ""))
    if r.outcome != OK:
        head = next((hex_bytes(l[2:]) for l in lines if l.startswith("0:5902") and len(l) >= 12 and HEX.fullmatch(l[2:])), None)
        code = head and dtc(head[3], head[4])
        if code:
            return code_list(OK, [(code, "")], True), f"{code}, poi interrotta"
        # Aveva detto «aspetta»: la richiesta la conosce, e' la risposta che non e' arrivata.
        return code_list(FAILED if UDS_WAIT in lines and not r.refused else r.outcome), " ".join(lines)[:40]
    return code_list(OK, out, short), " ".join(detail)


COMMON_MONITORS = ("misfire", "fuel", "components")
SPARK = ("catalyst", "heated_catalyst", "evap", "secondary_air", "gpf_ac", "o2", "o2_heater", "egr")
COMPRESSION = ("nmhc", "nox", None, "boost", None, "exhaust_sensor", "particulate", "egr")


def readiness(ecu, d, diesel=None):
    """Byte A-D dei PID 01 e 41: controlli sulle emissioni previsti e completati."""
    if len(d) < 4:
        return None
    if diesel is None:
        diesel = bool(d[1] & 8)
    done = [(m, not d[1] & 0x10 << i) for i, m in enumerate(COMMON_MONITORS) if d[1] & 1 << i]
    done += [(m, not d[3] & 1 << i) for i, m in enumerate(COMPRESSION if diesel else SPARK) if m and d[2] & 1 << i]
    return {"ecu": ecu, "diesel": diesel, "done": done}


def self_tests(m):
    """Mode 06 su CAN: blocchi di 9 byte (MID, TID, unita', valore, minimo, massimo)."""
    out, d = [], m.bytes[1:]
    for i in range(0, len(d) // 9 * 9, 9):
        b = d[i:i + 9]
        unit, raw = b[2], [b[3] * 256 + b[4], b[5] * 256 + b[6], b[7] * 256 + b[8]]
        v, low, high = (n - 0x10000 if unit >= 0x80 and n >= 0x8000 else n for n in raw)
        uas = COMMON["uas"].get(str(unit))
        out.append({"ecu": m.ecu, "mid": b[0], "tid": b[1], "unit": uas and uas[1], "scale": uas and uas[0],
                    "result": "not_run" if not any(raw) else "ok" if low <= v <= high else "bad",
                    "raw": raw, "values": uas and [n * uas[0] + uas[2] for n in (v, low, high)]})
    return out


def psa_applies(make, protocol):
    """Vale la pena di chiedere: marca del gruppo e CAN a 11 bit e 500 kbit/s."""
    return make.strip().lower() in PSA_MAKES and protocol.endswith("6")


def psa_verified(coolant, rpm, psa_coolant, psa_rpm):
    """La tabella vale per questa centralina? Liquido e giri devono dire la stessa cosa nei due modi."""
    if psa_coolant and len(psa_coolant) == 2 and coolant is not None:
        return abs(number(psa_coolant, True) - coolant) <= 8
    # A motore spento zero e zero non provano niente.
    return bool(psa_rpm) and len(psa_rpm) == 2 and rpm is not None and rpm > 300 and abs(number(psa_rpm) - rpm) <= 250


# Da provare se l'auto dice di non avere nessun valore.
USUAL = (0x01, 0x04, 0x05, 0x0B, 0x0C, 0x0D, 0x0F, 0x10, 0x11, 0x2F, 0x42, 0x46)


def protocol_by_name(name):
    """Da "AUTO,ISO15765-4(CAN11/500)" al numero; None se non si riconosce."""
    if "15765" in name:
        return next((n for t, n in (("29/250", "9"), ("11/250", "8"), ("29/500", "7"), ("11/500", "6")) if t in name), None)
    if "14230" in name:
        return "5" if "FAST" in name else "4"
    return next((n for t, n in (("PWM", "1"), ("VPW", "2"), ("9141", "3")) if t in name), None)


class Elm:
    """[port]: open(), close(), read(attesa) -> byte arrivati (b"" se niente), write(byte); OSError se il canale cade."""

    def __init__(self, port):
        self.port, self.version, self.protocol = port, "", ""
        self.headers = self.headers_refused = self.volts_refused = self.psa_address = False
        self.protocol_unknown = False  # senza sapere se e' CAN i codici non si leggono: a indovinare se ne inventano
        self.target = None  # le richieste vanno (o forse vanno) solo a questa centralina
        self.shared = -1, [], set()
        self.together = False  # piu' valori in una richiesta: solo su CAN, finche' auto e adattatore rispondono bene
        self.single, self.good, self.bad = set(), 0, 0  # valori che da' una centralina sola; richieste insieme riuscite e no
        self.scales, self.rank = {}, {}  # massimi dichiarati dall'auto; quanti valori ha ogni centralina

    @property
    def is_can(self):
        return self.protocol[-1:] in tuple("6789ABC")

    def init(self):
        self._settle()
        reset = self.send("ATZ", 4)
        self.version = next((l for l in reset if "ELM" in l), reset[-1] if reset else "")
        # Senza OK la risposta era di un comando prima (un saluto arrivato tardi): le altre sarebbero tutte spostate di uno.
        for _ in range(3):
            if any("OK" in l for l in self.send("ATE0", 2)):
                break
            self._settle()
        for cmd in ("ATL0", "ATS0", "ATH0", "ATSP0"):
            self.send(cmd, 2)

    def _settle(self):
        """Butta quello che l'adattatore manda da se' appena collegato (certi Wi-Fi e Bluetooth salutano), fino al prompt o a 0,3 s."""
        end = time.monotonic() + 0.3
        while (left := end - time.monotonic()) > 0:
            if b">" in self.port.read(left):
                return

    def _find_protocol(self):
        """Il numero del protocollo; certi cloni non lo sanno (ATDPN: "0" o "?"), ma il nome si'."""
        def ask(cmd):
            try:
                return self.send(cmd, 2)
            except OSError:
                return []
        found = next((l for l in ask("ATDPN") if re.fullmatch("A?[1-9A-C]", l)), "") or next(filter(None, map(protocol_by_name, ask("ATDP"))), "")
        self.protocol_unknown = not found
        return found

    def supported(self):
        """PID che l'auto dice di avere. La prima richiesta fa partire la ricerca del protocollo; vuoto se l'auto non risponde."""
        out, empty = set(), False
        self.single = set()
        for base in range(0, 0xC0, 0x20):
            if base and base not in out:
                break
            data = self.mode01(base, 3 if base else 15)
            if not data:
                break
            for b in data:
                empty |= not base and len(b) >= 4
                out |= bitmap(base, b)
            maps = sorted((bitmap(base, b) for b in data), key=len)
            self.single |= maps[-1].difference(*maps[:-1])
        if out or empty:
            self.protocol = self._find_protocol()
        self.together = self.is_can
        if empty and not out:  # certe auto rispondono con l'elenco vuoto ma i valori li danno: si provano i soliti
            out = {p for p in USUAL if any(self.mode01(p, 2))}
        first = lambda pid: next((b for b in self.mode01(pid, 2) if any(b)), []) if pid in out else []
        self.scales = scales(first(0x4F), first(0x50))
        for request, some in SHARED.items():  # di ognuno solo i sensori che l'auto ha
            if request in out:
                data = self.mode01(request, 2) if any("bit" in p for p in some) else []
                for p in some:
                    good = "bit" not in p or any(present(p, b) for b in data)
                    out = out | {p["pid"]} if good else out - {p["pid"]}
        return out

    def supported_one_by_one(self):
        """Certi cloni con la ricerca automatica non trovano l'auto: i protocolli uno per uno. E' lunga."""
        for p in PROTOCOLS:
            if "OK" not in self.send("ATTP" + p, 2):
                continue
            try:
                found = self.supported()
            except NoCar:
                continue
            if found:
                if self.protocol_unknown:
                    self.protocol, self.protocol_unknown = p, False
                return found
        self.send("ATSP0", 2)
        return set()

    def read(self, p):
        request = p["pid"] & 0xFF
        # Piu' valori nella stessa risposta: finche' se ne leggono di diversi non la si richiede.
        if request != self.shared[0] or p["pid"] in self.shared[2]:
            self.shared = request, self._best(p, self.mode01(request, 2)), set()
        self.shared[2].add(p["pid"])
        v = next((v for b in self.shared[1] if (v := value(p, b)) is not None), None)
        return self._scaled(p, v)

    def _easy_one(self, p):
        r = p["pid"] & 0xFF
        return self.together and r in self.single and r in SIZE

    def cost(self, pids):
        """Quante richieste servono per leggerli."""
        easy = {p["pid"] & 0xFF for p in pids if self._easy_one(p)}
        return -(-len(easy) // TOGETHER) + len({p["pid"] & 0xFF for p in pids if not self._easy_one(p)})

    def some(self, first, slow, at, extra):
        """I valori lenti di questo giro, da [at] in poi: insieme ne entrano molti di piu' nello stesso tempo."""
        out, limit = [], self.cost(first) + (extra - 1 if self.together else extra)
        for i in range(len(slow)):
            if self.cost(first + out + [slow[(at + i) % len(slow)]]) > limit:
                break
            out.append(slow[(at + i) % len(slow)])
        return out

    def read_all(self, pids):
        """[(valore, numero o None)], con meno richieste che si puo'."""
        requests, got = list(dict.fromkeys(p["pid"] & 0xFF for p in pids if self._easy_one(p))), {}
        for i in range(0, len(requests), TOGETHER):
            some = requests[i:i + TOGETHER]
            if len(some) > 1 and self.together:
                got |= self._group(some)
        return [(p, self._scaled(p, value(p, got[r])) if (r := p["pid"] & 0xFF) in got else self.read(p)) for p in pids]

    def _group(self, some):
        try:
            lines = [l for l in self.send("01" + "".join(f"{r:02X}" for r in some), 2) if not l.startswith("NODATA")]
        except OSError:
            self.bad += 1
            raise
        whole = self.joined(lines) if len(lines) > 1 and all(len(l) == 3 or l[1:2] == ":" for l in lines) else lines
        out = split(whole[0], some) if len(whole) == 1 and HEX.fullmatch(whole[0]) else None
        if out is None:
            self.bad += 1
            self.together = self.bad <= 2 + self.good // 20
            return {}
        self.good += 1
        self.single -= set(some) - set(out)  # chi manca si chiede da solo
        return out

    def _scaled(self, p, v):
        return None if v is None else v * self.scales.get(p["id"], 1)

    def _best(self, p, data):
        """Se piu' centraline danno valori diversi (ibride): per la velocita' il piu' alto, per il resto quella del motore."""
        have = [(v, b) for b in data if (v := value(p, b)) is not None]
        if len(have) < 2:
            return data
        good = [x for x in have if credible(p, x[0])] or have
        numbers = [v for v, _ in good]
        if p["id"] == "SPEED":
            good.sort(key=lambda x: -x[0])
        elif max(numbers) - min(numbers) > max(3, 0.1 * max(map(abs, numbers))):
            good = self._engine_first(p) or good
        return [b for _, b in good]

    def _engine_first(self, p):
        """La stessa richiesta con le intestazioni: prima la centralina che ha piu' valori, che e' sempre quella del motore."""
        try:
            self._headers_on()
            if not self.headers:
                return []
            if not self.rank:
                for base in (0x00, 0x20, 0x40, 0x60):
                    more = False
                    for m in self.request(1, f"01{base:02X}").messages:
                        if m.bytes[1] == base:
                            some = bitmap(base, m.bytes[2:])
                            self.rank[m.ecu] = self.rank.get(m.ecu, 0) + len(some)
                            more |= base + 0x20 in some
                    if not more:
                        break
            request = p["pid"] & 0xFF
            got = [(m.ecu, value(p, m.bytes[2:]), m.bytes[2:]) for m in self.request(1, f"01{request:02X}").messages if m.bytes[1] == request]
            return [(v, b) for _, v, b in sorted(got, key=lambda x: (-self.rank.get(x[0], 0), x[0])) if v is not None and credible(p, v)]
        finally:
            try:
                self._headers_off()
            except AdapterState as x:
                raise OSError(str(x))

    def read_byte(self, pid):
        return next((b[0] for b in self.mode01(pid, 2) if b), None)

    def odometer(self, supported):
        """Chilometri totali dal PID A6, se l'auto lo dichiara (poche, quasi tutte dal 2019)."""
        b = next((b for b in self.mode01(ODOMETER, 2) if len(b) >= 4), None) if ODOMETER in supported else None
        return b and number(b[:4]) / 10

    def adapter_volts(self):
        """Tensione misurata dall'adattatore sulla presa; None se non la sa dire (poi non si richiede)."""
        if self.volts_refused or self.headers or self.psa_address or self.target:
            return None
        try:
            v = next((float(m[1]) for m in map(VOLTS.fullmatch, self.send("ATRV", 1)) if m), None)
        except OSError:
            v = None
        self.volts_refused = v is None
        return v

    def monitor_status(self):
        """(spia accesa, numero di codici) di tutte le centraline; None se non risponde."""
        a = [b[0] for b in self.mode01(MONITOR_STATUS, 2) if b]
        return (any(x & 0x80 for x in a), sum(x & 0x7F for x in a)) if a else None

    # ---- diagnosi ----

    def diagnosis(self, block):
        """Con le intestazioni ogni risposta dice di chi e'. Alla fine si torna sempre ad ATH0, anche con un errore."""
        try:
            self._headers_on()
            return block()
        finally:
            self._headers_off()

    def plain(self, block):
        """Letture normali in mezzo alla diagnosi."""
        was = self.headers
        self._headers_off()
        block()
        if was:
            self._headers_on()

    def _ok(self, cmd):
        try:
            return "OK" in self.send(cmd, 2)
        except OSError:
            return False

    def _headers_on(self):
        if self.headers or self.headers_refused:
            return
        self.headers = True  # da subito: se la risposta si perde potrebbero essere accese
        said = self.send("ATH1", 2)
        if "OK" not in said:
            if said == ["?"]:  # comando sconosciuto: di sicuro sono rimaste spente
                self.headers = False
            self._headers_off()
            self.headers_refused = True

    def _headers_off(self):
        # Due tentativi: dopo un timeout il primo comando puo' solo interrompere la risposta di prima.
        if self.headers:
            if not (self._ok("ATH0") or self._ok("ATH0")):
                raise AdapterState("l'adattatore non conferma ATH0")
            self.headers = False

    def request(self, mode, cmd):
        wait = f"7F{mode:02X}78"
        for _ in range(3):
            lines = self.send(cmd, 5)
            if any(l.startswith("UNABLETOCONNECT") for l in lines):
                raise NoCar("l'auto non risponde")
            # Solo «aspetta» e poi piu' niente: l'adattatore ha smesso di ascoltare, si richiede.
            if not any(wait in l for l in lines) or any(wait not in l and not l.startswith("NODATA") for l in lines):
                break
        kind = {"7": "CAN29", "9": "CAN29"}.get(self.protocol[-1:], "CAN11" if self.is_can else "BUS")
        # Intestazioni accese ma non stampate: un clone che dice OK a tutto.
        if self.headers and any(has_header(l, kind) or l.startswith("NODATA") for l in lines):
            return parse_headers(mode, lines, kind)
        return parse(mode, lines, self.is_can)

    def codes(self, mode):
        """3 memorizzati, 7 in attesa, 10 permanenti (solo CAN)."""
        if self.protocol_unknown:
            return code_list(FAILED)
        if mode == 10 and not self.is_can:
            return code_list(UNSUPPORTED)
        return decode_codes(self.request(mode, f"{mode:02X}"), self.is_can)

    def freeze_frames(self, breathe=lambda: None):
        """Valori salvati quando la centralina ha memorizzato un codice (mode 02)."""
        out = lambda outcome, frames=(), partial=False: {"outcome": outcome, "frames": list(frames), "partial": partial}
        data = lambda r, pid: [Message(m.ecu, m.bytes[3:]) for m in r.messages if len(m.bytes) > 3 and m.bytes[1] == pid]
        first = self.request(2, "020200")
        if first.outcome != OK:  # nessuna risposta: certe auto fanno cosi' quando non c'e' niente di salvato
            return out(NO_ANSWER if first.outcome == UNSUPPORTED and not first.refused else first.outcome)
        frames = [{"ecu": m.ecu, "code": c, "values": {}} for m in data(first, 2) if len(m.bytes) >= 2 and (c := dtc(*m.bytes[:2]))]
        by = {f["ecu"]: f for f in frames}
        if len(by) < len(frames):  # due centraline e nessun modo di dire di chi e' un valore: solo i codici
            return out(OK, frames, True)
        if not frames:
            return out(OK, partial=first.garbled)
        partial, have = first.garbled, set()
        for base in (0x00, 0x20, 0x40):
            if base and base not in have:
                break
            breathe()
            r = self.request(2, f"02{base:02X}00")
            partial |= r.outcome == FAILED
            for m in data(r, base):
                have |= bitmap(base, m.bytes)
        for pid, p in FREEZE.items():
            if pid not in have:
                continue
            breathe()
            r = self.request(2, f"02{pid:02X}00")
            partial |= r.outcome == FAILED
            for m in data(r, pid):
                v = value(p, m.bytes)
                if m.ecu in by and v is not None:
                    by[m.ecu]["values"].setdefault(pid, v * self.scales.get(p["id"], 1))
        return out(OK, frames, partial)

    def readiness(self, pid, diesel=None):
        r = self.request(1, f"01{pid:02X}")
        ecus = [x for m in r.messages if len(m.bytes) > 2 and m.bytes[1] == pid and (x := readiness(m.ecu, m.bytes[2:], diesel))]
        return {"outcome": r.outcome if r.outcome != OK else OK if ecus else FAILED, "ecus": ecus, "partial": r.garbled}

    def self_tests(self, breathe=lambda: None):
        """Test interni (mode 06), solo CAN: una richiesta per ogni controllo dichiarato."""
        out = lambda outcome, tests=(), partial=False: {"outcome": outcome, "tests": list(tests), "partial": partial}
        if not self.is_can:
            return out(UNSUPPORTED)
        mids, partial, tests = set(), False, []
        for base in range(0, 0x100, 0x20):
            if base and base not in mids:
                break
            if base:
                breathe()
            r = self.request(6, f"06{base:02X}")
            if not base and r.outcome != OK:
                return out(r.outcome)
            partial |= r.outcome == FAILED or r.garbled
            for m in r.messages:
                if len(m.bytes) >= 6 and m.bytes[1] == base:
                    mids |= bitmap(base, m.bytes[2:])
        for mid in sorted(m for m in mids if m % 0x20):
            breathe()
            r = self.request(6, f"06{mid:02X}")
            partial |= r.outcome == FAILED or r.garbled
            tests += [t for m in r.messages for t in self_tests(m) if t["mid"] == mid]
        return out(OK, tests, partial)

    def vin(self):
        """Numero di telaio (mode 09 PID 02), o None."""
        assert not self.headers
        lines = self.send("0902", 5)
        if any(l.startswith(("NODATA", "UNABLETOCONNECT")) for l in lines):
            return None
        # Piu' centraline insieme: senza sapere di chi e' ogni pezzo ne verrebbe un telaio inventato.
        if sum("490201" in l for l in lines) > 1:
            return self._vin_by_ecu()
        data = ""
        for l in lines:
            if not re.fullmatch(r"([0-9A-F]:)?[0-9A-F]+", l) or len(l) <= 3 and ":" not in l:
                continue
            h = l.split(":")[-1]
            data += h[6:] if h.startswith("4902") else h
        return self._vin_in(hex_bytes(data))

    @staticmethod
    def _vin_in(data):
        m = VIN.search("".join(chr(b) for b in data if 0x30 <= b <= 0x39 or 0x41 <= b <= 0x5A))
        return m and m[0]

    def _vin_by_ecu(self):
        """Il telaio della prima centralina che lo da' intero. Fuori dal CAN sono cinque messaggi: senza intestazioni non si sa di chi."""
        found = self.diagnosis(lambda: self.request(9, "0902")).messages
        by = {}
        for i, m in enumerate(found):
            if self.is_can or m.ecu:
                by.setdefault(i if self.is_can else m.ecu, []).extend(m.bytes[3:])
        return next(filter(None, map(self._vin_in, by.values())), None)

    # ---- dati PSA ----

    def psa(self, block):
        """Le richieste vanno a 6A8 e si ascolta solo 688; alla fine si torna sempre a quelle standard. False se l'adattatore non sa farlo."""
        assert not self.headers
        self.psa_address = True  # da subito: se la risposta si perde l'indirizzo potrebbe essere cambiato
        try:
            if not all("OK" in self.send(c, 2) for c in ("ATSH6A8", "ATCRA688")):
                return False
            block()
            return True
        finally:
            for _ in range(2):
                if self._ok("ATSH7DF") and (self._ok("ATAR") or self._ok("ATCRA")):
                    self.psa_address = False
                    break
            else:
                raise AdapterState("l'adattatore non torna alle richieste standard")

    def psa_read(self, did):
        prefix = f"62{did:04X}"
        lines = self.send(f"22{did:04X}", 2)
        if any(l.startswith("UNABLETOCONNECT") for l in lines):
            raise NoCar("l'auto non risponde")
        return next((hex_bytes(l[6:]) for l in lines if l.startswith(prefix) and len(l) > 6 and len(l) % 2 == 0 and HEX.fullmatch(l)), None)

    def psa_faults(self):
        """Guasti della centralina motore PSA. Per una risposta lunga l'adattatore deve dire «continua» proprio a 6A8."""
        manual = False
        try:
            if all("OK" in self.send(c, 2) for c in ("ATFCSH6A8", "ATFCSD30000A")):
                manual = True
                manual = "OK" in self.send("ATFCSM1", 2)
            for _ in range(3):
                lines = self.send(FAULTS, 5)
                if any(l.startswith("UNABLETOCONNECT") for l in lines):
                    raise NoCar("l'auto non risponde")
                # «Aspetta» e poi piu' niente: l'adattatore ha smesso di ascoltare, si richiede.
                if UDS_WAIT not in lines or any(l != UDS_WAIT and not l.startswith("NODATA") for l in lines):
                    break
            return uds_codes(lines)
        finally:
            if manual and not self._ok("ATFCSM0") and not self._ok("ATFCSM0"):
                raise AdapterState("l'adattatore non torna al controllo di flusso automatico")

    # ---- una centralina alla volta (sola lettura) ----

    def choose(self, p):
        """Protocollo di un'elettrica che non risponde alle richieste standard: ATDPN non l'ha detto."""
        if "OK" not in self.send("ATTP" + p, 2):
            return False
        self.protocol = p
        return True

    def at(self, a, block):
        """Letture alla sola centralina [a]; alla fine si torna sempre alle richieste standard. None se l'adattatore non sa farlo."""
        assert not self.headers and not self.psa_address and not self.target
        base = self.protocol[-1:]
        if centraline.old(a):
            return self._at_old(a, base, block) if base in centraline.OLD_HEAD else None
        if not base or base not in "6789":
            return None
        # Certe auto parlano a 11 e a 29 bit sugli stessi fili.
        other = {"6": "7", "8": "9"}.get(base) if centraline.wide(a) else {"7": "6", "9": "8"}.get(base)
        self.target = a  # da subito: se la risposta si perde l'indirizzo potrebbe essere cambiato
        try:
            if not all("OK" in self.send(c, 2) for c in (["ATTP" + other] if other else []) + centraline.turn_on(a) + centraline.flow(a) + ["ATFCSM1"]):
                return None
            return block()
        finally:
            self._leave(a, base, other)

    def _leave(self, a, base, switched):
        for _ in range(2):
            # Tutti, anche se uno non riesce: chi non conosce ATFCSM non l'ha neanche acceso.
            done = [self._ok("ATFCSM0"), not a.ext or self._ok("ATCEA"), not centraline.wide(a) or self._ok("ATCP18"), not switched or self._ok("ATTP" + base),
                    self._ok("ATSHDB33F1" if base in "79" else "ATSH7DF"), self._ok("ATAR") or self._ok("ATCRA")]
            if all(done):
                self.target = None
                return
        raise AdapterState("l'adattatore non torna alle richieste standard")

    # Senza CAN l'adattatore apre il collegamento con la centralina da se', alla prima richiesta, con l'indirizzo dell'intestazione (avvio rapido)
    # o di ATIIA (avvio lento). Prima si chiude quello di prima, se no il nuovo non partirebbe.

    def _turn_old(self, a, base):
        """L'adattatore parla alla centralina [a]? ISO 9141 non ha un modo di chiamarne una sola: si prova l'avvio rapido del KWP."""
        setup = (["ATTP5"] if base == "3" else [] if self._ok("ATPC") else ["ATTP" + base]) + centraline.turn_on(a) + ([f"ATIIA{a.tx[2:4]}"] if base == "4" else [])
        return all("OK" in self.send(c, 2) for c in setup)

    def _at_old(self, a, base, block):
        self.target = a
        try:
            self._ok("ATAL")  # risposte piu' lunghe di 7 byte; chi non lo conosce le taglia, e si vede
            return block() if self._turn_old(a, base) else None
        finally:
            self._leave_old(base)

    def _leave_old(self, base):
        for _ in range(2):
            self._ok("ATPC")
            if all([self._ok("ATTP" + base), self._ok("ATSH" + centraline.OLD_STANDARD[base]), base != "4" or self._ok("ATIIA33")]):
                self.target = None
                break
        else:
            raise AdapterState("l'adattatore non torna alle richieste standard")
        if base in "345":
            self.send("0100", 10)  # il collegamento col motore si riapre adesso, con calma: le letture dopo hanno attese brevi

    def ask(self, cmd):
        """Risposta della centralina di [at]; «aspetta» (7F .. 78) e poi niente: si richiede."""
        assert self.target
        wait = f"7F{cmd[:2]}78"
        for _ in range(3):
            lines = self.send(cmd, 10 if centraline.old(self.target) else 5)
            if f"7F{cmd[:2]}21" in lines:  # occupata
                time.sleep(0.3)
                continue
            if wait not in lines or any(l != wait and not l.startswith("NODATA") for l in lines):
                break
        self.answered = any(l.startswith("7F" + cmd[:2]) for l in lines)  # anche un rifiuto passeggero dice che c'e'
        return parse(int(cmd[:2], 16), lines, not centraline.old(self.target))

    def _easy(self, a):
        """Si prova senza cambiare altro che l'indirizzo: no per le BMW (indirizzo nel messaggio) e per chi parla con un altro numero di bit."""
        return not a.ext and centraline.wide(a) == (self.protocol[-1:] in ("7", "9"))

    def present_units(self, slots):
        """Quali rispondono: un solo ritorno alle richieste standard per tutto il gruppo. Quelle che da qui non si provano ([_easy]) si danno per presenti."""
        assert not self.headers and not self.psa_address and not self.target
        if slots and centraline.old(slots[0].address):
            return self._present_old(slots)
        direct, extended = [s for s in slots if self._easy(s.address)], [s for s in slots if not self._easy(s.address)]
        out = []
        if not direct:
            return extended
        try:
            for s in direct:
                self.target = s.address
                if all("OK" in self.send(c, 2) for c in centraline.turn_on(s.address)) and \
                        any(l.startswith(("7F19", "5902", "0:59")) for l in self.send(centraline.FAULTS, 5)):
                    out.append(s)
        finally:
            self._leave(direct[-1].address, self.protocol[-1:], None)
        return out + extended

    def _present_old(self, slots):
        out, base = [], self.protocol[-1:]
        cmd = centraline.OLD_FAULTS[base][0]
        heads = "7F" + cmd[:2], f"{int(cmd[:2], 16) + 0x40:02X}"
        try:
            for s in slots:
                self.target = s.address
                if self._turn_old(s.address, base) and any(l.startswith(heads) for l in self.send(cmd, 10)):
                    out.append(s)
        finally:
            self._leave_old(base)
        return out

    def _unit_old(self, slot):
        """Come [unit], senza CAN: le richieste sono di prima dell'UDS, e la prima che la centralina accetta basta."""
        base = self.protocol[-1:]

        def block():
            there = False
            for cmd in centraline.OLD_FAULTS[base]:
                r = self.ask(cmd)
                there |= self.answered or bool(r.messages) or r.refused
                if not there and r.outcome != FAILED:
                    return None
                if r.outcome != UNSUPPORTED:
                    break
            faults, short = [], r.garbled
            for m in r.messages:
                if base in "345":
                    n, data = (m.bytes[1] if len(m.bytes) > 1 else 0) * 3, m.bytes[2:]
                    short |= len(data) < n or len(m.bytes) < 2
                    some = [(*data[i:i + 2], centraline.old_status(data[i + 2])) for i in range(0, min(len(data), n) // 3 * 3, 3)]
                else:  # GM: un codice e il suo stato per messaggio, l'ultimo a zero; Ford: tre codici, i posti vuoti a zero
                    data = m.bytes[1:3] if base == "2" else m.bytes[1:]
                    some = [(*data[i:i + 2], 0x08) for i in range(0, len(data) // 2 * 2, 2)]
                faults += [(c, s) for high, low, s in some if (c := dtc(high, low))]
            info = {}
            for cmd, did in centraline.OLD_INFO.items() if base in "345" else ():
                b = next((m.bytes for m in self.ask(cmd).messages if len(m.bytes) > 2 and m.bytes[1] == int(cmd[2:], 16)), None)
                t = b and centraline.text(b[2:])
                if t:
                    info[did] = t
            if r.outcome == FAILED and not there and not info:
                return None
            return {"address": centraline.short(slot.address), "kind": slot.kind, "outcome": r.outcome,
                    "faults": [{"code": c, "type": 0, "status": s} for c, s in dict.fromkeys(faults)], "partial": short, "info": info}
        return self.at(slot.address, block)

    def unit(self, slot):
        """Guasti e nome del ricambio della centralina; None se a quell'indirizzo non c'e' nessuno."""
        if centraline.old(slot.address):
            return self._unit_old(slot)

        def block():
            r = self.ask(centraline.FAULTS)
            if not r.messages and not r.refused and r.outcome != FAILED:
                return None
            info, there = {}, self.answered
            for did in centraline.INFO:
                b = next((m.bytes for m in self.ask(f"22{did:04X}").messages if len(m.bytes) > 3 and number(m.bytes[1:3]) == did), None)
                t = b and centraline.text(b[3:])
                if t:
                    info[f"{did:04X}"] = t
            if r.outcome == FAILED and not info and not there and not self._easy(slot.address):  # un disturbo e nient'altro
                return None
            good = [m.bytes for m in r.messages if len(m.bytes) >= 3 and m.bytes[1] == 2]
            four = [b[i:i + 4] for b in good for i in range(3, len(b) - 3, 4)]
            faults = list(dict.fromkeys((c, b[2], b[3]) for b in four if b[3] & centraline.MASK and (c := dtc(b[0], b[1]))))
            return {"address": centraline.short(slot.address), "kind": slot.kind, "outcome": FAILED if r.outcome == OK and not good else r.outcome,
                    "faults": [{"code": c, "type": t, "status": s} for c, t, s in faults], "partial": r.garbled or any((len(b) - 3) % 4 for b in good), "info": info}
        return self.at(slot.address, block)

    def ev(self, read):
        """Valori di una richiesta della batteria di trazione, solo dentro [at]."""
        echo = [int(read.cmd[:2], 16) + 0x40] + hex_bytes(read.cmd[2:])
        data = next((m.bytes[len(echo):] for m in self.ask(read.cmd).messages if m.bytes[:len(echo)] == echo), None)
        out = {}
        for f in read.fields if data is not None else []:
            # Lo stesso valore puo' avere piu' formati: vale il primo che da' un numero credibile.
            if f.id not in out and (v := TABLES.decode(f, data)) is not None:
                out[f.id] = v
        return out

    def cells(self, some, go=lambda: True):
        """{numero: volt} delle celle di una centralina."""
        def block():
            out = {}
            for cmd in dict.fromkeys(c.cmd for c in some):
                if not go():
                    break
                mine = [c for c in some if c.cmd == cmd]
                echo = [int(cmd[:2], 16) + 0x40] + hex_bytes(cmd[2:])
                data = next((m.bytes[len(echo):] for m in self.ask(cmd).messages if m.bytes[:len(echo)] == echo), None)
                if data is None and not out and mine[0].first > 3:
                    break  # le prime non ci sono: non e' quest'auto
                for c in mine if data is not None else []:
                    for i in range(c.count):
                        f = centraline.Field("EV_CELL_MAX", c.bit + i * c.step, c.length, c.scale, c.add, False, False)
                        if (v := TABLES.decode(f, data)) is not None:
                            out[c.first + i] = v
            return out
        return self.at(some[0].address, block) or {}

    # ---- basso livello ----

    def mode01(self, pid, timeout):
        assert not self.headers
        prefix = f"41{pid:02X}"
        lines = self.send(f"01{pid:02X}", timeout)
        if any(l.startswith("UNABLETOCONNECT") for l in lines):
            raise NoCar("l'auto non risponde")
        found = [hex_bytes(l[4:]) for l in lines + self.joined(lines) if l.startswith(prefix) and HEX.fullmatch(l)]
        # Tutti FF e' «non disponibile»: se un'altra centralina ha il valore, vale quello.
        return sorted(found, key=lambda b: len(b) > 0 and all(x == 0xFF for x in b))

    @staticmethod
    def joined(lines):
        """Le risposte lunghe arrivano a pezzi ("00C", "0:4170...", "1:..."): qui una riga sola. Due intrecciate si lasciano perdere."""
        size = [int(l, 16) for l in lines if len(l) == 3 and HEX.fullmatch(l)]
        parts = [l for l in lines if l[1:2] == ":"]
        if len(size) != 1 or any(p[0] != f"{i % 16:X}" for i, p in enumerate(parts)):
            return []
        text = "".join(p[2:] for p in parts)
        return [text[:size[0] * 2]] if len(text) >= size[0] * 2 else []

    def send(self, cmd, timeout):
        """Righe della risposta senza spazi, eco e messaggi di servizio."""
        if not (allowed(cmd) or self.target and allowed_at(cmd, centraline.old(self.target))):
            raise ValueError(f"Comando OBD non ammesso (sola lettura): {cmd!r}")
        return self._exchange(cmd, timeout)

    def clear_codes(self):
        """Mode 04: l'unico comando che cambia qualcosa nell'auto. Lo chiama solo obd.py dopo la doppia conferma, ad auto ferma."""
        assert not self.headers
        lines = self._exchange("04", 5)
        done = any(l.startswith("44") for l in lines)
        if not any(l.startswith("7F0478") for l in lines) and not (done and any(l.startswith("7F04") for l in lines)):
            return done
        # «Aspetta», o una conferma e un'altra rifiuta: il comando non si ripete, lo dicono i codici riletti.
        time.sleep(1)
        r = self.diagnosis(lambda: self.codes(3))
        return r["outcome"] == OK and not r["partial"] and not r["codes"]

    def _exchange(self, cmd, timeout):
        echo = bare(cmd)
        # Una richiesta standard non va mai alla sola centralina PSA, e viceversa.
        right = echo in (centraline.OLD_REQUESTS if centraline.old(self.target) else TABLES.requests) if self.target else echo in PSA_REQUESTS if self.psa_address else \
            echo[:2] == "01" or echo not in PSA_REQUESTS | TABLES.requests | centraline.OLD_REQUESTS
        assert echo.startswith("AT") or right, f"{cmd} all'indirizzo sbagliato"
        while self.port.read(0):  # avanzi di una risposta arrivata in ritardo
            pass
        self.port.write(cmd.encode("ascii") + b"\r")
        text, end = "", time.monotonic() + timeout
        while ">" not in text:
            left = end - time.monotonic()
            if left <= 0:
                raise OSError(f"nessuna risposta a {cmd}")
            text += "".join(chr(b) for b in self.port.read(min(left, 0.2)) if b in (10, 13) or 32 <= b <= 126)
        lines = (SERVICE.sub("", bare(l), count=1) for l in re.split(r"[\r\n]", text[:text.index(">")]))
        return [l for l in lines if l and l != echo]
