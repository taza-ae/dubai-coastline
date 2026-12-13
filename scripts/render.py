#!/usr/bin/env python3
"""Pictures for the README, drawn from the yearly rasters that build.py leaves in ./cache.

  python scripts/render.py rings      # img/tree-rings.png: every year's shoreline, earliest to newest
  python scripts/render.py palm       # img/palm-jumeirah.gif: Palm Jumeirah, year by year
  python scripts/render.py coast      # img/coast.gif: the whole coast, year by year
  python scripts/render.py checks Y.. # checks/<year>.jpg: shoreline over the true-colour composite
"""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(__file__))
import build  # noqa: E402

ROOT = build.ROOT
IMG = os.path.join(ROOT, "img")
# Taza palette
INK = (12, 33, 60)           # deep sea ink
SEA_TOP, SEA_BOT = (16, 42, 82), (9, 74, 104)
SAND = (243, 231, 200)
MINT = (127, 214, 194)
RAMP = [(0.0, (52, 98, 168)), (0.35, (64, 160, 196)), (0.7, (127, 214, 194)), (1.0, (248, 236, 196))]
FONT = "/System/Library/Fonts/HelveticaNeue.ttc"


def font(size, bold=True):
    try:
        return ImageFont.truetype(FONT, size, index=1 if bold else 0)
    except Exception:
        return ImageFont.load_default()


def ramp(t):
    for (a, ca), (b, cb) in zip(RAMP, RAMP[1:]):
        if t <= b:
            u = (t - a) / (b - a)
            return tuple(round(x + (y - x) * u) for x, y in zip(ca, cb))
    return RAMP[-1][1]


def published_years():
    return sorted(int(f[:-8]) for f in os.listdir(os.path.join(ROOT, "coastline")) if f.endswith(".geojson"))


def year_source(y):
    return "sentinel2" if y >= build.S2_FIRST_YEAR else "landsat"


def load_field(y, src=None):
    """Sea-only water frequency (lakes set to land) on the year's own grid."""
    src = src or year_source(y)
    z = np.load(os.path.join(build.CACHE, "years", f"{y}-{src}.npz"))
    shape = tuple(z["shape"])
    sea = np.unpackbits(z["sea"])[: shape[0] * shape[1]].reshape(shape).astype(bool)
    f = np.nan_to_num(z["freq"].astype("f4"))
    f = np.where(sea, np.maximum(f, 0.5001), np.minimum(f, 0.4999))
    return f, (30 if src == "landsat" else 10)


def lonlat_box_to_px(box, res, scale=1.0):
    from pyproj import Transformer
    T, w, h = build.grid(res)
    t = Transformer.from_crs(4326, build.EPSG, always_xy=True)
    x0, y0 = t.transform(box[0], box[3]); x1, y1 = t.transform(box[2], box[1])
    c0, r0 = ~T * (x0, y0); c1, r1 = ~T * (x1, y1)
    return int(c0), int(r0), int(c1), int(r1)


def sea_panel(W, H):
    a = np.linspace(0, 1, H)[:, None, None]
    top = np.array(SEA_TOP)[None, None]; bot = np.array(SEA_BOT)[None, None]
    return Image.fromarray(np.broadcast_to(top + (bot - top) * a, (H, W, 3)).astype("u1"))


def land_mask(y, box, out_w, out_h):
    """Smooth land mask (0..1) of a lon/lat box at the output size, upsampled from the frequency field."""
    from scipy import ndimage as ndi
    src = year_source(y)
    z = np.load(os.path.join(build.CACHE, "years", f"{y}-{src}.npz"))
    shape = tuple(z["shape"])
    sea = np.unpackbits(z["sea"])[: shape[0] * shape[1]].reshape(shape).astype(bool)
    res = 30 if src == "landsat" else 10
    c0, r0, c1, r1 = lonlat_box_to_px(box, res)
    land = ndi.gaussian_filter((~sea[r0:r1, c0:c1]).astype("f4"), 0.8)
    big = np.asarray(Image.fromarray(land).resize((out_w, out_h), Image.BICUBIC))
    return np.clip((big - 0.5) * 5 + 0.5, 0, 1)  # smooth edge from the clean sea mask


