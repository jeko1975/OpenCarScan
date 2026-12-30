"""Registrazione dei valori col loro orario, e i conti sul viaggio: strada, tempi, consumo. Le stesse regole di ObdRecFile.kt e TripCalc.kt.

Formato .ocs: "OCSR", versione, ora di inizio (ms, 8 byte), id dell'auto e carburante (lunghezza e testo); poi un pezzo per lettura: ms dalla
lettura prima (varint), numero del valore, differenza dal valore prima in centesimi (varint zigzag). Un numero oltre 0xFF sta dopo il
byte EF, in due byte; da F0 in su gli eventi. Un viaggio di un'ora sta in poche centinaia di KB. Niente telaio ne' adattatore.
"""
import re
import threading
import time
from pathlib import Path

from elm import BY_ID, PIDS

MAGIC, VERSION = b"OCSR", 1
WIDE, CODE_OLD, CODE_NEW, GAP = 0xEF, 0xF0, 0xF1, 0xF2
IDLE = 180  # senza dati da cosi' tanto (auto spenta) la registrazione finisce
MIN_MS = 5000
LIMIT = 200 * 1024 * 1024
NAME = re.compile(r"[0-9]{1,15}\.ocs")
KEY = {p["pid"]: p for p in PIDS}

# ---- consumo: rapporto aria/carburante e densita' (g/l), come FuelCalc.kt ----
FUEL = {"petrol": (14.7, 745), "diesel": (14.5, 832), "lpg": (15.5, 540), "ethanol": (9.0, 789)}
# Cosa si sceglie per l'auto, e il carburante che si conta in litri; a gas il gas. Come CarFuel in TripCalc.kt.
CAR_FUEL = {k: k for k in FUEL} | {"electric": "", "petrol+electric": "petrol", "diesel+electric": "diesel", "petrol+lpg": "lpg"}
FUELS = {1: "petrol", 9: "petrol", 17: "petrol", 4: "diesel", 19: "diesel", 23: "diesel", 5: "lpg", 7: "lpg", 12: "lpg", 14: "lpg", 3: "ethanol", 11: "ethanol", 18: "ethanol"}
STEP = 15_000  # due letture piu' lontane di cosi' non si uniscono


def litres_per_hour(v, fuel, cc):
    """Dalla fonte migliore che c'e' in [v] (id -> valore): consumo dichiarato (litri o grammi), flusso d'aria, pressione nel collettore con la cilindrata."""
    rpm = v.get("RPM")
    if rpm is not None and rpm < 1:
        return 0.0
    if v.get("FUEL_RATE") is not None:
        return v["FUEL_RATE"]
    afr, density = FUEL.get(CAR_FUEL.get(fuel)) or FUEL["petrol"]
    if v.get("FUEL_MASS") is not None:
        return v["FUEL_MASS"] / density * 3600
    air = v.get("MAF")
    if air is None:
        if not cc or None in (rpm, v.get("MAP"), v.get("INTAKE")):
            return None
        air = v["MAP"] * 1000 * (cc / 1e6) * 0.85 * rpm / 120 / (287.05 * (v["INTAKE"] + 273.15)) * 1000
    ratio = v.get("LAMBDA")
    return air / (afr * (ratio if ratio is not None and 0.5 <= ratio <= 4 else 1)) / density * 3600


def pack(code):
    """"P0420" nei suoi due byte."""
    return ("PCBU".index(code[0]) << 14) | int(code[1]) << 12 | int(code[2:], 16) if re.fullmatch("[PCBU][0-3][0-9A-F]{3}", code) else None


class Writer:
    def __init__(self, file, start, car, fuel):
        self.out, self.t, self.last, self.start = open(file, "wb"), 0, {}, start
        self.out.write(MAGIC + bytes([VERSION]) + start.to_bytes(8, "big") + b"".join(bytes([len(b)]) + b for b in ((s or "").encode()[:255] for s in (car, fuel))))

    @staticmethod
    def varint(n):
        out = bytearray()
        while n > 0x7F:
            out.append(n & 0x7F | 0x80)
            n >>= 7
        return bytes(out) + bytes([n])

    def head(self, t):
        d, self.t = max(0, t - self.t), max(t, self.t)
        return self.varint(d)

    def value(self, t, pid, v):
        raw = round(v * 100)
        d, self.last[pid] = raw - self.last.get(pid, 0), raw
        self.out.write(self.head(t) + (bytes([WIDE]) + pid.to_bytes(2, "big") if pid > 0xFF else bytes([pid])) + self.varint(d * 2 if d >= 0 else -d * 2 - 1))

    def code(self, t, code, new):
        if pack(code) is not None:
            self.out.write(self.head(t) + bytes([CODE_NEW if new else CODE_OLD]) + pack(code).to_bytes(2, "big"))

    def gap(self, t):
        self.out.write(self.head(t) + bytes([GAP]))


