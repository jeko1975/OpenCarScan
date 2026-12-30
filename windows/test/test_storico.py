"""Storico dei guasti e della batteria: le stesse prove di FaultLogTest.kt e BatteryTrackerTest.kt."""
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import storico
from elm import FAILED, NO_ANSWER, OK, UNSUPPORTED, code_list
from garage import Garage
from storico import NEW_LOG, History, Tracker, active, drop, on_clear, on_diagnosis, on_ev, on_read, view


def ok(*codes, ecu="7E8", ecus=("7E8",), partial=False):
    return code_list(OK, [(c, ecu) for c in codes], partial, ecus)


def stored(log, at, l, **more):
    return on_read(log, {"stored": l}, at, **more)


class Faults(unittest.TestCase):
    def types(self, log, code):
        return [e[0] for e in log["faults"][code]["events"]]

    def test_first_time(self):
        self.assertEqual(["seen"], self.types(stored(NEW_LOG, 100, ok("P0420")), "P0420"))
        r = stored(stored(NEW_LOG, 100, ok()), 200, ok("P0420"), km=[5000, False])["faults"]["P0420"]
        self.assertEqual((100, [["new", 200, [5000, False]]], [5000, False]), (r["before"], r["events"], r["firstKm"]))
        # Lettura fallita, incompleta, di un'altra centralina o di un altro tipo: non dice che prima non c'era.
        for l in (code_list(FAILED), code_list(UNSUPPORTED), code_list(NO_ANSWER), ok(partial=True), ok(ecus=["7E9"])):
            self.assertEqual(["seen"], self.types(stored(stored(NEW_LOG, 100, l), 200, ok("P0420")), "P0420"), l)
        self.assertEqual(["seen"], self.types(on_read(stored(NEW_LOG, 100, ok()), {"pending": ok("P0420")}, 200), "P0420"))

    def test_bad_reading_removes_nothing(self):
        log = stored(NEW_LOG, 100, ok("P0420"))
        for l in (code_list(FAILED), code_list(UNSUPPORTED), code_list(NO_ANSWER), ok(partial=True), ok(ecus=["7E9"]), ok("P0700", ecu="7E9", ecus=["7E9"])):
            r = stored(log, 200, l)["faults"]["P0420"]
            self.assertEqual((True, 1, 100), (active(r), len(r["events"]), r["last"]), l)
        self.assertTrue(active(stored(log, 200, ok(), declared=1)["faults"]["P0420"]))
        more = stored(log, 200, ok("P0133", partial=True))
        self.assertTrue(active(more["faults"]["P0420"]) and active(more["faults"]["P0133"]))
        self.assertEqual({"7E8": 100}, more["reads"]["stored"])

    def test_gone(self):
        r = stored(stored(stored(NEW_LOG, 100, ok("P0420")), 150, ok("P0420")), 200, ok(), declared=0)["faults"]["P0420"]
        self.assertEqual((False, 150, ["gone", 200, None]), (active(r), r["last"], r["events"][-1]))
        self.assertFalse(active(stored(stored(NEW_LOG, 100, ok("P0420")), 200, ok(ecus=[""]))["faults"]["P0420"]))

    def test_same_code_from_two_units(self):
        both = code_list(OK, [("U0100", "7E8"), ("U0100", "7E9")], False, ["7E8", "7E9"])
        one = stored(stored(NEW_LOG, 100, both), 200, ok())
        self.assertTrue(active(one["faults"]["U0100"]))
        self.assertFalse(active(stored(one, 300, ok(ecus=["7E9"]))["faults"]["U0100"]))

    def test_kinds(self):
        log = stored(on_read(NEW_LOG, {"pending": ok("P0171")}, 100), 200, ok())
        self.assertTrue(active(log["faults"]["P0171"]))
        self.assertFalse(active(on_read(log, {"pending": ok()}, 300)["faults"]["P0171"]))
        log = on_read(stored(on_read(NEW_LOG, {"pending": ok("P0171")}, 100), 200, ok("P0171")), {"pending": ok()}, 300)
        self.assertEqual((["stored"], 0, 1), (view(log["faults"]["P0171"])["present"], log["faults"]["P0171"]["returns"], len(log["faults"]["P0171"]["events"])))

    def test_comes_back(self):
        log = stored(NEW_LOG, 100, ok("P0420"))
        for i in range(1, 201):
            log = stored(stored(log, i * 1000, ok()), i * 1000 + 1, ok("P0420"))
        r = log["faults"]["P0420"]
        self.assertEqual((200, 100, 200_001, "seen", 60), (r["returns"], r["first"], r["last"], r["events"][0][0], len(r["events"])))

    def test_clear(self):
        cleared = on_clear(stored(NEW_LOG, 100, ok("P0420")), 200, [9000, True])
        self.assertTrue(view(cleared["faults"]["P0420"])["unchecked"])
        self.assertTrue(view(stored(cleared, 210, code_list(FAILED))["faults"]["P0420"])["unchecked"])
        empty = stored(cleared, 210, ok())
        r = view(empty["faults"]["P0420"])
        self.assertEqual((False, False, 200, None), (r["active"], r["unchecked"], r["cleared"], r["after"]))
        r = view(stored(empty, 900, ok("P0420"))["faults"]["P0420"])
        self.assertEqual((["back", 900, None], 1), (r["after"], r["returns"]))
        r = view(stored(cleared, 210, ok("P0420"))["faults"]["P0420"])
        self.assertEqual(("still", 0), (r["after"][0], r["returns"]))
        gone = stored(stored(NEW_LOG, 100, ok("P0420")), 200, ok())
        self.assertEqual(gone["faults"], on_clear(gone, 300)["faults"])

    def test_clear_leaves_maker_and_permanent(self):
        maker = code_list(OK, [("P1435", "")])
        log = on_read(on_clear(on_read(NEW_LOG, {"stored": ok("P1435"), "maker": maker}, 100), 200), {"stored": ok(), "maker": maker}, 210)
        r = view(log["faults"]["P1435"])
        self.assertEqual((["maker"], "still", 0), (r["present"], r["after"][0], r["returns"]))
        log = stored(on_clear(on_read(stored(NEW_LOG, 100, ok("P0420")), {"permanent": ok("P0420")}, 110), 200), 210, ok())
        r = view(log["faults"]["P0420"])
        self.assertEqual((False, ["permanent"], "gone"), (r["active"], r["present"], r["events"][-1][0]))

    def test_freeze_and_tries(self):
        none = {"outcome": FAILED, "ecus": [], "partial": False}
        f = lambda n, partial: {"outcome": OK, "frames": [{"ecu": "7E8", "code": "P0420", "values": {i: i for i in range(n)}}], "partial": partial}
        log = on_diagnosis(NEW_LOG, f(5, False), none, none, None, 100)
        self.assertEqual(log["freeze"], on_diagnosis(log, f(2, True), none, none, None, 200)["freeze"])  # una lettura a meta' non prende il posto di quella intera
        self.assertEqual(200, on_diagnosis(log, f(2, False), none, none, None, 200)["freeze"]["P0420"]["at"])
        self.assertEqual({"at": 100, "is": FAILED, "full": False}, log["tries"]["ready"])
        log = stored(stored(NEW_LOG, 100, ok("P0420")), 300, ok(), declared=1)
        self.assertEqual(({"at": 300, "is": OK, "full": False}, {"7E8": 100}), (log["tries"]["stored"], log["reads"]["stored"]))

    def test_traction_battery(self):
        day = storico.DAY
        log = on_ev(on_ev(NEW_LOG, {"EV_SOH": 96, "SPEED": 3}, {}, day * 10), {"EV_SOC": 50}, {1: 3.7}, day * 10 + 60, [1000, False])
        self.assertEqual([{"at": day * 10 + 60, "values": {"EV_SOH": 96, "EV_SOC": 50}, "cells": {"1": 3.7}, "km": [1000, False]}], log["ev"])
        self.assertIs(NEW_LOG, on_ev(NEW_LOG, {"SPEED": 3}, {}, 5))
        for i in range(11, 300):
            log = on_ev(log, {"EV_SOH": 90}, {}, day * i)
        self.assertEqual((200, day * 10 + 60), (len(log["ev"]), log["ev"][0]["at"]))