# ------------------------------------------------------------------ tree rings
def lines_px(y, box, W, H):
    from pyproj import Transformer
    t = Transformer.from_crs(4326, build.EPSG, always_xy=True)
    x0, y0 = t.transform(box[0], box[3]); x1, y1 = t.transform(box[2], box[1])
    out = []
    for ln in json.load(open(os.path.join(ROOT, "coastline", f"{y}.geojson")))["features"][0]["geometry"]["coordinates"]:
        xs, ys = t.transform(*np.array(ln).T)
        out.append(list(zip((xs - x0) / (x1 - x0) * W, (y0 - ys) / (y0 - y1) * H)))
    return out


RINGS_BOX = (54.955, 24.955, 55.375, 25.335)


def draw_rings(W, H, box=RINGS_BOX, width=2.2, ss=2, land=True, transparent=False):
    Ws, Hs = W * ss, H * ss
    im = Image.new("RGBA", (Ws, Hs), (0, 0, 0, 0)) if transparent else sea_panel(Ws, Hs).convert("RGBA")
    land = land and not transparent
    ys = published_years()
    if land:  # newest land, faint, so the rings sit on a quiet ground
        m = land_mask(ys[-1], box, Ws, Hs)
        lay = np.zeros((Hs, Ws, 4), "u1"); lay[..., :3] = INK; lay[..., 3] = (m * 255).astype("u1")
        im = Image.alpha_composite(im, Image.fromarray(lay))
    glow = Image.new("RGBA", (Ws, Hs), (0, 0, 0, 0)); gd = ImageDraw.Draw(glow)
    lines = Image.new("RGBA", (Ws, Hs), (0, 0, 0, 0)); ld = ImageDraw.Draw(lines)
    # newest first, oldest last: where the coast never moved the old colour shows, and every island takes the colour
    # of the years in which it was built
    for i, y in reversed(list(enumerate(ys))):
        c = ramp(i / (len(ys) - 1))
        for ln in lines_px(y, box, Ws, Hs):
            gd.line(ln, fill=c + (90,), width=round(width * ss * 3), joint="curve")
            ld.line(ln, fill=c + (255,), width=round(width * ss), joint="curve")
    im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(4 * ss)))
    im = Image.alpha_composite(im, lines)
    return im.resize((W, H), Image.LANCZOS)


def cmd_rings():
    os.makedirs(IMG, exist_ok=True)
    W = H = 2000
    im = draw_rings(W, H)
    d = ImageDraw.Draw(im)
    ys = published_years()
    # title and legend in the open sea, top left
    d.text((90, 90), "Dubai's shoreline, every year", font=font(64), fill=(255, 255, 255))
    d.text((92, 172), "each line is one year's coast, from Landsat and Sentinel-2", font=font(32, False), fill=(207, 232, 238))
    bx, by, bw, bh = 92, 250, 640, 18
    for k in range(bw):
        d.line([(bx + k, by), (bx + k, by + bh)], fill=ramp(k / (bw - 1)))
    d.text((bx, by + 30), str(ys[0]), font=font(30), fill=ramp(0))
    tw = d.textlength(str(ys[-1]), font=font(30))
    d.text((bx + bw - tw, by + 30), str(ys[-1]), font=font(30), fill=ramp(1))
    d.text((W - 90 - d.textlength("taza.ae", font=font(40)), H - 120), "taza.ae", font=font(40), fill=MINT)
    d.text((W - 90 - d.textlength("github.com/taza-ae/dubai-coastline", font=font(24, False)), H - 66),
           "github.com/taza-ae/dubai-coastline", font=font(24, False), fill=(207, 232, 238))
    im.convert("RGB").save(os.path.join(IMG, "tree-rings.png"), optimize=True)
    # detail crops
    for name, box in DETAILS.items():
        sub = draw_rings(1200, 1200, box=box, width=2.4)
        dd = ImageDraw.Draw(sub)
        dd.text((50, 44), LABELS[name], font=font(46), fill=(255, 255, 255))
        dd.text((1200 - 50 - dd.textlength("taza.ae", font=font(30)), 1200 - 76), "taza.ae", font=font(30), fill=MINT)
        sub.convert("RGB").save(os.path.join(IMG, f"rings-{name}.png"), optimize=True)
    print("rings done")


