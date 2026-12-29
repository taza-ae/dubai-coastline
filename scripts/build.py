#!/usr/bin/env python3
"""Build Dubai's yearly shoreline from Landsat (1984-2016) and Sentinel-2 (2017 onward).

Steps, per year:
  1. find clear scenes over the area (Microsoft Planetary Computer STAC: Landsat Collection 2 Level-2,
     Sentinel-2 Level-2A);
  2. per scene: water = MNDWI > 0 or NDWI > 0 (MNDWI = (green - SWIR1) / (green + SWIR1),
     NDWI = (green - NIR) / (green + NIR)); Landsat cloud and shadow masked from the QA band;
  3. per pixel: water frequency = water observations / clear observations in the year;
  4. sea = water frequency >= 0.5, connected to the open Gulf (lakes and pools are not sea);
  5. the shoreline is the 0.5 contour of the frequency, drawn only where sea meets land;
  6. land area per zone = land pixels inside each zone polygon (zones.geojson).

Usage:
  python scripts/build.py scenes            # search and write scenes.csv
  python scripts/build.py run [--years 1984-2026] [--source landsat|sentinel2|auto]
  python scripts/build.py areas             # land_added.csv from the cached rasters
Outputs go to the repository root; downloads and rasters are cached in ./cache (not committed).
"""
import argparse, csv, json, math, os, re, sys, warnings
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, ROUND_HALF_EVEN

import numpy as np

warnings.filterwarnings("ignore")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CACHE = os.environ.get("COAST_CACHE", os.path.join(ROOT, "cache"))
STAC = "https://planetarycomputer.microsoft.com/api/stac/v1"

# Area of interest: Dubai's coast from the Abu Dhabi border to the Sharjah border, lon/lat.
AOI = (54.88, 24.92, 55.42, 25.36)
EPSG = 32640  # WGS 84 / UTM zone 40N
# Points far out in the Gulf, used to find the sea body.
SEA_SEEDS = [(54.95, 25.30), (55.15, 25.33), (55.30, 25.35), (54.90, 25.10)]
# Water bodies open to the sea that wide road bridges cut off at satellite resolution. Water connected to one of these
# points counts as sea, like water connected to the Gulf.
OPEN_WATER = {
    "Dubai Creek, Al Maktoum Bridge to Garhoud": (55.3093, 25.2618),
    "Dubai Creek at Garhoud": (55.3297, 25.2417),
    "Dubai Creek at Festival City": (55.3401, 25.2302),
    "Dubai Creek at Al Jaddaf": (55.3469, 25.2157),
    "Ras Al Khor": (55.3361, 25.1954),
    "Business Bay (Creek extension)": (55.3014, 25.1933),
    "Al Khan lagoon (Sharjah)": (55.3825, 25.3359),
}
S2_FIRST_YEAR = 2017
LANDSAT_MAX_SCENES = 24
S2_PER_TILE = 5


def grid(res):
    from pyproj import Transformer
    t = Transformer.from_crs(4326, EPSG, always_xy=True)
    xs, ys = [], []
    for lon in (AOI[0], AOI[2]):
        for lat in (AOI[1], AOI[3]):
            x, y = t.transform(lon, lat)
            xs.append(x); ys.append(y)
    x0 = math.floor(min(xs) / 30) * 30
    y1 = math.ceil(max(ys) / 30) * 30
    x1 = math.ceil(max(xs) / 30) * 30
    y0 = math.floor(min(ys) / 30) * 30
    w, h = int((x1 - x0) / res), int((y1 - y0) / res)
    from rasterio.transform import from_origin
    return from_origin(x0, y1, res, res), w, h


def catalog():
    from pystac_client import Client
    import planetary_computer as pc
    return Client.open(STAC, modifier=pc.sign_inplace)


# ---------------------------------------------------------------- scene search
def search_landsat(cat, year):
    out = []
    for cc in (10, 30):
        items = list(cat.search(collections=["landsat-c2-l2"], bbox=list(AOI),
                                datetime=f"{year}-01-01/{year}-12-31",
                                query={"eo:cloud_cover": {"lt": cc}}).items())
        items = [i for i in items if i.properties.get("landsat:wrs_path") == "160"]
        if len(items) >= 3:
            break
    items.sort(key=lambda i: i.properties["eo:cloud_cover"])
    for i in items[:LANDSAT_MAX_SCENES]:
        out.append(dict(year=year, source="landsat", scene_id=i.id, platform=i.properties["platform"],
                        date=i.properties["datetime"][:10], cloud_cover=round(i.properties["eo:cloud_cover"], 2)))
    return out


