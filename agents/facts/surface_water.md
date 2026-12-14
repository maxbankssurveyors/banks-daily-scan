# surface_water.py: flood risk across the whole site

Reports the **worst** Environment Agency surface water band that touches the land, and the share of the site in each band. Also reports the worst Flood Map for Planning zone (rivers and sea) and its share. Both are read over the whole site polygon, not at the address point.

Why: three valuations in a row missed HIGH surface water risk. Only the address point, or a street-scale view, was read. Surface water risk is patchy (a ditch, a hollow, a yard corner). A point check misses it.

## Use

Run from the `emailsync` folder. Output is JSON on stdout. Add `--out file.json` to save it too.

```
python -m agents.facts.surface_water --en "352000,432000;352080,432000;352080,432060;352000,432060"
python -m agents.facts.surface_water --latlng "53.79,-2.70;53.791,-2.70;53.791,-2.698"
python -m agents.facts.surface_water --geojson site.geojson         # Polygon/MultiPolygon/Feature, WGS84 or BNG
python -m agents.facts.surface_water --point 53.79,-2.70 --radius 60
python -m agents.facts.surface_water --point-en 352000,432000 --radius 60
python -m agents.facts.surface_water --bbox-en 352000,432000,352200,432150    # title plan bounding box
python -m agents.facts.surface_water --os-sheet SD5329NE              # whole title-plan sheet (screening only)
python -m agents.facts.surface_water --drawing "0,0;40,0;40,25;0,25" --control "0,0=352000,432000;40,0=352040,432000"
python -m agents.facts.surface_water --drawing "0,0;40,0;40,25" --origin-en 352000,432000 --scale 1 --rotation 10
python -m agents.facts.surface_water --postcode "PR1 1AA" --radius 50 # centroid only: flagged approximate
```

Options:
- `--address-point LAT,LNG` also shows the point-only reading, so the report can show the difference.
- `--buffer 25` (the default) reports how far each worse band lies outside the boundary. Land outside the boundary never counts as on site. Use `--buffer 0` to turn this off.
- `--no-flood-zone` and `--no-surface-water` skip one of the two checks.
- `--spacing M` sets the sample grid in metres. The default is automatic: at most 40,000 points, never finer than 0.5 m.

Exit code: 0 = ok or partial, 2 = unavailable, 3 = not_found.

In Python:

```python
from agents.facts import surface_water as sw
site = sw.site_from_geojson(gj)                    # or site_from_en / site_from_latlng / site_from_point
site = sw.site_from_drawing(pts, control=[((0, 0), (352000, 432000)), ((40, 0), (352040, 432000))])
site = sw.site_from_title_plan_bbox(min_e, min_n, max_e, max_n)
result = sw.check_site(site, address_point_latlng=(lat, lng))
```

Pure helpers (no network): `wgs84_to_bng`, `bng_to_wgs84`, `gridref_to_en`, `os_sheet_bbox`, `drawing_to_en`, `polygon_from_bbox`, `classify_area`, `rings_intersect`, `polygon_distance`, `nearby_bands`, `parse_wkt_multipolygon`.

## Getting the site polygon (best first)

1. **The red line as coordinates.** Use a GeoJSON from a drawing or GIS, or E/N points (`--en`).
2. **A drawing in local units.** Use `--drawing` with two control points whose E/N you know, such as two corners read off the OS base. Scale and rotation are solved from them.
3. **The INSPIRE polygon** from planning.data.gov.uk `title-boundary`. First check it is the subject title: match its shape to the title plan. Unregistered land has no INSPIRE polygon, so never take a neighbour's.
4. **The title plan's bounding box** (`--bbox-en`) or OS sheet (`--os-sheet`). These cover more than the title, so a hit must be checked against the red line.
5. **Postcode centroid + radius.** Screening only: the result is flagged with `position_uncertainty_m`.

## What the output means

- `surface_water.worst_band`: `high` / `medium` / `low` / `very low`. It comes from an exact polygon overlap test, so a strip narrower than the sample grid still counts.
- `surface_water.shares`: fraction of the site area in each band, sampled on a grid. A point takes the worst band covering it.
- `surface_water.touches`: which bands overlap the site at all.
- `surface_water.nearest_m`: distance from the boundary to each band, within the buffer. 0 means on the site.
- `centre_point_band`, `address_point_band`: point-only readings, shown for contrast. **Report the worst band, not these.**
- `flood_zone.worst_zone`: 1 / 2 / 3, with `shares` and `nearest_m`.
- Bands: High = more than 3.3% a year; Medium = 1% to 3.3%; Low = 0.1% to 1%; Very Low = under 0.1%. Very Low is land covered by no High/Medium/Low polygon. Flood Zone 1 is land outside the Zone 2/3 polygons.
- Every block has a `source` with the dataset name, the exact query URL, `dataset_page`, `retrieved` (UTC), the dataset's publication and revision dates from data.gov.uk, and `complete` (false if the page cap was hit).