def read(file):
    """{start, car, fuel, ms, series: {id: [tempi, valori]}, codes: [[t, codice, nuovo]], gaps: [t]}. Un file interrotto vale fin dove e' intero."""
    d = Path(file).read_bytes()
    if d[:4] != MAGIC or len(d) < 15 or d[4] != VERSION:
        raise ValueError("non e' una registrazione")
    i, names = 13, []
    for _ in range(2):
        names.append(d[i + 1:i + 1 + d[i]].decode("utf-8", "replace"))
        i += 1 + d[i]
    out = {"start": int.from_bytes(d[5:13], "big"), "car": names[0], "fuel": names[1], "ms": 0, "series": {}, "codes": [], "gaps": []}
    t, raw = 0, {}

    def varint():
        nonlocal i
        n = shift = 0
        while True:
            b = d[i]
            i += 1
            n |= (b & 0x7F) << shift
            shift += 7
            if b < 0x80:
                return n

    try:
        while i < len(d):
            t += varint()
            kind = d[i]
            i += 1
            if kind == GAP:
                out["gaps"].append(t)
            elif kind in (CODE_OLD, CODE_NEW):
                a, b = d[i], d[i + 1]
                i += 2
                out["codes"].append([t, f"{'PCBU'[a >> 6]}{a >> 4 & 3}{a & 15:X}{b:02X}", kind == CODE_NEW])
            else:
                if kind == WIDE:
                    kind = d[i] << 8 | d[i + 1]
                    i += 2
                elif kind > WIDE:
                    break  # file rovinato: vale fin qui
                z = varint()
                raw[kind] = raw.get(kind, 0) + (z >> 1 ^ -(z & 1))
                if kind in KEY:
                    s = out["series"].setdefault(KEY[kind]["id"], [[], []])
                    s[0].append(t)
                    s[1].append(raw[kind] / 100)
            out["ms"] = t
    except IndexError:
        pass
    order = {p["id"]: n for n, p in enumerate(PIDS)}
    out["series"] = dict(sorted(out["series"].items(), key=lambda x: order[x[0]]))
    return out


def trip(r, fuel="", cc=0):
    """Strada, tempi e litri di una registrazione. [litres] None se l'auto non da' di che calcolarlo."""
    s, gaps = r["series"], r["gaps"]
    t, v = s.get("SPEED", [[], []])
    broken = lambda a, b: b - a > STEP or any(a <= g < b for g in gaps)
    km = moving = still = 0.0
    for i in range(1, len(t)):
        if broken(t[i - 1], t[i]):
            continue
        dt = (t[i] - t[i - 1]) / 1000
        mean = (v[i] + v[i - 1]) / 2
        km += mean * dt / 3600
        if mean > 1:
            moving += dt
        else:
            still += dt
    # Elettriche e ibride: l'energia uscita dalla batteria meno quella rientrata. Il segno cambia da un'auto all'altra, il totale di un viaggio no.
    tp, power = s.get("EV_POWER", [[], []])
    energy = abs(sum((power[i] + power[i - 1]) / 2 * (tp[i] - tp[i - 1]) for i in range(1, len(tp)) if not broken(tp[i - 1], tp[i]))) / 3_600_000 if len(tp) > 1 else None
    source = next((i for i in ("FUEL_RATE", "FUEL_MASS", "MAF", "MAP") if i in s), None)
    litres = None
    if source:
        used = [i for i in ("RPM", "LAMBDA", "INTAKE", source) if i in s]
        at, now, before = dict.fromkeys(used, 0), {}, None
        for a in s[source][0]:
            for i in used:
                ts, vs = s[i]
                while at[i] < len(ts) and ts[at[i]] <= a:
                    now[i] = vs[at[i]]
                    at[i] += 1
            rate = litres_per_hour(now, CAR_FUEL.get(fuel) or r["fuel"], cc)
            if rate is None:
                before = None
                continue
            litres = litres or 0.0
            if before and not broken(before[0], a):
                litres += (rate + before[1]) / 2 * (a - before[0]) / 3_600_000
            before = a, rate
    return {"km": km, "moving": moving, "still": still, "max": max(v, default=0), "average": km / moving * 3600 if moving else 0, "litres": litres, "energy": energy,
            "to100": to100(t, v, gaps)}


