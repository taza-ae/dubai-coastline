#!/usr/bin/env python3
"""Chart of land made from the sea, for Wikimedia Commons and reuse. Plain Python 3, no packages.

  python figures/build_chart.py

Reads land_added.csv (Landsat rows) and writes figures/Dubai_land_reclamation_1984-2026.svg.
The three maps in this folder are drawn from the yearly sea masks that scripts/build.py leaves in its cache;
their script is not included here because it needs that cache (about 11 GB).
"""
import csv, os
from xml.sax.saxutils import escape

OUT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.dirname(OUT)



# Fonts that Wikimedia's SVG renderer (librsvg) has; Arial for browsers that lack DejaVu.
FONT = "'DejaVu Sans', 'Liberation Sans', Arial, Helvetica, sans-serif"

SEA = "#c6ecff"
LAND = "#f5f3ea"
LAND_EDGE = "#8a8a7a"
ADDED = "#f47230"      # land made from the sea
LOST = "#4a90c8"       # land dug out to water (marinas, canals)
INK = "#202122"
INK2 = "#54595d"
GRID = "#dcdcdc"

SOURCE = "Data: Taza (taza.ae), 2026"


def t(s):
    return escape(str(s))


def write_if_changed(path, text):
    """iCloud Desktop makes conflict copies on needless rewrites: only write when the bytes differ."""
    data = text.encode("utf-8")
    if os.path.exists(path):
        with open(path, "rb") as f:
            if f.read() == data:
                print("same   ", os.path.basename(path))
                return
    with open(path, "wb") as f:
        f.write(data)
    print("written", os.path.basename(path), f"{len(data)/1024:.0f} KB")


GROSS = "#84b9f3"   # light step of one blue ramp
NET = "#1757ac"     # dark step of the same ramp
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]   # fixed categorical order, validated


def rows(name):
    with open(os.path.join(DATA, name), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def head(W, H, title, desc):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
            f'font-family="{FONT}" fill="{INK}">',
            f'<title>{t(title)}</title>', f'<desc>{t(desc)}</desc>',
            f'<rect width="{W}" height="{H}" fill="#ffffff"/>']


def spread(items, gap):
    """Push end labels apart vertically: items are [y, ...], sorted by y; returns new ys."""
    ys = [i[0] for i in items]
    for _ in range(50):
        moved = False
        for k in range(1, len(ys)):
            if ys[k] - ys[k - 1] < gap:
                d = (gap - (ys[k] - ys[k - 1])) / 2
                ys[k - 1] -= d; ys[k] += d; moved = True
        if not moved:
            break
    return ys



# ---------------------------------------------------------------- land made from the sea, by year

def reclamation():
    data = [r for r in rows("land_added.csv") if r["source"] == "Landsat"]
    lines = [("all", "Whole coast", INK),
             ("palm-jebel-ali", "Palm Jebel Ali", SERIES[0]),
             ("dubai-islands", "Dubai Islands", SERIES[1]),
             ("the-world", "The World", SERIES[2]),
             ("palm-jumeirah", "Palm Jumeirah", SERIES[3]),
             ("jebel-ali-port", "Jebel Ali Port", SERIES[4])]
    W, H = 1000, 600
    L, R, T, B = 70, 175, 92, 70
    x0, x1, y0, y1 = 1984, 2026, -5, 85
    X = lambda y: L + (y - x0) / (x1 - x0) * (W - L - R)
    Y = lambda v: T + (y1 - v) / (y1 - y0) * (H - T - B)
    title = "Land made from the sea in Dubai, 1984–2026"
    out = head(W, H, title, "Area of land added to Dubai's coast since 1984, by year, in square kilometres, measured "
               "on yearly Landsat water masks (30 m pixels). No figure for 1985 (no clear scene). "
               "Data: Taza (taza.ae), dubai-coastline, CC BY 4.0. Landsat imagery courtesy of the U.S. Geological Survey.")
    out.append(f'<text x="{L}" y="34" font-size="22" font-weight="bold">{t(title)}</text>')
    out.append(f'<text x="{L}" y="60" font-size="14" fill="{INK2}">Land added since 1984, km², measured each year '
               f'on Landsat satellite images</text>')
    for v in range(0, 81, 10):
        out.append(f'<line x1="{L}" x2="{W - R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{GRID if v else "#a2a9b1"}" '
                   f'stroke-width="1"/>')
        out.append(f'<text x="{L - 8}" y="{Y(v) + 4:.1f}" font-size="12" text-anchor="end" fill="{INK2}">{v}</text>')
    for y in range(1985, 2026, 5):
        out.append(f'<line x1="{X(y):.1f}" x2="{X(y):.1f}" y1="{Y(0):.1f}" y2="{Y(0) + 5:.1f}" stroke="#a2a9b1"/>')
        out.append(f'<text x="{X(y):.1f}" y="{Y(0) + 20:.1f}" font-size="12" text-anchor="middle" fill="{INK2}">{y}</text>')
    ends = []
    for zone, name, color in lines:
        pts = sorted((int(r["year"]), float(r["land_added_km2"])) for r in data if r["zone"] == zone)
        segs, cur, prev = [], [], None
        for y, v in pts:
            if prev is not None and y != prev + 1:
                segs.append(cur); cur = []
            cur.append((y, v)); prev = y
        segs.append(cur)
        for s in segs:
            d = " ".join(f"{X(y):.1f},{Y(v):.1f}" for y, v in s)
            if len(s) > 1:
                out.append(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="{2.5 if zone == "all" else 2}" '
                           f'stroke-linejoin="round"/>')
        ends.append([Y(pts[-1][1]), name, pts[-1][1], color])
    ends.sort()
    for (y, name, v, color), ny in zip(ends, spread(ends, 17)):
        out.append(f'<circle cx="{X(2026):.1f}" cy="{y:.1f}" r="3.5" fill="{color}"/>')
        out.append(f'<text x="{X(2026) + 10:.1f}" y="{ny + 4:.1f}" font-size="13">'
                   f'<tspan font-weight="bold">{v:.1f}</tspan> {t(name)}</text>')
    out.append(f'<text x="{L}" y="{H - 30}" font-size="11.5" fill="{INK2}">Small rises and falls before 2002 and '
               f'between years are measurement noise (tide, haze, 30 m pixels). 1985: no clear image.</text>')
    out.append(f'<text x="{W - 12}" y="{H - 10}" font-size="10" text-anchor="end" fill="{INK2}">{t(SOURCE)} · '
               f'Landsat imagery courtesy of the U.S. Geological Survey</text>')
    out.append("</svg>")
    write_if_changed(os.path.join(OUT, "Dubai_land_reclamation_1984-2026.svg"), "\n".join(out) + "\n")


if __name__ == "__main__":
    reclamation()
