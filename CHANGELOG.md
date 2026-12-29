# Changelog

## v1.1.2 (29 December 2026)

- Calculate both area columns in whole square metres and round directly to 0.01 km², with ties to even.
  In `land_added.csv`, 48 values in 45 of 624 rows change by 0.01 km². The whole-box change since 1984
  stays the same in every year. The masks, shoreline files, zones, scene selection and column names are unchanged.
- Rebuild the Landsat chart and add regression checks for the two 10 m totals, subtraction and exact ties.
  The [previous table](https://github.com/taza-ae/dubai-coastline/blob/v1.1.1/land_added.csv) remains available.

## v1.1.1 (24 December 2026)

No change in the lines or the tables.

- METHOD.md: why the length of the shoreline should not be compared between years (914 km in 2026 against 824 in 2025, with
  almost the same land), and a check that the figures in the text match the files.
- A check that every file names the same release.

## v1.1.0 (24 December 2026)

- New zone `naia-island` (Naïa Island, off Jumeirah) in `zones.geojson` and `land_added.csv`: 52 new rows. The rows of
  the other zones and of the whole coast are the same as before.
- METHOD.md: the gap between Landsat and Sentinel-2 is 6–16 km² over the whole coast, not 10–13, and the two sensors
  agree on the direction of 4 of the 9 yearly steps.
- `scenes.csv`: the satellite Sentinel-2C is spelled one way throughout.
- `scripts/check.py` checks the tables, the shorelines and the scene list against each other on every push.

## v1.0.1 (17 December 2026)

- First release archived on Zenodo, with a DOI. No change in the data.
- README: short FAQ, BibTeX, links to the editions on other platforms and to the rest of Taza's open data. No data
  changed.
- New cover and share picture.
- `figures/`: three SVG maps (the coast in 1984 and 2026, Palm Jumeirah 2001–2026, Palm Jebel Ali 2003–2026) and an SVG
  chart of land added since 1984, plain and unbranded for encyclopaedias, CC BY 4.0; `figures/build_chart.py` rebuilds the chart.
  No data changed.
- `figures/`: five more SVG maps (The World 2003–2026, Dubai Islands 2004–2026, Dubai Water Canal 2012 and 2026,
  Dubai Creek extension 2004–2026, Jebel Ali Port 1990–2026), same style and licence. No data changed.

## v1.0.0 (14 December 2026)

First release.

- `coastline/<year>.geojson` for 1984 and 1986–2026 (1985 has no clear scene): Landsat 4, 5, 7 and 8 to 2016,
  Sentinel-2 from 2017.
- `land_added.csv`: land added per zone and year against 1984, Landsat for every year (Landsat 7, 8 and 9 from 2017)
  and Sentinel-2 from 2017.
- `zones.geojson`: ten named zones.
- `scenes.csv`: 1,209 scenes.
- `checks/`: the shoreline over true-colour composites for 1984, 1990, 2000, 2010, 2017 and 2026.
- Pictures: tree rings, Palm Jumeirah and whole-coast animations.
- `scripts/build.py` and `scripts/render.py` rebuild everything from the public archives.
