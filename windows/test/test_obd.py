"""Prove della versione Windows, senza adattatore: python -m unittest discover -s windows/test"""
import re
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT / "windows"))

import centraline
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

    def car(self, answers):
        """Le risposte di [answers]; con le intestazioni quelle di "H:..."."""
        on = [False]

        def reply(c):
            on[0] = c == "ATH1" or on[0] and c != "ATH0"
            return answers.get(("H:" if on[0] else "") + c, answers.get(c, "OK" if c.startswith("AT") else "NO DATA")) + "\r\r>"
        w = Wire(reply)
        return Elm(w), w

    LIST = {"0100": "410000180000", "ATDPN": "6"}

    def test_two_units_disagree(self):
        """Risposte registrate su auto vere (archivi OBDb): i giri del motore elettrico non coprono quelli del motore."""
        units = {"0100": "41000018 0000\r410000180000\r4100983B8011", "ATDPN": "7", "H:0100": "18DAF1DF06410000180000\r18DAF1DB06410000180000\r18DAF115064100983B8010",
                 "010C": "410C1B83\r410C0FD2\r410C1E6B", "H:010C": "18DAF1DF04410C1B83\r18DAF11504410C0FD2\r18DAF1DB04410C1E6B",
                 "010D": "410D00\r410D83\r410DFF", "0142": "4142005A\r41422FA8", "0105": "4105F0\r410556"}
        e, w = self.car(units)
        e.supported()
        for _ in range(2):
            self.assertEqual(1012.5, e.read(RPM))
            self.assertEqual("ATH0", w.sent[-1])
        self.assertEqual(2, w.sent.count("0100"))  # quella con le intestazioni una volta sola
        self.assertEqual(131, e.read(BY_ID["SPEED"]))  # Renault ZOE
        n = len(w.sent)
        self.assertAlmostEqual(12.2, e.read(BY_ID["VOLTAGE"]), 1)  # Volvo XC60
        self.assertEqual(46, e.read(BY_ID["COOLANT"]))  # Renault Clio
        self.assertEqual(n + 2, len(w.sent))
        e, w = self.car({**units, "ATH1": "?"})  # un clone senza intestazioni: la prima risposta
        e.supported()
        self.assertEqual(1760.75, e.read(RPM))

    def test_declared_scales(self):
        """PID 4F e 50: Renault Megane, diesel Volkswagen e Peugeot 308 dichiarano massimi loro."""
        lists = {"0100": "410000210001", "0120": "412010001001", "0140": "414000030000", "ATDPN": "6"}
        for limits, air, asked, raw, want in (("000000FF", "00000000", "MAP", "410B0A", 100), ("00000028", "00000000", "MAP", "410B40", 100.4), ("00000000", "00000000", "MAP", "410B63", 99),
                                              ("20000000", "00000000", "O2_1_WIDE", "41240800FFFF", 1), ("20000000", "00000000", "O2_1_RATIO", "413408008000", 1),
                                              ("00000000", "64000000", "MAF", "41100306", 11.81), ("00000000", "00000000", "MAF", "41100306", 7.74)):
            p = BY_ID[asked]
            e, _ = self.car({**lists, "014F": "414F" + limits, "0150": "4150" + air, f"01{p['pid']:02X}": raw})
            e.supported()
            self.assertAlmostEqual(want, e.read(p), 1, asked + limits)

    def test_vin_from_two(self):
        frames = lambda *f: "\r".join(h + x for x in f for h in ("7E8", "7E9"))
        two = {**self.LIST, "0902": "014\r0:490201575657\r014\r0:490201575657\r1:5A5A5A314B5A41\r1:5A5A5A314B5A41\r2:57303030303031\r2:57303030303031"}
        e, w = self.car({**two, "H:0902": frames("1014490201575657", "215A5A5A314B5A41", "2257303030303031")})
        e.supported()
        self.assertEqual("WVWZZZ1KZAW000001", e.vin())
        self.assertEqual("ATH0", w.sent[-1])
        e, _ = self.car({**two, "ATH1": "?"})
        e.supported()
        self.assertIsNone(e.vin())

    def test_empty_list(self):
        e, _ = self.car({"0100": "BUS INIT: ...OK\r41 00 00 00 00 00", "ATDPN": "A5", "010C": "41 0C 1A F8", "0105": "41 05 7B"})
        self.assertEqual({0x05, 0x0C}, e.supported())
        self.assertEqual("A5", e.protocol)

    def test_protocol_by_name(self):
        codes = {**self.LIST, "H:03": "7E806430201330420", "03": "430201330420"}
        for no in ("0", "A0", "?", "NO DATA"):
            e, _ = self.car({**codes, "ATDPN": no, "ATDP": "AUTO, ISO 15765-4 (CAN 11/500)"})
            e.supported()
            self.assertEqual("6", e.protocol)
            self.assertEqual(["P0133", "P0420"], [c for c, _ in e.diagnosis(lambda: e.codes(3))["codes"]])
        e, _ = self.car({**codes, "ATDPN": "?", "ATDP": "?", "ATH1": "?"})
        e.supported()
        self.assertEqual(elm.FAILED, e.diagnosis(lambda: e.codes(3))["outcome"])

    def test_not_available(self):
        for t in ("41 0D FF\r41 0D 32", "41 0D 32\r41 0D FF"):
            self.assertEqual(50, saying(t).read(BY_ID["SPEED"]))

    def test_wait(self):
        n = []
        e = Elm(Wire(lambda c: {"0100": "410000180000", "ATDPN": "6", "03": "43010133" if n else "7F0378"}.get(c, "?") + "\r\r>" + ("" if c != "03" else n.append(1) or "")))
        e.supported()
        self.assertEqual(["P0133"], [c for c, _ in e.codes(3)["codes"]])
        # La cancellazione non si ripete mai: decide la rilettura.
        for answer, after, ok in (("7F 04 78", "43 00", True), ("7F 04 78", "43 01 01 33", False), ("44\r7F 04 22", "43 01 01 33", False), ("44", "", True)):
            e, w = self.car({**self.LIST, "ATH1": "?", "04": answer, "03": after})
            e.supported()
            self.assertEqual(ok, e.clear_codes(), answer)
            self.assertEqual(1, w.sent.count("04"))

    def test_baud_never_repeats(self):
        """Una riga vuota fa ripetere all'ELM327 l'ultimo comando, magari la cancellazione."""
        with unittest.mock.patch.object(porte.serial, "Serial") as s:
            s.return_value.in_waiting, s.return_value.read.return_value = 0, b"OK\r\r>"
            porte.Com("COM9").open()
            self.assertEqual({b"ATE0\r"}, {c.args[0] for c in s.return_value.write.call_args_list})

    def test_silence(self):
        with self.assertRaises(OSError):
            Elm(Wire(lambda c: "")).send("010C", 0.05)