def to100(t, v, gaps):
    """Il miglior tempo da fermo a 100 km/h, [secondi, errore]: la velocita' OBD e' un numero intero letto poche volte al secondo."""
    best, stop, top = None, -1, 0
    for i, x in enumerate(v):
        if x <= 0:
            stop, top = i, 0
            continue
        if stop < 0:
            continue
        if t[i] - t[i - 1] > 2500 or any(t[i - 1] <= g < t[i] for g in gaps) or x < top - 4:
            stop = -1
            continue
        top = max(top, x)
        if x < 100:
            continue
        a, b = stop + 1, i
        if b - stop >= 3:
            slope = lambda j: (v[j] - v[j - 1]) / max(1, t[j] - t[j - 1])
            s0, s1 = slope(a + 1), slope(b)
            begin = min(max(t[a] - v[a] / s0 if s0 > 0 else (t[stop] + t[a]) / 2, t[stop]), t[a])
            est = t[b - 1] + (100 - v[b - 1]) / s1 - begin
            err = max(est - (t[b - 1] - t[a]), t[b] - t[stop] - est) + 1 / s1 + 1 / (s0 if s0 > 0 else s1)
            if est <= 60_000 and err <= est / 2 and (best is None or est / 1000 < best[0]):
                best = [est / 1000, err / 1000]
        stop = -1
    return best


def csv(r, headers, names, comma):
    """Una riga per giro di letture, vuoto dove in quel giro il valore non si e' letto. Con la virgola decimale il separatore e' il punto e virgola."""
    sep, ids = ";" if comma else ",", list(r["series"])
    text = lambda s: '"' + s.replace('"', '""') + '"' if sep in s or '"' in s else s
    num = lambda x, d: f"{x:.{d}f}".replace(".", "," if comma else ".")
    column = {i: n for n, i in enumerate(ids)}
    events = sorted([(t, 1, i, x) for i, (ts, vs) in r["series"].items() for t, x in zip(ts, vs)] + [(t, 0, c, None) for t, c, _ in r["codes"]], key=lambda e: e[:2])
    rows, row, codes, begin = [], {}, [], None

    def flush():
        if begin is not None:
            w = time.localtime((r["start"] + begin) / 1000)
            rows.append(sep.join([time.strftime("%d/%m/%Y" if comma else "%Y-%m-%d", w), time.strftime("%H:%M:%S", w), num(begin / 1000, 2),
                                  *[row.get(n, "") for n in range(len(ids))], " ".join(codes)]))

    for t, kind, what, x in events:
        if begin is not None and (t - begin > 1000 or kind and column[what] in row):
            flush()
            row, codes, begin = {}, [], None
        begin = t if begin is None else begin
        if kind:
            row[column[what]] = num(x, max(BY_ID[what]["decimals"], 0 if what in ("SPEED", "COOLANT") else 1))
        else:
            codes.append(what)
    flush()
    return "\ufeff" + "\n".join([sep.join(text(h) for h in headers[:3] + [names[i] for i in ids] + headers[3:]), *rows]) + "\n"


