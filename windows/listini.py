"""Listini della ricarica pubblica in Italia: come ChargePrices.kt. Si scaricano solo aprendo la pagina, al massimo una volta al giorno."""
import datetime
import time
import urllib.request
from pathlib import Path

FILE = "https://raw.githubusercontent.com/jeko1975/OpenBoxAuto/main/data/chargers/prices_IT.tsv"
MAX_DAYS = 60


def tiers(text):
    out = [[float(v) for v in t.split(":")] for t in text.split(";") if t]
    out = [[t[0] if len(t) > 1 else 0, t[-1]] for t in out]
    return [t for i, t in enumerate(out) if not i or t[1] != out[i - 1][1]]


def parse(text, today):
    """Dal meno caro in alternata; None se il file non e' un listino o e' troppo vecchio. Righe rovinate saltate."""
    lines = text.splitlines()
    head = lines[0].split("\t") if lines else []
    if len(head) != 4 or head[:2] != ["#chargerprices", "1"] or (today - datetime.date.fromisoformat(head[3])).days > MAX_DAYS:
        return None
    rows = []
    for f in (l.split("\t") for l in lines if not l.startswith("#")):
        try:
            _, name, _, ac, dc, day, app, _ = f
            row = {"name": name, "ac": tiers(ac), "dc": tiers(dc), "day": str(datetime.date.fromisoformat(day)), "app": app}
        except ValueError:
            continue
        if row["ac"] or row["dc"]:
            rows.append(row)
    first = lambda p: p[0][1] if p else 9
    return sorted(rows, key=lambda r: (first(r["ac"]), first(r["dc"]), r["name"])) or None


def load(folder):
    """La copia di oggi, o quella nuova; senza rete quella che c'e'. None se non c'e' niente."""
    file, today, saved = Path(folder) / "listini.tsv", datetime.date.today(), None
    try:
        saved = parse(file.read_text(encoding="utf-8"), today)
        if saved and 0 <= time.time() - file.stat().st_mtime < 86400:
            return saved
    except (OSError, ValueError):
        pass
    try:
        with urllib.request.urlopen(FILE, timeout=10) as r:
            text = r.read(200_000).decode("utf-8")
        rows = parse(text, today)
        if rows:
            file.write_text(text, encoding="utf-8", newline="\n")
        return rows or saved
    except (OSError, ValueError):
        return saved