class Battery(unittest.TestCase):
    def setUp(self):
        self.t, self.now, self.done = Tracker(), 1_000_000_000, []

    def check(self, at):
        if self.t.starts_new(at):
            self.done.append(self.t.current())

    def hold(self, seconds, rpm, volts, speed=0):
        """Un giro di letture al secondo: giri e subito dopo tensione."""
        for _ in range(seconds):
            self.now += 1
            for late, feed in ((0, lambda a: self.t.speed(a, speed)), (0.06, lambda a: self.t.rpm(a, rpm)), (0.12, lambda a: self.t.volts("e", a, volts))):
                self.check(self.now + late)
                feed(self.now + late)

    def ecu(self):
        return self.t.current()["volts"].get("e")

    def test_whole_start(self):
        self.t = Tracker(self.now - 36_000)
        self.hold(6, 0, 12.52)
        self.hold(1, 210, 10.1)
        self.hold(120, 820, 14.2)
        self.assertEqual(({"rest": 12.52, "low": 10.1, "charge": 14.2}, 600), (self.ecu(), self.t.current()["pause"]))

    def test_running_when_connected(self):
        self.hold(120, 800, 14.1)
        self.assertEqual(({"rest": None, "low": None, "charge": 14.1}, None), (self.ecu(), self.t.current()["pause"]))

    def test_reading_inside_the_start(self):
        self.hold(3, 0, 12.6)
        self.now += 1
        self.t.rpm(self.now, 0)
        self.t.volts("e", self.now + 0.06, 9.8)
        self.hold(5, 900, 14)
        self.assertEqual((12.6, 9.8), (self.ecu()["rest"], self.ecu()["low"]))

    def test_not_at_rest(self):
        self.hold(30, 0, 14.3)  # ibrida gia' in carica
        self.assertTrue(self.ecu() is None and self.t.current()["offCharging"])
        self.t = Tracker()
        self.hold(20, 0, 12.9, speed=20)
        self.assertIsNone(self.ecu())
        self.hold(5, 0, 27.8)
        self.assertIsNone(self.ecu())

    def test_stop_and_start_is_not_a_new_start(self):
        for rpm, v in ((800, 14.2), (0, 12.3), (800, 14.2)):
            self.hold(60, rpm, v)
        self.assertEqual(([], {"rest": None, "low": None, "charge": 14.2}), (self.done, self.ecu()))

    def test_after_a_stop(self):
        self.hold(60, 800, 14.2)
        self.now += 5 * 3600
        self.hold(5, 0, 12.5)
        self.assertEqual((1, 300), (len(self.done), self.t.current()["pause"]))
        self.now += 11 * 60  # spento senza partire, e ricollegato
        self.hold(2, 0, 12.5)
        self.assertEqual((2, 311), (len(self.done), self.t.current()["pause"]))

    def test_key_on_long_after_the_trip(self):
        self.hold(60, 800, 14.2)
        self.hold(700, 0, 12.7)
        self.assertEqual(1, len(self.done))
        self.assertLess(self.t.current()["pause"], storico.RESTED)

    def test_adapter_alone(self):
        self.t = Tracker(self.now - 86_400)
        for _ in range(3):
            self.now += 10
            self.t.volts("a", self.now, 12.4)
            self.t.rpm(self.now + 1, 0)
        self.assertEqual({"a": {"rest": 12.4, "low": None, "charge": None}}, self.t.current()["volts"])

    NOISE = (0.02, -0.03, 0.01, -0.01, 0.03, -0.02, 0)

    def drop(self, *rest, today=None):
        d = [[i, v, 14.2] for i, v in enumerate(rest)]
        return drop(d, d[-1][0] if today is None else today, 0.15)

    def test_trend(self):
        self.assertIsNone(self.drop(*(12.55 + self.NOISE[i % 7] for i in range(40))))
        r = self.drop(*((12.6 if i < 20 else 12.6 - (i - 20) * 0.02) + self.NOISE[i % 7] for i in range(40)))
        self.assertTrue(12 <= r["days"] <= 21 and 0.15 <= r["volts"] <= 0.4, r)
        self.assertIsNone(self.drop(*(12.0 if i == 19 else 12.55 for i in range(20))))
        self.assertIsNone(self.drop(*(12.2 + i * 0.02 for i in range(20))))
        self.assertIsNone(self.drop(12.6, 12.5, 12.4, 12.3, 12.2))
        self.assertIsNotNone(self.drop(12.6, None, 12.55, None, 12.45, None, 12.35, None, 12.25))
        self.assertIsNone(self.drop(*(12.7 - i * 0.02 for i in range(20)), today=40))


