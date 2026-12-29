"""Disegna il logo una volta sola e ne ricava tutto: SVG, PNG, .ico per Windows, icona adattiva per Android.

Uso: python branding/genera.py   (servono cairosvg, Pillow e fonttools, e il carattere Segoe UI di Windows)
Le coordinate sono quelle dell'icona adattiva di Android: 108x108, col soggetto dentro il cerchio di raggio 33 al centro.
"""
import io
import math
import os
from pathlib import Path

import cairosvg
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from PIL import Image

HERE = Path(__file__).parent
ROOT = HERE.parent
RES = ROOT / "android/app/src/main/res"
WEB = ROOT / "windows/web"

STOPS = [(0, "#FFB547"), (0.5, "#E2553B"), (1, "#4A163F")]
WHITE, NIGHT, AMBER, RED = "#FFFFFF", "#2B0F2A", "#FFD08A", "#FF4B3A"


def box(x, y, w, h, r):
    return (f"M{x + r},{y}h{w - 2 * r}a{r},{r} 0 0 1 {r},{r}v{h - 2 * r}a{r},{r} 0 0 1 {-r},{r}h{2 * r - w}"
            f"a{r},{r} 0 0 1 {-r},{-r}v{2 * r - h}a{r},{r} 0 0 1 {r},{-r}z")


def disc(x, y, r):
    return f"M{x - r},{y}a{r},{r} 0 1 0 {2 * r},0a{r},{r} 0 1 0 {-2 * r},0z"


def arc(r, start, end, cx=54, cy=52):
    """Arco di cerchio, in gradi: 180 = sinistra, 270 = in alto, 360 = destra."""
    p = [(cx + r * math.cos(math.radians(g)), cy + r * math.sin(math.radians(g))) for g in (start, end)]
    return f"M{p[0][0]:.2f},{p[0][1]:.2f}A{r},{r} 0 {int(end - start > 180)} 1 {p[1][0]:.2f},{p[1][1]:.2f}"


def ray(r0, r1, g, cx=54, cy=52):
    c, s = math.cos(math.radians(g)), math.sin(math.radians(g))
    return f"M{cx + r0 * c:.2f},{cy + r0 * s:.2f}L{cx + r1 * c:.2f},{cy + r1 * s:.2f}"


# La presa OBD-II: un trapezio con gli angoli tondi, largo in alto.
PLUG = "M33,58H75a3,3 0 0 1 2.9,3.8L74.6,74.6a4,4 0 0 1 -3.9,3H37.3a4,4 0 0 1 -3.9,-3L30.1,61.8a3,3 0 0 1 2.9,-3.8z"
NEEDLE = 312


def shapes(small=False):
    """(tracciato, riempimento, tratto, spessore). small: sotto i 32 pixel restano solo le forme grandi."""
    if small:
        return [(arc(22, 180, 322), None, WHITE, 6), (arc(22, 338, 360), None, RED, 6),
                (ray(0, 15, NEEDLE), None, AMBER, 5), (PLUG, WHITE, None, 0),
                ("M40,67.5H68", None, NIGHT, 5)]
    pins = "".join(box(38.2 + i * 4.1, y, 2.6, 4.4, 0.6) for y in (62.2, 69.2) for i in range(8) if y < 65 or 0 < i < 7)
    return [
        (arc(23, 180, 318), None, WHITE, 4.2),
        (arc(23, 328, 360), None, RED, 4.2),
        ("".join(ray(15.5, 18, g) for g in (198, 222, 246, 270, 294)), None, AMBER, 1.6),
        (ray(0, 17, NEEDLE), None, AMBER, 2.8),
        (disc(54, 52, 3.6), WHITE, None, 0),
        (PLUG, WHITE, None, 0),
        (pins, NIGHT, None, 0),
    ]


def paths(items):
    out = []
    for d, fill, stroke, width in items:
        paint = f'fill="{fill}"' if fill else f'fill="none" stroke="{stroke}" stroke-width="{width}" stroke-linecap="round"'
        out.append(f'<path d="{d}" {paint}/>')
    return "\n    ".join(out)


GRADIENT = ('<linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
            + "".join(f'<stop offset="{o}" stop-color="{c}"/>' for o, c in STOPS) + "</linearGradient>")


def tile(small=False, x=0, y=0, side=108, zoom=1.35):
    """La tessera: il soggetto e' ingrandito, che qui non c'e' una maschera a tagliarlo."""
    k = side / 108
    return (f'<g transform="translate({x} {y}) scale({k})"><rect width="108" height="108" rx="25" fill="url(#g)"/>\n  '
            f'<g transform="translate(54 54) scale({zoom}) translate(-54 {-53.5 if small else -52.5})">\n    {paths(shapes(small))}\n  </g></g>')


