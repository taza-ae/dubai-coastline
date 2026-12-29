#!/usr/bin/env python3
"""Checks on the published files. Standard library only, no network: python3 scripts/check.py

- land_added.csv: every zone has one row a year for each satellite, and on Landsat the land added is the land of
  that year minus the land of 1984;
- zones.geojson names the same zones as the table;
- coastline/: one shoreline a year, each a valid line inside the study area, with the year and the number of
  scenes that scenes.csv lists for it (scenes marked as skipped are not counted);
- METHOD.md: the lengths of the line and the areas it quotes for 2025 and 2026 are the ones in the files.
"""
import collections
import csv
import glob
import json
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOX = (54.5, 24.5, 56.0, 25.7)          # west, south, east, north: the coast of Dubai with room to spare
SENSOR = {"Landsat": "landsat", "Sentinel-2": "sentinel2"}
errors = []


def table(name):
    with open(os.path.join(ROOT, name), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


land = table("land_added.csv")
series = collections.defaultdict(dict)
for r in land:
    key, year = (r["zone"], r["source"]), int(r["year"])
    if year in series[key]:
        errors.append("land_added.csv: %s %s %d is there twice" % (key + (year,)))
    series[key][year] = (float(r["land_km2"]), float(r["land_added_km2"]))
    if r["source"] not in SENSOR:
        errors.append("land_added.csv: unknown source %r" % r["source"])

# Values from the archived masks. Catch double rounding, subtraction after rounding
# and ties in both directions without importing the raster processing libraries.
for key, year, area, added in [
    (("all", "Landsat"), 1986, 1234.70, -0.42),  # 1234.70 minus displayed 1235.11 would give -0.41
    (("all", "Sentinel-2"), 2024, 1303.07, 67.96),
    (("all", "Sentinel-2"), 2026, 1303.08, 67.97),
    (("the-world", "Landsat"), 2015, 8.50, 8.50),  # 8.5050
    (("jebel-ali-port", "Landsat"), 2015, 21.90, 3.20),  # 3.1950 added
]:
    if series[key].get(year) != (area, added):
        errors.append("land_added.csv: %s %s %d: check area rounding" % (key + (year,)))

zones = sorted({z for z, _ in series})
for (zone, source), years in sorted(series.items()):
    first, last = min(years), max(years)
    if source == "Landsat":
        gaps = [y for y in range(1986, last + 1) if y not in years]     # 1985 has no usable scenes
        if first != 1984 or gaps:
            errors.append("land_added.csv: %s on Landsat starts in %d, missing %s" % (zone, first, gaps))
        base = years[1984][0]
        for y, (area, added) in years.items():
            if abs(area - base - added) > 0.011:
                errors.append("land_added.csv: %s %d: %.2f - %.2f is not %.2f" % (zone, y, area, base, added))
    else:
        gaps = [y for y in range(first, last + 1) if y not in years]
        if gaps:
            errors.append("land_added.csv: %s on %s misses %s" % (zone, source, gaps))

with open(os.path.join(ROOT, "zones.geojson"), encoding="utf-8") as f:
    drawn = sorted(feat["properties"]["zone"] for feat in json.load(f)["features"])
if drawn != [z for z in zones if z != "all"]:
    errors.append("zones.geojson and land_added.csv name different zones")

scenes = collections.Counter((r["year"], r["source"]) for r in table("scenes.csv") if not r["note"].startswith("skipped"))
files = sorted(glob.glob(os.path.join(ROOT, "coastline", "*.geojson")))
landsat_years = sorted(series[("all", "Landsat")])
if [int(os.path.basename(p)[:4]) for p in files] != landsat_years:
    errors.append("coastline/ does not hold one file for each year of land_added.csv")
length = {}


def metres(a, b):
    """Distance between two near points on the WGS 84 ellipsoid."""
    e2, lat = 0.00669437999, math.radians((a[1] + b[1]) / 2)
    w = 1 - e2 * math.sin(lat) ** 2
    north = math.radians(b[1] - a[1]) * 6378137 * (1 - e2) / w ** 1.5
    east = math.radians(b[0] - a[0]) * 6378137 * math.cos(lat) / w ** 0.5
    return math.hypot(north, east)


for path in files:
    name = os.path.basename(path)
    with open(path, encoding="utf-8") as f:
        feats = json.load(f)["features"]
    if len(feats) != 1 or feats[0]["geometry"]["type"] != "MultiLineString":
        errors.append("%s: expected one MultiLineString" % name)
        continue
    props, lines = feats[0]["properties"], feats[0]["geometry"]["coordinates"]
    if str(props["year"]) != name[:4]:
        errors.append("%s: the year inside is %s" % (name, props["year"]))
    points = [p for line in lines for p in line]
    length[name[:4]] = "%.0f km" % (sum(metres(a, b) for line in lines for a, b in zip(line, line[1:])) / 1000)
    if not points or any(len(line) < 2 for line in lines):
        errors.append("%s: an empty line" % name)
    elif not all(BOX[0] <= x <= BOX[2] and BOX[1] <= y <= BOX[3] for x, y in points):
        errors.append("%s: a point outside the study area" % name)
    sensor = SENSOR.get(props["source"].split(" ")[0])
    if scenes.get((name[:4], sensor)) != props["scenes"]:
        errors.append("%s: says %s scenes, scenes.csv lists %s" % (name, props["scenes"], scenes.get((name[:4], sensor))))

with open(os.path.join(ROOT, "METHOD.md"), encoding="utf-8") as f:
    method = re.sub(r"\s+", " ", f.read())
world = series[("the-world", "Sentinel-2")]
quotes = ["The 2026 line is %s long and the 2025 line %s" % (length["2026"], length["2025"]),
          "%.2f km² against %.2f" % (world[2026][0], world[2025][0])]
for quote in quotes:
    if quote not in method:
        errors.append("METHOD.md does not say: " + quote)

for e in errors:
    print("FAIL  " + e)
print("%d zones, %d rows of land, %d shorelines: %s" % (
    len(zones), len(land), len(files), "%d problems" % len(errors) if errors else "all checks passed"))
sys.exit(1 if errors else 0)
