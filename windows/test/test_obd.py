"""Prove della versione Windows, senza adattatore: python -m unittest discover -s windows/test"""
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT / "windows"))

import codici
import elm
import porte
from elm import BY_ID, Elm, NoCar
from finta import VIN, Simulator
from obd import Log, Obd

KOTLIN = ROOT / "android/app/src/main/java/dev/opencarscan/obd"


class Wire:
    """Filo grezzo: [answer] da' la risposta, che arriva a pezzi di [size] byte."""

    def __init__(self, answer, size=999):
        self.answer, self.size, self.data, self.sent = answer, size, b"", []

    def read(self, wait):
        out, self.data = self.data[:self.size], self.data[self.size:]
        return out

    def write(self, data):
        cmd = data.decode().rstrip("\r")
        self.sent.append(cmd)
        self.data += self.answer(cmd).encode("latin-1")


def saying(text, size=999):
    return Elm(Wire(lambda c: text + "\r\r>", size))


RPM = BY_ID["RPM"]


class Protocol(unittest.TestCase):
    def test_pieces_echo_noise(self):
        for size in range(1, 14):
            self.assertEqual(1726, saying("41 0C 1A F8", size).read(RPM))
        self.assertEqual(1726, Elm(Wire(lambda c: f"{c}\r41 0C 1A F8\r\r>")).read(RPM))
        for t in ("41 0C\0 1A F8", "\r\n410C1AF8\r\n", "41 0c 1a f8"):
            self.assertEqual(1726, saying(t).read(RPM))

    def test_missing_value(self):
        for bad in ("NO DATA", "?", "", "CAN ERROR", "BUFFER FULL", "STOPPED", "41 0C 1A F8 <DATA ERROR", "41 0C 1A", "41 0D 32", "7F 01 12", "SEARCHING...\rNO DATA"):
            self.assertIsNone(saying(bad).read(RPM), bad)
        self.assertIsNone(saying("NO DATA").monitor_status())

    def test_service_line(self):
        for t in ("SEARCHING...41 00 00 10 00 00", "BUS INIT: ...OK41 00 00 10 00 00", "BUS INIT: OK\r41 00 00 10 00 00"):
            self.assertIn(0x0C, saying(t).supported())
        with self.assertRaises(NoCar):
            saying("SEARCHING...UNABLE TO CONNECT").supported()

    def test_many_ecus(self):
        answers = {"0100": "SEARCHING...\r41 00 80 18 00 00\r41 00 00 00 80 01", "0120": "41 20 00 02 00 00", "ATDPN": "A6",
                   "010C": "41 0C 1A\r41 0C 1A F8\r41 0C 00 00", "0101": "41 01 81 07 65 04\r41 01 02 00 00 00"}
        e = Elm(Wire(lambda c: answers.get(c, "?") + "\r\r>"))
        self.assertEqual({0x01, 0x0C, 0x0D, 0x11, 0x20, 0x2F}, e.supported())
        self.assertEqual(1726, e.read(RPM))
        self.assertEqual((True, 3), e.monitor_status())

    def test_one_by_one(self):
        now = ["0"]

        def car(c):
            if c.startswith("ATTP"):
                now[0] = c[4]
            return ("OK" if c.startswith("ATTP") else "7" if c == "ATDPN" else "4100BE3EB810" if c == "0100" and now[0] == "7" else "UNABLE TO CONNECT") + "\r\r>"
        w = Wire(car)
        self.assertIn(0x0C, Elm(w).supported_one_by_one())
        self.assertEqual(["ATTP6", "0100", "ATTP8", "0100", "ATTP7", "0100", "ATDPN"], w.sent)

    def test_odometer(self):
        w = Wire(lambda c: ("41A6 0008499A" if c == "01A6" else "NO DATA") + "\r\r>")
        self.assertAlmostEqual(54313, Elm(w).odometer({0x0D, 0xA6}), 0)
        self.assertIsNone(Elm(w).odometer({0x0D}))
        self.assertEqual(1, len(w.sent))

    def test_many_values_in_one_answer(self):
        pages = {"0100": "4100 00000001", "0120": "4120 00000001", "0140": "4140 00000001", "0160": "4160 02010000", "0167": "4167 01 6E 00",
                 "0170": "00C\r0:4170 03 0F00 0E\r1:80 0000000000 AA", "ATDPN": "A6"}
        w = Wire(lambda c: pages.get(c, "NO DATA") + "\r\r>")
        e = Elm(w)
        have = e.supported()
        self.assertEqual((True, False), (0x67 in have, 0x167 in have))
        n = len(w.sent)
        self.assertEqual((120, 116), (e.read(BY_ID["BOOST_ASKED"]), e.read(BY_ID["BOOST"])))
        self.assertEqual(n + 1, len(w.sent))
        self.assertEqual(70, e.read(BY_ID["COOLANT_1"]))

    def test_vin(self):
        self.assertEqual(VIN, saying("014\r0: 49 02 01 4C 36 54\r1: 30 30 30 30 30 30 53\r2: 30 30 30 30 30 30 31").vin())
        self.assertEqual(VIN, saying("49 02 01 00 00 00 4C\r49 02 02 36 54 30 30\r49 02 03 30 30 30 30\r49 02 04 53 30 30 30\r49 02 05 30 30 30 31").vin())
        self.assertIsNone(saying("014\r0: 49 02 01 4C 36 54\r1: 30 30 30 30 30 30 53").vin())

    def test_silence(self):
        with self.assertRaises(OSError):
            Elm(Wire(lambda c: "")).send("010C", 0.05)