def platform_name(p):
    """One spelling per satellite: the catalogue gives both "Sentinel-2C" and "sentinel-2c"."""
    return "Sentinel-" + p[9:].upper() if p.lower().startswith("sentinel-") else p


def search_s2(cat, year):
    items = list(cat.search(collections=["sentinel-2-l2a"], bbox=list(AOI),
                            datetime=f"{year}-01-01/{year}-12-31",
                            query={"eo:cloud_cover": {"lt": 5}}).items())
    by_tile = {}
    for i in items:
        tile = re.search(r"_T(\d\d[A-Z]{3})_", i.id).group(1)
        by_tile.setdefault(tile, []).append(i)
    out = []
    for tile, its in sorted(by_tile.items()):
        # spread over the year: clearest scene of each of up to S2_PER_TILE two-month windows
        its.sort(key=lambda i: i.properties["eo:cloud_cover"])
        picked, months = [], set()
        for i in its:
            m = (int(i.properties["datetime"][5:7]) - 1) // 2
            if m not in months:
                picked.append(i); months.add(m)
            if len(picked) >= S2_PER_TILE:
                break
        for i in picked:
            out.append(dict(year=year, source="sentinel2", scene_id=i.id, platform=platform_name(i.properties["platform"]),
                            date=i.properties["datetime"][:10], cloud_cover=round(i.properties["eo:cloud_cover"], 2)))
    return out


