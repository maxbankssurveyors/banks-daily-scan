# road_class: nearest roads and their official classification

Answers two questions: "what are the nearest roads to this site, and what is each one's official class?" and "is the site within 25 m of a trunk or classified road?" (Part 6 Class A.1(h), and other tests that use the same wording).

Why it exists: a blind test cleared A.1(h) because OpenStreetMap tagged the lane `highway=unclassified`. It was a C road. In OSM, `highway` describes how a road is used, not its legal class, so most C roads are tagged `unclassified`. This tool takes the class from the highway authority's data, as published by Ordnance Survey.

## Usage

Run from the `emailsync` folder:

```
python -m agents.facts.road_class --en 352000 432000                 # BNG point
python -m agents.facts.road_class --polygon "e,n;e,n;e,n;e,n"        # site edge in BNG (best)
python -m agents.facts.road_class --geojson site.geojson             # Point/Polygon, WGS84 or BNG
python -m agents.facts.road_class --lat 53.79 --lon -2.70            # WGS84 point (+/- 5 m)
python -m agents.facts.road_class --postcode "PR1 1AA"               # centroid only, +/- 100 m, screening only
  options: --radius 500 (m)   --allow-osm   --out result.json
```

Exit code 0 means `ok` or `partial`, 1 means `not_found` or `unavailable`, and 2 means bad input. Output is JSON on stdout. Progress messages go to stderr.

From Python:

```python
from agents.facts import road_class as R
res = R.lookup({"type": "Polygon", "coords": [(e1, n1), (e2, n2), ...]}, radius=500)
# pure core, no network:  R.assess(geom, links, source, radius, approx_m)
```

## Output

- `status`: one of `ok`, `partial` (OSM fallback only), `not_found` (no roads in the radius) or `unavailable` (no data could be had). `not_found` and `unavailable` always come with a `reason`.
- `roads[]`: the nearest roads within the radius, at most 8, one entry per road number or name. Each entry has:
  - `class`: one of `Motorway`, `A`, `B`, `C`, `Unclassified`, `Not Classified` or `Unknown`.
  - `official_class`: the raw OS value. OS uses `Classified Unnumbered` for a C road.
  - `road_number`, `trunk`, `classified` (true for Motorway, A, B, C or any trunk road), `name`, `function`, `form_of_way` and `os_link_id`.
  - `distance_centreline_m`: the distance from the site edge to the road centreline.
  - `distance_edge_estimate_m`: the centreline distance minus an assumed half-width, which is stated in `edge_assumption`.
  - `source`: the dataset, OS release version, URL, specification URL, 100 km tiles used, retrieval date, and `official: true`.
  - `name_hint`, only with `--allow-osm`: for an OS link that has no name, the name of the OSM way that matches it, with its own source and `official: false`. The class still comes from OS.
- `nearest_classified`: the nearest road where `classified` is true.
- `a1h_25m`: the 25 m test against `nearest_classified`.
  - `within_25m` is `yes`, `no`, `borderline` or `unknown`.
  - `yes`: even the centreline distance, plus any input uncertainty, is 25 m or less.
  - `no`: even the edge estimate, minus 10 m and minus the input uncertainty, is more than 25 m.
  - `borderline`: anything in between. Measure the building to the carriageway edge on site or on a scaled plan.
  - The test also gives its `caveats` and `source`.
- `input`: the geometry used, the position uncertainty, and how the input was converted.

## Sources

| What | Source | Notes |
|---|---|---|
| Road class, number, name, trunk flag, centreline | OS Open Roads, https://api.os.uk/downloads/v1/products/OpenRoads ([spec](https://docs.os.uk/os-downloads/products/transport-network-portfolio/os-open-roads/os-open-roads-technical-specification)) | Free under OGL. No key or sign-up. Updated twice a year; the release version, e.g. `2026-10`, is in every `source`. The tool range-reads only the 100 km tile it needs (e.g. `SD`, about 27 MB compressed, 175 MB unpacked) from the GB shapefile zip. |
| Cache | `output/cache/os_open_roads/<version>/<tile>_RoadLink.*` + `<tile>_meta.json` | Git-ignored. A new OS release is fetched automatically. If the API is down, the newest cached release is used. Override the location with `ROAD_CLASS_CACHE`. |
| Postcode to E/N | postcodes.io (ONS Postcode Directory) | Gives a centroid only. Flagged with +/- 100 m. |
| WGS84 to BNG | Helmert transform + Transverse Mercator, coded in the tool | About 2 m against postcodes.io E/N in Lancashire tests. Flagged with +/- 5 m. |
| Fallback only | OpenStreetMap via Overpass (overpass-api.de, then mirrors) | Never used for class. Gives name hints, and the `partial` result when OS data cannot be had. |

The OS licence line to quote: "Contains OS data (c) Crown copyright and database right."

## Limits

- **Centreline, not carriageway edge.** A.1(h) measures to the metalled portion. The true distance is shorter than `distance_centreline_m`. The edge estimate uses assumed half-widths: A 3.65 m, B 3.0 m, C 2.75 m, unclassified 2.5 m, motorway 11 m. Anything near 25 m comes back as `borderline`. A building set back just over 25 m therefore comes back `borderline`, never a clean `no`.
- **Point input is not the building.** Give the building footprint as a polygon when it is known. A farmstead GPS point or a postcode centroid is for screening only.
- **No C numbers.** OS Open Roads does not publish C-road numbers or USRNs. `Classified Unnumbered` is the C class. Quote the USRN from the highway authority's street gazetteer: for Lancashire, the Lancashire County Council highways map, or FindMyStreet (free view).
- **Unnamed links.** Some rural C roads have no name in OS Open Roads. Use `--allow-osm` for a flagged name hint, or name the road from the plan.
- **`Unknown` and `Not Classified`.** Mostly private or service roads and tracks, often a farm's own track. These are not classified roads for A.1(h).
- **Currency.** The data is only as current as the last OS release, which is twice a year. A reclassification after that release will not show. The release version is in the output. To respect a blind-test cutoff, check that the version is not later than the cutoff.
- **OS Open USRN** is not used. It is a single 300 MB GB file and carries no class.

## Fallback order

1. OS Open Roads, latest release.
2. OS Open Roads, newest cached release (the `source.version` shows which).
3. With `--allow-osm` only: OSM roads, `status: partial`, every road `class: unverified`, and `a1h_25m.status: unavailable`. Never use this to clear A.1(h).
4. Otherwise `status: unavailable` with the reason. The drafter writes `[check]` and asks the surveyor to confirm the class with the highway authority (Lancashire: LCC highways) and to measure on site.

## Tests

- `python tests/test_facts_road_class.py`: 17 checks on invented data, with no network. The checks cover tiles, the coordinate transform, distances, the class mapping, the yes/no/borderline verdict, not_found and unavailable, the OSM fallback and name hints, a synthetic shapefile, the zip range reader and the offline cache.
- The live runs against real sites in Fylde, West Lancashire, Wyre, Ribble Valley, Lancaster and Preston are kept in `output/blindtests/road_class_live/` (git-ignored).