class ReadOnly(unittest.TestCase):
    def test_same_list_as_android(self):
        src = (KOTLIN / "Elm327.kt").read_text(encoding="utf-8")
        block = src[src.index("private val AT = setOf"):src.index("/** Letture di [Ecus]")]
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


class Values(unittest.TestCase):
    """Cambio, gomme, energia e celle (valori.txt)."""

    def test_every_read(self):
        e = car("FAULTS", ev=elm.TABLES.car("Hyundai", "Kona Electric"))
        for c in elm.TABLES.extra:
            e.port.more = c.reads
            for r in c.reads:
                self.assertLessEqual({f.id for f in r.fields}, set(e.at(r.address, lambda: e.ev(r))), (c.names[:2], r.cmd))

    def test_which_car(self):
        ids = lambda *a: {f.id for r in elm.TABLES.others(*a) for f in r.fields}
        tyres = {"TYRE_FL", "TYRE_FR", "TYRE_RL", "TYRE_RR"}
        self.assertEqual(tyres | {"GEAR_OIL"}, ids("Ford", "F-150") & (tyres | {"GEAR_OIL"}))
        self.assertIn("EV_ENERGY_IN", ids("Hyundai", "Kona Electric"))
        self.assertEqual(set(), ids("Geely", "Starray EM-i"))
        for c in elm.TABLES.extra:
            got = {f.id for r in c.reads for f in r.fields}
            self.assertTrue({"g": got == {"GEAR_OIL"}, "t": got == tyres, "e": got <= {"EV_ENERGY_IN", "EV_ENERGY_OUT", "EV_CHARGING"}}[c.flags], c.names)

    def test_cells(self):
        e = car("FAULTS", ev=elm.TABLES.car("Nissan", "Leaf"))
        for make, n in (("Nissan", 96), ("Hyundai", 64), ("Volkswagen", 108), ("Toyota", 96), ("Porsche", 108), ("Honda", 84)):
            got = e.cells(elm.TABLES.cells_of(make)[0])
            self.assertEqual(list(range(1, n + 1)), sorted(got), make)
            self.assertEqual(37, min(got, key=got.get), make)
            self.assertAlmostEqual(3.71, got[37], delta=0.02)
        self.assertEqual([], elm.TABLES.cells_of("Geely"))


