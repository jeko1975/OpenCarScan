"""Il ciclo di lettura: un thread solo parla con l'adattatore e pubblica lo stato. Le stesse regole di Obd.kt."""
import re
import threading
import time
from pathlib import Path

import elm
import avvisi
import centraline
import porte
import registra
import storico
from elm import BY_ID, PIDS, FAILED, NO_ANSWER, OK, UNSUPPORTED, AdapterState, Elm, NoCar

SLOW_EVERY = 6  # la tensione chiesta all'adattatore una volta ogni tanti giri
SLOW_PER_ROUND = 3  # i valori lenti (temperature, sonde, contatori) a turno: le auto recenti ne danno decine e le lancette aspetterebbero
PAUSE = 0.12
CLEAR_MAX_RPM = 1100
ONE_BY_ONE = 600
CHARGING_VOLTS = 13.2  # da qui in su l'alternatore carica: il motore gira
PSA_STEP, PSA_PER_STEP = 2, 3
FAULTS_EVERY, FAULTS_ALL = 30, 300
MORE_STEP = 5  # cambio, gomme ed energia: una centralina per volta, cambiano piano
EV_STEP = 1  # batteria delle elettriche: una centralina per volta
HYBRID_PID = 0x9A  # tensione e corrente della batteria di trazione
SCAN_MAX_KMH, SCAN_CHUNK = 5, 8
BREATHE = 0.4
EMPTY = {"status": "NOT_SET", "device": "", "adapter": "", "protocol": "", "supported": None, "values": {}, "mil": None, "dtcs": None,
         "reading": False, "failed": False, "clear": "NONE", "diag": None, "diagReading": False, "testsReading": False, "scan": None, "volts": None,
         "odometer": None, "cells": None, "moving": False, "fuel": None, "alert": None}