def svg(w, h, body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">\n<defs>{GRADIENT}</defs>\n{body}\n</svg>\n'


def name(x, y, size, first, second):
    """Il nome in tracciati, non in testo: cosi' e' uguale anche dove il carattere non c'e'."""
    font = TTFont(os.path.join(os.environ["WINDIR"], "Fonts", "segoeuib.ttf"))
    glyphs, letters, k = font.getGlyphSet(), font.getBestCmap(), size / font["head"].unitsPerEm
    out = []
    for word, color in (("Open", first), ("CarScan", second)):
        d = SVGPathPen(glyphs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
        for c in word:
            glyphs[letters[ord(c)]].draw(TransformPen(d, (k, 0, 0, -k, x, y)))
            x += glyphs[letters[ord(c)]].width * k
        out.append(f'<path fill="{color}" d="{d.getCommands()}"/>')
    return "\n".join(out)


def png(source, side, path=None):
    data = cairosvg.svg2png(bytestring=source.encode(), output_width=side)
    if path:
        path.write_bytes(data)
    return Image.open(io.BytesIO(data)).convert("RGBA")


def vector(items, tint=None):
    """Un disegno vettoriale di Android. tint: tutto di un colore, per le icone a tema (Android 13)."""
    rows = []
    for d, fill, stroke, width in items:
        paint = f'android:fillColor="{tint or fill}"' if fill else \
            f'android:strokeColor="{tint or stroke}"\n        android:strokeWidth="{width}"\n        android:strokeLineCap="round"'
        rows.append(f'    <path\n        {paint}\n        android:pathData="{d}" />')
    return ('<?xml version="1.0" encoding="utf-8"?>\n<!-- Generato da branding/genera.py. -->\n'
            '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n    android:width="108dp"\n    android:height="108dp"\n'
            '    android:viewportWidth="108"\n    android:viewportHeight="108">\n' + "\n".join(rows) + "\n</vector>\n")


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def main():
    icon, little = svg(108, 108, tile()), svg(108, 108, tile(True, zoom=1.5))
    write(HERE / "icona.svg", icon)
    write(HERE / "logo.svg", svg(426, 112, tile(x=2, y=2) + name(130, 72, 46, "#6B7A90", "#E8632F")))
    write(HERE / "logo-scuro.svg", svg(426, 112, tile(x=2, y=2) + name(130, 72, 46, "#FFFFFF", "#FFB547")))
    write(HERE / "logo-verticale.svg", svg(360, 260, tile(x=100, y=8, side=160) + name(36, 228, 46, "#6B7A90", "#E8632F")))
    for f in ("logo", "logo-scuro", "logo-verticale"):
        png((HERE / f"{f}.svg").read_text(encoding="utf-8"), 1120, HERE / f"{f}.png")
    for side in (192, 512, 1024):
        png(icon, side, HERE / f"icona-{side}.png")

    # Windows: sotto i 32 pixel il disegno semplice, se no diventa una macchia.
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    images = [png(little if s < 32 else icon, s) for s in sizes]
    images[-1].save(ROOT / "windows/opencarscan.ico", sizes=[(s, s) for s in sizes], append_images=images[:-1])
    write(WEB / "icona.svg", icon)

    write(RES / "drawable/ic_launcher_foreground.xml", vector(shapes()))
    # A tema: solo i contorni, che un colore solo non distingue i contatti dalla presa.
    mono = [shapes()[i] for i in (0, 1, 2, 3, 4)] + [(PLUG, None, WHITE, 2.2), shapes()[6]]
    write(RES / "drawable/ic_launcher_mono.xml", vector(mono, "#FFFFFFFF"))
    write(RES / "drawable/ic_launcher_background.xml",
          '<?xml version="1.0" encoding="utf-8"?>\n<!-- Generato da branding/genera.py. -->\n<shape xmlns:android="http://schemas.android.com/apk/res/android">\n'
          f'    <gradient\n        android:angle="315"\n        android:startColor="{STOPS[0][1]}"\n        android:centerColor="{STOPS[1][1]}"\n        android:endColor="{STOPS[2][1]}" />\n</shape>\n')
    write(RES / "mipmap-anydpi-v26/ic_launcher.xml",
          '<?xml version="1.0" encoding="utf-8"?>\n<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
          '    <background android:drawable="@drawable/ic_launcher_background" />\n    <foreground android:drawable="@drawable/ic_launcher_foreground" />\n'
          '    <monochrome android:drawable="@drawable/ic_launcher_mono" />\n</adaptive-icon>\n')


if __name__ == "__main__":
    main()