class Together(unittest.TestCase):
    """Piu' valori in una richiesta sola."""
    SOME = [BY_ID[i] for i in ("SPEED", "RPM", "LOAD", "COOLANT", "FUEL", "THROTTLE", "INTAKE", "VOLTAGE")]

    def elm(self, answer, single=(0x0C, 0x0D, 0x05)):
        e = Elm(Wire(lambda c: answer(c) + "\r\r>"))
        e.protocol, e.together, e.single = "A6", True, set(single)
        return e

    def test_same_numbers(self):
        e = car("FAULTS")
        with unittest.mock.patch("finta.time", unittest.mock.Mock(monotonic=lambda: e.port.start + 50)):  # valori fermi
            one = [e.read(p) for p in self.SOME]
            sent, write = [], e.port.write
            e.port.write = lambda d: (sent.append(d), write(d))
            self.assertTrue(e.together)
            self.assertEqual(one, [v for _, v in e.read_all(self.SOME)])
            self.assertEqual([b"010D0C04052F11\r", b"010F42\r"], sent)

    def test_only_can(self):
        for s in ("KLINE", "ISO"):
            e = car(s)
            e.supported()
            self.assertFalse(e.together)
            self.assertIsNotNone(dict((p["id"], v) for p, v in e.read_all(self.SOME))["RPM"])

    def test_refused(self):
        """Chi non le capisce: uno per volta, e dopo tre volte non si riprova."""
        ones = {"010C": "410C0BE0", "010D": "410D32", "0105": "41057B"}
        three = [RPM, BY_ID["SPEED"], BY_ID["COOLANT"]]
        for bad in ("NO DATA", "?", "7F0112", "410C0BE0", "410C0BE00D32057B99", "410C0BE00D3205", "410D320D32", "410C0BE00D32\r410D31", "00A\r0:410C0BE00D32\r1:057B", "CAN ERROR"):
            e = self.elm(lambda c: ones.get(c, bad))
            for _ in range(5):
                self.assertEqual([760, 50, 83], [v for _, v in e.read_all(three)], bad)
            self.assertFalse(e.together, bad)
            self.assertEqual(3, e.port.sent.count("010C0D05"))

    def test_missing_one(self):
        """Quello che manca si chiede da solo, anche dopo; gli altri restano insieme."""
        e = self.elm(lambda c: {"0105": "41057B", "010C0D05": "410C0BE00D32", "010C0D": "410C0BE00D32"}.get(c, "?"))
        for _ in range(3):
            self.assertEqual([760, 50, 83], [v for _, v in e.read_all([RPM, BY_ID["SPEED"], BY_ID["COOLANT"]])])
        self.assertEqual(["010C0D05", "0105", "010C0D", "0105", "010C0D", "0105"], e.port.sent)

    def test_long(self):
        """La risposta in due pezzi; se ne manca un byte non vale niente."""
        some = [RPM] + [BY_ID[i] for i in ("SPEED", "COOLANT", "FUEL", "VOLTAGE")]
        for size, want in (("00D", [760, 50, 83, 128 * 100 / 255, 35.595]), ("00E", [None] * 5)):
            e = self.elm(lambda c: size + "\r0:410C0BE00D32\r1:057B2F80428B0B" if c == "010C0D052F42" else "NO DATA", (0x0C, 0x0D, 0x05, 0x2F, 0x42))
            for w, (_, v) in zip(want, e.read_all(some)):
                self.assertAlmostEqual(w, v) if w else self.assertIsNone(v)

    def test_two_units(self):
        """I valori che danno due centraline si chiedono da soli."""
        e = Elm(Wire(lambda c: {"0100": "4100181A8000\r410000180000", "ATDPN": "A6"}.get(c, "NO DATA") + "\r\r>"))
        e.supported()
        self.assertEqual({0x04, 0x05, 0x0F, 0x11}, e.single)


