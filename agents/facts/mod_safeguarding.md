# mod_safeguarding.py: MOD and aerodrome safeguarding, military explosives storage

## The short answer: no free official machine-readable source

Official safeguarding zones are drawn on maps issued to each local planning authority (LPA). They cover:

- safeguarded aerodromes
- technical sites (radar and similar)
- military explosives storage areas

The maps are issued under the Town and Country Planning (Safeguarded Aerodromes, Technical Sites and Military Explosives Storage Areas) Direction 2002 (ODPM Circular 01/2003). As at 11 Dec 2026, no free national dataset of these zones exists.

- planning.data.gov.uk defines the datasets `safeguarded-aerodrome`, `safeguarded-military-explosives-site` and `public-safety-zone-around-airport`. All three hold **0 records**.
- data.gov.uk lists only a handful of council layers (Stockport, Gosport, Carlisle and others). None is national. The Lancashire entry ("Blackpool Aerodrome Safeguarding (2006)") has no downloadable resource.
- The MOD does not publish its safeguarding maps as open data. It publishes guidance only.
- The CAA publishes aerodrome licences as web pages and PDFs, not as a spatial dataset.

So the tool returns **`unavailable`** for each official zone, with the manual check to do. It never returns "no" for these zones. It returns "no" only if a dataset holds records and none of them covers the site.

## What the tool does

1. **Official (planning.data.gov.uk).** Reads the record count of each dataset. If the dataset holds records, it asks which of them cover the site. As each dataset gets populated, answers start to come through with no code change.
2. **Nearby features (indicative only).** Lists features from OpenStreetMap (via Overpass) within the screening radius, with straight-line distance:
   - aerodromes, heliports and helipads
   - military land, ranges, bunkers and ammunition sites

   This is screening only. A farm strip near the site does not mean the site is in a safeguarding zone. A military aerodrome or major airport within 13 km usually does.
3. **Manual checks.** These are always listed:
   - the LPA's safeguarding map or constraints layer
   - GOV.UK MOD safeguarding: https://www.gov.uk/government/publications/wind-farms-ministry-of-defence-safeguarding
   - Circular 01/2003: https://www.gov.uk/government/publications/safeguarding-aerodromes-technical-sites-and-military-explosives-storage-areas
   - CAA licences: https://www.caa.co.uk/licences-and-other-approvals/
   - UK AIP: https://nats-uk.ead-it.com/cms-nats/opencms/en/Publications/AIP/

## Use

```
python -m agents.facts.mod_safeguarding --lat 53.77 --lon -2.90
python -m agents.facts.mod_safeguarding --en 343000 428000 --radius 20000
python -m agents.facts.mod_safeguarding --postcode "PR4 1AA"
```

`--radius` sets the screening radius for nearby features. The default is 15 km (the bird-strike zone is about 13 km). Helipads are searched within 5 km only.

Status:

- `ok`: every official dataset answered.
- `partial`: some official datasets answered, or only the OSM screening worked. In practice this is the usual result today.
- `unavailable`: nothing answered.

Exit code: 0 = ok or partial, 2 = unavailable.

Overpass is often at capacity. The tool tries four mirrors with backoff (waits of 0, 8, 20 and 45 s) before it gives up.

## Live test (11 Dec 2026, Lancashire)

| Location | Official zones | Nearest indicative features |
|---|---|---|
| Near Warton (53.77, -2.90) | unavailable (all 3) | Warton Aerodrome 3.0 km, military land 2.7 km, range 5.6 km |
| Burnley | unavailable (all 3) | helipads 4.7 km, nothing military within 7 km |
| Garstang | unavailable (all 3) | several small airfields 5.6-10 km, MOD Inskip 9.3 km |

Tests: `python tests/test_facts_mod_safeguarding.py` (invented data, no network).