class Recorder:
    """Scrive cio' che il motore legge comunque. [garage]: quale auto, e la scelta «registra ogni viaggio»."""

    def __init__(self, folder, garage, log):
        self.folder, self.garage, self.log = Path(folder) / "registrazioni", garage, log
        self.lock, self.on, self.out, self.problem = threading.RLock(), False, None, False
        self.known, self.at, self.count, self.file, self.sim, self.stopped = None, 0, 0, None, False, False

    @property
    def status(self):
        return {"on": self.on, "start": self.out.start if self.out else 0, "values": self.count if self.out else 0, "problem": self.problem}

    def start(self):
        with self.lock:
            self.on, self.at, self.problem, self.stopped = True, time.time(), False, False

    def stop(self, by_hand=False):
        with self.lock:
            self.on, self.stopped = False, by_hand
            self.close()

    def feed(self, read, codes, sim, fuel):
        with self.lock:
            if not self.on and self.garage.prefs["record"] and not sim and not self.stopped:
                self.start()
            if not self.on or not read:
                return
            car = "sim" if sim else (self.garage.current or {}).get("id", "")
            if self.out and (car != self.car):
                self.close()  # altra auto, altra registrazione
            try:
                if not self.out:
                    self.open(car, fuel, int(read[0][0] * 1000))
                ms = lambda t: max(0, int(t * 1000) - self.out.start)
                for t, pid, v in read:
                    self.out.value(ms(t), pid, v)
                self.count += len(read)
                self.at = time.time()
                if codes is not None:
                    for c in codes:
                        if c not in (self.known or ()):
                            self.out.code(ms(self.at), c, self.known is not None)
                    self.known = {*(self.known or ()), *codes}
                if self.at - self.flushed > 5:
                    self.out.out.flush()
                    self.flushed = self.at
            except OSError as x:
                self.log(f"registrazione: {x}")
                self.problem, self.on, self.stopped = True, False, True
                self.close()

    def open(self, car, fuel, start):
        self.folder.mkdir(parents=True, exist_ok=True)
        self.prune()
        self.file, self.car, self.count, self.known, self.flushed = self.folder / f"{start}.ocs", car, 0, None, time.time()
        self.out = Writer(self.file, start, car, fuel)

    def lost(self):
        """Collegamento caduto: fra prima e dopo non si sa niente."""
        with self.lock:
            self.stopped = False  # il prossimo collegamento e' un altro viaggio
            if self.out:
                if self.count:
                    self.out.gap(self.out.t)
                if time.time() - self.at > IDLE:
                    self.stop()

    def close(self):
        out, self.out = self.out, None
        if out:
            try:
                out.out.close()
            except OSError as x:
                self.log(f"registrazione: {x}")
            if out.t < MIN_MS:
                self.file.unlink(missing_ok=True)

    def path(self, name):
        if not NAME.fullmatch(name):
            raise ValueError("nome non valido")
        return self.folder / name

    def files(self):
        return sorted((f for f in self.folder.glob("*.ocs") if NAME.fullmatch(f.name)), key=lambda f: int(f.stem), reverse=True) if self.folder.is_dir() else []

    def prune(self):
        """Oltre il limite si cancellano le piu' vecchie non segnate «da tenere»."""
        files = self.files()
        total = sum(f.stat().st_size for f in files)
        for f in reversed(files):
            if total <= LIMIT:
                break
            if not f.with_suffix(".tieni").exists():
                total -= f.stat().st_size
                f.unlink()

    def list(self):
        out, cars = [], {c["id"]: c for c in self.garage.prefs["cars"]}
        for f in self.files():
            if self.out and f == self.file:
                continue
            try:
                r = read(f)
            except (OSError, ValueError, IndexError) as x:
                self.log(f"registrazione illeggibile: {x}")
                continue
            c = cars.get(r["car"], {})
            out.append({"name": f.name, "start": r["start"], "ms": r["ms"], "car": r["car"], "keep": f.with_suffix(".tieni").exists(),
                        "newCodes": sum(n for _, _, n in r["codes"]), "price": c.get("price", 0)} | trip(r, c.get("fuel", ""), c.get("cc", 0)))
        return out

    def bring(self, data):
        """Un viaggio arrivato da un altro dispositivo: "done", "already" o "bad". L'inizio, al millesimo, dice se c'e' gia'."""
        self.folder.mkdir(parents=True, exist_ok=True)
        part = self.folder / "arrivo.parte"
        try:
            part.write_bytes(data)
            r = read(part)
            if not r["series"] or not 0 < r["start"] < 10 ** 14:
                return "bad"
            file = self.folder / f"{r['start']}.ocs"
            if file.exists():
                return "already"
            part.rename(file)
            return "done"
        except (OSError, ValueError, IndexError) as x:
            self.log(f"importazione: {x}")
            return "bad"
        finally:
            part.unlink(missing_ok=True)

    def keep(self, name, on):
        mark = self.path(name).with_suffix(".tieni")
        mark.touch() if on else mark.unlink(missing_ok=True)

    def delete(self, name):
        self.path(name).unlink(missing_ok=True)
        self.path(name).with_suffix(".tieni").unlink(missing_ok=True)