class ReadOnly(unittest.TestCase):
    def test_same_list_as_android(self):
        src = (KOTLIN / "Elm327.kt").read_text(encoding="utf-8")
        block = src[src.index("private val AT = setOf"):src.index("/** Mode 09 solo")]
        self.assertEqual(set(re.findall(r'"(AT\w+)"', block)) | {"ATTP" + p for p in re.search(r'PROTOCOLS = "(\d+)"', src)[1]}, elm.AT)
        psa = (KOTLIN / "Psa.kt").read_text(encoding="utf-8")
        log = re.search(r"LOG_ONLY: List<Int> = listOf\((.*?)\)", psa)[1]
        self.assertEqual([int(x, 16) for x in log.split(", ")], list(elm.LOG_ONLY))

    def test_every_command(self):
        ok = [c for n in (2, 4) for i in range(16 ** n) if elm.allowed(c := f"{i:0{n}X}")]
        self.assertEqual({"03", "07", "0A", "01", "06", "09"}, {c[:2] for c in ok})
        self.assertEqual(["0902"], [c for c in ok if c[:2] == "09"])
        three = [c for a in ("02", "10", "11", "14", "19", "22", "27", "28", "2E", "2F", "31", "3B", "3E", "85") for i in range(65536) if elm.allowed(c := f"{a}{i:04X}")]
        self.assertEqual(256, sum(c[:2] == "02" for c in three))
        self.assertEqual(elm.PSA_REQUESTS, {c for c in three if c[:2] != "02"})

    def test_forbidden(self):
        w = Wire(lambda c: "OK\r\r>")
        for c in ("04", " 0 4 ", "08", "0801", "14FFFFFF", "2EF19000", "3101FF00", "ATSH7E0", "22F190", "ATPP0CSV23", "ATMA", "ATSP6", "ATH1\r04", "010C\r04",
                  "010C\n04", "010C\x0004", "", " ", "\r", "0", "01", "010CFF", "0202", "03\n", "010C\n"):
            with self.assertRaises(ValueError, msg=repr(c)):
                Elm(w).send(c, 0.1)
        self.assertEqual([], w.sent)

    def test_clear_is_only_where_expected(self):
        for f in (ROOT / "windows").glob("*.py"):
            n = f.read_text(encoding="utf-8").count("clear_codes(")
            self.assertEqual({"elm.py": 1, "obd.py": 1}.get(f.name, 0), n, f.name)
        self.assertTrue(saying("44").clear_codes())
        for no in ("NO DATA", "?", "7F 04 22", ""):
            self.assertFalse(saying(no).clear_codes())


def car(scenario, **more):
    s = Simulator(scenario, slow=False, **more)
    s.open()
    e = Elm(s)
    e.init()
    e.supported()
    return e