DETAILS = {
    "palms-and-marina": (55.040, 25.040, 55.200, 25.170),
    "the-world-and-dubai-islands": (55.150, 25.180, 55.360, 25.340),
}
LABELS = {"palms-and-marina": "Palm Jumeirah, Bluewaters, Dubai Harbour",
          "the-world-and-dubai-islands": "The World, the Creek, Dubai Islands"}


# ------------------------------------------------------------------ year-by-year GIFs
def frames(box, W, H, years, title, label_pos, out, hold=4, scale_note=None):
    prev = None
    imgs = []
    panel = np.asarray(sea_panel(W, H)).astype("f4")
    for y in years:
        m = land_mask(y, box, W, H)
        rgb = panel * (1 - m[..., None]) + np.array(SAND)[None, None] * m[..., None]
        if prev is not None:
            new = np.clip(m - prev, 0, 1)
            rgb = rgb * (1 - new[..., None]) + np.array(MINT)[None, None] * new[..., None]
        prev = np.maximum(m, prev) if prev is not None else m
        im = Image.fromarray(rgb.astype("u1"))
        d = ImageDraw.Draw(im)
        x, yy = label_pos
        d.text((x, yy), title, font=font(round(W / 26)), fill=(255, 255, 255))
        d.text((x, yy + round(W / 20)), str(y), font=font(round(W / 9)), fill=MINT)
        d.text((W - 24 - d.textlength("taza.ae", font=font(round(W / 30))), H - round(W / 30) - 26), "taza.ae",
               font=font(round(W / 30)), fill=MINT)
        imgs.append(im)
    durs = [450] * len(imgs); durs[-1] = 450 * hold; durs[0] = 900
    pal = imgs[-1].quantize(colors=96, method=Image.MEDIANCUT)
    q = [i.quantize(palette=pal, dither=Image.NONE) for i in imgs]
    q[0].save(out, save_all=True, append_images=q[1:], duration=durs, loop=0, optimize=True)
    print(out, os.path.getsize(out) // 1024, "KB")


def cmd_palm():
    ys = [y for y in published_years() if y >= 1999]
    frames((55.060, 25.078, 55.175, 25.1525), 720, 512, ys, "Palm Jumeirah", (28, 22), os.path.join(IMG, "palm-jumeirah.gif"))


def cmd_coast():
    frames(RINGS_BOX, 760, 690, published_years(), "Dubai's coast", (30, 26), os.path.join(IMG, "coast.gif"))


# ------------------------------------------------------------------ checks against true colour
def cmd_checks(years):
    os.makedirs(os.path.join(ROOT, "checks"), exist_ok=True)
    for y in years:
        src = year_source(y)
        rgb = np.load(os.path.join(build.CACHE, "years", f"{y}-{src}.rgb.npy")).astype("f4")
        res = 30 if src == "landsat" else 10
        for name, box in CHECK_BOXES.items():
            c0, r0, c1, r1 = lonlat_box_to_px(box, res)
            a = np.clip(np.nan_to_num(rgb[:, r0:r1, c0:c1]) / 0.3, 0, 1) ** (1 / 1.6)
            im = Image.fromarray((np.moveaxis(a, 0, -1) * 255).astype("u1"))
            W = 900; H = round(im.height * W / im.width)
            im = im.resize((W, H), Image.BICUBIC).convert("RGBA")
            lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
            for ln in lines_px(y, box, W, H):
                d.line(ln, fill=(255, 60, 110, 255), width=2)
            im = Image.alpha_composite(im, lay).convert("RGB")
            ImageDraw.Draw(im).text((16, 12), f"{y}  {'Sentinel-2' if src == 'sentinel2' else 'Landsat'} true colour + extracted shoreline",
                                    font=font(22), fill=(255, 255, 255))
            im.save(os.path.join(ROOT, "checks", f"{y}-{name}.jpg"), quality=86)
    print("checks done")


CHECK_BOXES = {"palm-jumeirah": (55.090, 25.080, 55.180, 25.150),
               "creek-and-port-rashid": (55.250, 25.200, 55.360, 25.290),
               "jebel-ali": (54.960, 24.960, 55.080, 25.060)}

if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "rings": cmd_rings()
    elif cmd == "palm": cmd_palm()
    elif cmd == "coast": cmd_coast()
    elif cmd == "checks": cmd_checks([int(a) for a in sys.argv[2:]])
