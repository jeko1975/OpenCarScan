"""Il ciclo di lettura: un thread solo parla con l'adattatore e pubblica lo stato. Le stesse regole di Obd.kt."""
import re
import threading
import time
from pathlib import Path

import elm
import avvisi
import porte
import registra
from elm import BY_ID, FAILED, NO_ANSWER, OK, UNSUPPORTED, AdapterState, Elm, NoCar

SLOW_EVERY = 6  # la tensione chiesta all'adattatore una volta ogni tanti giri
SLOW_PER_ROUND = 3  # i valori lenti (temperature, sonde, contatori) a turno: le auto recenti ne danno decine e le lancette aspetterebbero
PAUSE = 0.12
CLEAR_MAX_RPM = 1100
CHARGING_VOLTS = 13.2  # da qui in su l'alternatore carica: il motore gira
PSA_STEP, PSA_PER_STEP = 2, 3
FAULTS_EVERY, FAULTS_ALL = 30, 300
BREATHE = 0.4
EMPTY = {"status": "NOT_SET", "device": "", "adapter": "", "protocol": "", "supported": None, "values": {}, "mil": None, "dtcs": None,
         "reading": False, "failed": False, "clear": "NONE", "diag": None, "diagReading": False, "testsReading": False, "volts": None,
         "odometer": None, "moving": False, "fuel": None, "alert": None}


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

    def __init__(self, log, car, open_port=porte.transport, recorder=None):
        self.log, self.car, self.open_port, self.recorder = log, car, open_port, recorder
        self.raw, self.fuel, self.limits, self.alarm = None, None, lambda: {}, lambda: None
        self.state, self.version = dict(EMPTY), 0
        self.changed, self.wake = threading.Condition(), threading.Event()
        self.key, self.name, self.port = "", "", None
        self.wants, self.psa_refused, self.one_by_one_failed = set(), "", ""
        self.running = True
        self.worker = threading.Thread(target=self.loop, daemon=True)
        self.worker.start()

    # ---- dalla pagina ----

    def choose(self, key, name):
        same, self.key, self.name = key == self.key, key, name
        self.poke(not same)  # lo stesso di prima resta collegato; se stava aspettando di riprovare, riprova subito

    def ask(self, *what):
        """Chiede "codes", "diagnosis", "tests" o "clear" al prossimo giro."""
        if self.state["status"] != "CONNECTED":
            if "clear" in what:
                self.publish(clear="FAILED")
            return
        flags = {"codes": {"reading": True, "failed": False}, "diagnosis": {"diagReading": True}, "tests": {"testsReading": True}, "clear": {"clear": "RUNNING"}}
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
        try:
            have = e.supported()
        except NoCar:
            have = set()
        if not have and (rest or 0) >= CHARGING_VOLTS and key != self.one_by_one_failed:
            # Motore acceso e auto muta: la ricerca automatica di alcuni cloni sbaglia. Una volta sola per adattatore.
            have = e.supported_one_by_one()
            self.log(f"protocolli provati uno per uno: {e.protocol if have else 'nessuno risponde'}")
            if not have:
                self.one_by_one_failed = key
        if not have:
            self.fresh("NO_CAR", adapter=e.version, volts=rest)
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
        values = self.probe_psa(e, key, have)
        try:
            km = values.get("PSA_ODOMETER") or e.odometer(have)
        except OSError:
            km = None
        mine = [p for p in elm.STANDARD if p["pid"] in have]
        psa = [p for p in elm.PSA_PIDS if p["id"] in values]
        try:
            self.fuel = registra.FUELS.get(e.read_byte(elm.FUEL_TYPE)) if elm.FUEL_TYPE in have else None
        except OSError:
            self.fuel = None
        # Quello che serve al consumo si legge a ogni giro, come le lancette.
        fast = {*elm.FAST, *[i for i in ("FUEL_RATE", "MAF") if BY_ID[i]["pid"] in have][:1]}
        at = 0
        self.wants, gate = {"codes"}, avvisi.Gate()
        self.fresh("CONNECTED", fuel=self.fuel, adapter=e.version, protocol=e.protocol, supported=[p["id"] for p in mine + psa], values=values, volts=rest, odometer=km)
        turn = psa_turn = 0
        psa_at = time.monotonic() + PSA_STEP
        faults_at, all_at = time.monotonic() + FAULTS_EVERY, time.monotonic() + FAULTS_ALL
        while self.running and key == self.key:
            now = time.monotonic()
            if "clear" in self.wants:
                self.wants.discard("clear")
                self.clear(e, have)
            if "codes" in self.wants:
                self.wants.discard("codes")
                self.read_codes(e, key, have)
            if self.wants & {"diagnosis", "tests"}:
                self.read_diagnosis(e, have)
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
            now = fast | set(self.limits())  # un avviso non puo' aspettare il giro lento
            first, slow_ones = [p for p in mine if p["id"] in now], [p for p in mine if p["id"] not in now]
            for p in first + [slow_ones[(at + i) % len(slow_ones)] for i in range(min(SLOW_PER_ROUND, len(slow_ones)))]:
                v = e.read(p)
                self.put(values, p, v)
                if v is not None:
                    read.append((time.time(), p["pid"], v))
            at += SLOW_PER_ROUND
            if psa and now >= psa_at:
                psa_at = now + PSA_STEP
                some = [psa[(psa_turn + i) % len(psa)] for i in range(min(PSA_PER_STEP, len(psa)))]
                psa_turn += len(some)
                self.with_psa(e, key, lambda: [self.put(values, p, (b := e.psa_read(p["did"])) and elm.value(p, b)) for p in some])
            volts = e.adapter_volts() if slow and "VOLTAGE" not in values else self.state["volts"]
            self.publish(values=values, volts=volts, moving=self.moving(values))
            if self.recorder:
                self.recorder.feed(read, self.state["dtcs"], key == "sim", self.fuel)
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
        self.log("codici cancellati" if done else "l'auto non ha accettato la cancellazione")
        again = "sinceClear" in (self.state["diag"] or {})  # i controlli sono ripartiti da zero: si rileggono
        self.wants |= {"codes", "diagnosis"} if again else {"codes"}
        self.publish(diag=None, diagReading=again, reading=True, clear="DONE" if done else "FAILED")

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
            step("pending", none, lambda: e.codes(7))
            step("permanent", none, lambda: e.codes(10))
            step("freeze", {"outcome": FAILED, "frames": [], "partial": False}, lambda: e.freeze_frames(breathe))
            lost = {"outcome": FAILED, "ecus": [], "partial": False}
            checks = lambda pid, diesel: e.readiness(pid, diesel) if pid in have else lost | {"outcome": UNSUPPORTED}
            clear = step("sinceClear", lost, lambda: checks(elm.MONITOR_STATUS, None))
            diesel = next((x["diesel"] for x in clear["ecus"] if x["done"]), None)
            step("thisTrip", lost, lambda: checks(elm.MONITOR_TRIP, diesel))
            self.publish(diagReading=False)
        if "tests" in self.wants:
            self.wants.discard("tests")
            step("tests", {"outcome": FAILED, "tests": [], "partial": False}, lambda: e.self_tests(breathe))
            self.publish(testsReading=False)
