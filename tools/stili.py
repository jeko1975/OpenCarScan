"""I cruscotti disegnati per descrizione: qui si descrivono, le app li disegnano (DashSkins.kt su Android, cluster.js su Windows).

Uso: python tools/stili.py                       riscrive cruscotti.json e i nomi nelle cinque lingue
     python tools/stili.py --controlla           esce con 1 se non sono aggiornati
     python tools/stili.py --in <app/src/main> <cartella delle risorse java>    li scrive anche in un'altra app

Ogni cruscotto ha due disegni: "wide" (200 x 100) e "square" (100 x 100, schermo diviso e telefono), riempiti dal fondo.
Un elemento e' un dizionario: "t" dice che cos'e' (dial, num, text, bar, arc, scale, tape, rect, line, circle, icon, lamps, extras,
clock, scan, voice), "g" quale valore mostra, x y r w h la posizione. Colori #RRGGBB o #RRGGBBAA.
"""
import json

import sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).parent.parent
MAIN = ROOT / "android/app/src/main"
WEB = ROOT / "windows/web"
KMH, RPM_X, RPM_U = "@obd_unit_kmh", "@obd_dash_rpm_scale", "@obd_unit_rpm"


def el(t, **k):
    return {"t": t} | {a: (round(v, 2) if isinstance(v, float) else v) for a, v in k.items() if v is not None}


def dial(g, x, y, r, base, **k):
    kind = {"SPEED": dict(max=240, step=20, minor=2, every=2), "RPM": dict(max=8000, step=1000, div=1000, minor=2, red=6500),
            "COOLANT": dict(min=40, max=130, step=30, minor=3), "FUEL": dict(max=100, step=50, minor=2, marks=["E", "½", "F"]),
            "VOLTAGE": dict(min=10, max=16, step=2, minor=2), "OIL": dict(min=30, max=150, step=40, minor=2),
            "LOAD": dict(max=100, step=50, minor=5)}[g]
    small = {} if g in ("SPEED", "RPM") else dict(ns=0.26, nr=0.56, tl=0.2, tw=0.05, nw=0.06, hub=0.13)
    return el("dial", g=g, x=x, y=y, r=r, **(kind | small | base | k))


def num(g, x, y, h, c, font="cond", **k):
    return el("num", g=g, x=x, y=y, h=h, c=c, font=font, **k)


def text(s, x, y, h, c, font="cond", **k):
    return el("text", s=s, x=x, y=y, h=h, c=c, font=font, **k)


def rect(x, y, w, h, c=None, **k):
    return el("rect", x=x, y=y, w=w, h=h, c=c, **k)


def line(x, y, x2, y2, c, lw=0.4):
    return el("line", x=x, y=y, x2=x2, y2=y2, c=c, lw=lw)


def bar(g, x, y, w, h, cols, **k):
    return el("bar", g=g, x=x, y=y, w=w, h=h, cols=cols, **k)


def arc(g, x, y, r, a, s, w, cols, **k):
    return el("arc", g=g, x=x, y=y, r=r, a=a, s=s, w=w, cols=cols, **k)


def icon(i, x, y, h, c, g=None):
    return el("icon", i=i, x=x, y=y, h=h, c=c, g=g)


def lamps(x, y, h):
    return el("lamps", x=x, y=y, h=h)


def clock(x, y, h, c, font="cond", **k):
    return el("clock", x=x, y=y, h=h, c=c, font=font, **k)


def extras(x, y, w, h, cols, rows, c, muted, font="cond", **k):
    return el("extras", x=x, y=y, w=w, h=h, cols=cols, rows=rows, c=c, muted=muted, font=font, **k)


def solid(c):
    return [[0, c]]


# ---------------------------------------------------------------- dieci ispirati ad auto vere

def stuttgart(w):
    """Cinque strumenti che si coprono, il contagiri al centro."""
    b = dict(face=["#1B1D20", "#0A0B0C"], rim="flat", rimc="#4A4E53", rimw=0.03, tick="#F2F2F2", num="#FFFFFF", font="condb", redc="#E5341F",
             nk="line", nc="#FF5A1F", nl=0.82, nt=0.2, nw=0.02, hub=0.12, hubc="#1A1C1E", unitc="#A7ADB3", tl=0.09)
    tach = lambda x, y, r: dial("RPM", x, y, r, b, unit=RPM_X, minor=5, rg="SPEED", ry=0.46, rs=0.26, rc="#FFFFFF", rf="condb", ru=KMH)
    if w:
        return [dial("VOLTAGE", 18, 57, 16.5, b, unit="VOLT", a=150, s=240), dial("FUEL", 182, 57, 16.5, b, unit="FUEL", a=150, s=240),
                dial("COOLANT", 49, 54, 26, b, unit="°C"), dial("SPEED", 151, 54, 26, b, unit=KMH, ns=0.17),
                tach(100, 51, 36), lamps(100, 7, 7), clock(9, 8, 7, "#D7DBDF", al="l"), extras(4, 87, 62, 12, 3, 1, "#FFFFFF", "#8A9096"),
                extras(134, 87, 62, 12, 3, 1, "#FFFFFF", "#8A9096", skip=3)]
    return [dial("COOLANT", 17, 76, 15, b), dial("FUEL", 83, 76, 15, b), dial("SPEED", 50, 78, 21, b, unit=KMH, ns=0.17), tach(50, 30, 28),
            lamps(86, 8, 7), clock(4, 7, 6, "#D7DBDF", al="l")]


def maranello(w):
    """Contagiri giallo al centro, strumenti neri ai lati."""
    y = dict(face=["#FFDD2E", "#F0BE00"], rim="flat", rimc="#111111", rimw=0.05, tick="#111111", num="#111111", font="condi", redc="#D0121B",
             nk="taper", nc="#D0121B", nl=0.86, nt=0.22, nw=0.035, hub=0.13, hubc="#141414", unitc="#3A3000", tl=0.1, ns=0.18)
    k = dict(face=["#202124", "#0B0B0C"], rim="flat", rimc="#55585C", rimw=0.03, tick="#FFFFFF", num="#FFFFFF", font="condi", redc="#D0121B",
             nk="taper", nc="#E8202A", hubc="#141414", unitc="#9BA0A6")
    tach = lambda x, yy, r: dial("RPM", x, yy, r, y, unit=RPM_X, minor=5, bands=[[6500, 8000, "#D0121B"]])
    if w:
        return [el("weave", c="#FFFFFF08", step=3), dial("SPEED", 35, 53, 31, k, unit=KMH, rg="SPEED", ry=0.45, rs=0.24, rc="#FFDD2E", rf="condi"),
                dial("COOLANT", 160, 31, 18, k, unit="°C"), dial("FUEL", 160, 73, 18, k), icon("fuel", 160, 80, 5, "#9BA0A6", "FUEL"), tach(100, 53, 39),
                rect(188, 18, 3, 64, "#D0121B"), rect(9, 90, 62, 1, "#D0121B"), lamps(100, 6.5, 7), clock(192, 8, 7, "#FFFFFF", "condi", al="r"),
                extras(2, 1, 60, 16, 3, 1, "#FFFFFF", "#9BA0A6", "condi")]
    return [el("weave", c="#FFFFFF08", step=3), tach(50, 34, 31), dial("SPEED", 27, 78, 20, k, unit=KMH, ns=0.17), dial("COOLANT", 63, 81, 14, k), dial("FUEL", 88, 81, 11, k),
            lamps(86, 8, 7), clock(4, 7, 6, "#FFFFFF", "condi", al="l")]


def torino(w):
    """Uno strumento solo, tondo, sulla plancia color pastello: la velocita' fuori, i giri dentro."""
    ink, red = "#2B2A27", "#C8352B"
    b = dict(face=["#FBF7EA", "#E9E1C8"], rim="chrome", rimw=0.05, tick=ink, num=ink, font="round", redc=red, nk="dart", nc=red, unitc="#7A7364", hub=0)

    def one(x, y, r):
        return [dial("SPEED", x, y, r, b, max=200, minor=4, every=1, ns=0.12, nr=0.69, tl=0.08, tw=0.014, nw=0.05, nl=0.93, nt=-0.56),
                dial("RPM", x, y, r * 0.53, b, rim="flat", rimc="#CFC6AC", rimw=0.02, ns=0.17, nr=0.7, nc=ink, nl=0.9, nt=-0.42, nw=0.08, minor=1),
                num("SPEED", x, y - r * 0.02, r * 0.22, ink, "round"), text(KMH, x, y + r * 0.15, r * 0.08, "#7A7364", "round")]
    if w:
        return [rect(0, 72, 200, 1.2, "#FFFFFF66"), rect(0, 74.5, 200, 0.6, "#FFFFFF66"), *one(100, 50, 45),
                dial("FUEL", 28, 40, 18, b, nk="taper", nl=0.8, nt=0.1, hub=0.12, hubc=ink), dial("COOLANT", 172, 40, 18, b, nk="taper", nl=0.8, nt=0.1, hub=0.12, hubc=ink, unit="°C"),
                clock(28, 84, 10, "#FFFFFF", "round"), lamps(172, 84, 9)]
    return [rect(0, 86, 100, 1.2, "#FFFFFF66"), *one(50, 41, 38), dial("FUEL", 14, 85, 12, b, nk="taper", nl=0.8, nt=0.1, hub=0.12, hubc=ink),
            dial("COOLANT", 86, 85, 12, b, nk="taper", nl=0.8, nt=0.1, hub=0.12, hubc=ink), clock(50, 93, 7, "#FFFFFF", "round"), lamps(50, 83.5, 6)]


