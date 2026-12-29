"""Garage, preferenze e server della finestra Windows, senza adattatore e senza rete."""
import json
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT / "windows"))

import server
from finta import VIN
from garage import Garage


class GarageTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.g = Garage(self.folder.name)

    def test_vin(self):
        g = self.g
        g.vin_read(VIN, "sim")
        self.assertIsNone(g.current)  # il telaio del simulatore non entra
        g.update(make="Fiat", model="Panda")
        g.vin_read("ZFA00000000000001", "com:COM5")
        self.assertEqual([(c["make"], c["vin"]) for c in g.prefs["cars"]], [("Fiat", "ZFA00000000000001")])
        g.vin_read("VF300000000000002", "com:COM5")
        self.assertEqual((len(g.prefs["cars"]), g.make()), (2, "Peugeot"))
        g.vin_read("ZFA00000000000001", "com:COM5")
        self.assertEqual((len(g.prefs["cars"]), g.make()), (2, "Fiat"))
        self.assertEqual(Garage(self.folder.name).prefs, g.prefs)  # riletto dal disco

    def test_adapter_of_each_car(self):
        g = self.g
        g.choose("com:COM5", "OBDII")
        g.update(make="Fiat")
        first = g.current["id"]
        g.add()
        g.choose("ble:AA", "Veepeak")
        g.choose("sim", "")
        self.assertEqual(g.current["key"], "ble:AA")  # il simulatore e' solo una prova
        self.assertTrue(g.switch(first))
        self.assertEqual(g.prefs["adapter"], {"key": "com:COM5", "name": "OBDII"})
        g.remove(first)
        self.assertEqual((len(g.prefs["cars"]), g.current["key"]), (1, "ble:AA"))

    def test_broken_file(self):
        (Path(self.folder.name) / "preferenze.json").write_text("{rotto", encoding="utf-8")
        self.assertEqual(Garage(self.folder.name).prefs["style"], "classic")

    def test_known_models(self):
        self.assertIn("Starray", self.g.models("Geely"))
        self.assertEqual(self.g.models(""), [])


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.app = server.App(self.folder.name, ROOT / "windows/web", "it")
        self.addCleanup(self.app.obd.stop)
        self.local = server.start(self.app)
        self.addCleanup(self.local.server_close)
        self.addCleanup(self.local.shutdown)

    def get(self, url, body=None, host=None):
        r = urllib.request.Request(url, None if body is None else json.dumps(body).encode(), {"Host": host} if host else {})
        try:
            with urllib.request.urlopen(r, timeout=15) as a:
                return a.status, a.read()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read()

    def test_only_with_the_key(self):
        base = f"http://{self.local.host}/"
        self.assertEqual(self.get(self.local.url)[0], 200)
        self.assertEqual(self.get(base)[0], 404)
        self.assertEqual(self.get(base + "sbagliata/api/now", {})[0], 404)
        self.assertEqual(self.get(self.local.url, host="example.com")[0], 404)
        self.assertEqual(self.get(self.local.url + "..%5Cserver.py")[0], 404)
        self.assertEqual(self.get(self.local.url + "api/niente", {})[0], 404)

    def test_refused(self):
        self.assertEqual(self.get(self.local.url + "api/adapter", {"key": "com:C:\\file"})[0], 502)
        self.assertEqual(self.get(self.local.url + "api/search", {"code": "P0420&x=1"})[0], 502)
        self.assertEqual(self.get(self.local.url + "api/save", {"style": "inventato"})[0], 200)
        self.assertEqual(self.app.garage.prefs["style"], "classic")

    def test_simulator(self):
        self.get(self.local.url + "api/adapter", {"key": "sim", "name": ""})
        end, version, s = time.monotonic() + 15, None, {}
        while time.monotonic() < end and not s.get("dtcs"):
            s = json.loads(self.get(self.local.url + "api/now", {"version": version})[1])
            version = s["version"]
        self.assertEqual(s["status"], "CONNECTED")
        self.assertIn("Catalizzatore", s["names"]["P0420"])
        self.assertIsNone(s["car"])
        self.get(self.local.url + "api/adapter", {"key": "sim", "name": ""})  # riscelto: non cade
        time.sleep(1)
        self.assertEqual(self.app.obd.state["status"], "CONNECTED")


if __name__ == "__main__":
    unittest.main()
