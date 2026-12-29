"""Il server locale della finestra. Risponde solo a questo computer e solo a chi conosce la chiave."""
import json
import os
import re
import secrets
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import codici
import porte
from elm import COMMON
from garage import Garage, years
from obd import Log, Obd

TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml"}
STYLES = {s["id"] for s in COMMON["styles"]}
CODE = re.compile(r"[PCBU][0-9A-F]{4}")
PAGES = {"bluetooth": "ms-settings:bluetooth", "wifi": "ms-settings:network-wifi"}


class App:
    """Lo stato dell'app: preferenze, auto e collegamento. [window]: full() e save(nome, testo), della finestra vera."""

    def __init__(self, data, web, lang, fahrenheit=False):
        self.data, self.web, self.lang, self.fahrenheit, self.window = Path(data), Path(web), lang, fahrenheit, None
        self.data.mkdir(parents=True, exist_ok=True)
        self.garage, self.log = Garage(data), Log(data)
        self.obd = Obd(self.log, self.garage)
        self.connect()

    def connect(self):
        a = self.garage.prefs["adapter"]
        self.log.name = a["name"]
        self.obd.choose(a["key"], a["name"])

    # ---- chiamate della pagina: api_<nome>(richiesta) ----

    def api_start(self, q):
        return {"lang": self.lang, "fahrenheit": self.fahrenheit, "years": years()}

    def api_now(self, q):
        """Lo stato appena cambia, con la descrizione di ogni codice."""
        s = self.obd.wait(q.get("version"), 8)
        g = self.garage
        car = g.current
        psa = any(p["did"] and p["id"] in (s["supported"] or []) for p in COMMON["pids"]) or s["device"] != "" and g.prefs["adapter"]["key"] != "sim" and g.psa()
        d = s["diag"] or {}
        codes = {c for part in ("stored", "maker", "pending", "permanent") for c, _ in (d.get(part) or {}).get("codes", [])} | set(s["dtcs"] or [])
        return s | {"psa": psa, "names": {c: codici.describe(c, self.lang, psa, g.make()) for c in codes},
                    "psaCodes": [c for c in codes if psa and (c in codici.DTC["psa"] or c in codici.PSA)],
                    "car": car and car | {"makeShown": g.make(), "yearShown": g.year()}, "cars": [c | {"makeShown": g.make(c)} for c in g.prefs["cars"]],
                    "adapterKey": g.prefs["adapter"]["key"], "adapterName": g.prefs["adapter"]["name"], "style": g.prefs["style"], "temp": g.prefs["temp"]}

    def changed(self):
        self.obd.publish()
        return {}

    def api_ask(self, q):
        self.obd.ask(*[w for w in q["what"] if w in ("codes", "diagnosis", "tests", "clear")])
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
        return self.changed()

    def api_car(self, q):
        what = {k: str(q[k]).strip()[:60] for k in ("name", "make", "model") if k in q} | ({"year": int(q["year"] or 0)} if "year" in q else {})
        if "make" in what and what["make"] != (self.garage.current or {}).get("make", ""):
            what["model"] = ""  # marca nuova: il modello di prima non vale piu'
        self.garage.update(**what)
        return self.changed()

    def api_garage(self, q):
        if q["do"] == "add":
            self.garage.add()
        elif q["do"] == "remove":
            self.garage.remove(q["id"])
        elif q["do"] == "switch" and self.garage.switch(q["id"]):
            self.connect()
        return self.changed()

    def api_models(self, q):
        try:
            return self.garage.models(self.garage.make())
        except (OSError, ValueError):
            return []  # senza rete il modello si scrive a mano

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

    def api_report(self, q):
        return {"file": self.window.save("OpenCarScan.txt", str(q["text"])[:500_000]) if self.window else ""}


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