def oxford(w):
    """Tachimetro grande in mezzo e due satelliti, sul verde da corsa con le strisce."""
    b = dict(face=["#17191A", "#0A0B0B"], rim="chrome", rimw=0.07, tick="#F4F1E6", num="#F4F1E6", font="sans", redc="#D8392B", nk="line", nc="#F4F1E6",
             nw=0.018, nl=0.84, nt=0.18, hub=0.1, hubc="#C9CDD0", unitc="#B8B4A4", a=150, s=240)
    red = dict(nc="#E0402F")
    big = lambda x, y, r: dial("SPEED", x, y, r, b | red, unit=KMH, ns=0.12, every=1, nr=0.68, minor=4, uy=-0.32, rg="SPEED", ry=0.5, rs=0.2, rc="#F4F1E6", rf="sans")
    if w:
        return [rect(84, 0, 11, 100, "#F4F1E6"), rect(105, 0, 11, 100, "#F4F1E6"), big(100, 50, 43),
                dial("RPM", 172, 46, 25, b, unit=RPM_X, ns=0.2), dial("COOLANT", 28, 30, 17, b, unit="°C"), dial("FUEL", 28, 70, 17, b),
                clock(172, 84, 9, "#F4F1E6", "sans"), lamps(172, 10, 8), icon("fuel", 28, 77, 5, "#B8B4A4", "FUEL")]
    return [rect(41, 0, 6, 100, "#F4F1E6"), rect(53, 0, 6, 100, "#F4F1E6"), big(50, 37, 34), dial("RPM", 50, 82, 17, b, ns=0.22, nr=0.6),
            dial("COOLANT", 15, 82, 13, b), dial("FUEL", 85, 82, 13, b), lamps(89, 8, 7), clock(3, 7, 6, "#F4F1E6", "sans", al="l")]


def monaco(w):
    """Luce ambra di notte: quattro strumenti in fila e il computer di bordo."""
    o, d = "#FF7A1C", "#B4500E"
    b = dict(face=["#0D0D0E", "#0D0D0E"], rim="none", tick=o, num=o, font="sansb", redc="#FF2A12", nk="line", nc="#FF3B14", nw=0.022, nl=0.88, nt=0,
             hub=0.17, hubc="#1C1C1E", unitc=d, tl=0.1, glow=1)
    small = dict(a=200, s=140, ns=0.24, nr=0.62, nl=0.95)
    lcd = lambda x, y, ww, h, c: [rect(x, y, ww, h, "#1D0D04", rr=1.5, line="#3A2010", lw=0.5), extras(x + 1, y, ww - 2, h, c, 1, "#FF8E2E", d, "mono")]
    if w:
        return [rect(3, 5, 194, 74, "#0D0D0E", rr=10, line="#242426", lw=0.8), dial("FUEL", 21, 46, 17, b, **small), dial("COOLANT", 179, 46, 17, b, **small),
                icon("fuel", 21, 58, 6, d, "FUEL"), icon("thermo", 179, 58, 6, d, "COOLANT"),
                dial("SPEED", 69, 43, 34, b, unit=KMH, uy=0.32), dial("RPM", 134, 43, 34, b, unit=RPM_X, uy=0.32, minor=5),
                num("SPEED", 101.5, 70, 10, o, "mono"), lamps(101.5, 13, 7), *lcd(3, 83, 150, 14, 5), clock(176, 90, 10, o, "mono")]
    return [rect(2, 3, 96, 74, "#0D0D0E", rr=8, line="#242426", lw=0.8), dial("SPEED", 27, 30, 23, b, unit=KMH, uy=0.34, ns=0.17), dial("RPM", 73, 30, 23, b, unit=RPM_X, uy=0.34, ns=0.17),
            dial("FUEL", 24, 68, 13, b, **small), dial("COOLANT", 76, 68, 13, b, **small), icon("fuel", 24, 73, 4, d, "FUEL"), icon("thermo", 76, 73, 4, d, "COOLANT"),
            num("SPEED", 50, 62, 10, o, "mono"), lamps(50, 72, 5), *lcd(2, 80, 96, 9, 3), clock(50, 94.5, 7, o, "mono")]


def dearborn(w):
    """Due pozzetti profondi con la cornice cromata nell'alluminio, quattro piccoli in mezzo."""
    m = "#C9F5EC"
    b = dict(face=["#25282B", "#050606"], rim="chrome", rimw=0.1, tick=m, num=m, font="wide", redc="#F0452E", nk="taper", nc="#FF4B2B", nw=0.03, nl=0.82, nt=0.12,
             hub=0.1, hubc="#8E9499", unitc="#7FB7AC", ns=0.13, nr=0.62)
    small = dict(ns=0.24, rimw=0.12)
    brushed = [line(0, y + 0.5, 200 if w else 100, y + 0.5, "#FFFFFF14" if y % 4 else "#00000018", 0.3) for y in range(0, 100, 2)]
    if w:
        return [*brushed, rect(0, 47, 200, 6, "#15171988"), dial("SPEED", 45, 50, 41, b, unit=KMH, rg="SPEED", ry=0.48, rs=0.2, rc=m, rf="wide"), dial("RPM", 155, 50, 41, b, unit=RPM_X, minor=5),
                *[dial(g, x, y, 11.5, b, **small) for g, x, y in (("FUEL", 88, 26), ("COOLANT", 112, 26), ("OIL", 88, 74), ("VOLTAGE", 112, 74))],
                text("FUEL", 88, 10.5, 4, "#1B1E20", "wide"), text("TEMP", 112, 10.5, 4, "#1B1E20", "wide"), text("OIL", 88, 90, 4, "#1B1E20", "wide"), text("VOLT", 112, 90, 4, "#1B1E20", "wide"),
                clock(100, 50, 5.5, m, "wide"), lamps(100, 4, 5)]
    return [*brushed, rect(0, 27, 100, 5, "#15171988"), dial("SPEED", 25.5, 30, 23.5, b, unit=KMH, ns=0.16), dial("RPM", 74.5, 30, 23.5, b, unit=RPM_X, ns=0.16),
            *[dial(g, x, 72, 11, b, **small) for g, x in (("FUEL", 13), ("COOLANT", 37.5), ("OIL", 62.5), ("VOLTAGE", 87))],
            *[text(s, x, 87, 4, "#1B1E20", "wide") for s, x in (("FUEL", 13), ("TEMP", 37.5), ("OIL", 62.5), ("VOLT", 87))], clock(50, 95, 6, "#1B1E20", "wide"), lamps(50, 57, 5)]


def kentucky(w):
    """Cristalli liquidi del 1984: grafici che salgono e cifre a segmenti."""
    g, y, r, o, dim = "#3BFFA0", "#FFE14A", "#FF4B3A", "#FFA02E", "#5E7F77"
    grow = [[0, g], [0.6, y], [0.81, r]]
    sp = [[0, g], [0.54, y], [0.75, r]]

    def side(gg, x, ww, y0, h, cols, unit, digits):
        return [rect(x, y0, ww, h, "#070C0C", rr=2, line="#23403A", lw=0.5), bar(gg, x + 3, y0 + 4, ww - 6, h * 0.42, cols, n=26, h0=0.18),
                *[line(x + 3, y0 + 4 + h * 0.42 + 1, x + ww - 3, y0 + 4 + h * 0.42 + 1, "#23403A", 0.4)],
                num(gg, x + ww * 0.5, y0 + h * 0.73, min(h * 0.29, ww * 1.1 / digits), g, "seg", d=digits), text(unit, x + ww - 3, y0 + h * 0.94, h * 0.08, dim, "condb", al="r")]
    if w:
        return [*side("SPEED", 3, 72, 6, 88, sp, KMH, 3), *side("RPM", 125, 72, 6, 88, grow, RPM_U, 4), rect(78, 6, 44, 88, "#070C0C", rr=2, line="#23403A", lw=0.5),
                icon("fuel", 84, 17, 6, dim, "FUEL"), bar("FUEL", 90, 14, 28, 6, [[0, r], [0.15, o], [0.25, g]], n=12), icon("thermo", 84, 29, 6, dim, "COOLANT"),
                bar("COOLANT", 90, 26, 28, 6, [[0, g], [0.7, y], [0.82, r]], n=12), num("COOLANT", 98, 43, 10, o, "seg", d=3), text("°C", 112, 45, 5, dim),
                extras(79, 51, 42, 24, 2, 2, o, dim, "condb", skip=1), lamps(100, 80, 6), clock(100, 89, 7, g, "condb")]
    return [*side("SPEED", 2, 96, 2, 44, sp, KMH, 3), *side("RPM", 2, 54, 48, 40, grow, RPM_U, 4), rect(58, 48, 40, 40, "#070C0C", rr=2, line="#23403A", lw=0.5),
            icon("fuel", 63, 55, 5, dim, "FUEL"), bar("FUEL", 68, 52.5, 27, 5, [[0, r], [0.15, o], [0.25, g]], n=12), icon("thermo", 63, 64, 5, dim, "COOLANT"),
            bar("COOLANT", 68, 61.5, 27, 5, [[0, g], [0.7, y], [0.82, r]], n=12), num("COOLANT", 76, 77, 10, o, "seg", d=3), text("°C", 91, 79, 5, dim),
            lamps(80, 94, 6), clock(4, 94, 7, g, "condb", al="l")]


