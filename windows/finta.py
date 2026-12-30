"""Auto finta: un adattatore ELM327 che risponde a byte come uno vero, per provare senza auto. Come ObdSimulator.kt e SimulatedDiag.kt.

15 secondi al minimo e un giro di guida di 90; due codici memorizzati e la spia accesa; il mode 04 li cancella fino al prossimo
collegamento. Con [scenario] risponde in un altro modo: FAULTS, CLEAN, UNSUPPORTED, DIESEL, MULTI, MIXED, CLONE, CAN29, KLINE, ISO.
"""
import math
import time

import centraline
from elm import FAULTS, TABLES, hex_bytes

VIN = "L6T000000S0000001"
SUPPORTED = {0x01, 0x04, 0x05, 0x06, 0x07, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F, 0x10, 0x11, 0x15, 0x1F, 0x21, 0x23, 0x2E, 0x2F, 0x30, 0x31, 0x33, 0x34,
             0x3C, 0x41, 0x42, 0x43, 0x44, 0x45, 0x46, 0x47, 0x49, 0x4C, 0x4D, 0x4E, 0x51, 0x5C, 0x61, 0x62, 0x63, 0x70}
# Valori al momento del guasto: 87 km/h, 2250 giri, motore caldo.
FREEZE = {0x04: "6B", 0x05: "82", 0x06: "86", 0x07: "8F", 0x0B: "3D", 0x0C: "2328", 0x0D: "57", 0x0E: "9A", 0x0F: "3E", 0x11: "33",
          0x1F: "0474", 0x2F: "8C", 0x33: "63", 0x42: "3728"}
# MID -> prove: TID, unita', valore, minimo, massimo. Il 21 (catalizzatore) e' fuori limite.
PETROL = {0x01: ["010B01C201C201C2", "05100032000000C8", "800B02EE025803E8"], 0x02: ["070B006400000190", "080B030202580FFF"],
          0x21: ["801EC2AA00009A00"], 0x3C: ["8117000000000000"], 0x41: ["8114000A00040020"], 0xA2: ["0B24000000000032", "0C24000200000032"],
          0xA3: ["0B24000000000032", "0C24000000000032"], 0xE1: ["A075123400002000"]}
DIESEL = {0x31: ["80AFFC18F83007D0"], 0x85: ["8117012C00000BB8", "82FDFF38FC1803E8"], 0xB0: ["8017C2AA00009A00"]}
STORED = {"FAULTS": [["0133", "0420"]], "KLINE": [["0133", "0420"]], "ISO": [["0133", "0420"]], "DIESEL": [["2002"]],
          "MULTI": [["0133", "0420", "0171", "1456"], ["0700"]], "MIXED": [["0133", "0420", "0171"], ["0700", "0730", "C100"]]}
STORED |= {"CAN29": STORED["MULTI"], "CLONE": STORED["MIXED"]}
PENDING = {"FAULTS": [["0171"]], "DIESEL": [["0401"]], "MULTI": [["0302"], []], "CAN29": [["0302"], []]}


def bits(base, present):
    """Bitmap dei PID da base + 1 a base + 32; l'ultimo bit dice che c'e' la pagina dopo."""
    if base and not any(p > base for p in present):
        return None
    n = sum(1 << 32 - (p - base) for p in present if base < p <= base + 32)
    return f"{n | any(p > base + 32 for p in present):08X}"


def chunk(s, n):
    return [s[i:i + n] for i in range(0, len(s), n)]


