# site_facts: every public-data fact for a site in one call

`agents/facts/site_facts.py` locates a site, then runs each fact reader in `agents/facts/` that applies. It returns a short bundle that the morning run (or another model) can use to answer questions such as "Is the site in a flood zone?" or "Is there a right of way across it?".

It uses each reader's own API and does not re-implement any of them. `title_reader` (needs a PDF) and `answers_check` are not run.

## Use

```python
from agents.facts.site_facts import site_facts
b = site_facts(postcode="ZZ9 9ZZ")                     # or address=..., lat=..., lon=..., polygon=...
```

```
python -m agents.facts.site_facts --postcode "ZZ9 9ZZ"
python -m agents.facts.site_facts --lat 53.9 --lon -2.6 --timeout 150
python -m agents.facts.site_facts --polygon "352000,432000;352050,432000;352050,432040"   # BNG or lat,lon pairs
  options: --only flood|coal|prow|road_class|road_distance|mod|register|article4|designations|land|
           surface_water|parcels|amenities|epc|population|neighbours|aerodromes|radon|moorland|council|cs_targeting
           (repeatable; designations onwards are in site_layers.py)  --cache DIR  --out FILE
```

Inputs: `postcode`, `address`, `lat`/`lon`, `polygon` (list of `(lat, lon)` or BNG `(e, n)` pairs, or a `"a,b;c,d;..."` string), `timeout_s` (overall deadline, default 90), and `cache` (the OS Open Roads cache folder for `road_class`). The exit code is 0 when the site was located and 2 when it was not.

## What runs

1. **Locate.** A polygon or a lat/lon point is used as given (confidence high). Otherwise `locate_site.locate()` uses the address and postcode. A postcode centroid or a weak address match is marked as **approximate**. When `locate` finds nothing, the site falls back to the road named in the address (if OpenStreetMap has it) or the centre of the postcode district (if the full postcode is unknown). `located.sure` is false for every approximate location.
2. **Local authority.** This comes from `locate_site` admin areas, or from `postcode_at.reverse()` when a point is given.
3. **Readers in parallel.** Each reader runs in its own daemon thread with its own time limit (30 s; 40 s for the council register; 60 s for the two EA flood checks), inside the overall deadline. A reader past its limit goes to `failed` and the rest are kept. The site_layers readers are listed in `site_layers.py`.
   - `surface_water.check_site`: flood zone and surface water risk. It reads the polygon, or a 50 m circle round the point (100 m when approximate).
   - `coal.lookup`
   - `prow.lookup`
   - `road_class.lookup`
   - `road_distance.lookup`: towns, motorway junctions and stations.
   - `mod_safeguarding.lookup`
   - `council_register.search`: searches by postcode, using the district's council. Ribble Valley also matches by distance.
   - `council_register.planning_data_fallback`: Article 4 directions.

## Output

```json
{"located": {"lat": .., "lon": .., "easting": .., "northing": .., "how": "postcode centroid (approximate)",
             "confidence": "low", "approximate": true, "warnings": [..]},
 "facts":  [{"topic": "Flood risk (rivers and sea)", "text": "...", "source": "<dataset>, <URL>, retrieved <date>",
             "confidence": "high|medium|low"}],
 "failed": [{"topic": "Distance to nearest towns", "reason": "timed out after 90 s"}],
 "seconds": 90.0}
```

- Each `text` is one or two plain sentences and makes sense on its own.
- When the location is approximate, every text ends with a warning. Confidence is then at most medium. It drops to low for facts that depend on the exact position: flood risk, rights of way, road class and Article 4.
- If a reader raises, fails or misses the deadline, it is added to `failed` and the other readers carry on. The function never raises for data or network problems. It raises `ValueError` only when no input is given or a polygon is bad.
- The source data has no free layer for listed buildings, conservation areas or national landscapes, so no facts are given for these. The MOD safeguarding check is "not determined" plus nearby OSM features (see `mod_safeguarding.md`).

## Timing

The readers run in parallel, and each has its own limit, so a run takes about a minute at most. In a live run on 14 Dec 2026, `road_distance` took about 105 s on its own because the Overpass query is slow; it now fails at 30 s with "timed out after 30 s (its own limit)" and the other facts are kept.

## Tests

`python tests/test_site_facts.py`: every reader is monkeypatched, uses invented places, and makes no network calls. Output is PASS/FAIL lines and ends with ALL PASS.
