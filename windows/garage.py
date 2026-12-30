"""Preferenze e auto dell'utente: le stesse regole di Garage.kt e ObdVehicle.kt. Il telaio resta su questo PC."""
import json
import threading
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from codici import psa_car, vin_make, vin_year
from elm import COMMON

BASIC = {"cars": [], "car": "", "adapter": {"key": "", "name": ""}, "style": "classic", "temp": "auto", "models": {}, "units": "auto", "record": False,
         "alerts": {"COOLANT": [None, 110], "FUEL": [10, None]}, "sound": True, "faultHistory": True, "batteryHistory": True, "chart": ["SPEED", "RPM", "LOAD"]}
CAR = {"name": "", "make": "", "model": "", "year": 0, "vin": "", "key": "", "adapter": "",
       "fuel": "", "cc": 0, "price": 0, "km": 0, "kmAt": 0, "kmRead": False, "upkeep": []}


def read_json(file, other):
    try:
        v = json.loads(Path(file).read_text(encoding="utf-8"))
        return v if isinstance(v, type(other)) else other
    except (OSError, ValueError):
        return other


def write_json(file, value):
    """Prima un file accanto, poi al suo posto: un'interruzione a meta' non rovina quello di prima."""
    file = Path(file)
    new = file.with_suffix(".nuovo")
    new.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    new.replace(file)


class Garage:
    def __init__(self, folder):
        self.file, self.lock = Path(folder) / "preferenze.json", threading.RLock()
        self.prefs = BASIC | read_json(self.file, {})
        self.prefs["cars"] = [CAR | c for c in self.prefs["cars"] if isinstance(c, dict) and c.get("id")]

    def save(self, **what):
        with self.lock:
            self.prefs = self.prefs | what
            write_json(self.file, self.prefs)

    # ---- auto ----

    @property
    def current(self):
        cars = self.prefs["cars"]
        return next((c for c in cars if c["id"] == self.prefs["car"]), cars[0] if cars else None)

    def make(self, car=None):
        """Quella scelta, se no quella del telaio."""
        c = car or self.current
        return (c["make"] or vin_make(c["vin"])) if c else ""

    def fuel(self):
        """Come [registra.CAR_FUEL]; "" = quello che dice l'auto."""
        return (self.current or {}).get("fuel", "")

    def model(self):
        return self.current["model"] if self.current else ""

    def year(self, car=None):
        c = car or self.current
        return (c["year"] or vin_year(c["vin"])) if c else 0

    def psa(self):
        c = self.current
        return bool(c) and psa_car(self.make(c), c["model"], self.year(c))

    def put(self, car, use=False):
        with self.lock:
            cars = self.prefs["cars"]
            known = any(c["id"] == car["id"] for c in cars)
            self.save(cars=[car if c["id"] == car["id"] else c for c in cars] if known else cars + [car],
                      car=car["id"] if use or not cars else self.current["id"])

    def update(self, **what):
        """Cambia l'auto in uso, creandone una se non ce ne sono."""
        with self.lock:
            a = self.prefs["adapter"]
            mine = {} if a["key"] == "sim" else {"key": a["key"], "adapter": a["name"]}
            self.put((self.current or CAR | {"id": str(uuid.uuid4())} | mine) | {k: v for k, v in what.items() if k in CAR})

    def add(self):
        self.put(CAR | {"id": str(uuid.uuid4())}, use=True)

    def remove(self, id):
        with self.lock:
            cars, now = [c for c in self.prefs["cars"] if c["id"] != id], self.current
            self.save(cars=cars, car=now["id"] if now and now["id"] != id else cars[0]["id"] if cars else "")

    def switch(self, id):
        """Passa a un'altra auto. True se ha un adattatore suo, diverso da quello di adesso."""
        with self.lock:
            car = next(c for c in self.prefs["cars"] if c["id"] == id)
            self.save(car=id)
            if not car["key"] or car["key"] == self.prefs["adapter"]["key"]:
                return False
            self.save(adapter={"key": car["key"], "name": car["adapter"]})
            return True

    def choose(self, key, name):
        """Adattatore scelto: e' quello dell'auto in uso. Il simulatore no, e' solo una prova."""
        with self.lock:
            self.save(adapter={"key": key, "name": name})
            if key != "sim" and self.current:
                self.update(key=key, adapter=name)

    def vin_read(self, vin, key):
        """Di un'auto nota si passa a quella; se quella in uso non ne ha uno e' il suo; se no e' un'auto nuova. Quello del simulatore non entra."""
        if key == "sim":
            return
        with self.lock:
            cur, match = self.current, next((c for c in self.prefs["cars"] if c["vin"] == vin), None)
            if match:
                if match["id"] != cur["id"]:
                    self.save(car=match["id"])
            elif cur and not cur["vin"]:
                self.put(cur | {"vin": vin})
            else:
                self.put(CAR | {"id": str(uuid.uuid4()), "vin": vin, "make": vin_make(vin), "year": vin_year(vin), "key": key,
                                "adapter": self.prefs["adapter"]["name"]}, use=True)

    # ---- modelli ----

    def models(self, make):
        """Quelli scritti qui o, per le altre marche, quelli del database pubblico americano vPIC. In rete va solo il nome della marca."""
        key = make.strip().lower()
        if not key:
            return []
        if key in COMMON["models"]:
            return sorted(COMMON["models"][key], key=str.lower)
        if key not in self.prefs["models"]:
            url = "https://vpic.nhtsa.dot.gov/api/vehicles/GetModelsForMake/" + urllib.parse.quote(make.strip(), safe="") + "?format=json"
            with urllib.request.urlopen(url, timeout=10) as r:
                rows = json.load(r).get("Results") or []
            # vPIC cerca la marca per parte del nome: si tengono solo le voci della marca esatta.
            names = {str(x.get("Model_Name") or "").strip() for x in rows if str(x.get("Make_Name") or "").strip().lower() == key}
            with self.lock:
                self.save(models=self.prefs["models"] | {key: sorted(names - {""}, key=str.lower)})
        return self.prefs["models"][key]


def years():
    """Dal prossimo indietro fino al 1996, quando l'OBD-II e' diventato obbligatorio negli USA."""
    return list(range(time.localtime().tm_year + 1, 1995, -1))