class Units(unittest.TestCase):
    """Tutte le centraline e batteria delle elettriche (centraline.py)."""

    def test_units(self):
        e = car("FAULTS")
        want = {"7E0", "7E1", "7E3", "720", "733", "760", "761"}
        here = e.present_units([s for s in centraline.ALL11 if s.address.tx in want])
        self.assertEqual({"7E0", "7E1", "720", "733", "760"}, {s.address.tx for s in here})
        by = {u["address"]: u for u in map(e.unit, here)}
        self.assertEqual(["P0133", "P0420"], [f["code"] for f in by["7E0"]["faults"]])
        self.assertEqual("SIM-ENGINE-01", by["7E0"]["info"]["F187"])
        self.assertEqual(("ok", []), (by["7E1"]["outcome"], by["7E1"]["faults"]))
        self.assertEqual("unsupported", by["733"]["outcome"])
        self.assertEqual([("C0035", 0x13, 9), ("U0100", 0x87, 8)], [tuple(f.values()) for f in by["760"]["faults"]])
        self.assertIsNone(e.target)
        self.assertIsNotNone(e.read(RPM))

    def test_battery(self):
        self.assertGreaterEqual(len(elm.TABLES.cars), 30)
        for c in elm.TABLES.cars:
            e = car("FAULTS", ev=c)
            for r in c.reads:
                got = e.at(r.address, lambda: e.ev(r))
                self.assertEqual({f.id for f in r.fields}, set(got), (c.names, r.cmd))
                for k, v, near in (("EV_SOC", 68, 1), ("EV_CELL_MAX", 3.84, 0.011), ("EV_TEMP_MIN", 24, 0.5), ("ODOMETER", 23456, 1)):
                    self.assertAlmostEqual(v, got.get(k, v), delta=near, msg=c.names)
            self.assertIsNotNone(e.read(RPM))

    def test_geely(self):
        """Starray EM-i: motore a 11 bit, batteria a 29 sugli stessi fili. I byte di 4801 e 4803 sono letti da una EX30 vera."""
        c = elm.TABLES.car("Geely", "Starray EM-i Max+")
        value = lambda cmd, data: elm.TABLES.decode(next(r for r in c.reads if r.cmd == cmd).fields[0], bytes.fromhex(data))
        for cmd, data, want in (("224801", "478A", 36.628), ("224803", "9824", 389.48), ("224802", "4000", 0), ("224802", "3D9E", -61)):
            self.assertAlmostEqual(want, value(cmd, data), 3)
        e = car("FAULTS", ev=c)
        some = [s for s in elm.TABLES.slots("Geely", "6") if centraline.wide(s.address) or s.address.tx in ("7E0", "701")]
        self.assertEqual(["7E0", "1DD01635"], [u["address"] for s in e.present_units(some) if (u := e.unit(s))])
        self.assertIsNotNone(e.read(RPM))

    def test_names(self):
        t = elm.TABLES
        self.assertIsNotNone(t.car("Hyundai", "IONIQ 5"))
        self.assertIs(t.car("Volkswagen", "ID.4"), t.car("volkswagen", "id.4 pro"))
        self.assertIsNot(t.car("BMW", "iX"), t.car("BMW", "iX3"))
        # Tutte le marche hanno una tabella, l'ultima e' quella di tutte: il nome dice quale.
        for make, model, name in (("Hyundai", "Ioniq Plug-in", "hyundai:ioniq plug"), ("Hyundai", "Ioniq", "hyundai:ioniq"), ("Hyundai", "Kona Hybrid", "hyundai:kona"), ("Volkswagen", "Golf GTE", "volkswagen:*"), ("Volkswagen", "e-Golf", "volkswagen:golf"),
            ("Volvo", "XC40 T5 Recharge", "volvo:xc40 t5"), ("Volvo", "XC40 Recharge", "volvo:xc40"), ("Kia", "Niro EV", "kia:niro"), ("BMW", "X3", "bmw:*"), ("BMW", "330e", "bmw:^3"),
            ("BMW", "iX2", "bmw:ix2"), ("Geely", "Starray", "*:*"), ("Ford", "Mustang", "ford:*"), ("Ford", "Kuga PHEV", "ford:kuga"), ("Hyundai", "", "hyundai:*"),
            ("", "", "*:*"), ("Omoda", "5 Hybrid", "*:*"), ("Toyota", "Yaris Cross", "toyota:yaris cross"), ("Toyota", "Yaris Hybrid", "toyota:yaris"), ("Toyota", "CHR", "toyota:*"),
            ("Toyota", "C HR", "toyota:c-hr"), ("Honda", "CR V e:HEV", "honda:cr-v"), ("Renault", "5 E-Tech", "renault:5 e"), ("Opel", "Ampera-e", "opel:ampera-e"), ("Opel", "Ampera", "opel:ampera"),
            ("Audi", "Q8 e-tron", "audi:q8 e-tron"), ("Audi", "Q8", "audi:q8"), ("Audi", "A6 e-tron", "audi:a6 e-tron"), ("Peugeot", "e-308", "peugeot:e-308"), ("Peugeot", "308 Hybrid", "peugeot:308"),
            ("Citroën", "ë-C4", "citroën:*"), ("Leapmotor", "B05", "leapmotor:*"), ("BYD", "Seal U DM-i", "byd:*"), ("Mercedes-Benz", "EQE", "mercedes-benz:^eq"), ("Lancia", "Ypsilon", "lancia:*"),
            ("Tesla", "Model 3", "*:*")):
            self.assertIn(tuple(name.split(":")), t.car(make, model).names, (make, model))
        # Il nome basta a dire che e' elettrica o ibrida? Se no la batteria vale solo con una tensione vera.
        for names, want in (("Volkswagen Golf;Fiat 500;Opel Corsa;Peugeot 208;Hyundai Kona;MG ZS;Volkswagen up!;Volvo XC40;Mercedes-Benz E 220 d;Mercedes-Benz Classe E;Jaguar E-Pace;BMW 320d;Toyota Yaris;"
                             "Ford Puma Mild Hybrid;Geely Starray;Tesla ;Audi Q8 50 TDI", False),
                            ("Volkswagen e-Golf;Fiat 500e;Opel Corsa-e;Peugeot e-208;Hyundai Kona Electric;MG ZS EV;Volkswagen e-up!;Volvo XC40 Recharge;Volkswagen ID.3;Hyundai IONIQ 5;Nissan Leaf;BMW 330e;"
                             "BMW X5 xDrive45e;Mercedes-Benz E 300 de;Mercedes-Benz EQA;Toyota Yaris Hybrid;Toyota Prius;Lexus NX 450h;Honda Jazz e:HEV;Jeep Compass 4xe;Audi Q5 TFSI e;Volvo XC60 T8;Volkswagen Tiguan eHybrid;Fiat Panda Ibrida;BYD Seal;Geely Starray EM-i", True)):
            for n in names.split(";"):
                self.assertEqual(want, t.surely(*n.split(" ", 1)), n)
        self.assertEqual([8, 15, 17, 21], [f for f in (None, 1, 4, 7, 8, 9, 15, 17, 21, 22) if centraline.electrified(f)])
        self.assertEqual((239, 230, 0, 246, 255, 26, 0, 40, 23), tuple(len(t.slots(*x)) for x in (("", "A7"), ("Honda", "6"), ("Audi", "A3"), ("Geely", "6"), ("Geely", "7"), ("MG", "6"), ("", "A5"), ("Opel", "A3"), ("Dacia", "5"))))

    def test_read_only(self):
        t = elm.TABLES
        self.assertFalse([c for c in t.requests if not re.fullmatch(r"19020D|21[0-9A-F]{2}|22[0-9A-F]{4}|019A", c)])
        self.assertFalse([c for c in t.commands if not c.startswith(("ATSH", "ATCRA", "ATCP", "ATCEA", "ATFCSH", "ATFCSD"))])
        self.assertFalse([c for c in (t.requests - elm.PSA_REQUESTS - {"019A"}) | (t.commands - elm.AT) if elm.allowed(c)])
        e = car("FAULTS")
        for c in ("19020D", "22F187", "ATSH7E4"):
            with self.assertRaises(ValueError):
                e.send(c, 0.1)
        for c in ("14FFFFFF", "1003", "2EF19000", "3101FF00", "04"):
            with self.assertRaises(ValueError):
                e.at(centraline.Address("7E0", "7E8", ""), lambda: e.send(c, 0.1))
        with self.assertRaises(AssertionError):
            e.at(centraline.Address("7E0", "7E8", ""), lambda: e.send("010C", 0.1))
        self.assertIsNotNone(e.read(RPM))

    def test_same_as_android(self):
        src = (KOTLIN / "Ecus.kt").read_text(encoding="utf-8")
        self.assertIn(f'FAULTS = "{centraline.FAULTS}"', src)
        self.assertEqual([int(x, 16) for x in re.search(r"INFO: List<Int> = listOf\((.*?)\)", src)[1].split(", ")], list(centraline.INFO))
        self.assertEqual({int(a, 16): b for a, b in re.findall(r'0x(\w\w) to "(\w+)"', src)}, centraline.NAMES29)
        ev = (KOTLIN / "Ev.kt").read_text(encoding="utf-8")
        for r in (centraline.HYBRID, centraline.ELECTRIC):
            self.assertIn(r.pattern.replace("\\", "\\\\"), ev)
        self.assertIn(f"TRACTION = {centraline.TRACTION}.0", ev)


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
        for name, value in (("ADAPTER_SERVICES", porte.ADAPTER_SERVICES), ("UPDATE", porte.UPDATE)):
            self.assertEqual(re.findall('"([^"]+)"', src.split(f"val {name} = setOf(")[1].split(")")[0]), list(value))

    def test_adapters(self):
        """I nomi veri degli adattatori degli altri progetti, e la scelta del canale: mai nei servizi di aggiornamento."""
        for name in ("OBDLink CX", "IOS-Vlink", "vLinker MC-IOS", "WiC_14c19f", "UniCarScan", "FIXD", "Carly Adapter", "TOPDON_760110", "FasLink M2",
                     "7Q-Automati", "V-checker", "iOBD2 mini", "Kiwi 3A", "TONWON", "KW902", "DODYMPS OBD2", "MAPCAR", "THINKCAR"):
            self.assertTrue(porte.looks_like_obd(name), name)
        for name in ("JBL Flip", "Galaxy Buds", "Govee_H6008", "BlueDriver 2.39"):
            self.assertFalse(porte.looks_like_obd(name), name)
        self.assertTrue(all(porte.wifi(a) for a, _ in elm.COMMON["places"]))
        full = lambda u: f"0000{u}-0000-1000-8000-00805f9b34fb" if len(u) == 4 else u
        thing = lambda **k: type("X", (), k)()
        gatt = lambda *services: [thing(uuid=full(s), characteristics=[thing(uuid=full(c), properties=p) for c, p in chars]) for s, chars in services]
        N, W, B = ["notify"], ["write"], ["notify", "write"]
        for service, notify, write in porte.PROFILES:
            got = porte.pick(gatt(("fe59", [("8ec9", B)]), ("180d", [("2a37", B)]), (service, [(notify, B)] if notify == write else [(notify, N), (write, W)])))
            self.assertEqual([full(notify), full(write)], [c.uuid for c in got], service)
        self.assertEqual(full("b020"), porte.pick(gatt(("786ef0cc-2a93-332c-0356-0cc60629af99", [("b030", W), ("b020", N)])))[0].uuid)
        self.assertIsNone(porte.pick(gatt(("fe59", [("8ec9", B)]), ("1805", [("2a2b", B)]), ("fef5", [("0001", B)]))))