def cmd_scenes(a):
    cat = catalog()
    rows = []
    for y in years(a.years):
        r = search_landsat(cat, y)
        if y >= S2_FIRST_YEAR:
            r += search_s2(cat, y)
        print(y, sum(1 for x in r if x["source"] == "landsat"), "landsat,",
              sum(1 for x in r if x["source"] == "sentinel2"), "sentinel-2", flush=True)
        rows += r
    with open(os.path.join(ROOT, "scenes.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["year", "source", "scene_id", "platform", "date", "cloud_cover", "note"], restval="")
        w.writeheader(); w.writerows(rows)


# ---------------------------------------------------------------- per-scene water
def read(href, transform, w, h, resampling):
    import rasterio
    from rasterio.vrt import WarpedVRT
    import planetary_computer as pc
    for attempt in range(4):
        try:
            with rasterio.open(pc.sign(href)) as src:
                with WarpedVRT(src, crs=f"EPSG:{EPSG}", transform=transform, width=w, height=h,
                               resampling=resampling, nodata=0) as v:
                    return v.read(1)
        except Exception as e:
            if attempt == 3:
                raise
            import time; time.sleep(3 * (attempt + 1))


def scene_water(item, source, res, want_rgb=False):
    from rasterio.enums import Resampling
    transform, w, h = grid(res)
    if source == "landsat":
        qa = read(item.assets["qa_pixel"].href, transform, w, h, Resampling.nearest)
        g = read(item.assets["green"].href, transform, w, h, Resampling.bilinear).astype("f4")
        s = read(item.assets["swir16"].href, transform, w, h, Resampling.bilinear).astype("f4")
        n = read(item.assets["nir08"].href, transform, w, h, Resampling.bilinear).astype("f4")
        valid = (qa != 0) & ((qa & 0b11111) == 0) & (g > 0) & (s > 0) & (n > 0)
        g = g * 0.0000275 - 0.2; s = s * 0.0000275 - 0.2; n = n * 0.0000275 - 0.2
        bands = ("red", "green", "blue")
        conv = lambda a: a.astype("f4") * 0.0000275 - 0.2
    else:
        scl = read(item.assets["SCL"].href, transform, w, h, Resampling.nearest)
        g = read(item.assets["B03"].href, transform, w, h, Resampling.bilinear).astype("f4")
        s = read(item.assets["B11"].href, transform, w, h, Resampling.bilinear).astype("f4")
        n = read(item.assets["B08"].href, transform, w, h, Resampling.bilinear).astype("f4")
        # Only no-data and saturated pixels are dropped: the scene classification marks bright new sand and concrete
        # as cloud, which would blank out exactly the reclaimed land. Scenes are under 5% cloud, and the yearly
        # majority vote removes the odd cloud.
        valid = ~np.isin(scl, [0, 1]) & (g > 0) & (s > 0) & (n > 0)
        off = -1000.0 if float(item.properties.get("s2:processing_baseline", "0")) >= 4.0 else 0.0
        g = (g + off) / 10000.0; s = (s + off) / 10000.0; n = (n + off) / 10000.0
        bands = ("B04", "B03", "B02")
        conv = lambda a: (a.astype("f4") + off) / 10000.0
    # Water: MNDWI above 0, or NDWI (green against near infrared) above 0. MNDWI separates water from bright sand and
    # concrete best; NDWI keeps open sea as water in summer haze, when the sea's SWIR reflectance lifts MNDWI below 0.
    with np.errstate(all="ignore"):
        mndwi = (g - s) / (g + s)
        ndwi = (g - n) / (g + n)
    water = valid & ((mndwi > 0) | (ndwi > 0))
    t = 0.0
    rgb = None
    if want_rgb:
        rgb = np.stack([conv(read(item.assets[b].href, transform, w, h, Resampling.bilinear)) for b in bands])
        rgb[:, ~valid] = np.nan
    return water, valid, t, rgb


def cached_scene(item, source, res, want_rgb):
    os.makedirs(os.path.join(CACHE, "scenes"), exist_ok=True)
    p = os.path.join(CACHE, "scenes", item.id + ".npz")
    pr = os.path.join(CACHE, "scenes", item.id + ".rgb.npy")
    if os.path.exists(p) and (not want_rgb or os.path.exists(pr)):
        z = np.load(p)
        shape = tuple(z["shape"])
        water = np.unpackbits(z["water"])[: shape[0] * shape[1]].reshape(shape).astype(bool)
        valid = np.unpackbits(z["valid"])[: shape[0] * shape[1]].reshape(shape).astype(bool)
        return water, valid, float(z["t"]), None
    water, valid, t, rgb = scene_water(item, source, res, want_rgb)
    np.savez_compressed(p, water=np.packbits(water), valid=np.packbits(valid), t=t, shape=np.array(water.shape))
    if want_rgb:
        np.save(pr, rgb.astype("f2"))
    return water, valid, t, None


# ---------------------------------------------------------------- year composite
def landsat_fallback(year, h, w):
    """The same year's Landsat water frequency on the 10 m grid, for pixels Sentinel-2 saw clear fewer than 3 times."""
    p = os.path.join(CACHE, "years", f"{year}-landsat.npz")
    if not os.path.exists(p):
        return None
    f30 = np.load(p)["freq"].astype("f4")
    return np.repeat(np.repeat(f30, 3, 0), 3, 1)[:h, :w]


def year_freq(year, source, rows, want_rgb=False):
    from pystac_client import Client
    import planetary_computer as pc
    res = 30 if source == "landsat" else 10
    ids = [r["scene_id"] for r in rows if int(r["year"]) == year and r["source"] == source]
    coll = "landsat-c2-l2" if source == "landsat" else "sentinel-2-l2a"
    cat = catalog()
    items = []
    for k in range(0, len(ids), 50):
        items += list(cat.search(collections=[coll], ids=ids[k:k + 50]).items())
    _, w, h = grid(res)
    wsum = np.zeros((h, w), "u2"); vsum = np.zeros((h, w), "u2")
    rgbs, ths = [], {}
    def safe(i):
        try:
            return cached_scene(i, source, res, want_rgb)
        except Exception as e:  # an unreadable file is skipped and reported, the other scenes carry the year
            print(f"  skipped {i.id}: {str(e)[:120]}", flush=True)
            return None
    with ThreadPoolExecutor(4) as ex:
        for item, got in zip(items, ex.map(safe, items)):
            if got is None:
                continue
            water, valid, t, rgb = got
            wsum += water; vsum += valid; ths[item.id] = t
            if want_rgb:
                rgbs.append(os.path.join(CACHE, "scenes", item.id + ".rgb.npy"))
    with np.errstate(all="ignore"):
        freq = np.where(vsum > 0, wsum / np.maximum(vsum, 1), np.nan).astype("f4")
    if source == "sentinel2":
        fb = landsat_fallback(year, h, w)
        if fb is not None:
            freq = np.where(vsum >= 3, freq, fb).astype("f4")
    if np.isnan(freq).any():  # pixels never seen clear take the value of the nearest pixel that was
        from scipy import ndimage as ndi
        idx = ndi.distance_transform_edt(np.isnan(freq), return_distances=False, return_indices=True)
        freq = freq[tuple(idx)]
    rgb = None
    if rgbs:  # per-pixel median of the clear scenes, in row blocks to keep memory low
        mm = [np.load(p, mmap_mode="r") for p in rgbs]
        rgb = np.zeros((3, h, w), "f2")
        for r0 in range(0, h, 256):
            rgb[:, r0:r0 + 256] = np.nanmedian(np.stack([m[:, r0:r0 + 256] for m in mm]).astype("f4"), axis=0)
    return freq, vsum, ths, rgb, res


def sea_mask(freq, res):
    from scipy import ndimage as ndi
    from pyproj import Transformer
    transform, w, h = grid(res)
    f = np.where(np.isnan(freq), 0.0, freq)
    water = f >= 0.5
    # isolated water smaller than 1 ha (pools, shadows) cannot join the sea through the bridge allowance below
    wl, nw = ndi.label(water)
    wsizes = np.bincount(wl.ravel())
    keep = wsizes >= 10000 / (res * res); keep[0] = False
    water_big = keep[wl]
    k = max(1, round(30 / res))  # grow 30 m each side: bridges up to ~60 m wide do not cut the Creek from the sea
    conn = ndi.binary_dilation(water_big, iterations=k)
    lab, n = ndi.label(conn, structure=np.ones((3, 3)))
    t = Transformer.from_crs(4326, EPSG, always_xy=True)
    seeds = set()
    for lon, lat in SEA_SEEDS + list(OPEN_WATER.values()):
        x, y = t.transform(lon, lat)
        c, r = ~transform * (x, y)
        r, c = int(r), int(c)
        if 0 <= r < h and 0 <= c < w and lab[r, c]:
            seeds.add(lab[r, c])
    sea = water_big & np.isin(lab, list(seeds))
    # land specks in the sea (boats, piers seen in a few scenes) smaller than ~0.4 ha become sea
    land = ~sea
    ll, nl = ndi.label(land)
    sizes = ndi.sum(land, ll, index=np.arange(1, nl + 1))
    min_px = max(4, int(4000 / (res * res)))
    small = np.zeros(nl + 1, bool); small[1:] = sizes < min_px
    edge = np.unique(np.concatenate([ll[0], ll[-1], ll[:, 0], ll[:, -1]]))
    small[edge] = False
    sea = sea | small[ll]
    return sea


def shoreline(freq, sea, res, nodata=None):
    from skimage import measure
    from shapely.geometry import LineString
    from pyproj import Transformer
    transform, w, h = grid(res)
    f = np.where(np.isnan(freq), 0.0, freq).astype("f4")
    f = np.where(sea, np.maximum(f, 0.5001), np.minimum(f, 0.4999))
    lines = []
    t = Transformer.from_crs(EPSG, 4326, always_xy=True)
    for c in measure.find_contours(f, 0.5):
        if len(c) < 4:
            continue
        xs = transform.c + (c[:, 1] + 0.5) * res
        ys = transform.f - (c[:, 0] + 0.5) * res
        ln = LineString(np.c_[xs, ys]).simplify(res * 0.25)
        if ln.length < 3 * res:
            continue
        lon, lat = t.transform(*np.array(ln.coords).T)
        lines.append([[round(a, 6), round(b, 6)] for a, b in zip(lon, lat)])
    return lines


def write_geojson(year, source, lines, n_scenes, res):
    os.makedirs(os.path.join(ROOT, "coastline"), exist_ok=True)
    fc = {"type": "FeatureCollection",
          "name": f"dubai-coastline-{year}",
          "features": [{"type": "Feature",
                        "properties": {"year": year,
                                       "source": "Landsat (USGS)" if source == "landsat" else "Sentinel-2 (Copernicus)",
                                       "scenes": n_scenes, "resolution_m": res,
                                       "method": "annual MNDWI water frequency, 0.5 contour, sea-connected water only",
                                       "credit": "Source: Taza (https://taza.ae), dubai-coastline"},
                        "geometry": {"type": "MultiLineString", "coordinates": lines}}]}
    with open(os.path.join(ROOT, "coastline", f"{year}.geojson"), "w") as f:
        json.dump(fc, f, separators=(",", ":"))


def years(spec):
    a, _, b = spec.partition("-")
    return list(range(int(a), int(b or a) + 1))


def load_rows():
    with open(os.path.join(ROOT, "scenes.csv")) as f:
        return list(csv.DictReader(f))


def cmd_run(a):
    rows = load_rows()
    rgb_years = {y for part in a.rgb.split(",") if part for y in years(part)}
    os.makedirs(os.path.join(CACHE, "years"), exist_ok=True)
    for y in years(a.years):
        sources = ["landsat"] + (["sentinel2"] if y >= S2_FIRST_YEAR else [])
        if a.source != "all":
            sources = [s for s in sources if s == a.source]
        for src in sources:
            if not any(int(r["year"]) == y and r["source"] == src for r in rows):
                print(y, src, "no scenes"); continue
            freq, vsum, ths, rgb, res = year_freq(y, src, rows, y in rgb_years)
            sea = sea_mask(freq, res)
            np.savez_compressed(os.path.join(CACHE, "years", f"{y}-{src}.npz"),
                                freq=freq.astype("f2"), sea=np.packbits(sea), vmin=vsum.min(), shape=np.array(sea.shape))
            if rgb is not None:
                np.save(os.path.join(CACHE, "years", f"{y}-{src}.rgb.npy"), rgb.astype("f2"))
            published = (src == "sentinel2") == (y >= S2_FIRST_YEAR)
            if published:
                write_geojson(y, src, shoreline(freq, sea, res), len(ths), res)
            print(y, src, f"{len(ths)} scenes, min clear obs {int(vsum.min())}, land km2 {(~sea).sum() * res * res / 1e6:.2f}",
                  "(published)" if published else "", flush=True)


def load_year(y, src):
    p = os.path.join(CACHE, "years", f"{y}-{src}.npz")
    if not os.path.exists(p):
        return None
    z = np.load(p)
    shape = tuple(z["shape"])
    sea = np.unpackbits(z["sea"])[: shape[0] * shape[1]].reshape(shape).astype(bool)
    return sea


def zone_masks(res):
    from rasterio.features import rasterize
    from pyproj import Transformer
    from shapely.geometry import shape
    from shapely.ops import transform as stransform
    transform, w, h = grid(res)
    t = Transformer.from_crs(4326, EPSG, always_xy=True).transform
    zs = json.load(open(os.path.join(ROOT, "zones.geojson")))["features"]
    out = []
    for z in zs:
        g = stransform(t, shape(z["geometry"]))
        out.append((z["properties"]["zone"], rasterize([(g, 1)], out_shape=(h, w), transform=transform, fill=0, dtype="u1").astype(bool)))
    out.append(("all", np.ones((h, w), bool)))  # the whole study box
    return out


def hundredths(km2):
    return str(km2.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN))


def cmd_areas(a):
    rows = []
    masks = {30: zone_masks(30), 10: zone_masks(10)}
    base = load_year(1984, "landsat")
    base_m2 = {z: int((~base & m).sum()) * 900 for z, m in masks[30]}
    for y in range(1984, 2027):
        for src in ("landsat", "sentinel2"):
            sea = load_year(y, src)
            if sea is None:
                continue
            res = 30 if src == "landsat" else 10
            published = (src == "sentinel2") == (y >= S2_FIRST_YEAR)
            for z, m in masks[res]:
                # Subtract integer square metres. Keep exact values until the public CSV is written.
                land_m2 = int((~sea & m).sum()) * res * res
                rows.append(dict(zone=z, year=y, source=src, published=int(published),
                                 land_km2=Decimal(land_m2) / 1_000_000,
                                 land_added_km2=Decimal(land_m2 - base_m2[z]) / 1_000_000))
    with open(os.path.join(CACHE, "areas_all.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    # Both sensors are written: Landsat for every year (one sensor family, one pixel size, the series to
    # chart), Sentinel-2 alongside it from 2017 (sharper, and the source of that year's shoreline file).
    pub = rows
    with open(os.path.join(ROOT, "land_added.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["zone", "year", "source", "land_km2", "land_added_km2", "shoreline_source"])
        for r in pub:
            w.writerow([r["zone"], r["year"], "Landsat" if r["source"] == "landsat" else "Sentinel-2",
                        hundredths(r["land_km2"]), hundredths(r["land_added_km2"]), r["published"]])
    print("written", len(pub), "rows")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scenes"); s.add_argument("--years", default="1984-2026")
    r = sub.add_parser("run"); r.add_argument("--years", default="1984-2026")
    r.add_argument("--source", default="all", choices=["all", "landsat", "sentinel2"])
    r.add_argument("--rgb", default="", help="years to also build a true-colour composite for, e.g. 1990 or 2003-2004")
    sub.add_parser("areas")
    a = p.parse_args()
    {"scenes": cmd_scenes, "run": cmd_run, "areas": cmd_areas}[a.cmd](a)
