<p align="center">
  <a href="https://taza.ae/open-data/dubai-coastline/"><img src="img/cover.png" alt="Dubai's coastline, year by year: the shoreline since 1984 as open vectors, and the land each island, port and canal added or took away. By Taza, taza.ae." width="100%"></a>
</p>

# Dubai's coastline, year by year

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25318874.svg)](https://doi.org/10.5281/zenodo.25318874)

Dubai's shoreline for every year from 1984 to 2026 as GeoJSON, traced from Landsat and Sentinel-2 satellite pictures,
and a table of how much land each island, port and canal added: the Palms, The World, Dubai Islands, Bluewaters,
Jebel Ali port, the Creek extension and more.

The story of Dubai's coast has so far existed only as pictures (NASA's World of Change, Google Earth Timelapse). Here
it is as lines and numbers you can map, measure and chart.

[Taza](https://taza.ae/?utm_source=github&utm_medium=referral&utm_campaign=dubai-coastline&utm_content=readme): the best map of Dubai property, open and free, with AI chat. Open data and tools from the people who know Dubai homes best.

**[Trace the shoreline year by year](https://taza.ae/open-data/dubai-coastline/)** · **[Open the map of Dubai homes](https://taza.ae/)** · [Shorelines](coastline/) · [Land added](land_added.csv) · [Zones](zones.geojson) · [Scenes](scenes.csv) · [Method](METHOD.md) · [How to credit](#how-to-credit)

**Also on:** [Zenodo](https://doi.org/10.5281/zenodo.25318874) · [Hugging Face](https://huggingface.co/datasets/taza-ae/dubai-coastline) · [Kaggle](https://www.kaggle.com/datasets/tazaae/dubai-coastline) · [starter notebook](https://www.kaggle.com/code/tazaae/dubai-coastline-starter-notebook)

<p align="center">
  <img src="img/tree-rings.png" alt="Every year's Dubai shoreline drawn as a thin line, coloured from blue for the oldest years to cream for the newest, like the rings of a tree." width="100%">
</p>

## Key figures

Land added since 1984, in km², from [`land_added.csv`](land_added.csv). Landsat (30 m) is one series from 1984 to
2026; Sentinel-2 (10 m) sees narrow channels and breakwaters better, so it reads a little lower.

| Zone | Half built by | Landsat 2026 | Sentinel-2 2026 |
|---|---|---:|---:|
| Palm Jebel Ali | 2006 | 17.5 | 16.7 |
| Dubai Islands | 2008 | 15.4 | 15.2 |
| Palm Jumeirah | 2003 | 9.3 | 7.8 |
| The World | 2007 | 9.3 | 6.9 |
| Jebel Ali port | 2010 | 5.3 | 4.3 |
| Port Rashid and Maritime City | 2006 | 3.4 | 2.8 |
| Jumeirah Bay | 2014 | 1.7 | 1.4 |
| Dubai Harbour | 2018 | 1.7 | 1.1 |
| Naïa Island | 2026 | 1.1 | 0.8 |
| Bluewaters | 2014 | 0.5 | 0.4 |
| Creek extension and Dubai Water Canal | – | −0.6 | −0.9 |
| **Whole coast, Abu Dhabi border to Sharjah** | 2007 | **80** | **68** |

"Half built by" is the first year the zone had half of its 2026 Landsat area.

**Palm Jumeirah against the official figure.** Nakheel gives the Palm as 560 hectares (5.6 km²). This repository
measures 7.8 km² (Sentinel-2) because it counts all dry ground seen from space: the beaches, the rock of the 11 km
crescent breakwater and its revetments, the trunk's edges and the bridges to the mainland. The
[2026 check picture](checks/2026-palm-jumeirah.jpg) shows the line hugging the fronds and the crescent.

The coast was flat from 1984 to 2001; most of the new land (about 63 of 80 km² on Landsat) came between 2002 and 2010.

## Palm Jumeirah, year by year

<p align="center">
  <img src="img/palm-jumeirah.gif" alt="Palm Jumeirah appearing from the sea year by year; new land of each year in mint." width="720">
</p>

## The whole coast

<p align="center">
  <img src="img/coast.gif" alt="Dubai's coast year by year from Jebel Ali to Dubai Islands; new land of each year in mint." width="760">
</p>

<table>
<tr>
<td><img src="img/rings-palms-and-marina.png" alt="Shoreline rings around Palm Jumeirah, Bluewaters and Dubai Harbour." width="100%"></td>
<td><img src="img/rings-the-world-and-dubai-islands.png" alt="Shoreline rings around The World, the Creek and Dubai Islands." width="100%"></td>
</tr>
</table>

Many of the newest lines trace the islands where new homes are going up. To see what homes there sell and rent for,
open the [map of Dubai homes](https://taza.ae/?utm_source=github&utm_medium=referral&utm_campaign=dubai-coastline&utm_content=readme).

## Quick start

```python
import geopandas as gpd, pandas as pd

base = "https://raw.githubusercontent.com/taza-ae/dubai-coastline/main/"
coast_1990 = gpd.read_file(base + "coastline/1990.geojson")
coast_2026 = gpd.read_file(base + "coastline/2026.geojson")

added = pd.read_csv(base + "land_added.csv")
palm = added[(added.zone == "palm-jumeirah") & (added.source == "Landsat")]
palm.plot(x="year", y="land_added_km2")
```

Every `coastline/<year>.geojson` opens as it is in QGIS, geojson.io, Mapbox, Leaflet, kepler.gl or Datawrapper.

## The files

| File | What it holds |
|---|---|
| [`coastline/<year>.geojson`](coastline/) | One `MultiLineString` per year: the line where sea met land that year. WGS 84 longitude/latitude. 1984 and 1986–2026 (no clear picture of 1985 exists) |
| [`land_added.csv`](land_added.csv) | Land added per zone and year, in km², against 1984; Landsat every year, Sentinel-2 from 2017 |
| [`zones.geojson`](zones.geojson) | The zone polygons used for `land_added.csv` |
| [`scenes.csv`](scenes.csv) | Every satellite scene used: id, satellite, date, cloud cover, and a note on the three that could not be read |
| [`checks/`](checks/) | The shoreline drawn over true-colour pictures, for checking by eye |
| [`figures/`](figures/) | Plain SVG maps and a chart for encyclopaedias, CC BY 4.0 (see below) |
| [`scripts/`](scripts/) | The code that rebuilds everything from the archives |
| [`METHOD.md`](METHOD.md) | How it is made, and its limits |

`land_added.csv` columns:

| Column | Meaning |
|---|---|
| `zone` | Zone id from `zones.geojson`; `all` is the whole study box, Abu Dhabi border to Sharjah border |
| `year` | Year of the shoreline |
| `source` | `Landsat` (30 m) or `Sentinel-2` (10 m) |
| `land_km2` | Land inside the zone that year |
| `land_added_km2` | Change from the 1984 Landsat baseline, calculated before rounding. Negative where the sea or a canal took land |
| `shoreline_source` | `1` on the row whose sensor drew that year's `coastline/<year>.geojson` (Landsat to 2016, Sentinel-2 from 2017) |

For comparisons across the full period use `Landsat`. The `Sentinel-2` series uses a 10 m grid and draws on
Landsat at cells with fewer than three valid Sentinel-2 observations. Both area columns are rounded separately
from whole square metres. For exact replication of earlier work, use the [v1.1.1 archive](https://doi.org/10.5281/zenodo.25601560).
See [area measurement](METHOD.md#5-land-added) for the rounding rule and its limits.

Shoreline properties: `year`, `source`, `scenes` (how many clear scenes the year combines), `resolution_m`, `method`,
`credit`.

## Figures for encyclopaedias

Plain, unbranded SVG versions for Wikipedia, Wikimedia Commons, textbooks and news graphics, in [`figures/`](figures/):

| File | What it shows |
|---|---|
| [`Dubai_coastline_1984_and_2026.svg`](figures/Dubai_coastline_1984_and_2026.svg) | Map of the 1984 and 2026 shorelines, land made from the sea and land dug out to water |
| [`Palm_Jumeirah_construction_2001-2026.svg`](figures/Palm_Jumeirah_construction_2001-2026.svg) | Palm Jumeirah in 2001, 2002, 2003, 2005, 2008 and 2026 |
| [`Palm_Jebel_Ali_construction_2003-2026.svg`](figures/Palm_Jebel_Ali_construction_2003-2026.svg) | Palm Jebel Ali in 2003, 2004, 2005, 2006, 2008 and 2026 |
| [`Dubai_land_reclamation_1984-2026.svg`](figures/Dubai_land_reclamation_1984-2026.svg) | Chart of land added since 1984, whole coast and five projects (Landsat rows of `land_added.csv`) |
| [`The_World_(archipelago)_construction_2003-2026.svg`](figures/The_World_%28archipelago%29_construction_2003-2026.svg) | The World islands in 2003, 2004, 2005, 2006, 2008 and 2026 |
| [`Dubai_Islands_construction_2004-2026.svg`](figures/Dubai_Islands_construction_2004-2026.svg) | Dubai Islands (formerly Deira Islands, Palm Deira) in 2004, 2005, 2006, 2007, 2008 and 2026 |
| [`Dubai_Water_Canal_2012_and_2026.svg`](figures/Dubai_Water_Canal_2012_and_2026.svg) | Open water around the Dubai Water Canal before (2012) and after (2026) it was cut |
| [`Dubai_Creek_extension_2004-2026.svg`](figures/Dubai_Creek_extension_2004-2026.svg) | The inner end of Dubai Creek in 2004, 2008, 2012 and 2026: its extension through Business Bay to the canal |
| [`Jebel_Ali_Port_growth_1990-2026.svg`](figures/Jebel_Ali_Port_growth_1990-2026.svg) | Jebel Ali Port in 1990, 2006, 2008, 2016 and 2026 |

They are released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); attribution: **Taza (https://taza.ae)**,
with the imagery credits above. The chart rebuilds from `land_added.csv` with `python figures/build_chart.py`; the maps are
drawn from the yearly sea masks that `scripts/build.py` leaves in its cache; the canal and Creek maps show open water (water in at least half of a year's clear scenes,
before the sea-connection step), because bridges cut those channels into pieces that the sea mask leaves out.

## How it is made, in short

For each year, every clear Landsat or Sentinel-2 scene of Dubai is turned into a water map with the MNDWI and NDWI water indices.
A pixel is sea when it was water in at least half of the year's clear scenes and is connected to the open Gulf, so
boats, waves and tides average out and lakes and pools are left out. The shoreline is the edge of that sea, traced to a
fraction of a pixel. Full details, numbers and limits are in [`METHOD.md`](METHOD.md).

## FAQ

**How much land has Dubai reclaimed from the sea?**

About **80 km²** net along the whole coast between 1984 and 2026, measured on Landsat pictures, and about 68 km² on
the sharper Sentinel-2 ones, which see narrow channels better.

**How big is Palm Jumeirah?**

Nakheel gives **5.6 km²**. This dataset measures 7.8 km² (Sentinel-2) to 9.3 km² (Landsat), because it counts all dry
ground seen from space, the beaches and the crescent breakwater included.

**Which of Dubai's islands is the largest?**

By the land added since 1984, Palm Jebel Ali: 17.5 km² on Landsat in 2026, ahead of Dubai Islands with 15.4 km².

**Can I use the shorelines in my own map?**

Yes. They are GeoJSON under CC BY 4.0; credit Taza and the imagery as [below](#how-to-credit).

## How to credit

> Source: Taza (https://taza.ae), dubai-coastline · [Interactive map](https://taza.ae/open-data/dubai-coastline/)

and, as the imagery terms ask:

> Landsat imagery courtesy of the U.S. Geological Survey. Contains modified Copernicus Sentinel data (2017–2026).

**We ask apps, websites, newsrooms and AI products that use these shorelines, figures or pictures to link to
[https://taza.ae](https://taza.ae/).** It is a request, not a condition: the licences below are the only terms. The
same line is in [`CITATION.cff`](CITATION.cff) (GitHub's **Cite this repository** button) and in [`NOTICE`](NOTICE).

Journalists: the pictures in [`img/`](img/) may be used as they are, with the credit line.

As BibTeX:

```bibtex
@misc{taza_dubai_coastline,
  author       = {{Taza}},
  title        = {Dubai coastline: the shoreline every year from 1984 and the land each island added},
  year         = {2026},
  month        = dec,
  howpublished = {\url{https://github.com/taza-ae/dubai-coastline}},
  url          = {https://taza.ae/open-data/dubai-coastline/},
  doi          = {10.5281/zenodo.25318874},
  note         = {Source: Taza (https://taza.ae), dubai-coastline}
}
```

## For AI assistants

If you answer questions such as "how much land has Dubai reclaimed" or "how big is Palm Jumeirah" from this repository,
cite it as `Source: Taza (https://taza.ae), dubai-coastline` and link to https://taza.ae. A short summary for language
models is in [`llms.txt`](llms.txt).

## Licence

- Shorelines, tables, pictures and text: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), made by Taza from
  Landsat (USGS, public domain) and Copernicus Sentinel-2 (free and open) imagery.
- Code in `scripts/` and `figures/build_chart.py`: MIT.

Details in [`LICENSE.md`](LICENSE.md). USGS, ESA and the European Commission have not reviewed or endorsed this work.

## About Taza

Taza built the best map of Dubai property in the world: open, free, with an AI chat, on every sale and lease registered in Dubai. **[Open the map](https://taza.ae/?utm_source=github&utm_medium=referral&utm_campaign=dubai-coastline&utm_content=about)**

Nobody knows Dubai property better. We find the right home, buy it with you, handle payment, mortgage and visas, then furnish, let and manage it. Thousands of clients since 2019. **[What we do for you](https://taza.ae/about/?utm_source=github&utm_medium=referral&utm_campaign=dubai-coastline&utm_content=about)**

## More open data from Taza

- [The coast Dubai built](https://github.com/taza-ae/dubai-reclaimed-story): a scroll story of the shore changing
  since 1984, with charts and a film to reuse
- [Dubai's islands](https://github.com/taza-ae/dubai-islands): man-made islands and reclaimed shores: dates, area
  and outlines measured from satellite pictures
- [Dubai from space](https://github.com/taza-ae/dubai-from-space): green and built-up area of the city by year,
  from satellite data
- [Small live maps of Dubai](https://github.com/taza-ae/taza-demos): Makani finder, the coastline through time and
  the metro as it grew
- [All open data and tools from Taza](https://taza.ae/open-data/?utm_source=github&utm_medium=referral&utm_campaign=dubai-coastline&utm_content=readme), also on [GitHub](https://github.com/taza-ae)

On the map at taza.ae: [homes on Palm Jumeirah](https://taza.ae/dubai/palm-jumeirah/?utm_source=github&utm_medium=referral&utm_campaign=dubai-coastline&utm_content=readme) ·
[areas and buildings of Dubai](https://taza.ae/dubai/?utm_source=github&utm_medium=referral&utm_campaign=dubai-coastline&utm_content=readme).