class Car:
    def __init__(self, make="", model=""):
        self.make, self.model, self.fuel = lambda: make, lambda: model, lambda: ""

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

    def session(self, simulator, car, look, ask=()):
        lines = []
        o = Obd(lines.append, car, lambda key: simulator() if key else None)
        try:
            o.choose("prova", "Prova")
            end = time.monotonic() + 15
            while time.monotonic() < end and not look(o.state):
                if ask and o.state["status"] == "CONNECTED":
                    o.ask(*ask)
                    ask = ()
                o.wait(o.version, 0.2)
            self.assertTrue(look(o.state), (o.state, lines))
            return o.state
        finally:
            o.stop()

    def test_electric(self):
        """Prima con le richieste standard, poi un'auto che risponde solo dalla batteria."""
        leaf = elm.TABLES.car("Nissan", "Leaf")

        class Mute(Simulator):
            def answer(self, c):
                return "NO DATA" if c[:2] in ("01", "03", "07", "09", "0A") and not c.startswith("AT") else super().answer(c)
        s = self.session(lambda: Simulator(slow=False, ev=leaf), Car("Nissan", "Leaf"), lambda s: s["values"].get("EV_POWER") is not None and s["scan"] and not s["scan"]["running"], ["scan"])
        self.assertTrue({"EV_SOC", "EV_POWER", "SPEED"} <= set(s["supported"]))
        s = self.session(lambda: Mute(slow=False, ev=leaf), Car("Nissan", "Leaf"), lambda s: s["values"].get("EV_SOC"))
        self.assertIn("EV_SOC", s["supported"])
        self.assertNotIn("RPM", s["supported"])

    def test_tables_checked(self):
        """Gli errori trovati confrontando le tabelle con quelle di altri progetti."""
        t = elm.TABLES
        # La 740 delle MG puo' far suonare l'antifurto: ne' con la marca ne' senza.
        for make in ("MG", "Roewe", "", "Honda", "Geely", "Fiat"):
            for protocol in "67":
                self.assertNotIn("748", [s.address.rx for s in t.slots(make, protocol)], make)
        self.assertTrue(all(len({s.address for s in t.slots(m, p)}) == len(t.slots(m, p)) for m in t.makes for p in "67"))
        # Nissan e Renault recenti: motore a 29 bit, ABS e airbag ancora a 11.
        self.assertTrue({"760", "772"} <= {s.address.rx for s in t.slots("Nissan", "7")})
        self.assertIn("785", [s.address.rx for s in t.slots("Mitsubishi", "6")])
        for make, model, name in (("Hyundai", "Ioniq Plug-in", "ioniq plug"), ("Hyundai", "Ioniq", "ioniq"), ("Hyundai", "Kona Hybrid", "palisade"), ("Volkswagen", "Golf GTE", "*"),
                                  ("Volkswagen", "e-Golf", "golf"), ("Volvo", "XC40 T5 Recharge", "xc40 t4"), ("Volvo", "XC40 Recharge", "xc40"), ("Kia", "Niro EV", "kona"), ("Geely", "EX5 EM-i", "em-i"),
                                  ("Geely", "Galaxy Starship 7", "em-i"), ("Geely", "Starship 7 EM-i Max", "em-i"), ("Geely", "Starray EMi", "em-i"), ("Geely", "EX5 PHEV", "em-i"), ("Geely", "E5 EM-i", "em-i"), ("Geely Galaxy", "Starship 7", "em-i"),
                                  ("Proton", "e.MAS 7 PHEV", "em-i"), ("Proton", "eMas 7", "em-i"), ("Geely", "Starray", "*")):
            c = t.car(make, model)
            self.assertEqual(name, c.names[0][1], model)
        value = lambda make, model, cmd, data: t.decode(next(r for r in t.car(make, model).reads if r.cmd == cmd).fields[0], bytes.fromhex(data))
        self.assertEqual(300, value("Volkswagen", "ID.3", "222AB6", "012C012C00000000"))
        self.assertEqual(20, value("Polestar", "Polestar 2", "224945", "00003C"))
        self.assertEqual(10, value("Volvo", "XC40 T5", "224802", "01F4"))
        for id, data, want in (("ADBLUE_SENSOR", "04003C00", None), ("ADBLUE_SENSOR", "08003CFF", 100), ("NOX_1", "01FFFF0000", None), ("NOX_1", "0100640000", 100)):
            self.assertEqual(want, elm.value(BY_ID[id], bytes.fromhex(data)), id)
        self.assertEqual([2020, 0, 0], [codici.vin_year(v) for v in ("KNAB3512BLT000001", "JMZBN14L201000001", "NM0XXXTTFX1000001")])

    def test_refusals(self):
        """Occupata: si richiede. Accesso protetto: la centralina c'e', non e' un errore di lettura."""
        n = []
        w = Wire(lambda c: ("7F1921" if c == "19020D" and not n and not n.append(1) else "7F1933" if c == "19020D" else "OK" if c.startswith("AT") else "NO DATA") + "\r\r>")
        e = Elm(w)
        e.protocol = "6"
        u = e.unit(next(s for s in elm.TABLES.slots("BMW", "6")))
        self.assertEqual((elm.UNSUPPORTED, 2), (u["outcome"], w.sent.count("19020D")))
        # Condizioni non adatte: non letta, ma c'e'.
        e = Elm(Wire(lambda c: ("7F1922" if c == "19020D" else "OK" if c.startswith("AT") else "NO DATA") + "\r\r>"))
        e.protocol = "6"
        self.assertEqual(elm.FAILED, e.unit(next(s for s in elm.TABLES.slots("BMW", "6")))["outcome"])
        self.assertEqual(elm.FAILED, elm.decode_codes(elm.parse(3, ["7F0322"], True), True)["outcome"])

    def test_hybrid_says_petrol(self):
        """Un'ibrida che si dichiara a benzina: la batteria si chiede lo stesso."""
        c = elm.TABLES.car("Geely", "Starray EM-i")

        class Petrol(Simulator):
            def mode01(self, pid):
                return "01" if pid == 0x51 else super().mode01(pid)
        self.session(lambda: Petrol(slow=False, ev=c), Car("Geely", "Starray EM-i"), lambda s: s["values"].get("EV_SOC"))

    def test_petrol_or_hybrid(self):
        """Lo stesso nome a benzina e ibrida: la batteria c'e' solo se da' una tensione vera, e di ogni valore vale la prima lettura buona."""
        c = elm.TABLES.car("Toyota", "Yaris")

        def of(volts, soc=68, silent=()):
            class Petrol(Simulator):
                def mode01(self, pid):
                    return "01" if pid == 0x51 else super().mode01(pid)

                def unit(self, x):
                    return [(0, "7F2231")] if x in silent else super().unit(x)

                def battery(self, read, *a):
                    s = super().battery(read, *a)
                    return f"0000{round(volts * 64):04X}0000" if read.cmd == "221F9A" else f"{round(soc * 2.55):02X}" if read.cmd == "221F5B" else s
            return lambda: Petrol(slow=False, ev=c)
        s = self.session(of(180), Car("Toyota", "Yaris"), lambda s: s["values"].get("EV_SOC"))
        self.assertEqual(180, s["values"]["EV_VOLTAGE"])
        for a in ((46,), (180, 68, ("221F9A",))):
            s = self.session(of(*a), Car("Toyota", "Yaris"), lambda s: s["status"] == "CONNECTED" and s["values"].get("SPEED") is not None)
            self.assertFalse([i for i in s["supported"] if i.startswith("EV_")], a)
        # Se il nome dice ibrida bastano gli altri valori.
        s = self.session(of(180, 68, ("221F9A",)), Car("Toyota", "Yaris Hybrid"), lambda s: s["values"].get("EV_SOC"))
        self.assertNotIn("EV_VOLTAGE", s["supported"])

    def test_model_chosen_later(self):
        """Prima ci si collega, poi si sceglie l'auto: la batteria compare senza ricollegarsi a mano."""
        who, leaf = ["", ""], elm.TABLES.car("Nissan", "Leaf")
        garage = Car("", "")
        garage.make, garage.model = lambda: who[0], lambda: who[1]

        def look(s):
            if s["status"] == "CONNECTED" and s["dtcs"] and not who[0]:
                self.assertNotIn("EV_SOC", s["supported"])
                who[:] = "Nissan", "Leaf"
            return s["values"].get("EV_SOC")
        self.session(lambda: Simulator(slow=False, ev=leaf), garage, look)

    def test_scan_without_can(self):
        """Linea K: una centralina per volta, ognuna con la richiesta che capisce, e poi di nuovo le letture del motore."""
        for scenario in ("KLINE", "ISO"):
            sent = []

            class Old(Simulator):
                def answer(self, c):
                    sent.append((self.target, c))
                    return super().answer(c)
            e = Elm(Old(scenario, slow=False))
            e.port.open()
            e.init()
            e.supported()
            units = {u["address"]: u for s in e.present_units(elm.TABLES.slots("Opel", e.protocol)) if (u := e.unit(s))}
            self.assertEqual({"10": "engine", "28": "abs", "58": "airbag", "60": "cluster"}, {a: u["kind"] for a, u in units.items()})
            self.assertEqual([{"code": "P0133", "type": 0, "status": 1}, {"code": "P0420", "type": 0, "status": 8}], units["10"]["faults"])
            self.assertEqual([{"code": "C0035", "type": 0, "status": 1}], units["28"]["faults"])
            self.assertEqual((elm.OK, []), (units["58"]["outcome"], units["58"]["faults"]))
            self.assertEqual(elm.UNSUPPORTED, units["60"]["outcome"])
            self.assertEqual({"F187": "SIM-ENGINE-01"}, units["10"]["info"])
            self.assertFalse(any(u["partial"] for u in units.values()))
            self.assertIsNotNone(e.read(BY_ID["RPM"]))
            # Le richieste di prima dell'UDS vanno solo a una centralina sola, e quelle standard mai.
            for target, c in sent:
                if not c.startswith("AT"):
                    self.assertEqual(bool(target), c in centraline.OLD_REQUESTS, (target, c))

    def test_other_buses(self):
        """J1850: Ford tre codici per messaggio, GM uno col suo stato e l'ultimo a zero; avvio lento con l'indirizzo della centralina."""
        class Bus:
            def __init__(self, protocol, answers):
                self.protocol, self.answers, self.target, self.sent, self.out = protocol, answers, "", [], b""

            def open(self): pass

            def read(self, wait):
                out, self.out = self.out, b""
                return out

            def write(self, data):
                c = data.decode().strip()
                self.sent.append(c)
                if c.startswith("ATSH"):
                    self.target = c[4:]
                self.out = ((self.protocol if c == "ATDPN" else "OK" if c.startswith("AT") else self.answers.get((self.target, c), "NO DATA")) + "\r\r>").encode()
        for protocol, target, cmd, answer, codes in (("1", "C410F1", "13", "53013304200000\r53113100000000", ["P0133", "P0420", "P1131"]), ("2", "6C10F1", "19FFFF00", "590133A1\r59000000", ["P0133"]),
                                                     ("4", "8110F1", "1802FF00", "BUS INIT: OK\r5801013360", ["P0133"])):
            bus = Bus(protocol, {(target, cmd): answer})
            e = Elm(bus)
            e.protocol = protocol
            slots = elm.TABLES.slots("Chevrolet", protocol)
            some = e.present_units(slots[:3])
            self.assertEqual([target], [s.address.tx for s in some])
            u = e.unit(some[0])
            self.assertEqual((elm.OK, codes, False), (u["outcome"], [f["code"] for f in u["faults"]], u["partial"]), protocol)
            self.assertEqual(centraline.OLD_STANDARD[protocol], bus.target)
            self.assertEqual(protocol == "4", "ATIIA10" in bus.sent)
        self.assertEqual("ATIIA33", [c for c in bus.sent if c.startswith("ATIIA")][-1])

    def test_scan(self):
        s = self.session(lambda: Simulator(slow=False), Car("Ford", "Focus"), lambda s: s["scan"] and not s["scan"]["running"] and s["scan"]["total"], ["scan"])
        self.assertEqual(s["scan"]["total"], s["scan"]["done"])
        self.assertEqual({"7E0", "7E1", "720", "733", "760"}, {u["address"] for u in s["scan"]["found"]})

    def test_psa_goes_on(self):
        """I valori PSA si rileggono durante il giro: nella 0.3.0 la lettura si fermava li'."""
        import obd
        with unittest.mock.patch.object(obd, "PSA_STEP", 0.01):
            end = []
            s = self.session(lambda: Simulator("DIESEL", psa=True, slow=False), Car("Peugeot", "3008"), lambda s: end.append(s["status"]) or len(end) > 60)
        self.assertNotIn("ERROR", end)
        self.assertIn("PSA_ODOMETER", s["supported"])


if __name__ == "__main__":
    unittest.main()