def suzuka(w):
    """Il contagiri e' un arco largo sopra le cifre arancio della velocita'."""
    o, dim = "#FF7A00", "#8A4A12"
    cols = [[0, "#FF9A2E"], [0.72, "#FF6A00"], [0.81, "#FF2A1A"]]
    scale = lambda x, y, r, a, s, ns: el("dial", g="RPM", x=x, y=y, r=r, a=a, s=s, max=8000, step=1000, div=1000, minor=2, red=6500, tick="#FFB066", num="#FFB066", redc="#FF2A1A",
                                         font="condi", ns=ns, nr=1.045, tr=0.995, tl=0.022, tw=0.004, nk="none", rim="none")
    low = lambda g, i, x, y, ww: [icon(i, x, y, 6, dim, g), bar(g, x + 6, y - 2.5, ww, 5, [[0, "#FF2A1A"], [0.15, o]] if g == "FUEL" else [[0, o], [0.8, "#FF2A1A"]], n=14)]
    if w:
        return [arc("RPM", 100, 152, 122, 227, 86, 13, cols, n=64), scale(100, 152, 132, 227, 86, 0.05),
                num("SPEED", 100, 62, 34, o, "seg", d=3), text(KMH, 134, 76, 7, "#FFB066", "condi", al="l"), *low("COOLANT", "thermo", 10, 74, 28), *low("FUEL", "fuel", 156, 74, 28),
                num("COOLANT", 52, 74, 7, o, "condb"), rect(8, 82, 184, 0.4, "#5A2C08"), extras(8, 84, 140, 14, 5, 1, "#FFB066", dim, "condb"),
                clock(190, 91, 9, o, "condb", al="r"), lamps(160, 91, 6.5)]
    return [arc("RPM", 50, 71, 54, 222, 96, 8, cols, n=48), scale(50, 71, 59.5, 222, 96, 0.08),
            num("SPEED", 48, 52, 28, o, "seg", d=3), text(KMH, 78, 63, 6, "#FFB066", "condi", al="l"), *low("COOLANT", "thermo", 7, 78, 32), *low("FUEL", "fuel", 56, 78, 32),
            extras(3, 84, 66, 13, 3, 1, "#FFB066", dim, "condb"), clock(97, 92, 8, o, "condb", al="r"), lamps(86, 50, 6)]


def parigi(w):
    """Il nastro della velocita' che scorre dietro una finestra, su una plancia chiara."""
    ink, cream, red, mut = "#1D2426", "#F3EEDC", "#D3402A", "#56646A"

    def lit(g, x, y, ww, h, i, ns):
        return [rect(x, y, ww, h, ink, rr=h / 2), el("scale", g=g, x=x + h * 0.6, y=y + h * 0.3, w=ww - h * 1.2, h=h * 0.34, step=8000 if g == "RPM" else 50 if g == "FUEL" else 30,
                                                      tick=cream, num=cream, nc=red, ns=0)] + ([icon(i, x + ww / 2, y - 5, 6, mut, g)] if i else [])
    if w:
        return [rect(10, 13, 180, 34, ["#8D9A9E", "#E9EEEF"], rr=17), el("tape", g="SPEED", x=13, y=16, w=174, h=28, c=cream, tick=ink, num=ink, nc=red, font="round", span=130, step=10, every=2, ns=0.42, rr=14),
                num("SPEED", 100, 62, 16, ink, "round"), text(KMH, 120, 64, 5.5, mut, "round", al="l"),
                rect(40, 74, 120, 16, ink, rr=8), el("scale", g="RPM", x=50, y=77.5, w=100, h=4, max=8000, step=1000, div=1000, minor=2, red=6500, tick=cream, num=cream, redc=red, nc=red, font="round", ns=4.6),
                *lit("COOLANT", 6, 76, 28, 10, "thermo", 0), *lit("FUEL", 166, 76, 28, 10, "fuel", 0), clock(12, 60, 8, ink, "round", al="l"), lamps(170, 60, 8), text(RPM_X, 100, 95, 4, mut, "round")]
    return [rect(3, 10, 94, 30, ["#8D9A9E", "#E9EEEF"], rr=15), el("tape", g="SPEED", x=5, y=12, w=90, h=26, c=cream, tick=ink, num=ink, nc=red, font="round", span=80, step=10, every=2, ns=0.42, rr=13),
            num("SPEED", 50, 52, 16, ink, "round"), text(KMH, 70, 54, 5.5, mut, "round", al="l"), rect(4, 64, 92, 14, ink, rr=7),
            el("scale", g="RPM", x=12, y=67, w=76, h=3.6, max=8000, step=1000, div=1000, minor=2, red=6500, tick=cream, num=cream, redc=red, nc=red, font="round", ns=4.4),
            *lit("COOLANT", 5, 87, 32, 9, "thermo", 0), *lit("FUEL", 63, 87, 32, 9, "fuel", 0), clock(50, 91, 7, ink, "round"), lamps(12, 53, 7)]


def chivasso(w):
    """Tanti strumenti neri dai numeri gialli, come le integrali da rally."""
    y = "#FFD21A"
    b = dict(face=["#141414", "#070707"], rim="flat", rimc="#2E2E2E", rimw=0.05, tick=y, num=y, font="condb", redc="#FF3320", nk="line", nc="#FF4A1C", nw=0.03, nl=0.86, nt=0.16,
             hub=0.13, hubc="#1E1E1E", unitc="#A88C1E", minor=2)
    cell = lambda g, x, yy, r, s: [rect(x - r - 1.5, yy - r - 1.5, 2 * r + 3, 2 * r + 3, "#0E0E0E", rr=2, line="#262626", lw=0.5), dial(g, x, yy, r, b, unit=s, uy=0.42, us=0.17)]
    if w:
        return [rect(1.5, 9, 72, 82, "#0E0E0E", rr=5, line="#262626", lw=0.6), rect(75.5, 9, 68, 82, "#0E0E0E", rr=5, line="#262626", lw=0.6),
                dial("SPEED", 37.5, 50, 34, b, unit=KMH, minor=4, uy=0.36, ns=0.16), dial("RPM", 109.5, 50, 32, b, unit=RPM_X, minor=4, uy=0.36, ns=0.18), *cell("COOLANT", 158.5, 23.5, 12.5, "°C"), *cell("OIL", 186, 23.5, 12.5, "OIL"),
                *cell("VOLTAGE", 158.5, 51, 12.5, "V"), *cell("FUEL", 186, 51, 12.5, "FUEL"), num("SPEED", 164, 77, 17, y, "condb"), text(KMH, 178, 79, 5, "#A88C1E", al="l"),
                clock(196, 91, 7, y, "condb", al="r"), lamps(156, 91, 6)]
    return [rect(1, 1, 48, 50, "#0E0E0E", rr=4, line="#262626", lw=0.6), rect(51, 1, 48, 50, "#0E0E0E", rr=4, line="#262626", lw=0.6), dial("SPEED", 25, 26, 22.5, b, unit=KMH, minor=2, uy=0.38, ns=0.18),
            dial("RPM", 75, 26, 22.5, b, unit=RPM_X, minor=2, uy=0.38, ns=0.19), *[e for g, x, s in (("COOLANT", 13, "°C"), ("OIL", 37.5, "OIL"), ("VOLTAGE", 62.5, "V"), ("FUEL", 87, "FUEL")) for e in cell(g, x, 65, 10.5, s)],
            num("SPEED", 42, 89, 18, y, "condb"), text(KMH, 58, 92, 5, "#A88C1E", al="l"), clock(97, 89, 8, y, "condb", al="r"), lamps(13, 89, 7)]


# ---------------------------------------------------------------- dieci di fantasia

