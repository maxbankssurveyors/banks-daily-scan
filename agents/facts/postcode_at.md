# postcode_at.py: postcode at a point, and point for a postcode

Source: **postcodes.io**, a free service with no key, serving the ONS Postcode Directory (OGL).

Every answer carries the source, the query URL and the date retrieved.

## Use

```
python -m agents.facts.postcode_at --lat 53.789 --lon -2.248             # reverse: nearest 5 within 500 m
python -m agents.facts.postcode_at --en 383700 432500 --limit 3 --radius 1000
python -m agents.facts.postcode_at --postcode "bb11 1ha"                 # forward
```

**Reverse lookup** returns the nearest live postcode centroids, each with:

- distance in metres
- position quality (the ONSPD quality code and its meaning)
- district, county, ward, parish and constituency

If nothing is found within the radius, the tool retries once at 2,000 m (the postcodes.io maximum) and adds `widened_from_m`. Rural sites need this. `--no-widen` turns it off.

**Forward lookup** returns the latitude/longitude, eastings/northings, quality and areas. If the postcode has been terminated, the status is `not_found` with `terminated: true` and the termination date.

Exit code: 0 = ok, 2 = unavailable, 3 = not_found.

## Caution

A postcode position is a **centroid**: the mean of its delivery points. A site can lie nearer another postcode's centroid than its own. The nearest centroid is a lead, not proof. Confirm the postcode against the title, a council tax or VOA record, or Royal Mail's address finder.

## Live test (11 Dec 2026, Lancashire)

| Point | Nearest | Distance |
|---|---|---|
| Burnley (53.789, -2.248) | BB11 1HA | 35.7 m |
| Rural point near the Fylde coast | (rural postcode) | 533 m (widened from 500 m) |
| Garstang (53.90, -2.77) | PR3 1RB | 219 m |

Forward lookup of `BB11 1HA` returned the centroid. A terminated postcode returned `not_found` with `terminated: true`.

Tests: `python tests/test_facts_postcode_at.py` (invented data, no network).
