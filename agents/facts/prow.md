# prow: public rights of way near a site

Answers "is there a public footpath, bridleway or byway across or near this site, and is it on the definitive map?" It uses the highway authority's own layer where a free one exists. Elsewhere it falls back to OpenStreetMap, and every OSM route is flagged **not definitive**.

Why it exists: a right of way across a yard or beside a building affects Class Q and Part 6 access, design, diversion orders and value. Blind tests had no tool for it.

## Usage

Run from the `emailsync` folder. Output is JSON on stdout. Add `--out FILE` to save it too. Put client material only under `output/blindtests/`, which git ignores.

```
python -m agents.facts.prow --postcode "ZZ9 9ZZ" [--radius 250]
python -m agents.facts.prow --lat 53.9 --lon -2.6
python -m agents.facts.prow --en 352000 432000
python -m agents.facts.prow --polygon "352000,432000;352050,432000;352050,432040"   # BNG site edge
python -m agents.facts.prow --geojson site.geojson
  [--authority lancashire|ydnpa|north_yorkshire|blackburn|blackpool] [--no-osm] [--allow-download] [--cutoff YYYY-MM-DD]
```

- The location gives the district (postcodes.io), and the district gives the authority. Use `--authority` to force one.
- A postcode gives only the centroid. Rural postcodes can be hundreds of metres out, so use `--polygon` or `--en` for the site.
- Distances run from the site edge to the mapped line. A distance of 0 means the route crosses the site or lies inside it.
- The exit code is 0 when the status is `ok` and 2 otherwise.

From Python: `from agents.facts import prow; prow.lookup(geom, radius, latlon, district)`. These functions are pure (no network): `parse_arcgis_features`, `lancs_route`, `ydnpa_route`, `nyc_route`, `osm_route`, `rank_routes`, `summarise` and `authorities_for`.

## Output

- `status`:
  - `ok`: official routes were found.
  - `not_found`: every official layer answered and none has a route within the radius.
  - `partial`: there is no official layer, or it failed, and OSM routes are shown.
  - `unavailable`: there is no official answer and no OSM route.
- A missing layer never gives `not_found`. If one authority layer failed, the status is `unavailable`, or `ok` with a `warning`.
- `routes`: the official routes, nearest first. Each has:
  - ref, type, distance_m and crosses_or_inside_site
  - `definitive`: True or False from LCC; None where the layer does not say
  - `source` (dataset, URL, retrieved date, official, and the layer's last edit date)
- Lancashire routes also have parish, district, public status, DMMO status and link, temporary closure, start, end and edit dates, and `flags`. The flags mark a route that is not on the definitive map, a live or closed modification order, an end date and a closure.
- `legal_orders` (Lancashire only): applications for modification or diversion orders within the radius. A live DMMO means the map may change.
- `osm_routes` (fallback only): each has `definitive: false` and a warning.
- `authorities`: the status of each layer queried, with the reason and fallback when it is unavailable.
- `summary`: the nearest route, the routes that cross, the count, and `any_not_definitive`.

## Sources and coverage (live, 11 Dec 2026)

| Area | Source | State |
|---|---|---|
| Lancashire (12 districts) | LCC open data ArcGIS `Public_Rights_of_Way` (EPSG:27700), the working copy of the definitive map. Also `PROW_Applications_for_Legal_Orders` (646 records). | **works**. Tested at public sites in Preston and Lancaster districts. Routes, distances and a live DMMO were returned. The layer was edited the same day. |
| Yorkshire Dales NP | YDNPA ArcGIS `ProW_within_the_Yorkshire_Dales` (route number and designation). Queried for North Yorkshire and Lancaster district points. | **works**. The layer was last edited Sep 2024. It covers the park only: Settle town, for example, is outside it. |
| North Yorkshire Council (Craven outside the park) | Monthly OGL shapefile from hub.datanorthyorkshire.org (Dec 2026 release, 6.8 MB) | **partial**. It is fetched only with `--allow-download` and cached under `output/cache/prow/`. The reader is unit-tested but not yet run live, because it needs Maxwell's OK to download. Without the flag the status is `unavailable` / `download_needed`, and OSM is used. The council's ArcGIS layer is only reachable through a map-viewer proxy, which the tool does not use. |
| Blackburn with Darwen | No free layer found | **unavailable**, and OSM is used (tested: 5 bridleways near a public site, all flagged). Ask the council for a definitive map extract. |
| Blackpool | No free layer found (the INSPIRE WFS server timed out) | **unavailable**, and OSM is used. Blackpool is mostly urban, and OSM often has no route there. |
| Fallback everywhere | OpenStreetMap through Overpass mirrors (ODbL). It finds ways tagged `designation=public_footpath`, `public_bridleway`, `byway_open_to_all_traffic` or `restricted_byway`, or tagged `prow_ref`. | **works when Overpass is not busy**. Mirrors often return 504 errors or HTML pages, so the tool tries each mirror in two rounds. |

## Limits

- The legal record is the sealed definitive map and statement. Online layers lag behind orders, and an LCC `DEFINITIVE=N` line may still be a public right of way, or may be awaiting a claim.
- The cutoff cannot be applied. The layers show today's network, so check the start and edit dates on any route that matters.
- Path widths are rarely recorded (0 in LCC means unknown), and distances are measured to the centreline.
- Unrecorded rights, permissive paths and access land are not covered. The LCC open data also has `Access_Land` and `CRoW_Act_2000_Access_Layer` if needed.
- OSM is volunteer data. It is a pointer, never evidence.

## Tests

`python tests/test_facts_prow.py`. These tests use invented data and faked network calls. They cover parsing, distances, flags, ranking, the status logic, the download gate and the shapefile reader.
