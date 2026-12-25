# %% [markdown]
# # Dubai coastline: starter notebook
#
# Dubai's shoreline for every year since 1984, traced from Landsat and Sentinel-2 satellite pictures by
# [Taza](https://taza.ae/), and the land each island, port and canal added. This notebook charts the land added by
# zone, draws every year's shoreline as rings, and compares the two satellites.
#
# [Taza](https://taza.ae/): the best map of Dubai property, open and free, with AI chat. Open data and tools from the people who know Dubai homes best.
#
# GitHub: [taza-ae/dubai-coastline](https://github.com/taza-ae/dubai-coastline) ·
# Prices and rents of the homes on the new islands: [taza.ae](https://taza.ae/)

# %%
import glob
import json
import urllib.request

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib import cm
from matplotlib.colors import LinearSegmentedColormap, Normalize

RELEASE = "https://raw.githubusercontent.com/taza-ae/dubai-coastline/v1.1.1/"
CREDIT = "Source: Taza (https://taza.ae), dubai-coastline. Landsat: USGS. Contains modified Copernicus Sentinel data."


def path(name, folder=""):
    """Find a file of the dataset on Kaggle; elsewhere read it from the GitHub release."""
    hits = glob.glob(f"/kaggle/input/**/{name}", recursive=True)
    return hits[0] if hits else RELEASE + folder + name


def geojson(name, folder=""):
    src = path(name, folder)
    if src.startswith("http"):
        with urllib.request.urlopen(src, timeout=60) as r:
            return json.load(r)
    with open(src, encoding="utf-8") as f:
        return json.load(f)


added = pd.read_csv(path("land_added.csv"))
scenes = pd.read_csv(path("scenes.csv"))
zones = {f["properties"]["zone"]: f["properties"]["name"] for f in geojson("zones.geojson")["features"]}
first, last = added.year.min(), added.year.max()
print(f"{added.year.nunique()} years ({first}-{last}), {len(zones)} zones, {len(scenes):,} scenes")
added.head()

# %% [markdown]
# ## Land added by each zone in the latest year
#
# `land_added_km2` is the zone's land that year minus its land in the first year. Sentinel-2 (10 m) sees narrow
# channels and breakwaters that Landsat (30 m) blurs into land, so it reads a little lower.

# %%
latest = (added[added.year == last]
          .pivot(index="zone", columns="source", values="land_added_km2")
          .rename(index=lambda z: zones.get(z, "Whole coast"))
          .sort_values("Landsat", ascending=False))
latest

# %% [markdown]
# ## When the land came
#
# The Landsat rows form one series over the whole period. "Half built" is the first year a zone had half of its
# latest Landsat area.

# %%
ls = added[(added.source == "Landsat") & (added.zone != "all")]
series = ls.pivot(index="year", columns="zone", values="land_added_km2")
order = series.loc[last].sort_values(ascending=False).index
half = {z: series.index[series[z] >= series.loc[last, z] / 2].min() for z in order if series.loc[last, z] > 0}
print(pd.Series({zones[z]: y for z, y in half.items()}, name="half built by").to_string())

colours = plt.get_cmap("tab10").colors
fig, ax = plt.subplots(figsize=(10, 6))
for z, c in zip(order, colours):
    ax.plot(series.index, series[z], color=c, lw=2, label=zones[z])
ax.axhline(0, color="#999", lw=0.8)
ax.legend(loc="upper left", frameon=False, fontsize=9)
ax.set_ylabel("Land added since %d, km² (Landsat)" % first)
ax.set_title("Dubai: land added by each island, port and canal")
ax.spines[["top", "right"]].set_visible(False)
ax.set_xlim(first, last)
fig.text(0.01, 0.005, CREDIT, fontsize=8, color="#555")
plt.tight_layout()
plt.show()

# %% [markdown]
# ## Every year's shoreline as rings
#
# Each `<year>.geojson` holds one `MultiLineString` in longitude/latitude. Plain matplotlib is enough to draw them;
# with geopandas, `gpd.read_file(path("2026.geojson", "coastline/"))` gives the same lines as a GeoDataFrame.

# %%
years = sorted(added.year.unique())
norm = Normalize(first, last)
rings = LinearSegmentedColormap.from_list("rings", ["#2f6fb0", "#7fd3c4", "#fff1d0"])
fig, ax = plt.subplots(figsize=(10, 8), facecolor="#0b2236")
for y in years:
    for feat in geojson(f"{y}.geojson", "coastline/")["features"]:
        for line in feat["geometry"]["coordinates"]:
            xs, ys = zip(*line)
            ax.plot(xs, ys, color=rings(norm(y)), lw=0.5)
ax.set_xlim(55.08, 55.36)
ax.set_ylim(25.05, 25.31)
ax.set_aspect(1 / 0.905)      # one degree of longitude is about 0.905 of a degree of latitude at 25° N
ax.set_axis_off()
ax.set_title("Palm Jumeirah, The World and the Creek: every year's shoreline", color="white")
bar = fig.colorbar(cm.ScalarMappable(norm=norm, cmap=rings), ax=ax, shrink=0.6)
bar.set_label("Year", color="white")
bar.ax.tick_params(colors="white")
fig.text(0.01, 0.005, CREDIT, fontsize=8, color="#bbb")
plt.tight_layout()
plt.show()

# %% [markdown]
# ## Landsat against Sentinel-2
#
# Both sensors were measured for the recent years. `shoreline_source` = 1 marks the sensor that drew that year's
# shoreline file.

# %%
both = added[(added.zone == "all")].pivot(index="year", columns="source", values="land_added_km2").dropna()
both["difference"] = both["Landsat"] - both["Sentinel-2"]
both.round(2)

# %% [markdown]
# ## The scenes behind each year
#
# A year's line combines all its clear scenes, so waves, boats and tides average out. A few scenes could not be read
# from the archive and are marked in `note`.

# %%
per_year = scenes[scenes.note.isna()].groupby(["year", "source"]).size().unstack(fill_value=0)
print(scenes[scenes.note.notna()][["year", "scene_id", "note"]].to_string(index=False))
per_year.tail()

# %% [markdown]
# ## Next steps
#
# - Open any year in QGIS, geojson.io or kepler.gl as it is; the zone polygons are in `zones.geojson`.
# - See what homes on Palm Jumeirah, Dubai Islands or Bluewaters sell and rent for on [taza.ae](https://taza.ae/).
# - Rental yields by area of Dubai: [dubai-net-rental-yields](https://github.com/taza-ae/dubai-net-rental-yields).
#
# **Credit:** Source: Taza (https://taza.ae), dubai-coastline. Landsat imagery courtesy of the U.S. Geological Survey.
# Contains modified Copernicus Sentinel data. Licence: CC BY 4.0.