Suggested report wording: "Surface water (EA RoFSW, read <date> across the whole title): highest band High (more than 3.3% a year) over about X% of the land, along <feature>; the rest Very Low."

## Sources

All are free, need no key, and are under the Open Government Licence.

| Use | Source | Interface |
|---|---|---|
| Surface water (primary) | EA Risk of Flooding from Surface Water, NaFRA2 (dataset `b5aaa28d-6eb9-460e-8d6f-43caa71fbe0e`), collection `rofsw`, field `risk_band` | OGC API Features `https://environment.data.gov.uk/geoservices/datasets/b5aaa28d-6eb9-460e-8d6f-43caa71fbe0e/ogc/features/v1/collections/rofsw/items` |
| Flood zones (primary) | EA Flood Map for Planning, Flood Zones 2 and 3 Rivers and Sea (dataset `04532375-a198-476e-985e-0579a0a11b47`), field `flood_zone` | OGC API Features, same pattern |
| Fallback 1 (both) | The same datasets | WFS 2.0 `.../geoservices/datasets/<id>/wfs` |
| Fallback 2 (surface water) | EA RoFSW extents 2024, **superseded** by NaFRA2 in Jan 2025 | ArcGIS Online FeatureServer `Risk_of_Flooding_from_Surface_Water_Extents` (layers 0/1/2 = 3.3% / 1% / 0.1%) |
| Fallback 2 (flood zones) | planning.data.gov.uk `flood-risk-zone`, an older copy (2023 entries) | `https://www.planning.data.gov.uk/entity.json` |
| Dataset dates | data.gov.uk CKAN `package_show` | `risk-of-flooding-from-surface-water3`, `flood-map-for-planning-flood-zones1` |
| Postcode (screening only) | postcodes.io | `https://api.postcodes.io/postcodes/<pc>` |

The tool asks the service for coordinates in the same system as the input: EPSG:27700 for BNG, CRS84 for lat/lng. Areas are measured in metres, so lat/lng input needs no local transform. The Helmert transform in this module (about 5 m accurate) is used only to label the centre point, for the coverage check, and for the planning.data fallback.

## Limits

- **England only.** If no surface water polygon lies within 1 km, the result is `not_found`, never "very low" or "Zone 1". This is usually because the site is outside England (Wales = NRW) or the location is wrong.
- Surface water is mapped on a 2 m grid with property-scale uncertainty. The EA says it is not for individual property decisions. Quote the band with the date read.
- The GOV.UK long-term flood risk service may describe "this area" around a property, not only the land inside the boundary. If a worse band lies just outside the boundary, the tool says so in `notes` and `nearest_m`. The report should then say which reading it gives.
- The EA revises datasets (for example, RoFSW revision 2026-11-10). A historic or retrospective valuation may need the band as it stood on the valuation date. Check `dataset_dates` against the cutoff.
- Flood zones cover rivers and sea only. They do not include surface water, groundwater or reservoirs, and they ignore defences.
- Very large sites (several km²) can hit the 40-page cap (`complete: false`, status `partial`). Split the site.
- Fallback data is older. In live tests, the planning.data copy missed a Flood Zone 2 strip that the EA service shows. Any fallback result is `partial` and must be confirmed on the EA site.

## Fallback and status

`status` is one of these:
- `ok`: primary EA data was read in full.
- `partial`: fallback data was used, the page cap was hit, or one of the two checks failed.
- `not_found`: no coverage, or the site was not located.
- `unavailable`: every source failed. The reason is given with `attempts` and a `manual_check` URL.

If the result is unavailable or not_found, read the EA services by eye over the whole red line:
- surface water: https://check-long-term-flood-risk.service.gov.uk/ (zoom to the plot, not the street)
- flood zones: https://flood-map-for-planning.service.gov.uk/ (draw the boundary for the free PDF)

Mark the fact `[check]` until it is read. Never write a band that was not read.

## Tests

- Unit tests use invented data only: `python tests/test_facts_surface_water.py` (pytest also works).
- Live checks (Dec 2026) used three blind-test valuation sites in South Ribble and Preston, plus public points in Wyre, Lancaster, Ribble Valley, Fylde, Chorley and Burnley, and one Welsh control. Case results are kept only in `output/blindtests/_facts_surface_water/` (git-ignored).