class Simulator:
    def __init__(self, scenario="FAULTS", psa=False, parked=False, slow=True, ev=None):
        self.more = []  # letture di cambio, gomme ed energia a cui risponde
        self.ev = ev  # auto elettrica (centraline.Car) di cui fa anche la batteria di trazione
        self.scenario, self.psa, self.parked, self.slow = scenario, psa, parked, slow
        self.bus = scenario in ("KLINE", "ISO")
        self.ecus = 2 if scenario in ("MULTI", "MIXED", "CLONE", "CAN29") else 1
        self.start = time.monotonic()
        self.pending, self.line, self.opened, self.cleared = b"", b"", False, False
        self._reset()

    def _reset(self):
        self.echo = self.spaces = True
        self.headers = self.searched = self.psa_address = self.flow = False
        self.target = ""  # dopo ATSH verso una centralina sola

    def open(self):
        self.wait(0.4)
        self.opened = True

    def close(self):
        self.opened = False

    def wait(self, s):
        if self.slow:
            time.sleep(s)

    def read(self, wait):
        if not self.opened:
            raise OSError("simulatore chiuso")
        out, self.pending = self.pending, b""
        if not out and wait:
            time.sleep(min(wait, 0.01))
        return out

    def write(self, data):
        if not self.opened:
            raise OSError("simulatore chiuso")
        *lines, self.line = (self.line + data).split(b"\r")
        for l in lines:
            raw = l.decode("ascii").strip()
            echo = raw + "\r" if self.echo else ""
            self.pending += (echo + self.answer(raw.replace(" ", "").upper()) + "\r\r>").encode("ascii")

    def fmt(self, line):
        return " ".join(chunk(line, 2)) if self.spaces and line != "NO DATA" else line

    def answer(self, c):
        self.wait(0.3 if c in ("ATZ", "04") else 0.03)
        if c == "ATZ":
            self._reset()
            return "\rELM327 v1.5"
        if c == "ATH1" and self.scenario == "CLONE":
            return "?"
        if c == "ATDPN":
            return {"KLINE": "A5", "ISO": "A3", "CAN29": "A7"}.get(self.scenario, "A6")
        if c == "ATRV":
            return f"{self.volts() - 0.1:.1f}V"
        if c.startswith("AT"):
            if c == "ATE0":
                self.echo = False
            elif c == "ATS0":
                self.spaces = False
            elif c in ("ATH0", "ATH1"):
                self.headers = c == "ATH1"
            elif c.startswith("ATSH"):
                self.target = "" if c in ("ATSH7DF", "ATSHDB33F1", "ATSHC233F1", "ATSH686AF1") else c[4:]
                self.psa_address = self.psa and self.target == "6A8"
            elif c in ("ATFCSM0", "ATFCSM1"):
                self.flow = c == "ATFCSM1"
            return "OK"
        if self.target and not self.psa_address:
            return "\r".join(map(self.fmt, self.render(self.unit(c), False)))
        if self.psa_address or c.startswith("22"):
            if not (self.psa and self.psa_address):
                return "NO DATA"
            if c == FAULTS:
                lines = self.render([(0, "5902FF" + ("" if self.cleared else "1435132F1434132F"))], False)
                return "\r".join(map(self.fmt, lines if self.flow else lines[:2]))
            return self.fmt(self.psa_answer(c[2:]) if c.startswith("22") else "NO DATA")
        if c == "04":
            self.cleared = True
            return self.fmt("44")
        if c == "0902":
            h = VIN.encode().hex().upper()
            return "\r".join(map(self.fmt, ["014", "0:490201" + h[:6], "1:" + h[6:20], "2:" + h[20:]]))
        found = self.messages(c)
        if found is None:
            return "?"
        first, self.searched = not self.searched and c[:2] == "01", self.searched or c[:2] == "01"
        if first:  # ricerca del protocollo, come l'ELM327 con ATSP0
            self.wait(1.5)
        return ("SEARCHING...\r" if first else "") + "\r".join(map(self.fmt, self.render(found, self.headers)))

    def messages(self, c):
        """[(centralina, risposta in esadecimale)]; None = comando sconosciuto."""
        if c in ("0101", "0141"):
            return self.status(c == "0141")
        if c == "03":
            return self.code_messages(3, self.stored())
        if c == "07":
            return [(0, "7F0711")] if self.scenario == "UNSUPPORTED" else self.code_messages(7, self.pending_codes())
        if c == "0A":
            some = [["0420"]] if self.scenario in ("FAULTS", "MULTI", "CAN29") else [[]]
            return [] if self.scenario == "UNSUPPORTED" or self.bus else self.code_messages(10, some + [[]] * (self.ecus - 1))
        if len(c) == 6 and c[:2] == "02":
            return self.freeze(int(c[2:4], 16))
        if len(c) == 4 and c[:2] == "06":
            return self.tests(int(c[2:], 16))
        if len(c) == 4 and c[:2] == "01":
            pid = int(c[2:], 16)
            data = self.mode01(pid)
            return [(0, f"41{pid:02X}{data}")] if data else []
        if c[:2] == "01" and len(c) in range(6, 15, 2) and not self.bus:  # piu' valori insieme, solo su CAN
            some = [(x, d) for x in chunk(c[2:], 2) if (d := self.mode01(int(x, 16)))]
            return [(0, "41" + "".join(x + d for x, d in some))] if some else []
        return None

    def stored(self):
        return [[]] * self.ecus if self.cleared else STORED.get(self.scenario, [[]])

    def pending_codes(self):
        return [[]] * self.ecus if self.cleared else PENDING.get(self.scenario, [[]] * self.ecus)

    def code_messages(self, mode, per_ecu):
        head = f"{mode + 0x40:02X}"
        if self.bus:  # tre codici per riga; senza codici questa centralina tace
            return [(0, head + "".join(g).ljust(12, "0")) for g in (lambda a: [a[i:i + 3] for i in range(0, len(a), 3)])(sum(per_ecu, []))]
        return [(i, f"{head}{len(c):02X}{''.join(c)}") for i, c in enumerate(per_ecu)]

    def render(self, messages, headers):
        """Righe come le stampa l'ELM327; con piu' centraline i frame si alternano."""
        if not messages:
            return ["NO DATA"]
        split = []
        for ecu, h in messages:
            n = len(h) // 2
            if headers and self.bus:
                head = f"{0x80 | n:02X}F110" if self.scenario == "KLINE" else "486B10"
                split.append([f"{head}{h}{sum(hex_bytes(head + h)) & 255:02X}"])
            elif headers:
                i = f"18DAF1{0x10 + 8 * ecu:02X}" if self.scenario == "CAN29" else f"7E{8 + ecu:X}"
                split.append([f"{i}{n:02X}{h.ljust(14, 'A')}"] if n <= 7 else
                             [f"{i}1{n:03X}{h[:12]}"] + [f"{i}2{(k + 1) % 16:X}{p.ljust(14, 'A')}" for k, p in enumerate(chunk(h[12:], 14))])
            else:
                split.append([h] if n <= 7 or self.bus else [f"{n:03X}", "0:" + h[:12]] +
                             [f"{(k + 1) % 16:X}:{p.ljust(14, '0')}" for k, p in enumerate(chunk(h[12:], 14))])
        return [s[i] for i in range(max(map(len, split))) for s in split if i < len(s)]

    def status(self, trip):
        diesel, clean = self.scenario == "DIESEL", self.scenario in ("CLEAN", "UNSUPPORTED")
        present, common = (0xEA, 0x0F) if diesel else (0xE5, 0x07)
        missing = present if self.cleared else present & 0x85 if trip else 0 if clean or self.bus else 0x42 if diesel else 0x05
        count = [0 if trip else len(c) for c in self.stored()]
        out = [(0, f"41{'41' if trip else '01'}{(0x80 if count[0] else 0) | count[0]:02X}{common | (0x70 if self.cleared else 0):02X}{present:02X}{missing:02X}")]
        return out + [(1, f"41{'41' if trip else '01'}{n:02X}040000") for n in count[1:self.ecus]]

    def freeze(self, pid):
        if self.scenario == "UNSUPPORTED":
            return [(0, "7F0212")]
        code = (self.stored()[0] or [None])[-1]
        if pid == 2:
            return [(0, "420200" + (code or "0000"))]
        data = code and (bits(pid, {*FREEZE, 2}) if pid % 0x20 == 0 else FREEZE.get(pid))
        return [(0, f"42{pid:02X}00{data}")] if data else []

    def tests(self, mid):
        if self.scenario == "UNSUPPORTED" or self.bus:
            return []
        have = DIESEL if self.scenario == "DIESEL" else PETROL
        if mid % 0x20 == 0:
            page = bits(mid, have)
            return [(0, f"46{mid:02X}{page}")] if page else []
        if mid not in have:
            return []
        good = lambda t: t[:4] + "0" * 12 if self.cleared else t.replace("C2AA", "4C00") if self.scenario == "CLEAN" else t
        return [(0, "46" + "".join(f"{mid:02X}{good(t)}" for t in have[mid]))]

    def unit(self, c):
        """Le centraline finte: motore, cambio, ABS, quadro e un climatizzatore che non dice i guasti; piu' la batteria di [ev]."""
        if self.bus:
            return self.old_unit(c)
        read = self.ev and next((r for r in self.ev.reads if r.cmd == c and r.address.tx.endswith(self.target)), None)
        some = [x for x in TABLES.cells if x.cmd == c and x.address.tx.endswith(self.target)] if self.ev else []
        more = [f for r in self.more if r.cmd == c and r.address.tx.endswith(self.target) for f in r.fields]
        if more:
            read = centraline.Read(None, c, more + (read.fields if read else []))
        name = {"7E0": "SIM-ENGINE-01", "7E1": "SIM-GEARBOX-02", "760": "SIM-ABS-03", "720": "SIM-CLUSTER-04", "733": "SIM-CLIMATE-05"}.get(self.target)
        if read or some:
            return [(0, f"{int(c[:2], 16) + 64:02X}{c[2:]}{self.battery(read, some)}")]
        if not name:
            return [(0, "5902FF")] if c == centraline.FAULTS and self.target == "D01635" and self.ev else []
        if c == centraline.FAULTS:
            bad = {"7E0": "".join(x + "002F" for x in STORED.get(self.scenario, [[]])[0]), "760": "40351309C1008708", "720": "D1401604"}.get(self.target, "")
            return [(0, "7F1911" if self.target == "733" else "5902FF" + ("" if self.cleared else bad))]
        text = {"22F187": name, "22F189": f"V0{name[-1]}.10"}.get(c)
        return [(0, f"62{c[2:]}{text.encode().hex().upper()}" if text else "7F2231")]

    def old_unit(self, c):
        """Senza CAN: un motore che vuole la richiesta 1800, un ABS, un airbag che si legge solo come le Renault, un quadro che non dice i guasti."""
        name = {"8110F1": "SIM-ENGINE-01", "8128F1": "SIM-ABS-03", "8158F1": "SIM-AIRBAG-06", "8160F1": "SIM-CLUSTER-04"}.get(self.target)
        if not name:
            return []
        faults = {("8110F1", "1800FF00"): "5802013360042020", ("8128F1", "1802FF00"): "58014035E0", ("8158F1", "17FF00"): "5700"}.get((self.target, c))
        if faults:
            return [(0, faults[:2] + "00" if self.cleared else faults)]
        return [(0, "5A87" + name.encode().hex().upper() if c == "1A87" else f"7F{c[:2]}12")]

    def battery(self, read, cells=()):
        """I valori messi nei bit che dice la tabella."""
        t, speed = time.monotonic() - self.start, int(self.mode01(0x0D), 16)
        now = {"ODOMETER": 23456, "SPEED": speed, "EV_SOC": 68 - t / 120, "EV_SOH": 96, "EV_VOLTAGE": 372 - speed * 0.1, "EV_RANGE": 291 - t / 60,
               "EV_CURRENT": 1.5 + speed * 0.7 + (18 * math.sin(t / 4) if speed else 0), "EV_TEMP": 25, "EV_TEMP_MAX": 27, "EV_TEMP_MIN": 24, "EV_CELL_MAX": 3.84, "EV_CELL_MIN": 3.82,
               "GEAR_OIL": min(84, 25 + t * 0.4), "TYRE_FL": 2.4, "TYRE_FR": 2.4, "TYRE_RL": 2.3, "TYRE_RR": 1.9, "EV_ENERGY_IN": 5120, "EV_ENERGY_OUT": 4890, "EV_CHARGING": 0}
        fields = read.fields if read else []
        ends = [f.bit + f.length for f in fields] + [x.bit + x.step * (x.count - 1) + x.length for x in cells]
        size, whole = (max(ends) + 7) // 8, 0
        for x in cells:
            for i in range(x.count):  # vicine fra loro, tranne la 37
                n = round(((3.71 if x.first + i == 37 else 3.82 + (x.first + i) % 7 * 0.002) - x.add) / x.scale)
                whole |= n << size * 8 - x.bit - x.step * i - x.length
        for f in {f.id: f for f in reversed(fields)}.values():  # di piu' formati dello stesso valore, il primo
            n = round((now[f.id] - f.add) / f.scale) & (1 << f.length) - 1
            if f.little:
                n = int.from_bytes(n.to_bytes(f.length // 8, "little"), "big")
            whole |= n << size * 8 - f.bit - f.length
        return f"{whole:0{size * 2}X}"

    def psa_answer(self, did):
        """Centralina motore PSA: una diesel con filtro e AdBlue; quello che non ha lo rifiuta (31)."""
        t = time.monotonic() - self.start
        w = lambda v: f"{int(v) & 0xFFFF:04X}"
        data = {"D40A": w(int(self.mode01(0x05), 16) - 40), "D400": w(int(self.mode01(0x0C), 16) / 4), "D467": w(87 * 16),
                "D497": f"{int((6.5 + 3 * math.sin(t / 9)) * 1024):08X}", "D496": w(36), "D49C": f"{98765 + int(t / 60):08X}", "D43F": w(7400),
                "D536": w(12600), "D52F": w((41 + t / 60) * 10.24), "D519": w((312 + t / 60) * 16), "D525": w(486 * 16),
                "D530": w(7000), "D513": "56"}.get(did)
        return f"62{did}{data}" if data else "7F2231"

    def volts(self):
        return 14.1 + 0.15 * math.sin((time.monotonic() - self.start) / 7)

    def mode01(self, pid):
        if pid % 0x20 == 0:
            return bits(pid, SUPPORTED)
        if pid not in SUPPORTED:
            return None
        t = time.monotonic() - self.start
        # Giro di 105 s: 15 fermi al minimo (per provare la cancellazione), poi 0 -> 110 km/h -> 0 in 90.
        tc = t % 105
        phase = max(0.0, (tc - 15) / 90)
        speed = 0 if tc < 15 or self.parked else max(0.0, 110 * math.sin(phase * math.pi) * 1.15 - 8)
        still = speed < 1
        gear = 1 if speed < 20 else 2 if speed < 40 else 3 if speed < 60 else 4 if speed < 85 else 5
        rpm = 780 if still else min(5200.0, 900 + speed * 3000 / (gear * 22))
        load = 18 if still else 25 + max(0.0, 35 * math.sin(phase * math.pi * 4))
        byte = lambda v: f"{int(v):02X}"
        word = lambda v: f"{int(v):04X}"
        pedal, boost = byte(0 if still else load * 0.8 * 255 / 100), 32 * (100 + load * 1.2)
        return {
            0x0D: byte(speed), 0x0C: word(rpm * 4), 0x05: byte(min(90, 22 + t * 0.6) + 40), 0x04: byte(load * 255 / 100),
            0x2F: byte(max(5.0, 62 - t / 900) * 255 / 100), 0x42: word(self.volts() * 1000), 0x0F: byte(64),
            0x11: byte(0 if still else load * 0.8 * 255 / 100), 0x0B: byte(30 + load * 1.9), 0x33: byte(100),
            0x3C: word((min(620, 60 + t * 6) + load * 2 + 40) * 10), 0x5C: byte(min(98, 20 + t * 0.45) + 40), 0x46: byte(52),
            0x10: word((2.3 + speed * 0.10 + (0 if still else load * 0.18)) * 100), 0x51: "08" if self.ev else "04" if self.scenario == "DIESEL" else "01",
            0x06: byte(128 + 4 * math.sin(t / 3)), 0x07: "84", 0x0E: byte((8 if still else 30 - load * 0.3) * 2 + 128), 0x15: byte(130 + 12 * math.sin(t / 5)) + "FF",
            0x1F: word(t), 0x21: "0000", 0x4D: "0000", 0x23: word((40 + load * 1.6) * 10), 0x2E: byte(0 if still else load * 0.9), 0x30: "0E",
            0x31: word(412 + t // 60), 0x34: word(32768 * (1 + 0.03 * math.sin(t))) + "8000", 0x43: word(load * 0.9 * 255 / 100), 0x44: "8000",
            0x45: pedal, 0x47: pedal, 0x4C: pedal, 0x49: byte((0 if still else load * 0.7) * 255 / 100 + 38), 0x4E: word(1310 + t // 60),
            0x61: byte(125 + load * 0.9), 0x62: byte(125 + load * 0.9), 0x63: word(230), 0x70: "03" + word(boost) + word(boost - 40) + "0000000000",
        }.get(pid)