class Diagnosis(unittest.TestCase):
    def codes(self, scenario, mode=3):
        e = car(scenario)
        r = e.diagnosis(lambda: e.codes(mode))
        self.assertFalse(e.headers)
        return r["outcome"], [c for c, _ in r["codes"]], r["partial"]

    def test_codes(self):
        two = ["P0133", "P0420"]
        self.assertEqual(("ok", two, False), self.codes("FAULTS"))
        self.assertEqual(("ok", ["P0171"], False), self.codes("FAULTS", 7))
        self.assertEqual(("ok", ["P0420"], False), self.codes("FAULTS", 10))
        self.assertEqual(("ok", [], False), self.codes("CLEAN"))
        self.assertEqual("unsupported", self.codes("UNSUPPORTED", 7)[0])
        self.assertEqual(("ok", two, False), self.codes("KLINE"))
        self.assertEqual(("ok", two, False), self.codes("ISO"))
        self.assertEqual("unsupported", self.codes("KLINE", 10)[0])
        self.assertEqual(("ok", ["P0700", *two, "P0171", "P1456"], False), self.codes("MULTI"))
        self.assertEqual(("ok", ["P0700", *two, "P0171", "P1456"], False), self.codes("CAN29"))
        self.assertEqual(("ok", [*two, "P0171", "P0700", "P0730", "U0100"], False), self.codes("MIXED"))
        self.assertEqual("failed", self.codes("CLONE")[0])  # frame intrecciati e nessuna intestazione: non si indovina

    def test_freeze_readiness_tests(self):
        e = car("FAULTS")
        f = e.diagnosis(e.freeze_frames)
        self.assertEqual("P0420", f["frames"][0]["code"])
        v = f["frames"][0]["values"]
        self.assertEqual((87, 2250, 90), (v[0x0D], v[0x0C], v[5]))
        self.assertAlmostEqual(11.72, v[7], 2)
        r = e.diagnosis(lambda: e.readiness(1))
        self.assertEqual((8, 6), (len(r["ecus"][0]["done"]), sum(d for _, d in r["ecus"][0]["done"])))
        t = e.diagnosis(e.self_tests)["tests"]
        self.assertEqual([0x21], [x["mid"] for x in t if x["result"] == "bad"])
        self.assertEqual(13, len(t))
        d = car("DIESEL")
        self.assertTrue(d.diagnosis(lambda: d.readiness(1))["ecus"][0]["diesel"])
        self.assertEqual({"bad", "ok"}, {x["result"] for x in d.diagnosis(d.self_tests)["tests"]})

    def test_psa(self):
        e = car("DIESEL", psa=True)
        got = {}
        self.assertTrue(e.psa(lambda: got.update({p["id"]: elm.value(p, e.psa_read(p["did"])) for p in elm.PSA_PIDS})))
        self.assertEqual((87, 18, 98765, 112000, 4300), tuple(round(got[k]) for k in ("PSA_CHARGE", "PSA_BATTERY_TEMP", "PSA_ODOMETER", "PSA_FILTER_LEFT", "PSA_ADBLUE")))
        e.psa(lambda: got.update(f=e.psa_faults()))
        self.assertEqual(["P1435", "P1434"], [c for c, _ in got["f"][0]["codes"]])
        self.assertFalse(e.psa_address)
        self.assertIsNotNone(e.read(RPM))
        self.assertEqual((["P1435"], True), (lambda r: ([c for c, _ in r["codes"]], r["partial"]))(elm.uds_codes(["00B", "0:5902FF143513"])[0]))


