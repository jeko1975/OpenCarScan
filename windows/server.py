"""Il server locale della finestra. Risponde solo a questo computer e solo a chi conosce la chiave."""
import base64
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
import webbrowser
import winsound
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import codici
import listini
import porte
from elm import BY_ID, COMMON, EV_DID, TABLES
from garage import Garage, years
from obd import Log, Obd
from storico import History
from registra import CAR_FUEL, Recorder, csv, litres_per_hour, read, trip

TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml"}
STYLES = {s["id"] for s in COMMON["styles"]}
CODE = re.compile(r"[PCBU][0-9A-F]{4}")
PAGES = {"bluetooth": "ms-settings:bluetooth", "wifi": "ms-settings:network-wifi"}


class App:
    """Lo stato dell'app: preferenze, auto e collegamento. [window]: full() e save(nome, testo), della finestra vera."""

    def __init__(self, data, web, lang, fahrenheit=False, miles=False):
        self.data, self.web, self.lang, self.fahrenheit, self.miles, self.window = Path(data), Path(web), lang, fahrenheit, miles, None
        self.data.mkdir(parents=True, exist_ok=True)
        self.garage, self.log = Garage(data), Log(data)
        self.recorder = Recorder(data, self.garage, self.log)
        self.history = History(data, self.garage, self.log)
        self.obd = Obd(self.log, self.garage, recorder=self.recorder, history=self.history)
        self.obd.limits = lambda: self.garage.prefs["alerts"]
        self.obd.alarm = lambda: self.garage.prefs["sound"] and winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        self.connect()

    def connect(self):
        a = self.garage.prefs["adapter"]
        self.log.name = a["name"]
        self.obd.choose(a["key"], a["name"])

    # ---- chiamate della pagina: api_<nome>(richiesta) ----

    def api_start(self, q):
        return {"lang": self.lang, "fahrenheit": self.fahrenheit, "miles": self.miles, "years": years()}

    def api_now(self, q):
        """Lo stato appena cambia, con la descrizione di ogni codice."""
        s = self.obd.wait(q.get("version"), 8)
        g = self.garage
        car = g.current
        if car and s["odometer"] and g.prefs["adapter"]["key"] != "sim" and (s["odometer"] > car["km"] + 1 or not car["kmRead"] and s["odometer"] >= car["km"] - 1):
            g.update(km=round(s["odometer"]), kmAt=time.time(), kmRead=True)
            car = g.current
        psa = any(0 < p["did"] < EV_DID and p["id"] in (s["supported"] or []) for p in COMMON["pids"]) or s["device"] != "" and g.prefs["adapter"]["key"] != "sim" and g.psa()
        d = s["diag"] or {}
        codes = {c for part in ("stored", "maker", "pending", "permanent") for c, _ in (d.get(part) or {}).get("codes", [])} | set(s["dtcs"] or []) | {f["code"] for u in (s["scan"] or {}).get("found", []) for f in u["faults"]}
        burning = litres_per_hour(s["values"], CAR_FUEL.get((car or {}).get("fuel")) or s["fuel"], (car or {}).get("cc", 0)) if s["status"] == "CONNECTED" else None
        return s | {"psa": psa, "hasCells": bool(TABLES.cells_of(g.make())), "burning": burning, "names": {c: codici.describe(c, self.lang, psa, g.make()) for c in codes},
                    "psaCodes": [c for c in codes if psa and (c in codici.DTC["psa"] or c in codici.PSA)],
                    "car": car and car | {"makeShown": g.make(), "yearShown": g.year()}, "cars": [c | {"makeShown": g.make(c)} for c in g.prefs["cars"]],
                    "adapterKey": g.prefs["adapter"]["key"], "adapterName": g.prefs["adapter"]["name"], "style": g.prefs["style"], "temp": g.prefs["temp"],
                    "recording": self.recorder.status, "past": self.history.past(g.prefs["adapter"]["key"] == "sim")} | {k: g.prefs[k] for k in ("units", "record", "alerts", "sound", "chart", "faultHistory", "batteryHistory")}

    def changed(self):
        self.obd.publish()
        return {}

    def api_ask(self, q):
        self.obd.ask(*[w for w in q["what"] if w in ("codes", "diagnosis", "tests", "clear", "scan", "stop", "cells")])
        return {}

    def api_ports(self, q):
        return porte.com_ports()

    def api_scan(self, q):
        try:
            return {"found": porte.ble_scan()}
        except porte.BluetoothOff:
            return {"off": True, "found": []}

    def api_adapter(self, q):
        key = q["key"]
        if key and porte.transport(key) is None:
            raise ValueError("adattatore non valido")
        self.garage.choose(key, str(q.get("name") or "")[:80])
        self.connect()
        return self.changed()

    def api_save(self, q):
        if q.get("style") in STYLES:
            self.garage.save(style=q["style"])
        if q.get("temp") in ("auto", "c", "f"):
            self.garage.save(temp=q["temp"])
        if q.get("units") in ("auto", "metric", "imperial"):
            self.garage.save(units=q["units"])
        self.garage.save(**{k: q[k] for k in ("record", "sound", "faultHistory", "batteryHistory") if isinstance(q.get(k), bool)})
        if isinstance(q.get("alerts"), dict):
            number = lambda x: float(x) if isinstance(x, (int, float)) else None
            self.garage.save(alerts={i: [number(v[0]), number(v[1])] for i, v in q["alerts"].items() if i in BY_ID and len(v) == 2})
        if isinstance(q.get("chart"), list):
            self.garage.save(chart=[i for i in q["chart"] if i in BY_ID][:6])
        return self.changed()

    def api_car(self, q):
        what = {k: str(q[k]).strip()[:60] for k in ("name", "make", "model") if k in q} | ({"year": int(q["year"] or 0)} if "year" in q else {})
        if "make" in what and what["make"] != (self.garage.current or {}).get("make", ""):
            what["model"] = ""  # marca nuova: il modello di prima non vale piu'
        if q.get("fuel") in ("", *CAR_FUEL):
            what["fuel"] = q["fuel"]
        what |= {k: max(0, float(q[k] or 0)) for k in ("cc", "price", "km") if k in q} | ({"kmAt": time.time(), "kmRead": False} if "km" in q else {})
        if isinstance(q.get("upkeep"), list):
            what["upkeep"] = [{"name": str(u.get("name") or "")[:60], "everyKm": max(0, float(u.get("everyKm") or 0)), "everyMonths": max(0, int(u.get("everyMonths") or 0)),
                               "lastKm": max(0, float(u.get("lastKm") or 0)), "lastDate": str(u.get("lastDate") or "")[:10]} for u in q["upkeep"][:50]]
        self.garage.update(**what)
        return self.changed()

    # ---- registrazioni e terminale ----

    def api_record(self, q):
        self.recorder.start() if q["on"] else self.recorder.stop(True)
        return self.changed()

    def api_recordings(self, q):
        return self.recorder.list()

    def api_recording(self, q):
        r = read(self.recorder.path(q["name"]))
        car = next((c for c in self.garage.prefs["cars"] if c["id"] == r["car"]), {})
        return r | {"trip": trip(r, car.get("fuel", ""), car.get("cc", 0)), "price": car.get("price", 0)}

    def api_keep(self, q):
        self.recorder.keep(q["name"], bool(q["on"]))
        return {}

    def api_forget(self, q):
        self.recorder.delete(q["name"])
        return {}

    def api_csv(self, q):
        """Per il foglio di calcolo: solo ora, valori e codici. I nomi delle colonne li scrive la pagina, nella sua lingua."""
        r = read(self.recorder.path(q["name"]))
        text = csv(r, [str(h) for h in q["headers"]], {i: str(q["names"].get(i, i)) for i in r["series"]}, self.lang != "en")
        name = time.strftime("OpenCarScan-%Y-%m-%d-%H%M.csv", time.localtime(r["start"] / 1000))
        return {"file": self.window.save(name, text) if self.window else ""}

    def api_send(self, q):
        """Il viaggio cosi' com'e', da importare su un altro dispositivo."""
        file = self.recorder.path(q["name"])
        name = time.strftime("OpenCarScan-%Y-%m-%d-%H%M.ocs", time.localtime(int(file.stem) / 1000))
        return {"file": self.window.save(name, file.read_bytes()) if self.window else ""}

    def api_import(self, _):
        files = self.window.choose("OpenCarScan (*.ocs)") if self.window else []
        return {"got": [self.recorder.bring(f.read_bytes()) if f.stat().st_size <= 64 << 20 else "bad" for f in files]}

    def api_raw(self, q):
        return {"lines": self.obd.ask_raw(str(q["cmd"])[:12])}

    def api_garage(self, q):
        if q["do"] == "add":
            self.garage.add()
        elif q["do"] == "remove":
            self.garage.remove(q["id"])
            for what in ("faults", "battery"):
                self.history.forget(what, q["id"])
        elif q["do"] == "switch" and self.garage.switch(q["id"]):
            self.connect()
        return self.changed()

    def api_models(self, q):
        try:
            return self.garage.models(self.garage.make())
        except (OSError, ValueError):
            return []  # senza rete il modello si scrive a mano

    def api_charging(self, q):
        return {"rows": listini.load(self.data)}

    def api_search(self, q):
        """Cerca un codice in rete con marca e modello, mai il telaio."""
        if not CODE.fullmatch(q["code"]):
            raise ValueError("codice non valido")
        words = [q["code"], self.garage.make(), (self.garage.current or {}).get("model", "")]
        webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote_plus(" ".join(w for w in words if w)))
        return {}

    def api_open(self, q):
        os.startfile(PAGES.get(q["what"]) or str(self.data))
        return {}

    def api_full(self, q):
        if self.window:
            self.window.full()
        return {}

    def api_history(self, _):
        """Gli storici dell'auto in uso (o del simulatore), coi nomi dei codici: per le loro pagine e per il rapporto."""
        g = self.garage
        sim = g.prefs["adapter"]["key"] == "sim"
        h, make = self.history.show(sim), "" if sim else g.make()
        psa = not sim and g.psa() or any("maker" in r["kinds"] for r in h["log"]["faults"].values())
        return h | {"sim": sim, "psa": psa, "make": make, "year": 0 if sim else g.year(), "car": None if sim else g.current, "names": {c: codici.describe(c, self.lang, psa, make) for c in h["log"]["faults"]}}

    def api_history_clear(self, q):
        self.history.forget({"faults": "faults", "battery": "battery"}[q["what"]], self.history.key(self.garage.prefs["adapter"]["key"] == "sim"))
        return self.changed()

    def api_report(self, q):
        """Il rapporto fatto dalla pagina: il PDF (in base64) o il testo di tutti i valori."""
        pdf = base64.b64decode(q["pdf"], validate=True) if "pdf" in q else None
        if pdf is not None and not pdf.startswith(b"%PDF-"):
            raise ValueError("non e' un PDF")
        name = time.strftime("OpenCarScan-%Y-%m-%d") + (".pdf" if pdf else ".txt")
        return {"file": self.window.save(name, pdf or str(q["text"])[:500_000]) if self.window else ""}


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, app):
        super().__init__(("127.0.0.1", 0), Handler)
        self.app = app
        # Un altro sito aperto nel browser puo' chiamare 127.0.0.1: senza la chiave non ottiene niente.
        self.key = secrets.token_urlsafe(24)
        self.host = f"127.0.0.1:{self.server_port}"
        self.url = f"http://{self.host}/{self.key}/"

    def handle_error(self, request, client_address):
        pass  # la pagina ha chiuso il collegamento


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def answer(self, code, kind="text/plain", body=b""):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'")
        self.end_headers()
        self.wfile.write(body)

    def path_of(self):
        key, _, rest = urllib.parse.urlsplit(self.path).path.lstrip("/").partition("/")
        good = self.headers.get("Host") == self.server.host and secrets.compare_digest(key.encode(), self.server.key.encode())
        return urllib.parse.unquote(rest) if good else None

    def do_GET(self):
        path, web = self.path_of(), self.server.app.web
        file = (web / (path or "index.html")).resolve()
        if path is None or file.parent != web.resolve() or file.suffix not in TYPES or not file.is_file():
            return self.answer(404)
        self.answer(200, TYPES[file.suffix], file.read_bytes())

    def do_POST(self):
        path = self.path_of()
        call = getattr(self.server.app, "api_" + path[4:], None) if path and path.startswith("api/") else None
        body = self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1_000_000))
        if not call:
            return self.answer(404)
        try:
            out, code = call(json.loads(body or b"{}")), 200
        except Exception as e:  # la pagina lo mostra; il server resta in piedi
            out, code = {"error": f"{type(e).__name__}: {e}"}, 502
        self.answer(code, TYPES[".json"], json.dumps(out, ensure_ascii=False).encode())


def start(app):
    s = Server(app)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s
