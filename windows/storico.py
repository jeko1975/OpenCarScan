"""Storico dei guasti e della batteria di ogni auto: le stesse regole di FaultLog.kt e BatteryTracker.kt. Resta su questo PC, senza telaio.

Un codice si da' per assente solo dopo una lettura completa e riuscita dello stesso tipo, a cui ha risposto la centralina che lo
aveva dato. Una lettura fallita o incompleta puo' aggiungere codici, mai toglierne."""
import copy
import re
import statistics
import threading
import time
from pathlib import Path

from elm import BY_ID, OK, NO_ANSWER
from garage import read_json, write_json

# ---- guasti ----

NEW_LOG = {"faults": {}, "reads": {}, "freeze": {}, "ready": None, "tries": {}, "ev": []}
EV = ("EV_SOC", "EV_SOH", "EV_VOLTAGE", "EV_TEMP", "EV_TEMP_MAX", "EV_TEMP_MIN", "EV_CELL_MAX", "EV_CELL_MIN", "EV_CELL_DELTA", "EV_RANGE", "EV_ENERGY_IN", "EV_ENERGY_OUT")
MAX_EVENTS, MAX_EV, DAY = 60, 200, 86_400


def present(r):
    return [k for k, t in r["kinds"].items() if t["is"] == "present"]


def active(r):
    """C'e' adesso, per quel che si sa. I permanenti contano solo per i codici mai visti in altro modo."""
    p = present(r)
    return any(k != "permanent" for k in p) or "permanent" in p and len(r["kinds"]) == 1


def happened(r, kind, at, km):
    e = r["events"] + [[kind, at, km]]
    r["events"] = e if len(e) <= MAX_EVENTS else e[:1] + e[1 - MAX_EVENTS:]


def on_read(log, lists, at, km=None, declared=None):
    """Le letture di uno stesso giro, insieme: un codice che cambia tipo non e' sparito e ricomparso. [declared]: quanti ne dichiara il PID 01."""
    log = copy.deepcopy(log)
    lists = {k: l for k, l in lists.items() if l}
    good = {k: l for k, l in lists.items() if l["outcome"] == OK}
    whole = {k: not l["partial"] and not (k == "stored" and declared is not None and declared > len(l["codes"])) for k, l in good.items()}
    log["tries"] |= {k: {"at": at, "is": l["outcome"], "full": whole.get(k, False)} for k, l in lists.items()}
    answered = lambda l, ecu: not ecu or not l.get("ecus") or "" in l["ecus"] or ecu in l["ecus"]  # senza intestazioni non si sa: vale la lettura completa
    for code in dict.fromkeys([*log["faults"], *(c for l in good.values() for c, _ in l["codes"])]):
        old = log["faults"].get(code)
        was, last = old and active(old), old and old["events"][-1][0]
        kinds = old["kinds"] if old else {}
        seen = verified = False
        for kind, l in good.items():
            ecus, track = sorted({e for c, e in l["codes"] if c == code}), kinds.get(kind)
            left = [e for e in track["ecus"] if not whole[kind] or not answered(l, e)] if track else []
            if ecus:
                seen = True
                kinds[kind] = {"is": "present", "ecus": sorted({*ecus, *(left if track and track["is"] == "present" else [])}), "at": at}
            elif track and track["is"] != "absent" and not left:
                kinds[kind] = {"is": "absent", "ecus": [], "at": at}
                verified = True
            elif track and len(left) < len(track["ecus"]):
                track["ecus"] = left  # l'aveva dato anche un'altra
            elif track and track["is"] == "absent" and whole[kind]:
                track["at"] = at
        if not old:
            before = [t for k, l in good.items() for c, e in l["codes"] if c == code for t in [log["reads"].get(k, {}).get(e) or log["reads"].get(k, {}).get("")] if t]
            log["faults"][code] = {"first": at, "last": at, "firstKm": km, "lastKm": km, "before": max(before, default=None), "returns": 0, "kinds": kinds,
                                   "events": [["new" if before else "seen", at, km]]}
            continue
        if seen:
            old["last"], old["lastKm"] = max(old["last"], at), km or old["lastKm"]
        now = active(old)
        if now and not was and last == "cleared":
            happened(old, "still", at, km)
        elif now and not was and last == "gone":
            happened(old, "back", at, km)
            old["returns"] += 1
        elif verified and not now and last != "gone":
            happened(old, "gone", at, km)
    for k, l in good.items():
        if whole[k]:
            log["reads"].setdefault(k, {}).update({e: at for e in l.get("ecus") or [""]})
    return log