class Names(unittest.TestCase):
    def test_describe(self):
        d = codici.describe
        self.assertEqual("Sonda lambda, banco 1, sensore 1, risposta lenta", d("P0133", "it"))
        self.assertIn("ABS", d("C0020", "it"))
        self.assertIn("costruttore", d("P1234", "it"))
        self.assertIn("Toyota", next(d(c, "it", make="Toyota") for c in codici.MAKERS["toyota"]))
        self.assertNotEqual(d("P1435", "it"), d("P1435", "it", psa=True))
        self.assertIn("2", d("P2303", "it", psa=True))
        for lang in ("en", "it", "fr", "de", "es"):
            for code in [*codici.STANDARD, *codici.PSA, "P0ABC", "U3FFF", "B1000"]:
                text = d(code, lang, psa=code in codici.PSA)
                self.assertTrue(text and "%" not in text, (lang, code, text))

    def test_psa_car(self):
        self.assertTrue(codici.psa_car("Opel", "Crossland X", 2017))
        self.assertFalse(codici.psa_car("Opel", "Corsa", 2017))
        self.assertTrue(codici.psa_car("Peugeot", "", 0))

    def test_vin(self):
        self.assertEqual(("Geely", 2025), (codici.vin_make(VIN), codici.vin_year(VIN)))
        self.assertEqual(0, codici.vin_year("WVWZZZ1KZAW000000"))

    def test_log_is_clean(self):
        with tempfile.TemporaryDirectory() as t:
            log = Log(t)
            log.name = "Veepeak di Anna"
            log(f"collegato a Veepeak di Anna 10:21:3E:4F:5A:6B 192.168.0.10 telaio {VIN} D47D=0123")
            text = log.file.read_text(encoding="utf-8")
        for secret in ("Anna", "10:21", "192.", VIN):
            self.assertNotIn(secret, text)
        self.assertIn("D47D=0123", text)


class Ports(unittest.TestCase):
    def test_keys(self):
        self.assertEqual(("192.168.0.10", 35000), porte.wifi("192.168.0.10:35000"))
        for bad in ("192.168.0:35000", "300.1.1.1:35000", "1.1.1.1:0", "1.1.1.1", "example.com:35000", "224.0.0.1:35000"):
            self.assertIsNone(porte.wifi(bad), bad)
        for bad in ("", "com:LPT1", r"com:\\.\PhysicalDrive0", "ble:", "file:x"):
            self.assertIsNone(porte.transport(bad), bad)

    def test_profiles_as_android(self):
        src = (KOTLIN / "ObdBle.kt").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'Triple\("([^"]+)", "([^"]+)", "([^"]+)"\)', src), list(porte.PROFILES))


class Car:
    def make(self):
        return ""

    def vin_read(self, vin, key):
        self.vin = vin


class Reading(unittest.TestCase):
    def test_whole_session(self):
        """Collegamento, valori, codici, diagnosi e cancellazione, con l'auto ferma e poi in marcia."""
        lines, sims = [], []

        def port(key):
            if not key:
                return None
            sims.append(Simulator(slow=False, parked=key == "parked"))
            return sims[-1]
        o = Obd(lines.append, Car(), port)

        def until(what, seconds=8):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                if what(o.state):
                    return o.state
                o.wait(o.version, 0.2)
            self.fail(f"non succede: {o.state}")
        try:
            o.choose("parked", "Prova")
            s = until(lambda s: s["dtcs"])
            self.assertEqual(["P0133", "P0420"], s["dtcs"])
            self.assertTrue(s["mil"])
            o.ask("diagnosis", "tests")
            s = until(lambda s: s["diag"] and s["diag"].get("tests"))
            self.assertEqual("ok", s["diag"]["thisTrip"]["outcome"])
            o.ask("clear")
            until(lambda s: s["clear"] == "DONE" and s["dtcs"] == [] and s["mil"] is False)
            self.assertTrue(any("prima: P0133 P0420" in l for l in lines))
            o.choose("moving", "Prova")
            until(lambda s: s["status"] == "CONNECTED" and s["dtcs"])
            sims[-1].start -= 60  # a meta' del giro
            until(lambda s: s["values"].get("SPEED", 0) > 20)
            o.ask("clear")
            until(lambda s: s["clear"] == "REFUSED")
            self.assertFalse(sims[-1].cleared)
            sims[-1].close()  # l'adattatore si stacca: si ricollega da solo
            until(lambda s: s["status"] == "ERROR")
            until(lambda s: s["status"] == "CONNECTED")
        finally:
            o.stop()
        self.assertFalse(o.worker.is_alive())


if __name__ == "__main__":
    unittest.main()
