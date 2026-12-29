# Method

How each year's shoreline and the land figures are made, and what they can and cannot tell you. Everything here is
done by [`scripts/build.py`](scripts/build.py); running it again from the same scene list gives the same files.

## 1. Imagery

| Years | Satellites | Pixel | Collection |
|---|---|---|---|
| 1984, 1986–2016 | Landsat 4, 5, 7, 8 | 30 m | USGS Landsat Collection 2 Level-2 (surface reflectance) |
| 2017–2026 | Sentinel-2A, 2B, 2C | 10 m (SWIR band 20 m) | Copernicus Sentinel-2 Level-2A |

Both archives are read as Cloud-Optimised GeoTIFFs from the free STAC catalogue of Microsoft's Planetary Computer
(`landsat-c2-l2`, `sentinel-2-l2a`); only the window over Dubai is downloaded. Landsat is processed for 2017–2026 as
well (Landsat 7, 8 and 9). From 2017, the shoreline and the rows labelled `Sentinel-2` use the 10 m grid.
At cells with fewer than three valid Sentinel-2 observations the standard build uses the same year's Landsat water
frequency. Run Landsat first when rebuilding a year separately, as this fallback needs the Landsat cache.

**1985 is missing.** The archive holds only two Landsat scenes of Dubai from 1985, both 85–98% cloud. No year is
filled in or interpolated.

**Scene choice.** Only clear scenes are used:

- Landsat: WRS-2 path 160 (rows 42 and 43), whole-scene cloud cover under 10% (under 30% only if a year has fewer than
  three such scenes; this never happened). Up to the 24 clearest scenes of the year.
- Sentinel-2: every tile over the box (39RZH, 39RZJ, 40RBN, 40RBP, 40RCN, 40RCP), cloud cover under 5%. Per tile, the
  clearest scene of each two-month window (five at most), so the year is spread over the seasons.

Every scene used is listed in [`scenes.csv`](scenes.csv) with its id, satellite, date and cloud cover. Inside each Landsat
scene any pixel the quality band marks as fill, dilated cloud, cirrus, cloud or cloud shadow is dropped (`QA_PIXEL` bits
0–4). In Sentinel-2 scenes only no-data and saturated pixels are dropped (scene classification classes 0 and 1): its
cloud classes also catch bright new sand and concrete, which would blank out exactly the reclaimed land. With under 5%
cloud per scene, the yearly majority vote below removes the odd cloud. Landsat 7 scenes after May
2003 have stripes of missing data (the scan-line corrector failure); those stripes are no data, and the other scenes
of the year fill them.

## 2. Water in one scene

For each scene two water indices are computed from surface reflectance (scale and offset applied, including the
Sentinel-2 offset of −1000 from processing baseline 04.00):

    MNDWI = (green − SWIR1) / (green + SWIR1)      Landsat bands 2/3 and 5/6, Sentinel-2 B03 and B11
    NDWI  = (green − NIR)   / (green + NIR)        Landsat bands 2/3 and 4/5, Sentinel-2 B03 and B08

A pixel is water when **MNDWI > 0 or NDWI > 0**. The thresholds are fixed, the same for every scene and sensor.

Why both: MNDWI separates water from Dubai's bright sand and concrete best, but in summer haze the open sea's SWIR
reflectance rises and its MNDWI falls below zero; NDWI still sees that water. In a test on ten 2026 Landsat scenes the
combined rule kept 100% of an open-sea box as water in nine of them (56% in the haziest) and marked 0.1% of an inland
desert box as water. A first version with a per-scene Otsu threshold on MNDWI alone lost large parts of the open sea in
hazy years, so it was dropped.

## 3. One year

All scenes of the year are put on one grid (UTM zone 40N, EPSG:32640; 30 m for Landsat years, 10 m for Sentinel-2
years). For each pixel:

    water frequency = scenes that saw water / scenes that saw the pixel clear

A pixel is **sea** when its water frequency is at least 0.5 **and** it is connected to the open Gulf. Lakes, pools,
golf-course ponds and the lagoons of the inland desert are water but not sea, so they never draw a shoreline. Dubai
Creek, Dubai Marina, the Dubai Water Canal and the lagoons between the fronds of the Palms are connected to the sea, so
their banks are shoreline. Connectivity is tested on water bodies of at least 1 ha, grown by 30 m on each side, so a bridge up to about
60 m wide does not cut a channel from the sea. The widest road crossings of Dubai Creek (Al Maktoum, Garhoud, Business
Bay) are wider than that, so the Creek, Ras Al Khor, Business Bay and, at the Sharjah border, the Al Khan lagoon are
named as open water in `build.py` (`OPEN_WATER`, one point each): water connected to those points counts as sea too.
The Dubai Water Canal joins the sea and Business Bay through gaps narrower than 60 m and needs no point of its own. Patches of land smaller than 0.4 ha in the sea (boats, buoys, a pontoon seen in a few scenes) are
counted as sea. A pixel never seen clear in the year (rare) takes the value of the nearest pixel that was.

Using the share of a year's scenes, rather than one picture, has three effects:

- boats, wakes and passing turbidity drop out;
- tide is averaged: the line is where the shore is wet at least half the time, close to mean sea level on steep
  reclaimed edges, and a few tens of metres seaward or landward on shallow natural beaches;
- an island built during the year appears in the year when it was dry in more than half of the clear scenes.

## 4. The shoreline