class Log:
    """Registro su file, senza telaio, indirizzi e nome dell'adattatore. Due file: pieno il primo, prende il posto del vecchio."""
    MOST = 256 * 1024
    CLEAN = ((re.compile(r"\b[0-9a-f]{2}(?:[:-][0-9a-f]{2}){5}\b", re.I), "<indirizzo>"), (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"), "<rete>"),
             (re.compile(r"\b(?=[A-Z0-9]*\d)[A-HJ-NPR-Z0-9]{17}\b"), "<telaio>"))

    def __init__(self, folder):
        self.file, self.name, self.seen = Path(folder) / "registro-obd.txt", "", {}

    def __call__(self, text):
        if text.startswith("stato ") or "; riprovo" in text:  # con l'adattatore spento tornano ogni 30 s
            key, now = text.split("; riprovo")[0], time.monotonic()
            if now - self.seen.get(key, -9999) < 600:
                return
            self.seen[key] = now
        if self.name.strip():
            text = text.replace(self.name.strip(), "adattatore")
        for pattern, by in self.CLEAN:
            text = pattern.sub(by, text)
        try:
            if self.file.exists() and self.file.stat().st_size >= self.MOST:
                self.file.replace(self.file.with_name("registro-obd-vecchio.txt"))
            with self.file.open("a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {text}\n")
        except OSError:
            pass  # disco pieno: le lancette vanno avanti


class Obd:
    """[car]: chi sa qual e' l'auto: make(), vin_read(telaio). [log]: funzione che scrive una riga."""

    def __init__(self, log, car, open_port=porte.transport, recorder=None, history=None):
        self.log, self.car, self.open_port, self.recorder, self.history = log, car, open_port, recorder, history
        self.raw, self.fuel, self.limits, self.alarm = None, None, lambda: {}, lambda: None
        self.state, self.version = dict(EMPTY), 0
        self.changed, self.wake = threading.Condition(), threading.Event()
        self.key, self.name, self.port = "", "", None
        self.wants, self.psa_refused, self.one_by_one_failed = set(), "", ("", 0)
        self.apart = ""  # adattatore che a piu' valori insieme non ha risposto: con lui uno per volta
        self.ev_refused = ""
        self.running = True
        self.worker = threading.Thread(target=self.loop, daemon=True)
        self.worker.start()

    # ---- dalla pagina ----

    def choose(self, key, name):
        same, self.key, self.name = key == self.key, key, name
        self.poke(not same)  # lo stesso di prima resta collegato; se stava aspettando di riprovare, riprova subito

    def ask(self, *what):
        """Chiede "codes", "diagnosis", "tests", "scan" o "clear" al prossimo giro; "stop" ferma la ricerca delle centraline."""
        if "stop" in what:
            self.wants.discard("scan")
            return
        if self.state["status"] != "CONNECTED":
            if "clear" in what:
                self.publish(clear="FAILED")
            return
        flags = {"codes": {"reading": True, "failed": False}, "diagnosis": {"diagReading": True}, "tests": {"testsReading": True}, "clear": {"clear": "RUNNING"}, "cells": {"cells": {"running": True, "volts": {}}}, "scan": {"scan": {"total": 0, "done": 0, "found": [], "running": True}}}
        self.publish(**{k: v for w in what for k, v in flags[w].items()})
        self.wants |= set(what)
        self.poke()

    def ask_raw(self, cmd):
        """Una richiesta scritta a mano, di sola lettura; le righe come le da' l'adattatore. None se non e' ammessa."""
        cmd = elm.bare(cmd)
        if not (elm.READS.fullmatch(cmd) or cmd in elm.TERMINAL):
            return None
        if self.state["status"] != "CONNECTED":
            return []
        box = {"cmd": cmd, "done": threading.Event(), "lines": []}
        self.raw = box
        self.poke()
        box["done"].wait(8)
        return box["lines"]

    def poke(self, close=False):
        port = self.port
        if close and port:
            port.close()
        self.wake.set()

    def stop(self):
        self.running = False
        self.poke(True)
        self.worker.join(3)

    def wait(self, version, seconds):
        """Lo stato appena cambia rispetto a [version]."""
        with self.changed:
            self.changed.wait_for(lambda: self.version != version, seconds)
            return {"version": self.version} | self.state

    # ---- il thread ----

    def publish(self, **what):
        with self.changed:
            old = self.state["status"]
            self.state = self.state | what
            self.version += 1
            self.changed.notify_all()
        if "status" in what and what["status"] not in (old, "CONNECTED", "NOT_SET"):
            self.log(f"stato {what['status']} ({self.state['device']})")

    def fresh(self, status, **what):
        self.publish(**EMPTY | {"status": status, "device": self.name} | what)
        if self.recorder and status != "CONNECTED":
            self.recorder.lost()

    def note(self, what, *more, **named):
        """Allo storico; un disco pieno o un file rovinato non fermano la lettura."""
        try:
            if self.history:
                getattr(self.history, what)(self.key == "sim", *more, **named)
        except (OSError, ValueError, KeyError, TypeError) as x:
            self.log(f"storico: {type(x).__name__}: {x}")

    def nap(self, seconds):
        self.wake.wait(seconds)
        self.wake.clear()

    def loop(self):
        backoff = 2
        while self.running:
            key, name = self.key, self.name
            port = self.open_port(key)
            if port is None:
                if self.state["status"] != "NOT_SET":
                    self.fresh("NOT_SET", device="")
                self.nap(5)
                continue
            try:
                # Senza il Wi-Fi dell'adattatore si riguarda ogni 5 s: lo stato resta quello, se no la scritta lampeggia.
                if self.state["status"] not in ("WIFI_OFF", "BT_OFF") or self.state["device"] != name:
                    self.fresh("CONNECTING")
                self.port = port
                port.open()
                if key != self.key:
                    continue
                if self.session(Elm(port), key):
                    backoff = 2
            except porte.WifiOff:
                self.fresh("WIFI_OFF")
                self.nap(5)
            except porte.BluetoothOff:
                self.fresh("BT_OFF")
                self.nap(5)
            except NoCar:
                self.fresh("NO_CAR")
                self.nap(10)
            except Exception as e:
                if key != self.key or not self.running:  # canale chiuso apposta
                    continue
                connected = self.state["status"] == "CONNECTED"
                self.log(f"{type(e).__name__}: {e}; riprovo fra {backoff} s")
                self.fresh("BUSY" if isinstance(e, porte.Busy) else "ERROR")
                self.nap(2 if connected else backoff)
                backoff = 2 if connected else min(backoff * 2, 30)
            finally:
                self.port = None
                try:
                    port.close()
                except OSError:
                    pass

    def session(self, e, key):
        """Dal collegamento fino a quando cambia l'adattatore. False se l'auto non risponde."""
        e.init()
        rest = e.adapter_volts()
        self.fresh("SEARCHING", adapter=e.version)
        silence = None
        try:
            have = e.supported()
        except NoCar:
            have = set()
        except OSError as x:
            have, silence = set(), x
        lately = self.one_by_one_failed[0] == key and time.monotonic() - self.one_by_one_failed[1] < ONE_BY_ONE
        if not have and (CHARGING_VOLTS if rest is None else rest) >= CHARGING_VOLTS and not lately:
            # Motore acceso e auto muta: la ricerca automatica di alcuni cloni sbaglia. E' lunga: ogni dieci minuti.
            have = e.supported_one_by_one()
            self.log(f"protocolli provati uno per uno: {e.protocol if have else 'nessuno risponde'}")
            if not have:
                self.one_by_one_failed = key, time.monotonic()
        e.together &= key != self.apart
        ev_named = self.ev_named(key)
        sure = elm.TABLES.surely(self.car.make(), self.car.model()) or self.car.fuel() == "electric"
        if not have and silence and not sure:
            raise silence
        ev_car, ev, ev_km, ev_reads = self.ev_car(key), {}, None, []
        if not have and ev_car and sure and e.choose("7" if centraline.wide(ev_car.reads[0].address) else "6"):
            # Molte elettriche non rispondono alle richieste standard: ci sono se risponde la batteria.
            ev, ev_km, ev_reads = self.probe_ev(e, key, ev_car, True)
        if not have and not ev:
            self.fresh("NO_CAR", adapter=e.version, volts=rest)
            self.note("battery", volts=rest, mute=True)
            self.port.close()
            self.nap(10)
            return False
        self.log(f"collegato a {self.name} ({e.version}, protocollo {e.protocol}), PID: " + " ".join(f"{p:02X}" for p in sorted(have)))
        try:
            vin = e.vin()
            if vin:
                self.car.vin_read(vin, key)
        except NoCar:
            pass
        except OSError as x:
            self.log(f"telaio non letto: {x}")
        self.note("link")
        self.note("battery", volts=rest)
        values = self.probe_psa(e, key, have)
        fuel = None
        try:
            fuel = e.read_byte(elm.FUEL_TYPE) if elm.FUEL_TYPE in have else None
        except OSError:
            pass
        speed_too = BY_ID["SPEED"]["pid"] not in have
        # La tabella dell'auto e, se non risponde nessuno, il PID 9A di quelle che lo dichiarano.
        others = elm.TABLES.any_car
        for c in ([ev_car] if ev_car is not others else []) + ([others] if HYBRID_PID in have else []) if have and ev_car else []:
            if not ev:
                ev, ev_km, ev_reads = self.probe_ev(e, key, c, speed_too, sure or centraline.electrified(fuel) or fuel is None and centraline.unproved(c))
        if ev_car:
            self.log("batteria di trazione: " + (" ".join(ev) or "nessun dato"))
        values |= ev
        try:
            km = values.get("PSA_ODOMETER") or ev_km or e.odometer(have)
        except OSError:
            km = None
        mine = [p for p in elm.STANDARD if p["pid"] in have]
        psa = [p for p in elm.PSA_PIDS if p["id"] in values]
        self.fuel = registra.FUELS.get(fuel)
        # Le letture della batteria, una centralina per volta.
        batteries = {}
        for r in ev_reads:
            batteries.setdefault(r.address, []).append(r)
        batteries, ev_turn, ev_at = list(batteries.values()), 0, 0
        shown = [p for p in PIDS if p["id"] in ev and p not in mine]
        # Quello che serve al consumo si legge a ogni giro, come le lancette.
        fast = {*elm.FAST, *[i for i in ("FUEL_RATE", "FUEL_MASS", "MAF") if BY_ID[i]["pid"] in have][:1]}
        # Cambio, gomme ed energia si cercano a collegamento fatto, una centralina per giro: i valori soliti non aspettano.
        make, model = self.car.make(), self.car.model()
        todo, extra, more_at = {}, [], 0
        for r in elm.TABLES.others(make, model) if key != self.ev_refused else []:
            todo.setdefault(r.address, []).append(r)
        todo = list(todo.items())
        if key == "sim":
            self.port.more = [r for _, some in todo for r in some]
        at = 0
        self.wants, gate = {"codes"}, avvisi.Gate()
        self.fresh("CONNECTED", fuel=self.fuel, adapter=e.version, protocol=e.protocol, supported=[p["id"] for p in mine + psa + shown], values=values, volts=rest, odometer=km)
        turn = psa_turn = 0
        psa_at = time.monotonic() + PSA_STEP
        faults_at, all_at = time.monotonic() + FAULTS_EVERY, time.monotonic() + FAULTS_ALL
        # Scelta un'altra auto nel garage, o riconosciuta dal telaio: si riparte, se no la sua batteria non si vede.
        while self.running and key == self.key and self.ev_named(key) is ev_named:
            now = time.monotonic()
            if "clear" in self.wants:
                self.wants.discard("clear")
                self.clear(e, have)
            if "codes" in self.wants:
                self.wants.discard("codes")
                self.read_codes(e, key, have)
            if self.wants & {"diagnosis", "tests"}:
                self.read_diagnosis(e, have)
            if "cells" in self.wants:
                self.read_cells(e, key, make)
            if "scan" in self.wants:
                self.scan(e, key, have)
            if now >= faults_at:
                # Spia e numero possono non cambiare (un codice al posto di un altro): ogni tanto si rileggono comunque.
                faults_at = now + FAULTS_EVERY
                s = elm.MONITOR_STATUS in have and e.monitor_status()
                if now >= all_at or s and s[0] != self.state["mil"]:
                    all_at = now + FAULTS_ALL
                    self.read_codes(e, key, have)
            slow = turn % SLOW_EVERY == 0
            turn += 1
            values = dict(self.state["values"])
            read = []
            often = fast | set(self.limits())  # un avviso non puo' aspettare il giro lento
            first, slow_ones = [p for p in mine if p["id"] in often], [p for p in mine if p["id"] not in often]
            some = e.some(first, slow_ones, at, SLOW_PER_ROUND)
            try:
                got = e.read_all(first + some)
            except OSError:
                if e.bad and not e.good:
                    self.apart = key
                raise
            for p, v in got:
                self.put(values, p, v)
                if v is not None:
                    read.append((time.time(), p["pid"], v))
            at += len(some)
            if psa and now >= psa_at:
                psa_at = now + PSA_STEP
                some = [psa[(psa_turn + i) % len(psa)] for i in range(min(PSA_PER_STEP, len(psa)))]
                psa_turn += len(some)
                self.with_psa(e, key, lambda: [self.put(values, p, (b := e.psa_read(p["did"])) and elm.value(p, b)) for p in some])
            if batteries and now >= ev_at:
                ev_at = now + EV_STEP
                some = batteries[ev_turn % len(batteries)]
                ev_turn += 1
                got, _ = self.read_ev(e, key, some, speed_too)
                for f in {f.id for r in some for f in r.fields} & {p["id"] for p in shown}:
                    self.put(values, BY_ID[f], got.get(f))
                    if f in got:
                        read.append((time.time(), BY_ID[f]["pid"], got[f]))
                centraline.derive(values)
                read += [(time.time(), BY_ID[i]["pid"], values[i]) for i in ("EV_POWER", "EV_CELL_DELTA") if i in values]
            if todo:
                address, some = todo.pop(0)
                seen = {f.id for r in extra for f in r.fields} | {i for i in ev}
                some = [r._replace(fields=[f for f in r.fields if f.id not in seen]) for r in some]
                got = {}

                def find():
                    for r in some:
                        new = {i: v for i, v in e.ev(r).items() if i not in got} if r.fields else {}
                        if new:
                            got.update(new)
                            extra.append(r._replace(fields=[f for f in r.fields if f.id in new]))
                self.alone(key, lambda: e.at(address, find))
                if got:
                    values |= got
                    self.log("altri valori: " + " ".join(got))
                    ids = {*self.state["supported"], *got}
                    self.publish(supported=[p["id"] for p in PIDS if p["id"] in ids])
            elif extra and now >= more_at:
                more_at = now + MORE_STEP
                some = [r for r in extra if r.address == extra[0].address]
                extra = [r for r in extra if r not in some] + some
                got, _ = self.read_ev(e, key, some, False)
                for i in {f.id for r in some for f in r.fields}:
                    self.put(values, BY_ID[i], got.get(i))
                    if i in got:
                        read.append((time.time(), BY_ID[i]["pid"], got[i]))
            volts = e.adapter_volts() if slow and "VOLTAGE" not in values else self.state["volts"]
            self.publish(values=values, volts=volts, moving=self.moving(values))
            if self.recorder:
                self.recorder.feed(read, self.state["dtcs"], key == "sim", self.fuel)
            self.note("battery", read, volts if slow and "VOLTAGE" not in values else None)
            new = gate.feed(read, self.state["dtcs"], self.limits())
            if new:
                self.publish(alert={"at": time.time(), "list": new})
                self.alarm()
            box, self.raw = self.raw, None
            if box:
                try:
                    box["lines"] = e.send(box["cmd"], 5)
                finally:
                    box["done"].set()
            if not self.wants:
                self.nap(PAUSE)
        return True

    @staticmethod
    def put(values, p, v):
        if v is None:
            values.pop(p["id"], None)
        else:
            values[p["id"]] = v

    def moving(self, values):
        """Con isteresi, per non cambiare a ogni semaforo."""
        v = values.get("SPEED")
        return self.state["moving"] if v is None or 1 <= v < 5 else v >= 5

    # ---- auto elettriche e tutte le centraline ----

    def ev_named(self, key):
        """La tabella che spetta a marca e modello di adesso. Il simulatore fa la batteria solo se il nome e' di un'elettrica."""
        model = self.car.model()
        return elm.TABLES.car(self.car.make(), model) if key != "sim" or elm.TABLES.surely(self.car.make(), model) else None

    def ev_car(self, key):
        """La tabella della batteria di quest'auto; None se non c'e' o se l'adattatore non sa cambiare indirizzo."""
        if key == self.ev_refused:
            return None
        if key == "sim":
            self.port.ev = self.ev_named(key)
        return self.ev_named(key)

    def alone(self, key, block):
        try:
            return block()
        except AdapterState:
            self.ev_refused = key  # con questo adattatore basta
            raise

    def read_ev(self, e, key, reads, speed):
        """(valori, con quelli ricavati; chilometri totali). La velocita' solo con [speed]."""
        out = {}
        for a in dict.fromkeys(r.address for r in reads):
            self.alone(key, lambda: e.at(a, lambda: [out.update(e.ev(r)) for r in reads if r.address == a]))
        km = out.pop("ODOMETER", None)
        if not speed:
            out.pop("SPEED", None)
        centraline.derive(out)
        return out, km

    def probe_ev(self, e, key, car, speed, sure=True):
        """(valori, chilometri, letture che li danno). Di ogni valore vale la prima lettura che risponde: la tabella ne ha piu' d'una perche'
        la stessa auto cambia centralina con gli anni. Se non si sa che e' elettrica o ibrida ([sure]) serve prima una tensione vera:
        un'auto a benzina col suo stesso nome non ne ha."""
        if not sure:
            volts = [r._replace(fields=[f for f in r.fields if f.id == "EV_VOLTAGE"]) for r in car.reads if any(f.id == "EV_VOLTAGE" for f in r.fields)]
            if not any(self.read_ev(e, key, [r], False)[0].get("EV_VOLTAGE", 0) >= centraline.TRACTION for r in volts):
                return {}, None, []
        found = {}  # valore -> (numero, lettura)
        for a in dict.fromkeys(r.address for r in car.reads):
            def read(some=[r for r in car.reads if r.address == a]):
                for r in some:
                    for i, v in e.ev(r).items():
                        # Uno zero puo' essere di una centralina che quel dato non lo tiene: se un'altra ne da' uno vero vale quello.
                        if i not in found or found[i][0] == 0 and v and i not in ("EV_CURRENT", "SPEED"):
                            found[i] = v, r
            self.alone(key, lambda: e.at(a, read))
        km = found.pop("ODOMETER", (None,))[0]
        if not speed:
            found.pop("SPEED", None)
        if not set(found) - {"SPEED"}:
            return {}, None, []
        reads = [r._replace(fields=mine) for r in car.reads if (mine := [f for f in r.fields if f.id in found and found[f.id][1] is r])]
        out = {i: v for i, (v, _) in found.items()}
        centraline.derive(out)
        return out, km, reads

    def read_cells(self, e, key, make):
        """Le celle della batteria una per una, dalla prima centralina che le da'."""
        self.publish(cells={"running": True, "volts": {}})
        found = {}
        for some in elm.TABLES.cells_of(make) if key != self.ev_refused else []:
            found = self.alone(key, lambda: e.cells(some, lambda: self.running and key == self.key))
            if len(found) >= 8:
                break
        self.wants.discard("cells")
        found = found if len(found) >= 8 else {}
        self.log(f"celle: {len(found)}" + (f", da {min(found.values()):.3f} a {max(found.values()):.3f} V" if found else ""))
        if found:
            self.note("ev", self.state["values"], found)
        self.publish(cells={"running": False, "volts": found, "at": time.time()})

    def scan(self, e, key, have):
        """Diagnosi di tutte le centraline, a gruppi: in mezzo si legge la velocita', e se l'auto si muove ci si ferma."""
        slots = [] if key == self.ev_refused else elm.TABLES.slots("Ford" if key == "sim" else self.car.make(), e.protocol)
        start, found, done, read_at = time.monotonic(), [], 0, 0
        for i in range(0, len(slots), SCAN_CHUNK):
            if not self.running or key != self.key:
                raise OSError("chiuso")
            if "scan" not in self.wants:
                break
            if BY_ID["SPEED"]["pid"] in have and time.monotonic() - read_at > BREATHE:
                read_at, values = time.monotonic(), dict(self.state["values"])
                v = e.read(BY_ID["SPEED"])
                self.put(values, BY_ID["SPEED"], v)
                self.publish(values=values, moving=self.moving(values))
                if v is not None and v >= SCAN_MAX_KMH:
                    break
            some = slots[i:i + SCAN_CHUNK]
            # Prima chi c'e' (svelto); poi le domande, che vogliono piu' comandi all'adattatore.
            found += self.alone(key, lambda: [u for s in e.present_units(some) if (u := e.unit(s))])
            done += len(some)
            self.publish(scan={"total": len(slots), "done": done, "found": list(found), "running": True})
        self.wants.discard("scan")
        self.log(f"centraline in {time.monotonic() - start:.0f} s su {len(slots)} indirizzi: " + ("; ".join(
            " ".join([u["address"], u["kind"], u["outcome"], *(f"{f['code']}-{f['type']:02X}/{f['status']:02X}" for f in u["faults"])]) for u in found) or "nessuna"))
        self.publish(scan={"total": len(slots), "done": done, "found": found, "running": False})

    # ---- dati PSA ----

    def psa_car(self, e, key):
        return key != "sim" and key != self.psa_refused and elm.psa_applies(self.car.make(), e.protocol)

    def with_psa(self, e, key, block):
        try:
            return e.psa(block)
        except AdapterState:
            self.psa_refused = key  # con questo adattatore basta
            raise

    def probe_psa(self, e, key, have):
        """Dati propri delle auto PSA, solo se i loro numeri tornano con quelli standard. Nel registro i byte come arrivano."""
        if not self.psa_car(e, key):
            return {}
        raw = {}

        def ask(dids):
            for d in dids:
                b = e.psa_read(d)
                if b is not None:
                    raw[d] = b

        def block():
            ask((elm.DID_COOLANT, elm.DID_RPM))
            if raw:
                ask([p["did"] for p in elm.PSA_PIDS] + list(elm.LOG_ONLY))
        if not self.with_psa(e, key, block):
            self.log("dati PSA: l'adattatore non sa cambiare indirizzo")
            return {}
        if not raw:
            self.log("dati PSA: la centralina motore non risponde al 6A8")
            return {}
        now = lambda i: e.read(BY_ID[i]) if BY_ID[i]["pid"] in have else None
        good = elm.psa_verified(now("COOLANT"), now("RPM"), raw.get(elm.DID_COOLANT), raw.get(elm.DID_RPM))
        self.log(f"dati PSA: {'confermati' if good else 'non confermati dai valori standard, non mostrati'}; " +
                 " ".join(f"{d:04X}={bytes(b).hex().upper()}" for d, b in raw.items()))
        return {p["id"]: v for p in elm.PSA_PIDS if p["did"] in raw and (v := elm.value(p, raw[p["did"]])) is not None} if good else {}

    # ---- codici ----

    def read_codes(self, e, key, have):
        try:
            status = e.monitor_status() if elm.MONITOR_STATUS in have else None
            stored = e.diagnosis(lambda: e.codes(3))
            maker = self.psa_faults(e, key)
        except NoCar:
            raise
        except OSError as x:
            self.log(f"lettura dei codici non riuscita: {x}")
            self.publish(reading=False, failed=True)
            return
        names = lambda l: list(dict.fromkeys(c for c, _ in l["codes"]))
        # Una centralina dice «nessuno» e un'altra non si legge: non si puo' dire che non ce ne sono.
        # Fuori dal CAN il silenzio puo' voler dire «nessun codice»: vale se lo dice anche il PID 01.
        codes = (None if stored["partial"] and not stored["codes"] else names(stored)) if stored["outcome"] == OK else \
            [] if stored["outcome"] == NO_ANSWER and status and status[1] == 0 else None
        self.note("read", {"stored": storico.silent(stored, status), "maker": maker}, status[1] if status else None)
        before = (self.state["diag"] or {}).get("maker")
        if maker and maker["outcome"] == FAILED and before and before["codes"]:  # una lettura andata male non fa sparire i codici di prima
            maker = before | {"partial": True}
        if maker and maker["codes"]:
            codes = list(dict.fromkeys((codes or []) + names(maker)))
        mil = status[0] if status else None
        self.log(f"codici di errore {'non letti (' + stored['outcome'] + ')' if codes is None else ' '.join(codes) or 'nessuno'}, spia {mil}")
        self.publish(mil=mil, dtcs=codes, reading=False, failed=stored["outcome"] == FAILED, diag=(self.state["diag"] or {}) | {"stored": stored, "maker": maker})

    def psa_faults(self, e, key):
        if not self.psa_car(e, key):
            return None
        got = [elm.code_list(FAILED), "l'adattatore non sa cambiare indirizzo"]
        try:
            self.with_psa(e, key, lambda: got.__setitem__(slice(None), e.psa_faults()))
        except NoCar:
            raise
        except OSError as x:
            got = [elm.code_list(FAILED), str(x)]
        self.log(f"codici dalla centralina motore PSA: {got[0]['outcome']}; {got[1]}")
        return got[0]

    def clear(self, e, have):
        """Mode 04, coi controlli rifatti qui sui valori appena letti: ferma, e motore spento o al minimo. Prima i codici nel registro."""
        speed = e.read(BY_ID["SPEED"])
        rpm = e.read(BY_ID["RPM"]) if BY_ID["RPM"]["pid"] in have else None
        if speed is None or speed > 0 or rpm is not None and rpm > CLEAR_MAX_RPM:
            self.log(f"cancellazione dei codici rifiutata (velocita' {speed}, giri {rpm})")
            self.publish(clear="REFUSED")
            return
        self.log(f"cancellazione dei codici; prima: {' '.join(self.state['dtcs'] or []) or 'nessuno o non letti'}, spia {self.state['mil']}")
        try:
            done = e.clear_codes()
        except OSError as x:
            self.log(f"cancellazione non riuscita: {x}")
            done = False
        if done:
            self.note("clear")
        self.log("codici cancellati" if done else "l'auto non ha accettato la cancellazione")
        again = "sinceClear" in (self.state["diag"] or {})  # i controlli sono ripartiti da zero: si rileggono
        self.wants |= {"codes", "diagnosis"} if again else {"codes"}
        self.publish(diag=None, scan=None, diagReading=again, reading=True, clear="DONE" if done else "FAILED")

    # ---- diagnosi ----

    def read_diagnosis(self, e, have):
        """Una parte alla volta, ognuna pubblicata appena letta; fra una richiesta e l'altra si leggono velocita' e giri."""
        last = time.monotonic()

        def breathe():
            nonlocal last
            if not self.running or self.port is None:
                raise OSError("chiuso")
            if time.monotonic() - last < BREATHE:
                return
            values = dict(self.state["values"])
            e.plain(lambda: [self.put(values, BY_ID[i], e.read(BY_ID[i])) for i in ("SPEED", "RPM") if BY_ID[i]["pid"] in have])
            self.publish(values=values, moving=self.moving(values))
            last = time.monotonic()

        def step(name, failed, read):
            breathe()
            try:
                r = e.diagnosis(read)
            except NoCar:
                raise
            except OSError as x:
                self.log(f"diagnosi, {name}: {x}")
                r = failed
            self.publish(diag=(self.state["diag"] or {}) | {name: r})
            return r

        if "diagnosis" in self.wants:
            self.wants.discard("diagnosis")
            none = elm.code_list(FAILED)
            pending = step("pending", none, lambda: e.codes(7))
            permanent = step("permanent", none, lambda: e.codes(10))
            freeze = step("freeze", {"outcome": FAILED, "frames": [], "partial": False}, lambda: e.freeze_frames(breathe))
            lost = {"outcome": FAILED, "ecus": [], "partial": False}
            checks = lambda pid, diesel: e.readiness(pid, diesel) if pid in have else lost | {"outcome": UNSUPPORTED}
            clear = step("sinceClear", lost, lambda: checks(elm.MONITOR_STATUS, None))
            diesel = next((x["diesel"] for x in clear["ecus"] if x["done"]), None)
            trip = step("thisTrip", lost, lambda: checks(elm.MONITOR_TRIP, diesel))
            self.note("read", {"pending": pending, "permanent": permanent})
            self.note("diagnosis", freeze, clear, trip, self.state["mil"])
            self.note("ev", self.state["values"], {})
            self.publish(diagReading=False)
        if "tests" in self.wants:
            self.wants.discard("tests")
            step("tests", {"outcome": FAILED, "tests": [], "partial": False}, lambda: e.self_tests(breathe))
            self.publish(testsReading=False)