def neon(w):
    """Notte di neon: due archi accesi e la griglia che corre all'orizzonte."""
    p, c = "#FF2EC4", "#21E6FF"
    ww, hz = (200, 66) if w else (100, 74)
    floor = [line(ww / 2 + (k * ww * 0.045), hz, ww / 2 + k * ww * 0.3, 100, "#B026FF66", 0.35) for k in range(-12, 13)]
    floor += [line(-200, hz + (100 - hz) * (k / 7) ** 1.9, 400, hz + (100 - hz) * (k / 7) ** 1.9, "#B026FF66", 0.35) for k in range(8)]
    x, y, r = (100, 48, 40) if w else (50, 40, 34)
    ring = [arc("RPM", x, y, r, 110, 140, 3, solid(p), glow=1), arc("LOAD", x, y, r, 70, -140, 3, solid(c), glow=1)]
    mid = [num("SPEED", x, y - 2, r * 0.8, "#FFFFFF", "condi", glow=p), text(KMH, x, y + r * 0.48, r * 0.18, c, "condi"), num("RPM", x - r * 1.3 if w else 20, y if w else 86, 10 if w else 9, p, "condi", glow=p),
           text(RPM_U, x - r * 1.3 if w else 20, (y + 9) if w else 94, 5, "#FFFFFF99", "condi")]
    side = lambda g, i, xx, yy, col, bw: [icon(i, xx, yy, 7, col, g), bar(g, xx + 7, yy - 1, bw, 2, solid(col), glow=1, round=1)]
    if w:
        return [*floor, *ring, *mid, num("LOAD", x + r * 1.3, y, 10, c, "condi", glow=c), text("LOAD %", x + r * 1.3, y + 9, 5, "#FFFFFF99", "condi"), *side("COOLANT", "thermo", 8, 14, c, 30), *side("FUEL", "fuel", 152, 14, p, 30),
                lamps(100, 27, 6), clock(100, 94, 8, "#FFFFFF", "condi")]
    return [*floor, *ring, *mid, *side("COOLANT", "thermo", 42, 84, c, 44), *side("FUEL", "fuel", 42, 94, p, 44), lamps(50, 22, 6), clock(97, 6, 6, "#FFFFFF", "condi", al="r")]