def on_clear(log, at, km=None):
    """L'auto ha confermato la cancellazione. I permanenti restano; i controlli sulle emissioni ripartono da zero."""
    log = copy.deepcopy(log)
    for r in log["faults"].values():
        if any(k != "permanent" for k in present(r)):
            for k, t in r["kinds"].items():
                if k != "permanent" and t["is"] == "present":
                    t["is"] = "cleared"
            happened(r, "cleared", at, km)
    log["ready"] = None
    log["tries"].pop("ready", None)
    return log


def on_diagnosis(log, freeze, clear, trip, mil, at):
    log = copy.deepcopy(log)
    log["tries"]["freeze"] = {"at": at, "is": freeze["outcome"], "full": freeze["outcome"] == OK and not freeze["partial"]}
    for f in freeze["frames"] if freeze["outcome"] == OK else []:
        # Una lettura a meta' non prende il posto di una che ha tutti i valori.
        if f["values"] and (not freeze["partial"] or len(f["values"]) >= len(log["freeze"].get(f["code"], {"values": {}})["values"])):
            log["freeze"][f["code"]] = {"at": at, "ecu": f["ecu"], "values": {str(k): v for k, v in f["values"].items()}}
    log["tries"]["ready"] = {"at": at, "is": clear["outcome"], "full": clear["outcome"] == OK and not clear["partial"]}
    if clear["outcome"] == OK and clear["ecus"]:
        log["ready"] = {"at": at, "clear": clear["ecus"], "trip": trip["ecus"], "mil": mil}
    return log


def on_ev(log, values, cells, at, km=None):
    """Batteria di trazione, al piu' una riga al giorno: nello stesso giorno vale l'ultima lettura di ogni valore."""
    mine = {k: v for k, v in values.items() if k in EV}
    if not mine and not cells:
        return log
    log = copy.deepcopy(log)
    old = log["ev"].pop() if log["ev"] and log["ev"][-1]["at"] // DAY == at // DAY else {"values": {}, "cells": {}, "km": None}
    log["ev"].append({"at": at, "values": old["values"] | mine, "cells": {str(n): v for n, v in cells.items()} or old["cells"], "km": km or old["km"]})
    if len(log["ev"]) > MAX_EV:
        del log["ev"][1]  # la prima resta: e' il confronto di tutte le altre
    return log


def view(r):
    """Il codice con quello che se ne puo' dire, per la pagina."""
    cleared = next((i for i in range(len(r["events"]) - 1, -1, -1) if r["events"][i][0] == "cleared"), None)
    after = next((e for e in r["events"][cleared + 1:] if e[0] in ("still", "back")), None) if cleared is not None else None
    return r | {"active": active(r), "present": present(r), "unchecked": not active(r) and r["events"][-1][0] == "cleared",
                "cleared": cleared is not None and r["events"][cleared][1], "after": after}


# ---- batteria a 12 V ----

NEW_AFTER = 600  # senza letture, o a motore fermo dopo un viaggio, da cosi' tanto: la prossima e' un'altra accensione
RESTED = 240  # minuti di sosta da cui la tensione a motore fermo conta come «a riposo»
CHARGE_AFTER, CHARGING, ENGINE_ON, CRANK, SAME = 30, 13.2, 400, 5, 15