class Files(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.garage = folder.name, Garage(folder.name)
        self.garage.add()
        self.lines = []
        self.h = History(self.folder, self.garage, self.lines.append)

    def test_kept_apart_and_read_again(self):
        self.h.link(False)
        self.h.read(False, {"stored": ok("P0420")})
        self.h.battery(False, volts=12.5)
        self.h.battery(False, mute=True)
        again = History(self.folder, self.garage, self.lines.append)
        self.assertEqual(["P0420"], list(again.show(False)["log"]["faults"]))
        self.assertEqual(12.5, again.show(False)["battery"]["starts"][0]["volts"]["a"]["rest"])
        self.assertEqual({}, again.show(True)["log"]["faults"])
        self.assertEqual({}, NEW_LOG["faults"])
        # Un'altra auto nel garage: quella collegata prima non le presta niente.
        self.garage.add()
        self.assertEqual({}, self.h.show(False)["log"]["faults"])
        self.assertEqual({}, self.h.past(False))

    def test_off_and_forgotten(self):
        self.garage.save(faultHistory=False)
        self.h.read(False, {"stored": ok("P0420")})
        self.assertEqual({}, self.h.show(False)["log"]["faults"])
        self.garage.save(faultHistory=True)
        self.h.read(False, {"stored": ok("P0420")})
        self.assertIn("P0420", self.h.past(False))
        self.h.forget("faults", self.h.key(False))
        self.assertEqual({}, self.h.show(False)["log"]["faults"])
        with self.assertRaises(ValueError):
            self.h.forget("faults", "../preferenze")

    def test_time_is_local(self):
        self.assertEqual(time.localtime()[7], time.gmtime(storico.day_of(time.time()) * 86_400)[7])


if __name__ == "__main__":
    unittest.main()
