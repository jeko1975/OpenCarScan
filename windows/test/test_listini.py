"""Listini di ricarica: gli stessi casi di ChargePricesTest.kt, e la copia salvata."""
import datetime
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))
import listini

FILE = "\n".join(["#chargerprices\t1\tIT\t2026-12-30", "#read\thttps://a\t2026-12-30",
                  "enel|ewiva\tEnel\t\t0.73\t0.79;100:0.82\t2026-12-01\t\thttps://e",
                  "neogy\tNeogy (Alto Adige)\t46.5,10.4,47.1,12\t0.45\t0.55\t2026-12-30\t\thttps://n",
                  "ionity\tIonity\t\t\t0.85;100:0.85\t2026-12-01\tEnel On Your Way\thttps://e", "rotta\tx\t1,2\ta\tb\tc\td\te"])
DAY = datetime.date(2026, 12, 31)


class Listini(unittest.TestCase):
    def test_parse(self):
        rows = listini.parse(FILE, DAY)
        self.assertEqual(["Neogy (Alto Adige)", "Enel", "Ionity"], [r["name"] for r in rows])
        self.assertEqual([[0, 0.79], [100, 0.82]], rows[1]["dc"])
        self.assertEqual([[0, 0.85]], rows[2]["dc"])
        self.assertIsNone(listini.parse("<html>", DAY))
        self.assertIsNone(listini.parse("", DAY))
        self.assertIsNone(listini.parse(FILE, DAY + datetime.timedelta(90)))

    def test_offline(self):
        """Senza rete vale la copia salvata anche se e' di ieri; senza copia niente."""
        with tempfile.TemporaryDirectory() as d, mock.patch.object(listini.urllib.request, "urlopen", side_effect=OSError):
            self.assertIsNone(listini.load(d))
            f = Path(d) / "listini.tsv"
            f.write_text(FILE.replace("2026-12-30", str(datetime.date.today())), encoding="utf-8")
            os.utime(f, (1, 1))
            self.assertEqual(3, len(listini.load(d)))


if __name__ == "__main__":
    unittest.main()