def aviator(w):
    """Sei strumenti d'aereo avvitati al pannello."""
    b = dict(face=["#121314", "#0B0C0C"], rim="flat", rimc="#2A2D2B", rimw=0.09, tick="#F5F5EE", num="#F5F5EE", font="sansb", nk="sword", nc="#F5F5EE", nw=0.055, nl=0.8, nt=0.14, hub=0.1, hubc="#2B2E2C",
             unitc="#B9BCB4", ns=0.17, nr=0.6, tl=0.12, uy=0.4, us=0.11)
    G, Y, R = "#35B44A", "#F2C230", "#E03C2C"
    six = [("SPEED", KMH, [[0, 130, G], [130, 180, Y], [180, 240, R]]), ("RPM", RPM_X, [[1500, 4500, G], [4500, 6500, Y], [6500, 8000, R]]), ("LOAD", "LOAD %", [[0, 70, G], [70, 90, Y], [90, 100, R]]),
           ("COOLANT", "TEMP °C", [[40, 70, Y], [70, 108, G], [108, 130, R]]), ("FUEL", "FUEL", [[0, 10, R], [10, 25, Y], [25, 100, G]]), ("VOLTAGE", "VOLT", [[10, 11.8, R], [11.8, 12.4, Y], [12.4, 15, G], [15, 16, R]])]
    xs, ys, r = ((36, 100, 164), (26, 73), 21) if w else ((26, 74), (18.5, 50.5, 82), 14)
    out = []
    for i, (g, u, bands) in enumerate(six):
        x, y = (xs[i % 3], ys[i // 3]) if w else (xs[i % 2], ys[i // 2])
        s = r * 1.08
        out += [rect(x - s, y - s, 2 * s, 2 * s, "#1C1F1D", rr=r * 0.3, line="#59605A", lw=0.5), *[el("screw", x=x + a * s * 0.86, y=y + c * s * 0.86, r=r * 0.075) for a in (-1, 1) for c in (-1, 1)],
                dial(g, x, y, r, b, unit=u, bands=bands, redc="#F5F5EE", ns=0.17 if g in ("SPEED", "RPM") else 0.2, nr=0.6, tl=0.13, tw=0.03, nw=0.07, hub=0.12)]
    return out + ([lamps(132, 50, 5.5), clock(68, 49.5, 6, "#F5F5EE", "mono")] if w else [clock(50, 98, 3.6, "#F5F5EE", "mono"), lamps(50, 34.5, 4)])


def nixie(w):
    """Valvole a cifre luminose su una piastra di ottone."""
    o, br = "#FF8A2A", "#C9A35A"
    plate = lambda x, y, ww, h: [rect(x, y, ww, h, ["#5A4322", "#2C2010"], rr=3, line="#A98444", lw=0.6), *[el("screw", x=x + a, y=y + c, r=1.4) for a in (3.5, ww - 3.5) for c in (3.5, h - 3.5)]]
    glow = lambda g, i, x, y, h: [rect(x - 3.4, y, 6.8, h, "#1A0E06", rr=3.4, line="#8A6A3A", lw=0.4), bar(g, x - 1, y + 3, 2, h - 6, solid(o), v=1, glow=1, round=1), icon(i, x, y + h + 6, 6, br, g)]
    if w:
        return [*plate(30, 6, 140, 58), num("SPEED", 88, 35, 44, o, "nixie", d=3), text(KMH, 156, 50, 7, br, "serif"), *plate(52, 67, 96, 29), num("RPM", 96, 81.5, 21, o, "nixie", d=4), text(RPM_U, 138, 86, 5, br, "serif"),
                *glow("COOLANT", "thermo", 15, 12, 64), *glow("FUEL", "fuel", 185, 12, 64), lamps(156, 28, 7), clock(24, 93, 7, br, "serif"), extras(152, 86, 46, 12, 2, 1, o, br, "serif")]
    return [*plate(4, 4, 92, 48), num("SPEED", 41, 28, 32, o, "nixie", d=3), text(KMH, 84.5, 40, 5.5, br, "serif"), *plate(15, 55, 70, 25), num("RPM", 42, 67.5, 16, o, "nixie", d=4), text(RPM_U, 74, 72, 4, br, "serif"),
            *glow("COOLANT", "thermo", 9, 56, 30), *glow("FUEL", "fuel", 91, 56, 30), clock(50, 90, 8, br, "serif"), lamps(86, 20, 6)]


def terminal(w):
    """Fosfori verdi: un vecchio terminale che fa il cruscotto."""
    g, d = "#4CFF7A", "#1F8A3E"
    ww = 200 if w else 100
    row = lambda s, gg, y, x, bw, h, cols: [text(s, x, y, h, d, "mono", al="l"), bar(gg, x + h * 3.6, y - h * 0.42, bw, h * 0.84, cols, n=30 if w else 22)]
    red = [[0, g], [0.81, "#D8FFE2"]]
    head = [text("OBD-II TERMINAL", 4, 6, 5, g, "mono", al="l"), clock(ww - 4, 6, 5, g, "mono", al="r"), line(4, 11, ww - 4, 11, d, 0.4)]
    if w:
        body = [text("> SPEED", 4, 18, 5, d, "mono", al="l"), num("SPEED", 40, 44, 42, g, "mono", glow=g), text(KMH, 84, 56, 7, g, "mono"), *row("RPM", "RPM", 24, 104, 66, 6, red), num("RPM", 125.6, 33.5, 7, g, "mono", al="l"),
                *row("LOAD", "LOAD", 44, 104, 66, 6, solid(g)), *row("TEMP", "COOLANT", 55, 104, 66, 6, red), *row("FUEL", "FUEL", 66, 104, 66, 6, solid(g)), line(4, 74, 196, 74, d, 0.4),
                extras(4, 76, 192, 15, 6, 1, g, d, "mono"), text("> _", 4, 95, 5, g, "mono", al="l", blink=1), lamps(180, 95, 6)]
    else:
        body = [num("SPEED", 40, 29, 32, g, "mono", glow=g), text(KMH, 82, 38, 7, g, "mono"), *row("RPM", "RPM", 53, 4, 74, 5.5, red), *row("LOAD", "LOAD", 62, 4, 74, 5.5, solid(g)), *row("TEMP", "COOLANT", 71, 4, 74, 5.5, red),
                *row("FUEL", "FUEL", 80, 4, 74, 5.5, solid(g)), text("> _", 4, 93, 5, g, "mono", al="l", blink=1), num("RPM", 60, 93, 6, g, "mono"), lamps(88, 93, 6)]
    return head + body + [line(0, y, ww, y, "#00000059", 0.7) for y in range(0, 100, 2)]


def blueprint(w):
    """Il disegno tecnico: linee bianche sulla carta blu, con le quote."""
    c, d = "#FFFFFF", "#9CC2FF"
    ww = 200 if w else 100
    grid = [line(x, 0, x, 100, "#FFFFFF26" if x % 25 == 0 else "#FFFFFF10", 0.25) for x in range(0, ww + 1, 5)] + [line(0, y, ww, y, "#FFFFFF26" if y % 25 == 0 else "#FFFFFF10", 0.25) for y in range(0, 101, 5)]
    b = dict(rim="flat", rimc=c, rimw=0.012, tick=c, num=c, font="mono", redc="#FFB3A8", nk="line", nc=c, nw=0.012, nl=0.95, nt=0.25, hub=0.05, hubc=c, unitc=d, ns=0.11, nr=0.7, tl=0.1, tw=0.01, minor=4)
    small = dict(ns=0.2, nr=0.6, nw=0.025, tw=0.02, rimw=0.025, minor=2)

    def cross(x, y, r):
        return [line(x - r * 1.12, y, x + r * 1.12, y, "#9CC2FF80", 0.2), line(x, y - r * 1.12, x, y + r * 1.12, "#9CC2FF80", 0.2), el("circle", x=x, y=y, r=r * 0.5, line="#9CC2FF80", lw=0.2)]

    def quote(x0, x1, y, s):
        return [line(x0, y, x1, y, d, 0.25), line(x0, y - 2, x0, y + 2, d, 0.25), line(x1, y - 2, x1, y + 2, d, 0.25), text(s, (x0 + x1) / 2, y - 3, 3.6, d, "mono")]
    if w:
        return [*grid, *cross(46, 47, 38), *cross(154, 47, 38), dial("RPM", 46, 47, 38, b, unit=RPM_X), dial("SPEED", 154, 47, 38, b, unit=KMH, minor=2), dial("COOLANT", 100, 28, 14, b, **small, unit="°C"), dial("FUEL", 100, 64, 14, b, **small),
                num("SPEED", 154, 66, 9, c, "mono"), num("RPM", 46, 66, 7, c, "mono"), *quote(46, 154, 95, "108.00"), lamps(100, 6, 6), clock(196, 6, 5, c, "mono", al="r"), text("SCALE 1:1", 4, 5, 4, d, "mono", al="l")]
    return [*grid, *cross(26, 27, 22), *cross(74, 27, 22), dial("RPM", 26, 27, 22, b, unit=RPM_X, ns=0.14), dial("SPEED", 74, 27, 22, b, unit=KMH, minor=2, ns=0.14), dial("COOLANT", 17, 69, 13, b, **small, unit="°C"), dial("FUEL", 83, 69, 13, b, **small),
            num("SPEED", 50, 67, 18, c, "mono"), text(KMH, 50, 78, 5, d, "mono"), *quote(26, 74, 57, "48.00"), clock(96, 95, 5.5, c, "mono", al="r"), text("SCALE 1:1", 4, 95, 4, d, "mono", al="l"), lamps(50, 91, 6)]


def rally(w):
    """Contagiri bianco da prova speciale, luci di cambiata, numeri fluo."""
    f, k = "#D4FF1F", "#0E0F10"
    dots = lambda x, y, ww, h, n: bar("RPM", x, y, ww, h, [[0, "#35E05A"], [0.45, "#FFD21A"], [0.75, "#FF3524"]], n=n, dot=1, lo=4000, hi=6600)
    b = dict(face=["#FFFFFF", "#ECECE6"], rim="flat", rimc="#0A0A0A", rimw=0.08, tick=k, num=k, font="condb", redc="#FF3B1F", nk="taper", nc="#FF3B1F", nw=0.04, nl=0.84, nt=0.2, hub=0.14, hubc=k, unitc="#55585A", ns=0.21, nr=0.62, tl=0.13, tw=0.025)

    def tach(x, y, r):
        return [dial("RPM", x, y, r, b, unit=RPM_X, us=0.085, minor=5, a=150, s=240), rect(x - r * 0.42, y + r * 0.34, r * 0.84, r * 0.4, "#1A1D12", rr=1), num("SPEED", x, y + r * 0.54, r * 0.34, f, "seg", d=3)]
    tile = lambda g, s, x, y, ww, h: [rect(x, y, ww, h, k, rr=1.5), rect(x, y, 1.6, h, f), text(s, x + 4, y + h * 0.24, h * 0.24, "#9BA0A2", "condb", al="l"), num(g, x + ww - 3, y + h * 0.6, h * 0.56, "#FFFFFF", "condb", al="r")]
    if w:
        return [rect(0, 0, 7, 100, f), rect(193, 0, 7, 100, f), dots(38, 3, 124, 7, 14), *tach(100, 56, 40), *tile("COOLANT", "TEMP °C", 11, 18, 44, 23), *tile("OIL", "OIL °C", 11, 44, 44, 23), *tile("FUEL", "FUEL %", 145, 18, 44, 23),
                *tile("VOLTAGE", "VOLT", 145, 44, 44, 23), *tile("LOAD", "LOAD %", 11, 70, 44, 23), clock(167, 81, 12, f, "condb"), lamps(22, 7, 8)]
    return [dots(8, 3, 84, 6, 12), *tach(50, 43, 31), *tile("COOLANT", "TEMP °C", 3, 77, 30, 19), *tile("FUEL", "FUEL %", 35, 77, 30, 19), *tile("VOLTAGE", "VOLT", 67, 77, 30, 19), clock(97, 71, 7, f, "condb", al="r"), lamps(10, 71, 7)]


def endurance(w):
    """Il display da corsa: barra dei giri, velocita' enorme, riquadri colorati."""
    G, Y, R, B, V = "#19E36B", "#FFD60A", "#FF3B30", "#2E8BFF", "#C04DFF"
    dots = lambda x, y, ww, h, n: bar("RPM", x, y, ww, h, [[0, G], [0.4, R], [0.75, B]], n=n, dot=1, lo=4500, hi=6800)
    tile = lambda g, s, x, y, ww, h, c: [rect(x, y, ww, h, "#0B0C0E", rr=1, line=c, lw=0.7), rect(x, y, ww, h * 0.27, c, rr=1), text(s, x + ww / 2, y + h * 0.14, h * 0.2, "#000000", "condb"), num(g, x + ww / 2, y + h * 0.64, h * 0.5, "#FFFFFF", "condb", mx=ww - 4)]
    cols = [[0, G], [0.55, Y], [0.81, R]]
    if w:
        nums = [text(str(k), 6 + 188 * k / 8, 28, 5, "#FFFFFF" if k < 7 else R, "condb") for k in range(1, 8)]
        return [dots(40, 2.5, 120, 6.5, 16), bar("RPM", 6, 12, 188, 12, cols, n=94), *nums, rect(62, 34, 76, 62, "#0B0C0E", rr=1.5, line="#3A3F45", lw=0.7), num("SPEED", 100, 62, 44, "#FFFFFF", "condb"), text(KMH, 100, 89, 7, Y, "condb"),
                *tile("COOLANT", "TEMP", 4, 34, 27, 29, B), *tile("OIL", "OIL", 33, 34, 27, 29, V), *tile("LOAD", "LOAD", 4, 67, 27, 29, Y), *tile("THROTTLE", "TPS", 33, 67, 27, 29, G), *tile("FUEL", "FUEL", 140, 34, 27, 29, G),
                *tile("VOLTAGE", "VOLT", 169, 34, 27, 29, Y), *tile("RPM", "RPM", 140, 67, 27, 29, R), rect(169, 67, 27, 29, "#0B0C0E", rr=1, line="#3A3F45", lw=0.7), clock(182.5, 77, 9, "#FFFFFF", "condb"), lamps(182.5, 88, 6)]
    return [dots(8, 2.5, 84, 5.5, 13), bar("RPM", 3, 11, 94, 10, cols, n=52), rect(3, 25, 94, 36, "#0B0C0E", rr=1.5, line="#3A3F45", lw=0.7), num("SPEED", 44, 43, 34, "#FFFFFF", "condb"), text(KMH, 84, 50, 7, Y, "condb"), lamps(84, 34, 6),
            *tile("COOLANT", "TEMP", 3, 64, 22, 23, B), *tile("FUEL", "FUEL", 27, 64, 22, 23, G), *tile("RPM", "RPM", 51, 64, 22, 23, R), *tile("LOAD", "LOAD", 75, 64, 22, 23, Y), clock(50, 94, 7, "#FFFFFF", "condb")]


def walnut(w):
    """Radica, smalto blu notte e oro."""
    au = "#E2BE73"
    b = dict(face=["#16294A", "#0A1428"], rim="gold", rimw=0.07, tick=au, num=au, font="serif", redc="#C8493A", nk="sword", nc="#F4DDA4", nw=0.03, nl=0.84, nt=0.22, hub=0.08, hubc=au, unitc="#B99A5C", ns=0.16, nr=0.65, tl=0.09, tw=0.012, minor=4)
    small = dict(ns=0.26, nr=0.58, tl=0.14, tw=0.035, nw=0.06, minor=2, hub=0.12)
    if w:
        return [el("wood", c="#2A1308"), dial("SPEED", 45, 50, 40, b, unit=KMH, minor=2, rg="SPEED", ry=0.46, rs=0.2, rc=au, rf="serif"), dial("RPM", 155, 50, 40, b, unit=RPM_X), dial("COOLANT", 100, 27, 16, b, **small, unit="°C"), dial("FUEL", 100, 65, 16, b, **small),
                rect(86, 86, 28, 11, "#0A1428", rr=2, line=au, lw=0.6), clock(100, 91.5, 7, au, "serif"), lamps(100, 5, 6)]
    return [el("wood", c="#2A1308"), dial("SPEED", 26, 28, 23, b, unit=KMH, minor=2, ns=0.18), dial("RPM", 74, 28, 23, b, unit=RPM_X, ns=0.18), dial("COOLANT", 19, 74, 16, b, **small, unit="°C"), dial("FUEL", 81, 74, 16, b, **small),
            num("SPEED", 50, 68, 17, au, "serif"), rect(37, 83, 26, 11, "#0A1428", rr=2, line=au, lw=0.6), clock(50, 88.5, 7, au, "serif"), lamps(50, 56, 6)]


def paper(w):
    """Inchiostro su carta: numeri grandi e una riga, leggibile in pieno sole."""
    k, m, r = "#141414", "#77746C", "#E0311F"
    sc = lambda x, y, ww, h, ns: el("scale", g="RPM", x=x, y=y, w=ww, h=h, max=8000, step=1000, div=1000, minor=10, red=6500, tick=k, num=k, redc=r, nc=r, font="sans", ns=ns)
    thin = lambda g, s, x, y, ww: [icon(s, x + 3, y, 6, m, g) if s[0] != "@" else text(s, x, y, 4.6, m, "sans", al="l", up=1, mx=ww - 17), num(g, x + ww, y, 8, k, "sansb", al="r"), line(x, y + 5.5, x + ww, y + 5.5, "#CFCBBF", 0.4), bar(g, x, y + 5.2, ww, 0.7, solid(k))]
    if w:
        return [num("SPEED", 8, 38, 66, k, "thin", al="l"), text(KMH, 10, 71, 6, m, "sans", al="l"), rect(126, 8, 0.5, 60, "#CFCBBF"), *thin("COOLANT", "thermo", 134, 16, 58), *thin("FUEL", "fuel", 134, 33, 58),
                *thin("LOAD", "@obd_pid_load", 134, 50, 58), sc(8, 82, 184, 6, 5), clock(192, 65, 7, k, "sansb", al="r"), lamps(140, 65, 7)]
    return [num("SPEED", 50, 27, 46, k, "thin"), text(KMH, 50, 49, 5, m, "sans"), sc(6, 57, 88, 5, 4.4), *thin("COOLANT", "thermo", 6, 78, 40), *thin("FUEL", "fuel", 54, 78, 40), clock(94, 94, 6, k, "sansb", al="r"), lamps(12, 94, 6)]


def aurora(w):
    """L'elettrica di domani: un anello sfumato e poco altro."""
    mix = [[0, "#3DF5C4"], [0.5, "#3E8BFF"], [1, "#B44DFF"]]
    x, y, r = (100, 50, 43) if w else (50, 41, 36)
    ring = [arc("RPM", x, y, r, 130, 280, 1.2, solid("#FFFFFF"), n=0, off="#FFFFFF1C", only=1), arc("RPM", x, y, r, 130, 280, 4, mix, n=100, mix=1, glow=1), el("circle", x=x, y=y, r=r * 0.86, c=["#FFFFFF12", "#FFFFFF02"]),
            num("SPEED", x, y - r * 0.05, r * 0.85, "#FFFFFF", "thin"), text(KMH, x, y + r * 0.42, r * 0.13, "#B8C4E0", "light"), num("RPM", x, y + r * 0.76, r * 0.16, "#3DF5C4", "light")]
    pill = lambda g, i, s, xx, yy, ww: [rect(xx, yy, ww, 19, "#FFFFFF12", rr=6), icon(i, xx + 8, yy + 7.5, 7, "#B8C4E0", g), num(g, xx + ww - 5, yy + 7.5, 9, "#FFFFFF", "light", al="r", u=s), bar(g, xx + 5, yy + 14.2, ww - 10, 1.4, mix, n=0, mix=1, round=1)]
    if w:
        return [*ring, *pill("COOLANT", "thermo", "°", 6, 18, 42), *pill("FUEL", "fuel", "%", 152, 18, 42), extras(4, 44, 46, 38, 2, 2, "#FFFFFF", "#8E9BBC", "light"), extras(150, 44, 46, 38, 2, 2, "#FFFFFF", "#8E9BBC", "light", skip=4),
                clock(100, 28, 7, "#B8C4E0", "light"), lamps(100, 95, 6)]
    return [*ring, *pill("COOLANT", "thermo", "°", 4, 79, 44), *pill("FUEL", "fuel", "%", 52, 79, 44), clock(50, 20, 6, "#B8C4E0", "light"), lamps(89, 8, 6)]


# ---------------------------------------------------------------- i sei di sempre: su Android sono disegnati in ObdClusterView.kt

def twin(b, strip, muted, font):
    def f(w):
        if w:
            return [dial("RPM", 44, 52, 40, b, unit=RPM_X), dial("SPEED", 156, 52, 40, b, unit=KMH, ry=0.42, rs=0.2, rc=b["textc"], rf=font), icon("thermo", 32, 80, 6, b["unitc"], "COOLANT"), bar("COOLANT", 37, 79, 20, 2, solid(b["textc"]), round=1),
                    icon("fuel", 144, 80, 6, b["unitc"], "FUEL"), bar("FUEL", 149, 79, 20, 2, solid(b["textc"]), round=1), lamps(100, 12, 7), extras(86, 22, 28, 58, 1, 5, strip, muted, font), clock(100, 90, 7, strip, font)]
        return [dial("RPM", 26, 30, 23, b, unit=RPM_X), dial("SPEED", 74, 30, 23, b, unit=KMH), num("SPEED", 50, 65, 18, strip, font), icon("thermo", 8, 82, 6, muted, "COOLANT"), bar("COOLANT", 14, 81, 30, 2, solid(strip), round=1),
                icon("fuel", 56, 82, 6, muted, "FUEL"), bar("FUEL", 62, 81, 30, 2, solid(strip), round=1), clock(50, 94, 6, strip, font), lamps(86, 65, 6)]
    return f


classic = twin(dict(face=["#1A1E24", "#07090C"], rim="flat", rimc="#3A4048", tick="#EDEDED", num="#FFFFFF", nc="#FF6A1A", redc="#E53935", bands=[], unitc="#8C96A3", textc="#FFFFFF", font="cond", nk="taper", nl=0.9, hubc="#3A4048"), "#FFFFFF", "#8C96A3", "cond")
retro = twin(dict(face=["#F4ECD8", "#D6C6A2"], rim="chrome", tick="#1A1A1A", num="#111111", nc="#C62828", redc="#B71C1C", unitc="#6D5D45", textc="#2B2118", font="serif", nk="taper", nl=0.9, hubc="#8A8A8A"), "#F1E7D0", "#B09A78", "serif")


def sport(w):
    s, g = "#FF2D2D", "#9E9E9E"
    x, y, r = (100, 52, 45) if w else (50, 42, 38)
    ring = [arc("RPM", x, y, r * 0.86, 135, 270, r * 0.12, [[0, "#FFFFFF"], [0.81, s]], n=0, off="#26262A"), el("dial", g="RPM", x=x, y=y, r=r, max=8000, step=1000, div=1000, red=6500, tick="#00000000", num="#BDBDBD", redc=s, font="condi", ns=0.13, nr=0.62, nk="none", rim="none"),
            num("SPEED", x, y - r * 0.03, r * 0.46, "#FFFFFF", "condi"), text(KMH, x, y + r * 0.3, r * 0.1, g), num("RPM", x, y + r * 0.7, r * 0.12, g, "cond"), lamps(x, y - r * 0.4, r * 0.14)]
    tile = lambda g_, k, xx, yy, ww: [text(k, xx, yy, 5, g, al="l", up=1, mx=ww), num(g_, xx, yy + 9, 10, "#FFFFFF", "condb", al="l"), bar(g_, xx, yy + 16, ww, 1.4, solid(s), off="#333338", round=1)]
    if w:
        return [*ring, *tile("COOLANT", "@obd_pid_coolant", 6, 16, 42), *tile("LOAD", "@obd_pid_load", 6, 44, 42), *tile("FUEL", "@obd_pid_fuel", 152, 16, 42), *tile("THROTTLE", "@obd_pid_throttle", 152, 44, 42), extras(4, 74, 46, 20, 2, 1, "#FFFFFF", g, skip=2), clock(173, 86, 9, "#FFFFFF", "condb")]
    return [*ring, *tile("COOLANT", "@obd_pid_coolant", 5, 80, 40), *tile("FUEL", "@obd_pid_fuel", 55, 80, 40), clock(96, 6, 6, g, al="r")]


def digital(w):
    c, m = "#33D6FF", "#8FA3BF"
    x, y, r = (100, 52, 45) if w else (50, 43, 36)
    up = [arc("RPM", x, y, r, 160, 220, r * 0.12, [[0, c], [0.65, "#FFB547"], [0.81, "#FF4D4D"]], n=44), num("SPEED", x, y - r * 0.1, r * 0.62, "#FFFFFF", "light"), text(KMH, x, y + r * 0.28, r * 0.11, c, "sans"), num("RPM", x, y + r * 0.46, r * 0.13, m, "sans"), lamps(x, y - r * 0.55, r * 0.14)]
    v = lambda g, i, xx, yy, h: [bar(g, xx - 1.5, yy, 3, h, solid(c), v=1, round=1), icon(i, xx, yy + h + 6, 7, m, g)]
    if w:
        return [*up, *v("COOLANT", "thermo", 12, 14, 48), *v("FUEL", "fuel", 188, 14, 48), line(8, 79, 192, 79, "#33D6FF33", 0.4), extras(6, 81, 156, 16, 5, 1, "#FFFFFF", m, "light"), clock(178, 89, 9, c, "light")]
    return [*up, *v("COOLANT", "thermo", 7, 8, 46), *v("FUEL", "fuel", 93, 8, 46), line(4, 74, 96, 74, "#33D6FF33", 0.4), extras(3, 76, 94, 14, 4, 1, "#FFFFFF", m, "light"), clock(50, 95, 6, c, "light")]


def night(w):
    n, d = "#79B489", "#3C5C45"
    x = 100 if w else 50
    bw = 100 if w else 70
    return [lamps(x, 10, 7), num("SPEED", x, 42, 42 if w else 36, n, "thin"), text(KMH, x, 63, 5, d, "light"), bar("RPM", x - bw / 2, 71.4, bw, 1.2, [[0, n], [0.775, "#FF4D4D"]], off=d, round=1),
            num("COOLANT", x - 26, 83, 6, d, "light", u=" °C"), num("FUEL", x, 83, 6, d, "light", u=" %"), clock(x + 26, 83, 6, d, "light")]


def eighties(w):
    r, lime, o, y, t = "#FF2B1C", "#B4EC6A", "#FF8A1A", "#F2E27A", "#3FD8B8"
    leds = [[0, "#7CFF6B"], [0.5, "#FFA726"], [0.75, "#FF3B30"]]
    panel = lambda x, yy, ww, h: rect(x, yy, ww, h, "#0E1013", line="#34393F", lw=0.4)
    key = lambda s, x, yy, ww, h, c, on=0: [rect(x, yy, ww, h, c if on else c + "40", rr=0.6), text(s, x + ww / 2, yy + h / 2, h * 0.42, "#140C04" if on else c, "monob")]
    if w:
        rows = [("ALT", lime, 1, "AUX", lime, 1), ("OIL", y, 0, "SAT", y, 0), ("EGT", r, 0, "SCAN", r, 1), ("FUEL", r, 0, "RADAR", r, 0), ("P1", o, 0, "BOOST", o, 0)]
        return [clock(4, 7, 6, r, "monob", al="l"), el("scan", x=60, y=3, w=80, h=8, c=r), lamps(180, 7, 6.5), panel(3, 14, 64, 70), arc("SPEED", 35, 48, 28, 160, 220, 5, leds, n=32), num("SPEED", 32, 46, 16, r, "seg", d=3), text(KMH, 35, 60, 4, t, "monob", up=1),
                *key("AM", 10, 69, 15, 9, o), *key("FM", 27.5, 69, 15, 9, lime, 1), *key("CB", 45, 69, 15, 9, o), panel(70, 14, 60, 70),
                *[e for i, (a, ca, oa, b, cb, ob) in enumerate(rows) for e in (*key(a, 72, 16 + i * 10.5, 14, 9, ca, oa), *key(b, 114, 16 + i * 10.5, 14, 9, cb, ob))], el("voice", x=88, y=16, w=24, h=51, c=r),
                *key("AUTO", 72, 70, 17.5, 11, lime), *key("NORMAL", 91.2, 70, 17.5, 11, y, 1), *key("PURSUIT", 110.5, 70, 17.5, 11, r), panel(133, 14, 64, 70), arc("RPM", 165, 44, 25, 180, 180, 5, solid(lime), n=26), num("RPM", 165, 40, 9, lime, "monob"),
                *[e for i, (s, g, c) in enumerate((("TEMP", "COOLANT", [[0, "#7CFF6B"], [0.72, "#FFA726"], [0.8, "#FF3B30"]]), ("FUEL", "FUEL", solid("#7CFF6B")), ("LOAD", "LOAD", [[0, "#7CFF6B"], [0.7, "#FFA726"], [0.86, "#FF3B30"]])))
                  for e in (text(s, 137, 53 + i * 10, 3.6, t, "monob", al="l"), bar(g, 137, 55.5 + i * 10, 56, 4, c, n=20))], panel(3, 86, 194, 12), extras(3, 86, 194, 12, 6, 1, r, t, "monob")]
    return [clock(3, 6, 5, r, "monob", al="l"), el("scan", x=28, y=2.5, w=44, h=7, c=r), lamps(88, 6, 6), panel(2, 12, 96, 40), arc("SPEED", 30, 38, 22, 160, 220, 4, leds, n=32), num("SPEED", 27.5, 38, 13, r, "seg", d=3), text(KMH, 30, 48.5, 3.6, t, "monob", up=1),
            arc("RPM", 76, 38, 18, 180, 180, 4, solid(lime), n=26), num("RPM", 76, 35, 7, lime, "monob"), text(RPM_U, 76, 44, 3.6, t, "monob"), panel(2, 54, 96, 44), el("voice", x=36, y=56, w=28, h=30, c=r),
            *[e for i, (a, ca, oa, b, cb, ob) in enumerate((("ALT", lime, 1, "AUX", lime, 1), ("OIL", y, 0, "SCAN", r, 1), ("EGT", r, 0, "BOOST", o, 0))) for e in (*key(a, 4, 56 + i * 10.3, 29, 9, ca, oa), *key(b, 67, 56 + i * 10.3, 29, 9, cb, ob))],
            *key("AUTO", 4, 88, 29, 8, lime), *key("NORMAL", 35.5, 88, 29, 8, y, 1), *key("PURSUIT", 67, 88, 29, 8, r)]


# id: (disegno, fondo [sopra, sotto], nomi e descrizioni en it fr de es)
SKINS = {
    "stuttgart": (stuttgart, ["#202327", "#08090A"], "Stuttgart|Stoccarda|Stuttgart|Stuttgart|Stuttgart", "Inspired by the Porsche 911: five dials, rev counter in the middle|Ispirato alla Porsche 911: cinque strumenti, il contagiri al centro|Inspiré de la Porsche 911 : cinq cadrans, compte-tours au centre|Inspiriert vom Porsche 911: fünf Instrumente, Drehzahlmesser in der Mitte|Inspirado en el Porsche 911: cinco relojes, cuentavueltas en el centro"),
    "maranello": (maranello, ["#191A1C", "#0A0A0B"], "Maranello|Maranello|Maranello|Maranello|Maranello", "Inspired by Ferrari: yellow rev counter in the middle|Ispirato alle Ferrari: contagiri giallo al centro|Inspiré des Ferrari : compte-tours jaune au centre|Inspiriert von Ferrari: gelber Drehzahlmesser in der Mitte|Inspirado en los Ferrari: cuentavueltas amarillo en el centro"),
    "torino": (torino, ["#8CC3BD", "#5E9D98"], "Turin|Torino|Turin|Turin|Turín", "Inspired by the Fiat 500: a single round dial on a pastel dashboard|Ispirato alla Fiat 500: un solo strumento tondo sulla plancia pastello|Inspiré de la Fiat 500 : un seul cadran rond sur planche pastel|Inspiriert vom Fiat 500: ein einziges rundes Instrument auf Pastell|Inspirado en el Fiat 500: un solo reloj redondo sobre salpicadero pastel"),
    "oxford": (oxford, ["#17563F", "#0A2C20"], "Oxford|Oxford|Oxford|Oxford|Oxford", "Inspired by the Mini: big central speedometer and bonnet stripes|Ispirato alla Mini: tachimetro grande in mezzo e strisce da cofano|Inspiré de la Mini : grand compteur central et bandes de capot|Inspiriert vom Mini: großer Tacho in der Mitte und Haubenstreifen|Inspirado en el Mini: gran velocímetro central y franjas del capó"),
    "monaco": (monaco, ["#1A1A1C", "#101011"], "Munich|Monaco|Munich|München|Múnich", "Inspired by the BMW 3 Series of the 1980s: amber light and on-board computer|Ispirato alla BMW Serie 3 anni '80: luce ambra e computer di bordo|Inspiré de la BMW Série 3 des années 80 : lumière ambre et ordinateur de bord|Inspiriert vom BMW 3er der 80er: bernsteinfarbenes Licht und Bordcomputer|Inspirado en el BMW Serie 3 de los 80: luz ámbar y ordenador de a bordo"),
    "dearborn": (dearborn, ["#B4BABF", "#6C7378"], "Dearborn|Dearborn|Dearborn|Dearborn|Dearborn", "Inspired by the Ford Mustang: two deep chrome dials in aluminium|Ispirato alla Ford Mustang: due pozzetti cromati nell'alluminio|Inspiré de la Ford Mustang : deux cadrans chromés dans l'aluminium|Inspiriert vom Ford Mustang: zwei tiefe Chrominstrumente in Aluminium|Inspirado en el Ford Mustang: dos relojes cromados en aluminio"),
    "kentucky": (kentucky, ["#030404", "#030404"], "Kentucky|Kentucky|Kentucky|Kentucky|Kentucky", "Inspired by the 1984 Corvette: liquid crystals and rising graphs|Ispirato alla Corvette del 1984: cristalli liquidi e grafici che salgono|Inspiré de la Corvette de 1984 : cristaux liquides et graphiques|Inspiriert von der Corvette von 1984: Flüssigkristalle und steigende Balken|Inspirado en el Corvette de 1984: cristal líquido y gráficos que suben"),
    "suzuka": (suzuka, ["#120A05", "#050302"], "Suzuka|Suzuka|Suzuka|Suzuka|Suzuka", "Inspired by the Honda S2000: a wide arc of revs over orange digits|Ispirato alla Honda S2000: arco largo dei giri sulle cifre arancio|Inspiré de la Honda S2000 : grand arc des tours sur chiffres orange|Inspiriert vom Honda S2000: breiter Drehzahlbogen über orangen Ziffern|Inspirado en el Honda S2000: arco ancho de vueltas sobre cifras naranjas"),
    "parigi": (parigi, ["#E4E9EA", "#B3BEC2"], "Paris|Parigi|Paris|Paris|París", "Inspired by the Citroën DS: the speed slides behind a window|Ispirato alla Citroën DS: la velocità scorre dietro una finestra|Inspiré de la Citroën DS : la vitesse défile derrière une fenêtre|Inspiriert von der Citroën DS: Die Geschwindigkeit läuft hinter einem Fenster|Inspirado en el Citroën DS: la velocidad pasa tras una ventana"),
    "chivasso": (chivasso, ["#1C1C1C", "#0B0B0B"], "Chivasso|Chivasso|Chivasso|Chivasso|Chivasso", "Inspired by the Lancia Delta Integrale: many dials with yellow figures|Ispirato alla Lancia Delta integrale: tanti strumenti dai numeri gialli|Inspiré de la Lancia Delta Integrale : de nombreux cadrans à chiffres jaunes|Inspiriert vom Lancia Delta Integrale: viele Instrumente mit gelben Zahlen|Inspirado en el Lancia Delta Integrale: muchos relojes con cifras amarillas"),
    "neon": (neon, ["#12022B", "#2B0540"], "Neon|Neon|Néon|Neon|Neón", "Pink and light blue tubes over an endless grid|Tubi rosa e azzurri sopra una griglia senza fine|Tubes roses et bleus sur une grille sans fin|Rosa und hellblaue Röhren über einem endlosen Gitter|Tubos rosas y azules sobre una cuadrícula sin fin"),
    "aviator": (aviator, ["#4C544A", "#363D35"], "Aviator|Aviatore|Aviateur|Flieger|Aviador", "Six aircraft instruments screwed to the panel|Sei strumenti d'aereo avvitati al pannello|Six instruments d'avion vissés au panneau|Sechs Flugzeuginstrumente, ans Paneel geschraubt|Seis instrumentos de avión atornillados al panel"),
    "nixie": (nixie, ["#24160C", "#0E0804"], "Nixie tubes|Valvole|Tubes Nixie|Nixie-Röhren|Tubos Nixie", "Glowing digits in glass tubes on brass|Cifre luminose nel vetro, su ottone|Chiffres lumineux dans le verre, sur laiton|Leuchtende Ziffern im Glas, auf Messing|Cifras luminosas en vidrio, sobre latón"),
    "terminal": (terminal, ["#031208", "#010803"], "Terminal|Terminale|Terminal|Terminal|Terminal", "Green text like an old computer|Testo verde come un vecchio computer|Texte vert comme un vieil ordinateur|Grüner Text wie auf einem alten Computer|Texto verde como un ordenador antiguo"),
    "blueprint": (blueprint, ["#1450A8", "#0B3579"], "Blueprint|Progetto|Plan|Blaupause|Plano", "White lines on blue paper, with dimensions|Linee bianche sulla carta blu, con le quote|Lignes blanches sur papier bleu, avec les cotes|Weiße Linien auf blauem Papier, mit Maßen|Líneas blancas sobre papel azul, con cotas"),
    "rally": (rally, ["#2A2D2F", "#151718"], "Rally|Rally|Rallye|Rallye|Rally", "White rev counter, shift lights and fluorescent yellow|Contagiri bianco, luci di cambiata e giallo fluo|Compte-tours blanc, témoins de passage et jaune fluo|Weißer Drehzahlmesser, Schaltlichter und Neongelb|Cuentavueltas blanco, luces de cambio y amarillo flúor"),
    "endurance": (endurance, ["#000000", "#000000"], "Endurance|Endurance|Endurance|Langstrecke|Resistencia", "The display of a racing car: rev bar and coloured boxes|Il display da corsa: barra dei giri e riquadri colorati|L'écran de course : barre de tours et cases colorées|Das Display eines Rennwagens: Drehzahlbalken und farbige Felder|La pantalla de competición: barra de vueltas y casillas de colores"),
    "walnut": (walnut, ["#7A4320", "#4A2410"], "Walnut|Radica|Ronce de noyer|Wurzelholz|Raíz de nogal", "Wood, midnight blue enamel and gold|Legno, smalto blu notte e oro|Bois, émail bleu nuit et or|Holz, nachtblaues Email und Gold|Madera, esmalte azul noche y oro"),
    "paper": (paper, ["#F7F5EE", "#EFECE2"], "Paper|Carta|Papier|Papier|Papel", "Black ink on white, readable in full sun|Inchiostro nero sul bianco, si legge in pieno sole|Encre noire sur blanc, lisible en plein soleil|Schwarze Tinte auf Weiß, lesbar in der prallen Sonne|Tinta negra sobre blanco, se lee a pleno sol"),
    "aurora": (aurora, ["#0C1033", "#1B0B33"], "Aurora|Aurora|Aurore|Aurora|Aurora", "A shaded ring and little else, like an electric car of tomorrow|Un anello sfumato e poco altro, come un'elettrica di domani|Un anneau dégradé et peu d'autre, comme une électrique de demain|Ein Ring mit Farbverlauf und wenig mehr, wie ein Elektroauto von morgen|Un anillo degradado y poco más, como un eléctrico del mañana"),
}
BASE = {"classic": (classic, ["#0B0D10", "#000000"]), "sport": (sport, ["#1C1C1F", "#050505"]), "digital": (digital, ["#071226", "#02060E"]),
        "retro": (retro, ["#2A1C12", "#140C07"]), "eighties": (eighties, ["#050607", "#050607"]), "night": (night, ["#000000", "#000000"])}
LANGS = ("en", "it", "fr", "de", "es")


def pack(skins):
    return json.dumps({i: {"bg": s[1], "wide": s[0](True), "square": s[0](False)} for i, s in skins.items()}, ensure_ascii=False, separators=(",", ":")) + "\n"


def strings(lang):
    n = LANGS.index(lang)
    out = ["<!-- Scritto da tools/stili.py -->", "<resources>"]
    for i, (_, _, names, hints) in SKINS.items():
        for key, s in ((f"obd_dash_{i}", names), (f"obd_dash_{i}_hint", hints)):
            assert s.count("|") == 4, (i, s)
            out.append(f'    <string name="{key}">{escape(s.split("|")[n]).replace(chr(39), chr(92) + chr(39))}</string>')
    return '<?xml version="1.0" encoding="utf-8"?>\n' + "\n".join(out) + "\n</resources>\n"


def files(main, java):
    out = {java / "cruscotti.json": pack(SKINS)}
    return out | {main / f"res/{'values' if l == 'en' else 'values-' + l}/strings_cruscotti.xml": strings(l) for l in LANGS}


if __name__ == "__main__":
    all_ = files(MAIN, MAIN / "resources/dev/opencarscan/obd") | {WEB / "cruscotti.json": pack(BASE | SKINS)}
    if "--in" in sys.argv:
        i = sys.argv.index("--in")
        all_ |= files(Path(sys.argv[i + 1]), Path(sys.argv[i + 2]))
    if "--controlla" in sys.argv:
        old = [str(f) for f, s in all_.items() if not f.exists() or f.read_text(encoding="utf-8") != s]
        sys.exit(f"da aggiornare con python tools/stili.py: {', '.join(old)}" if old else 0)
    for f, s in all_.items():
        f.write_text(s, encoding="utf-8", newline="\n")