class Tracker:
    """Segue le letture e riconosce le accensioni. I tempi sono secondi dell'ora di sistema, in ordine. [before]: ultima volta che il motore era acceso."""

    def __init__(self, before=0):
        self.before, self.start = before, 0
        self.reset()

    def reset(self):
        self.tracks = {s: {"rest": [], "charge": [], "low": None, "pending": []} for s in "ea"}
        self.start = self.last = self.first_on = self.last_on = self.off_since = self.rpm_at = 0
        self.off_charging = self.electric = self.cranking = self.seen_off = self.engine = False
        self.pause = None

    def current(self):
        if not self.start:
            return None
        volts = {}
        for s, t in self.tracks.items():
            v = {"rest": statistics.median(t["rest"]) if t["rest"] else None, "low": t["low"], "charge": statistics.median(t["charge"]) if len(t["charge"]) >= 3 else None}
            if any(x is not None for x in v.values()):
                volts[s] = {k: x and round(x, 2) for k, x in v.items()}
        return {"start": self.start, "end": self.last, "firstOn": self.first_on, "lastOn": self.last_on, "pause": self.pause, "offCharging": self.off_charging, "volts": volts}

    def starts_new(self, at):
        return bool(self.start) and (at - self.last > NEW_AFTER or bool(self.first_on and self.off_since) and at - self.off_since > NEW_AFTER)

    def touch(self, at):
        if self.starts_new(at):
            self.before = self.last_on or self.before
            self.reset()
        if not self.start:
            self.start = at
            self.pause = int((at - self.before) // 60) if 0 < self.before <= at else None  # orologio tornato indietro: non si sa
        self.last = max(self.last, at)

    def volts(self, source, at, v):
        if 5 <= v <= 17:  # oltre: sensore staccato, risposta rovinata, impianto a 24 V
            self.touch(at)
            self.tracks[source]["pending"] = self.tracks[source]["pending"][-7:] + [(at, v)]

    def speed(self, at, kmh):
        self.touch(at)
        if kmh > 0 and not self.engine and not self.first_on:
            self.electric = True

    def crank(self, t, v, near):
        """Conta solo un calo vero rispetto al riposo (o, senza riposo, a una batteria carica)."""
        if near and not self.electric and v <= (statistics.median(t["rest"]) if t["rest"] else 12) - 0.5:
            t["low"] = min(t["low"] or v, v)

    def rpm(self, at, rpm):
        self.touch(at)
        prev, self.rpm_at = self.rpm_at, at
        on = rpm >= ENGINE_ON
        self.first_on = self.first_on or (at if on else 0)
        for t in self.tracks.values():
            for when, v in t["pending"]:
                if on and not self.engine and self.first_on == at:
                    self.crank(t, v, self.seen_off and at - when <= CRANK)  # fra l'ultimo «fermo» e il primo «acceso»
                elif on and self.engine and when >= prev and when - self.first_on >= CHARGE_AFTER and at - when <= SAME:
                    t["charge"].append(v)
                    del t["charge"][:-3600]
                elif not on and rpm > 0 and not self.first_on:
                    self.crank(t, v, at - when <= CRANK)
                elif rpm <= 0 and not (self.first_on or self.cranking or self.electric or at - when > SAME):
                    if v >= CHARGING:
                        self.off_charging = True
                    else:
                        t["rest"].append(v)
                        del t["rest"][:-600]
            t["pending"] = []
        if on:
            self.cranking, self.last_on, self.off_since = False, at, 0
        elif rpm > 0:
            self.cranking = self.cranking or not self.first_on
        elif not self.first_on:
            self.seen_off, self.cranking = True, False
        else:
            self.off_since = self.off_since or at
        self.engine = on


day_of = lambda t: int((t + time.localtime(t).tm_gmtoff) // DAY)


def days(starts, source):
    """[giorno, a riposo, in carica] dal piu' vecchio: la mediana delle accensioni di quel giorno."""
    by = {}
    for i in starts:
        by.setdefault(day_of(i["start"]), []).append(i)
    out = []
    for d, l in sorted(by.items()):
        rest = [x for i in l if (i["pause"] or 0) >= RESTED and (x := i["volts"].get(source, {}).get("rest"))]
        charge = [x for i in l if (x := i["volts"].get(source, {}).get("charge"))]
        if rest or charge:
            out.append([d, statistics.median(rest) if rest else None, statistics.median(charge) if charge else None])
    return out


def best_source(starts):
    """Quella con piu' giorni a riposo, poi con piu' giorni; a pari merito la centralina."""
    score = lambda s: (sum(d[1] is not None for d in days(starts, s)), len(days(starts, s)))
    return "a" if score("a") > score("e") else "e"


def drop(all_days, today, least):
    """Calo della tensione a riposo, o None. Prudente: almeno 5 giorni misurati in 7, quasi tutte le coppie in discesa e un calo vero."""
    p = [(d, r) for d, r, _ in all_days if r is not None and today - 60 <= d <= today]
    if not p or today - p[-1][0] > 14:
        return None
    for i in range(len(p) - 4):
        w = p[i:]
        if w[-1][0] - w[0][0] < 7:
            return None
        pairs = [(b[1] > a[1]) - (b[1] < a[1]) for k, a in enumerate(w) for b in w[k + 1:]]
        third = max(2, len(w) // 3)
        top = statistics.median([v for _, v in w[:third]])
        fall = top - statistics.median([v for _, v in w[-third:]])
        if sum(pairs) > -0.6 * len(pairs) or fall < least - 1e-9:
            continue
        n = w[-1][0] - next(d for d, v in reversed(w) if v >= top - least / 4)
        if n >= 5:
            return {"kind": "drop", "days": n, "volts": fall, "readings": len(w)}
    return None


def battery_view(starts):
    source, today = best_source(starts), day_of(time.time())
    d = days(starts, source)
    rest = [x[0] for x in d if x[1] is not None and x[0] > today - 60]
    trend = drop(d, today, 0.15 if source == "e" else 0.2) or {"kind": "hybrid" if not rest and starts and starts[-1]["offCharging"] else "old" if rest and today - rest[-1] > 14
                                                               else "few" if len(rest) < 5 or rest[-1] - rest[0] < 7 else "stable", "readings": len(rest)}
    return {"starts": [i | {"rested": (i["pause"] or 0) >= RESTED} for i in starts[-20:][::-1]], "days": d, "source": source, "trend": trend, "today": today}


# ---- file ----

class History:
    SAVE = 60  # «visto l'ultima volta» cambia a ogni lettura: senza novita' si scrive ogni tanto
    KEEP = 730 * DAY

    def __init__(self, folder, garage, log):
        self.folder, self.garage, self.log, self.lock = Path(folder) / "storico", garage, log, threading.RLock()
        self.car, self.faults, self.saved = None, None, 0
        self.tracker, self.starts, self.battery_saved, self.last = None, [], 0, None

    def key(self, sim):
        return "sim" if sim else (self.garage.current or {}).get("id") or "none"

    def file(self, what, car):
        if not re.fullmatch(r"[A-Za-z0-9-]{1,64}", car):
            raise ValueError("auto non valida")
        return self.folder / what / f"{car}.json"

    def write(self, what, car, value):
        f = self.file(what, car)
        f.parent.mkdir(parents=True, exist_ok=True)
        write_json(f, value)

    def km(self, sim):
        """[chilometri, circa]; None se non si sanno. Una lettura non di oggi vale solo come indicazione."""
        c = None if sim else self.garage.current
        return [round(c["km"]), not c["kmRead"] or time.time() - c["kmAt"] > DAY / 2] if c and c["km"] else None

    # ---- dal thread dell'adattatore ----

    def link(self, sim):
        """Collegamento nuovo: potrebbe essere un'altra auto. Da qui le letture sono di questa, anche se nel garage se ne sceglie un'altra."""
        with self.lock:
            self.flush()
            self.car = self.key(sim)
            self.faults = NEW_LOG | read_json(self.file("faults", self.car), {})
            self.starts = [i for i in read_json(self.file("battery", self.car), []) if i["start"] > time.time() - self.KEEP]
            self.tracker, self.saved, self.battery_saved, self.last = Tracker(max((i["lastOn"] for i in self.starts), default=0)), 0, 0, None

    def change(self, sim, edit):
        if not self.garage.prefs["faultHistory"]:
            return
        with self.lock:
            if self.car is None:
                self.link(sim)
            old, self.faults = self.faults, edit(self.faults)
            shape = lambda l: ({c: len(r["events"]) for c, r in l["faults"].items()}, list(l["reads"]), list(l["freeze"]), l["ready"] is None, l["ev"],
                               {k: (t["is"], t["full"]) for k, t in l["tries"].items()})
            if self.faults != old and (shape(self.faults) != shape(old) or time.time() - self.saved > self.SAVE):
                self.write("faults", self.car, self.faults)
                self.saved = time.time()

    def read(self, sim, lists, declared=None):
        self.change(sim, lambda l: on_read(l, lists, time.time(), self.km(sim), declared))

    def clear(self, sim):
        self.change(sim, lambda l: on_clear(l, time.time(), self.km(sim)))

    def diagnosis(self, sim, freeze, clear, trip, mil):
        self.change(sim, lambda l: on_diagnosis(l, freeze, clear, trip, mil, time.time()))

    def ev(self, sim, values, cells):
        self.change(sim, lambda l: on_ev(l, values, cells, time.time(), self.km(sim)))

    def battery(self, sim, read=(), volts=None, mute=False):
        """[read]: (ora, pid, valore) di un giro; [volts]: tensione misurata dall'adattatore; [mute]: la centralina non risponde, quadro spento."""
        if not self.garage.prefs["batteryHistory"]:
            return
        with self.lock:
            if self.tracker is None or mute and self.car != self.key(sim):
                self.link(sim)
            t, now = self.tracker, time.time()
            calls = [(at, {BY_ID["RPM"]["pid"]: t.rpm, BY_ID["SPEED"]["pid"]: t.speed}.get(pid) or (lambda a, v: t.volts("e", a, v)), v) for at, pid, v in read
                     if pid in (BY_ID["RPM"]["pid"], BY_ID["SPEED"]["pid"], BY_ID["VOLTAGE"]["pid"])]
            if volts is not None:
                calls.append((now, lambda a, v: t.volts("a", a, v), volts))
            if mute:
                calls.append((now, t.rpm, 0))
            for at, feed, v in sorted(calls, key=lambda c: c[0]):
                if t.starts_new(at):
                    self.keep()
                    self.last = None
                feed(at, v)
            i = t.current() if calls else None
            # Subito cio' che potrebbe non tornare piu' (riposo, avviamento, prima carica), il resto ogni minuto.
            shape = lambda x: x and (x["start"], bool(x["firstOn"]), x["offCharging"], {s: (v["rest"] is None, v["low"], v["charge"] is None) for s, v in x["volts"].items()})
            if i and (shape(i) != shape(self.last) or now - self.battery_saved > self.SAVE):
                self.keep()

    def keep(self):
        """L'accensione in corso nel file, al posto di com'era prima. Un collegamento senza niente di misurato non e' da ricordare."""
        i = self.tracker and self.tracker.current()
        if i and i != self.last and (i["volts"] or i["firstOn"] or i["offCharging"]):
            self.starts = [x for x in self.starts if x["start"] != i["start"]] + [i]
            self.write("battery", self.car, self.starts)
            self.last, self.battery_saved = i, time.time()

    def flush(self):
        if self.car is not None:
            self.keep()

    # ---- dalla pagina ----

    def show(self, sim):
        with self.lock:
            car = self.key(sim)
            if car == self.car:
                self.flush()
            log = self.faults if car == self.car else NEW_LOG | read_json(self.file("faults", car), {})
            starts = self.starts if car == self.car else read_json(self.file("battery", car), [])
            return {"log": log | {"faults": {c: view(r) for c, r in log["faults"].items()}}, "battery": battery_view(starts)}

    def past(self, sim):
        """Per la pagina delle anomalie: ogni codice noto dell'auto collegata."""
        with self.lock:
            return {c: view(r) for c, r in self.faults["faults"].items()} if self.faults and self.car == self.key(sim) else {}

    def forget(self, what, car):
        with self.lock:
            self.file(what, car).unlink(missing_ok=True)
            if car == self.car:
                if what == "faults":
                    self.faults = copy.deepcopy(NEW_LOG)
                else:
                    self.starts, self.tracker, self.last = [], Tracker(), None
            self.log(f"storico cancellato: {what}")


def silent(stored, status):
    """Fuori dal CAN il silenzio puo' voler dire «nessun codice»: vale se lo dice anche il PID 01."""
    return stored | {"outcome": OK} if stored["outcome"] == NO_ANSWER and status and status[1] == 0 else stored
