"""Registrazioni e conti sul viaggio, senza adattatore."""
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import registra
from avvisi import Gate
from elm import BY_ID
from garage import Garage
from registra import Recorder, Writer, csv, read, trip

P = {i: p["pid"] for i, p in BY_ID.items()}


class Recordings(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.file = Path(self.folder.name) / "1.ocs"

    def write(self, rows, fuel="petrol", codes=(), gaps=()):
        w = Writer(self.file, 1_700_000_000_000, "auto", fuel)
        for t, i, v in rows:
            w.value(t, P[i], v)
        for t, c, new in codes:
            w.code(t, c, new)
        for t in gaps:
            w.gap(t)
        w.out.close()
        return read(self.file)

    def test_round_trip(self):
        r = self.write([(0, "SPEED", 0), (10, "COOLANT", -12), (900, "O2_1_CURRENT", -3.25), (1000, "SPEED", 87)], codes=[(1100, "P0420", True)], gaps=[1200])
        self.assertEqual({"SPEED": [[0, 1000], [0, 87]], "COOLANT": [[10], [-12]], "O2_1_CURRENT": [[900], [-3.25]]}, r["series"])
        self.assertEqual(([[1100, "P0420", True]], [1200], "auto", "petrol"), (r["codes"], r["gaps"], r["car"], r["fuel"]))
        whole = self.file.read_bytes()
        for n in range(26, len(whole)):  # interrotto in qualunque punto: si legge fin dove arriva
            self.file.write_bytes(whole[:n])
            read(self.file)
        self.file.write_bytes(b"altro")
        self.assertRaises(ValueError, read, self.file)

    def test_same_bytes_as_android(self):  # vedi RecFileTest.kt, stessiByteDiWindows
        self.write([(0, "SPEED", 50), (300, "BOOST", 120.25)], codes=[(400, "P0420", False)])
        self.assertEqual("4f435352010000018bcfe56800046175746f06706574726f6c000d904eac02ef0170f2bb0164f00420", self.file.read_bytes().hex())

    def test_trip(self):
        # Un'ora a 100 km/h con 10 g/s d'aria: 10/14,7/745*3600 = 3,29 litri.
        rows = [(t * 1000, i, v) for t in range(0, 3601, 5) for i, v in (("SPEED", 100), ("RPM", 2500), ("MAF", 10))]
        t = trip(self.write(rows))
        self.assertAlmostEqual(100, t["km"], 3)
        self.assertAlmostEqual(3.287, t["litres"], 2)
        self.assertAlmostEqual(100, t["average"], 3)
        self.assertIsNone(trip(self.write([(0, "SPEED", 10), (1000, "SPEED", 10)]))["litres"])
        self.assertEqual(0, trip(self.write([(0, "SPEED", 100), (60_000, "SPEED", 100)]))["km"])  # buco fra le letture: non si inventa la strada
        # Dichiarato dalla centralina: vale quello. A motore spento zero.
        self.assertAlmostEqual(6, trip(self.write([(t * 1000, "FUEL_RATE", 6) for t in range(0, 3601, 10)]))["litres"], 3)
        self.assertEqual(0, registra.litres_per_hour({"RPM": 0, "MAF": 3}, "petrol", 0))
        self.assertAlmostEqual(1.05, registra.litres_per_hour({"RPM": 800, "MAP": 35, "INTAKE": 25}, "petrol", 1600) * 1.0, 0)

    def test_car_fuel(self):  # vedi RecFileTest.kt, carburanteDellAuto
        v = {"RPM": 2000, "MAF": 10}
        for key, fuel in {"petrol+electric": "petrol", "diesel+electric": "diesel", "petrol+lpg": "lpg", "electric": "petrol", "": "petrol"}.items():
            self.assertEqual(registra.litres_per_hour(v, fuel, 0), registra.litres_per_hour(v, key, 0), key)

    def test_energy(self):
        """10 kW per mezz'ora, poi 5 kW indietro per sei minuti: 4,5 kWh, qualunque sia il segno della corrente."""
        for sign in (1, -1):
            t = list(range(0, 36 * 60_000 + 1, 1000))
            r = {"series": {"SPEED": [t, [50] * len(t)], "EV_POWER": [t, [sign * (10 if x < 30 * 60_000 else -5) for x in t]]}, "gaps": [], "fuel": ""}
            self.assertAlmostEqual(4.5, registra.trip(r)["energy"], delta=0.02)

    def test_to_100(self):
        s, e = trip(self.write([(t * 500, "SPEED", 0 if t < 4 else min(120, (t - 4) * 5)) for t in range(40)]))["to100"]
        self.assertAlmostEqual(10, s, 0)
        self.assertLess(e, 2)

    def test_alerts(self):
        g, limits = Gate(), {"COOLANT": [None, 110], "VOLTAGE": [12, 15]}
        say = lambda i, *vs: [a for v in vs for a in g.feed([(0, P[i], v)], None, limits)]
        self.assertEqual([], say("COOLANT", 111, 111, 90, 111, 112))  # mai tre di fila
        self.assertEqual([["COOLANT", 113, 110, "high"]], say("COOLANT", 113, 114, 115))
        self.assertEqual([], say("COOLANT", 109, 111, 111, 111))  # appena sotto non si riarma
        self.assertEqual(1, len(say("COOLANT", 100, 111, 111, 111)))
        self.assertEqual([["VOLTAGE", 11.5, 12, "low"]], say("VOLTAGE", 11.5, 11.5, 11.5, 11))
        self.assertEqual([], g.feed([], ["P0133"], limits))  # quelli gia' presenti non sono nuovi
        self.assertEqual([["code", "P0420"]], g.feed([], ["P0133", "P0420"], limits))

    def test_import(self):
        self.write([(0, "SPEED", 50), (6000, "SPEED", 60)])
        data = self.file.read_bytes()
        with tempfile.TemporaryDirectory() as d:
            r = Recorder(d, None, lambda _: None)
            self.assertEqual(["done", "already", "bad", "bad"], [r.bring(data), r.bring(data), r.bring(b"altro"), r.bring(data[:22])])
            self.assertEqual(data, r.files()[0].read_bytes())
            self.assertEqual(1, len(list(r.folder.iterdir())))

    def test_csv(self):
        r = self.write([(0, "SPEED", 50), (100, "VOLTAGE", 14.1), (500, "SPEED", 51)], codes=[(600, "P0420", True)])
        rows = csv(r, ["Data", "Ora", "Secondi", "Codici"], {"SPEED": "Velocità (km/h)", "VOLTAGE": "Tensione (V)"}, True).splitlines()
        self.assertEqual("\ufeffData;Ora;Secondi;Velocità (km/h);Tensione (V);Codici", rows[0])
        self.assertTrue(rows[1].endswith(";0,00;50;14,1;"), rows[1])
        self.assertTrue(rows[2].endswith(";0,50;51;;P0420"), rows[2])

    def test_recorder(self):
        g = Garage(self.folder.name)
        rec, now = Recorder(self.folder.name, g, print), time.time()
        rec.feed([(now, P["SPEED"], 1)], [], True, "petrol")
        self.assertFalse(rec.on)  # non richiesta
        rec.start()
        for i in range(8):
            rec.feed([(now + i, P["SPEED"], 36)], ["P0133"] + ["P0420"] * (i > 4), True, "petrol")
        self.assertEqual([], rec.list())  # quella in corso non e' ancora nell'elenco
        rec.lost()
        rec.stop(True)
        one, = rec.list()
        self.assertEqual((1, "sim"), (one["newCodes"], one["car"]))
        self.assertAlmostEqual(0.07, one["km"], 3)
        rec.keep(one["name"], True)
        self.assertTrue(rec.list()[0]["keep"])
        self.assertRaises(ValueError, rec.path, "../preferenze.json")
        rec.delete(one["name"])
        self.assertEqual([], rec.list())
        g.save(record=True)
        rec.feed([(now, P["SPEED"], 1)], [], True, None)
        self.assertFalse(rec.on)  # il simulatore non parte da solo
        rec.lost()
        rec.feed([(now, P["SPEED"], 1)], [], False, None)
        self.assertTrue(rec.on)
        rec.stop()


if __name__ == "__main__":
    unittest.main()