The shoreline is the 0.5 contour of the water frequency, traced with sub-pixel interpolation (marching squares) only
where sea meets land, then simplified by a quarter of a pixel and stored in longitude and latitude (WGS 84) with six
decimals. Each `coastline/<year>.geojson` holds one `MultiLineString`. Lines stop at the edge of the study box; they
are not closed polygons.

The study box is longitude 54.88 to 55.42 east, latitude 24.92 to 25.36 north. It runs from the Abu Dhabi border past
Jebel Ali to the Sharjah border, so a short stretch of both neighbours' coast is inside it.

## 5. Land added

[`zones.geojson`](zones.geojson) draws one polygon around each named project, wide enough to hold everything ever built
there and its sea, and with no overlap between zones. For each zone and year:

    land_added_km2 = land in the zone that year − land in the zone in 1984

where land is every pixel that is not sea, so a pond on an island counts as land, and a marina or canal dug out of the
desert counts as land lost. The Creek extension and Dubai Water Canal zone is therefore negative: it is land turned
into water. Each year is measured on its own grid (1984 on its 30 m grid), and the areas, not the pixels, are compared.

`zone = all` is the whole study box.

Each 30 m cell contributes 900 m² and each 10 m cell 100 m². We subtract the 1984 area in whole square
metres before converting to km². We round each result once to two decimals, with exact ties going to
the even hundredth. Subtracting two displayed areas can differ from the displayed change by 0.01 km².

For example, the 10 m masks for the whole box contain 13,030,748 land cells in 2024 and 13,030,789 in
2026. The table reports 1,303.07 and 1,303.08 km². The difference in the masks is 41 cells (0.0041 km²),
well below the uncertainty at the water's edge. These figures cannot establish a physical gain of land.
The previous table rounded first to three decimals and then to two, giving 1,303.08 km² for both years.

**Naïa Island** is joined to the Jumeirah beach by a narrow neck. The edge of its zone runs across that neck, so the
beach stays outside and the zone is open sea up to 2025. In 2026 it holds 1.07 km² of land on Landsat and 0.80 km² on
Sentinel-2.

## 6. Checks

- **By eye.** For 1984, 1990, 2000, 2010, 2017 and 2026, the shoreline is drawn over the year's median true-colour
  composite at three places (Palm Jumeirah, Creek and Port Rashid, Jebel Ali). The pictures are in [`checks/`](checks/).
- **Against an official figure.** Nakheel gives Palm Jumeirah as 560 hectares (5.6 km²) of land. This repository
  measures 7.8 km² in 2026 with Sentinel-2 and 9.3 km² with Landsat. The difference is what "land" means here: every
  dry pixel seen from space, including beaches, the rock of the 11 km crescent breakwater and its revetments, and the
  bridges. Mixed edge pixels add more at 30 m than at 10 m.
- **Landsat against Sentinel-2.** For 2017–2026 both sensors were processed and both are in `land_added.csv`.
  Sentinel-2 reads 6–16 km² less land over the whole coast, 12 km² less in 2026. The difference is spread along the
  coast; the largest single part is The World (about 2.4 km²), where 10 m pixels see the channels between the islands
  that 30 m pixels fill in. The change from one year to the next is a weaker figure: over the whole coast the two
  sensors move in the same direction in 4 of the 9 yearly steps. Read the trend over several years, not a single step.

## 7. Limits

- A 30 m pixel cannot show a breakwater or a pier narrower than about 30 m reliably; such features appear in some years
  and not in others. The Sentinel-2 years show them better.
- Before 2017 a single number is only as good as its edge pixels: an island with 10 km of shoreline carries about
  ±0.15 km² of edge uncertainty at 30 m.
- A year's line is a summary of that year, not a picture of one day. Islands under construction show the stage they
  were at for most of the year.
- Sand moved inside the zone (a beach cut back here, a spit grown there) nets out in `land_added_km2`.
- **1984** combines only 6 clear Landsat 5 scenes, and its true-colour check picture has gaps at the Port Rashid
  breakwaters. **1985** has no clear scene at all and is left out.
- **The Creek extension and canal zone** is noisy (since 2016 it swings by 0.5 to 1 km² from one year to the next in
  several years). Narrow water between bright banks gives mixed pixels in the 20 m short-wave infrared band, and the
  Ras Al Khor tidal flats are wet in some scenes and dry in others. Read its trend, not single years.
- Three Sentinel-2 scenes in `scenes.csv` could not be read from the archive when the data was built and were left
  out of their years (they are marked `skipped` in the `note` column): one each in 2017, 2019 and 2020. Each year
  still combines more than 25 scenes.
- **Do not compare the length of the line between years.** The 2026 line is 914 km long and the 2025 line 824 km, 11%
  more. About 10 km of it is Naïa Island and about 12 km the building of Palm Jebel Ali; most of the rest is a more
  jagged edge of the same shore. The World's islands gained 13 km of line with almost the same land, 6.90 km² against
  6.86. A line drawn from 10 m pixels grows with every pier, barge and wet pixel it follows; the land area does not.
- This is not a survey. For legal or engineering uses, ask the land and municipal authorities for their surveyed lines.

## Rebuild

```bash
pip install -r scripts/requirements.txt
python scripts/build.py scenes      # optional: search the archives again and rewrite scenes.csv
python scripts/build.py run         # downloads (a few GB, cached in ./cache), writes coastline/*.geojson
python scripts/build.py areas       # writes land_added.csv
python scripts/render.py rings      # pictures
```

A new year: add it to `scenes.csv` with `build.py scenes --years 2027`, then `run --years 2027` and `areas`.
