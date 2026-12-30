"""Scrive valori.txt: olio del cambio, pressione delle gomme, energia passata nella batteria, carica in corso e celle una per una.

Uso: python tools/valori.py CARTELLA   (gli stessi file di OBDb di tools/ev.py, licenza CC BY-SA 4.0)

Come per la batteria, di ogni auto entrano solo le letture che nelle risposte registrate danno numeri credibili. Righe:
  car|marca:modello;...|gruppo       gruppo: g cambio, t gomme, e energia
  read|...                           come in ev.txt
  cell|marca;...|protocollo|richiesta|risposta|esteso|comando|prima cella|bit|passo|quante|bit per cella|scala|aggiunta
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import ev

OUT = ev.OUT.with_name("valori.txt")
MAKES = sorted(json.loads((ev.OUT.parents[8] / "windows/web/comuni.json").read_text(encoding="utf-8"))["makes"], key=len, reverse=True)
METRIC = {"transmissionFluidTemperature": "GEAR_OIL", "frontLeftTirePressure": "TYRE_FL", "frontRightTirePressure": "TYRE_FR",
          "rearLeftTirePressure": "TYRE_RL", "rearRightTirePressure": "TYRE_RR"}
TYRES = ("TYRE_FL", "TYRE_FR", "TYRE_RL", "TYRE_RR")
UNITS = {"celsius": (1, 0), "fahrenheit": (5 / 9, -160 / 9), "bars": (1, 0), "kilopascal": (0.01, 0), "psi": (0.0689475729, 0)}
# Oltre questi numeri non e' una temperatura o una pressione; zero e' una ruota che non ha ancora parlato.
GOOD = {"GEAR_OIL": (-30, 150), **dict.fromkeys(TYRES, (1.2, 6))}
# «Calcolata» o massimo raggiunto: non e' l'olio di adesso.
SKIP = re.compile("calculated|max|clutch|converter|torque|ecu|reached|filter|difference|spec", re.I)
ENERGY = {
    "hyundai;kia;genesis": ["6|7E4|7EC||220101|ENERGY_IN,304,32,0.1,0,0,0;ENERGY_OUT,336,32,0.1,0,0,0;CHARGING,72,1,1,0,0,0",
                            "6|7E4|7EC||2101|ENERGY_IN,304,32,0.1,0,0,0;ENERGY_OUT,336,32,0.1,0,0,0"],
    "volkswagen;audi;seat;cupra;skoda;škoda;porsche": [f"{a}||221E32|ENERGY_IN,64,32,0.000116508400025,0,1,0;ENERGY_OUT,96,32,-0.000116508400025,0,1,0"
                                                       for a in ("7|17FC007B|17FE007B", "6|7E5|7ED")],
    "renault;dacia;nissan": ["7|18DADBF1|18DAF1DB||229245|ENERGY_OUT,0,32,0.001,0,1,0"],
    "byd": ["6|7E7|7EF||220011|ENERGY_IN,0,16,1,0,0,1", "6|7E7|7EF||220012|ENERGY_OUT,0,16,1,0,0,1"],
    "gac;aion": ["6|7E2|7EA||22114D|ENERGY_IN,0,24,0.1,0,0,0", "6|7E2|7EA||221189|ENERGY_OUT,0,24,0.1,0,0,0"],
    "mg": ["6|7E5|7ED||22B048|CHARGING,7,1,1,0,0,0"],
}
# Da che auto si prende l'elenco delle celle, e a chi vale. Solo famiglie con risposte registrate credibili.
CELLS = (("lexus;toyota;subaru", "Lexus-UX", "747", "22182E"), ("bmw;mini", "BMW-iX", "6F1", "22E554"), ("peugeot;citroën;citroen;ds;opel;vauxhall;fiat;jeep", "Peugeot-e-208", "6B4", "22D440"),
         ("volkswagen;audi;seat;cupra;skoda;škoda;porsche", "Audi-Q4-e-tron", "17FC007B", "221E.."), ("honda;acura", "Honda-Clarity", "18DA01F1", "222028"),
         ("honda;acura", "Honda-Clarity", "18DA16F1", "222028"), ("audi;porsche", "Porsche-Taycan", "7E5", "2218.."),
         ("hyundai;kia;genesis", "Hyundai-Kona", "7E4", "22010[2-4]"), ("hyundai;kia;genesis", "Hyundai-Sonata", "7E4", "210[2-4]"), ("nissan", "Nissan-Leaf", "79B", "2102"),
         ("renault;dacia;nissan;alpine", "Renault-ZOE", "18DADBF1", "2290.."), ("gac;aion", "GAC-Aion-V", "7E2", "221151"), ("haval", "Haval-H6-HEV", "78B", "22E114"))


def split(name):
    """("toyota", "4runner") dal nome del file; None se la marca non e' fra quelle dell'app."""
    n = re.sub(r"[\s-]+", " ", name.lower())
    if n.startswith("vauxhallopel"):
        return "opel", n[13:]
    m = next((x.lower() for x in MAKES if n.startswith(re.sub(r"[\s-]+", " ", x.lower()) + " ") or n == re.sub(r"[\s-]+", " ", x.lower())), None)
    return m and (m, n[len(m):].strip())


def names(make, model):
    out = [model if len(model) > 2 or not model.isdigit() else "=" + model]
    if re.fullmatch(r"\d", model) and make == "mazda":
        out.append("mazda" + model)
    if m := re.fullmatch(r"(\d) series(.*)", model):
        out.append(f"serie {m[1]}{m[2]}")
    if m := re.fullmatch(r"(\w{1,3}) class(.*)", model):
        out.append(f"classe {m[1]}{m[2]}")
    return [f"{a}:{x}" for a in (("opel", "vauxhall") if make == "opel" else (make,)) for x in out]


class Values:
    def __init__(self, folder):
        self.p, self.signals, self.cells = ev.Proofs(folder), {}, {}
        for f in sorted(folder.glob("*.json")):
            d = json.loads(f.read_text(encoding="utf-8"))
            try:
                self.signals[f.stem] = [x for c in json.loads(d["default.json"]).get("commands", []) for x in self.command(f.stem, c)]
            except (KeyError, json.JSONDecodeError):
                continue

    def command(self, name, c):
        (service, what), = c["cmd"].items()
        a = ev.address(c) if service in ("21", "22") and (c["hdr"] != "7DF" or c.get("rax")) else None
        for s in c["signals"] if a else ():
            f, k = s["fmt"], METRIC.get(s.get("suggestedMetric"))
            size, unit = f["len"], f.get("unit")
            if k and unit in UNITS and size <= 32 and not SKIP.search(s["name"]):
                m, add = UNITS[unit]
                yield k, a, service + what, f"{f.get('bix', 0)},{size},{f.get('mul', 1) / f.get('div', 1) * m:.8g},{f.get('add', 0) * m + add:.8g},{int(f.get('sign', False))},{int(f.get('blsb', False))}"
            n = s["name"].lower()
            if unit in ("volts", "millivolts") and "cell" in n and not re.search(r"48.?v|max|min|high|low|aver|mean|12.?v|sensor", n + s["id"].lower()):
                if m := re.search(r"cell\D{0,12}?(\d+)|(\d+)\s*$", n):
                    k = 0.001 if unit == "millivolts" else 1
                    self.cells.setdefault((name, a), {}).setdefault((service + what, f.get("bix", 0)), (int(m[1] or m[2]), size, f.get("mul", 1) / f.get("div", 1) * k, f.get("add", 0) * k))

    def share(self, k, a, cmd, line, only=None):
        """(credibili su dieci, quante) fra le risposte registrate di [only], o di tutte."""
        b, size, scale, add, signed, little = line.split(",")
        f = self.p.field(k, int(b), int(size), float(scale), float(add), signed == "1", little == "1")
        got = [decode(f, d) for n, all_ in self.p.answers.get((a[1], a[3], cmd), {}).items() if only is None or n in only for d in all_]
        zero = 0 if k in TYRES else None
        got = [v for v in got if v is not None and (zero is None or abs(v) > 0.05) and v not in (-40, -50)]
        ok = [v for v in got if GOOD[k][0] <= v <= GOOD[k][1]]
        return (len(ok) / len(got), len(ok)) if got else (0, 0)

    def best(self, files, kinds):
        """{(indirizzo, comando): righe} provate sulle auto di [files]."""
        out, seen = defaultdict(list), defaultdict(lambda: defaultdict(set))
        for n in files:
            for k, a, cmd, line in self.signals[n]:
                if k in kinds:
                    share, many = self.share(k, a, cmd, line, {n})
                    if share >= 0.7 and many:
                        seen[k][a, cmd, line].add(n)
        for k in kinds:
            by = defaultdict(list)
            for (a, cmd, line), who in seen[k].items():
                by[a, cmd].append((len(who), self.share(k, a, cmd, line)[0], line))
            for where, some in by.items():
                some.sort(reverse=True)
                # Due formule per gli stessi byte: vale quella di molte piu' auto, se no nessuna.
                if len(some) == 1 or len(files) == 1 and some[0] > some[1] or some[0][0] >= 3 * some[1][0]:
                    out[where].append((some[0][0], f"{k},{some[0][2]}"))
        return out

    def reads(self, files, kinds):
        out = self.best(files, kinds)
        if kinds == TYRES:  # tutte e quattro, o niente
            whole = defaultdict(set)
            for (a, _), some in out.items():
                whole[a] |= {l.split(",")[0] for _, l in some}
            out = {w: s for w, s in out.items() if len(whole[w[0]]) == 4}
        rank = sorted(out.items(), key=lambda x: (-max(n for n, _ in x[1]), x[0]))
        return tuple(f"read|{'|'.join(a)}|{cmd}|{';'.join(l for _, l in some)}" for (a, cmd), some in rank[:12 if kinds == TYRES else 5])


def decode(f, data):
    if len(data) * 8 < f.bit + f.length:
        return None
    n = int.from_bytes(data[f.bit // 8:(f.bit + f.length) // 8], "little") if f.little else int.from_bytes(data, "big") >> len(data) * 8 - f.bit - f.length & (1 << f.length) - 1
    if n == (1 << f.length) - 1 and f.length > 1:
        return None
    return (n - (1 << f.length) if f.signed and n >> f.length - 1 else n) * f.scale + f.add


def cells(v):
    out = []
    for makes, name, tx, want in CELLS:
        some = [(a, x) for (n, a), x in v.cells.items() if n == name and a[1] == tx]
        if not some:
            print("mancano", name, tx, [a[1] for n, a in v.cells if n == name])
            continue
        a, all_ = some[0]
        runs = []
        # L'ordine dei byte e' quello delle celle; i numeri nei nomi di OBDb hanno qualche buco.
        for (cmd, bit), (_, size, scale, add) in sorted((k, x) for k, x in all_.items() if re.fullmatch(want, k[0])):
            r = runs[-1] if runs else None
            if r and r[0] == cmd and (size, scale, add) == tuple(r[4:]) and (r[3] == 1 or (bit - r[1]) % r[2] == 0):
                r[2] = r[2] or bit - r[1]
                r[3] = (bit - r[1]) // r[2] + 1
            else:
                runs.append([cmd, bit, 0, 1, size, scale, add])
        first, good, all2 = 1, 0, 0
        for r in runs:
            out.append(f"cell|{makes}|{'|'.join(a)}|{r[0]}|{first}|{'|'.join(f'{x:.10g}' for x in r[1:])}")
            first += r[3]
            for d in [d for x in v.p.answers.get((a[1], a[3], r[0]), {}).values() for d in x]:
                for i in range(r[3]):
                    x = decode(v.p.field("", r[1] + i * r[2], r[4], r[5], r[6], False, False), d)
                    all2 += x is not None
                    good += x is not None and 2.5 <= x <= 4.35
        print(name, tx, first - 1, "celle in", len({r[0] for r in runs}), "richieste, credibili", good, "di", all2)
    return out


def main(folder):
    v, text = Values(folder), "# Generato da tools/valori.py dai dati di OBDb (https://github.com/OBDb), CC BY-SA 4.0. Non modificare a mano.\n"
    for group, kinds in (("g", ("GEAR_OIL",)), ("t", TYRES)):
        models, makes = [], defaultdict(list)
        for n in v.signals:
            if not (c := split(n)):
                continue
            makes[c[0]].append(n)
            if c[1] and (r := v.reads([n], kinds)):
                models += [(-len(x.partition(":")[2]), x, group, r) for x in names(*c)]
        text += ev.tables(sorted(models, key=lambda m: (m[0], m[1])), lambda a, flag: f"car|{a}|{flag}\n")
        whole = 0
        for m, files in sorted(makes.items()):
            if r := v.reads(files, kinds):
                whole += 1
                text += "car|" + ";".join(f"{x}:*" for x in (("opel", "vauxhall") if m == "opel" else (m,))) + f"|{group}\n" + "\n".join(r) + "\n"
        print(group, len(models), "modelli,", whole, "marche")
    for makes, r in ENERGY.items():
        text += "car|" + ";".join(f"{m}:*" for m in makes.split(";")) + "|e\n" + "".join(f"read|{x}\n" for x in r)
    text += "\n".join(cells(v)) + "\n"
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(text.count("\ncar|"), "tabelle,", len(text), "byte")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
