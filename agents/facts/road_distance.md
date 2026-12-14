# road_distance.py: driving distance and time to towns, motorway junctions and stations

For the "situation" or "communications" paragraph. Gives driving km and minutes from the site to:

- places you name
- the nearest towns, motorway junctions and railway stations

## Use

```
python -m agents.facts.road_distance --lat 53.789 --lon -2.248
python -m agents.facts.road_distance --postcode "PR3 1AA" --to Preston --to Lancaster --nearest 2
python -m agents.facts.road_distance --en 352000 432000 --to "PR1 2HE" --to "53.757,-2.703" --no-nearest
```

`--to` takes any of these, and can be repeated:

- a place name: OS Open Names via postcodes.io `/places`. Of the settlements with that name, the one nearest the site is used.
- a postcode: its centroid.
- a `lat,lon` point.

The tool also finds the nearest N towns or cities, motorway junctions and railway stations from OpenStreetMap (default N = 3). `--no-nearest` turns this off.

Exit code: 0 = ok or partial, 2 = unavailable, 3 = not_found.

## Sources and method

- **Routing:** the free public OSRM demo server, `router.project-osrm.org/table/v1/driving`. It uses OpenStreetMap roads with the car profile.
  - One table request per run.
  - At most 1 request a second, with retry on HTTP 429.
  - Answers are cached for 30 days under `output/cache/road_distance/`. Each record keeps its retrieved date. `osrm_cached: true` shows when the cache was used.
  - Times are **free-flow, with no traffic**. Real peak times are longer.
- **Destinations:**
  - Towns, stations and motorway junctions come from OpenStreetMap via Overpass (ODbL).
  - Heritage, light-rail and subway stations are dropped.
  - Each junction is labelled with its motorway number and junction number, for example "M65 J11 (Whittlefield Interchange)".
- **Junctions:** the OSM junction node is the point where the off-slip leaves the carriageway. Routing to it would add a run along the motorway. So the tool follows the off-slip, through up to four link ways, to where it meets a non-motorway road, and routes there (`route_to` in the output).
- **Warnings:** a route that is more than 3 times the straight line (and more than 5 km longer) is flagged. A destination snapped more than 300 m to the nearest road is also flagged. Either warning makes the status `partial`.

  The usual cause is snapping at a grade-separated junction: the roundabout sits over the motorway, and the point snaps to the motorway underneath. Check flagged figures on a map.
- **Fallback:** when OSRM cannot be reached, the tool uses the straight line x 1.3 at 50 km/h. The method is marked `straight_line_estimate`, with the reason.

  **OS Open Roads routing is not implemented.** Building a routable graph from the OS Open Roads tile (as road_class.py downloads it) is possible but was not done. The fallback is straight-line only, and is flagged as such.

## Output (one destination)

```json
{"name": "M65 J11 (Whittlefield Interchange)", "kind": "motorway_junction", "straight_line_km": 1.51,
 "driving_km": 1.5, "driving_min": 3, "method": "osrm",
 "source": "OSRM demo server (OpenStreetMap roads, car profile, free-flow: no traffic)",
 "location_source": "OpenStreetMap via Overpass (ODbL)", "retrieved": "2026-12-11",
 "route_to": {"lat": 53.798, "lon": -2.251, "basis": "local-road end of the off-slip (OSM)"}}
```

## Limits

- The OSRM demo server is best-effort and has no service guarantee. Do not loop it.
- Junction access can still be wrong where the slip-road end snaps to the motorway. Such cases are flagged.
- A town's location is its place node (the centre point), not the high street or the station.

## Live test (11 Dec 2026, Lancashire)

| Origin | Examples |
|---|---|
| Burnley | Preston 40.0 km / 32 min; M65 J11 1.5 km / 3 min; Burnley Central station 0.8 km |
| Near Warton | Kirkham 3.9 km / 9 min; M55 J3 4.6 km / 9 min; Kirkham and Wesham station 3.8 km |
| Garstang | Lancaster 18.8 km / 23 min; M6 J33 11.0 km / 12 min; M6 J32 flagged (33.7 km, motorway-to-motorway junction) |

Tests: `python tests/test_facts_road_distance.py` (invented data, no network).
