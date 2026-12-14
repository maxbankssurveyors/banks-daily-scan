# locate_site — find the actual site, not the postcode centroid

`agents/facts/locate_site.py` returns the best point for a site, the HMLR INSPIRE title polygon under it, a confidence and the method used. Every value carries its dataset, URL and date read. Free sources only, no keys, no sign-ups.

Why: a rural postcode centroid can be 1 km or more from the land, and every location-based fact (flood zone, designations, ALC, road class) inherits the error.

## Usage

Run from the `emailsync` folder.

```
python -m agents.facts.locate_site --dir path/to/inputs --postcode "ZZ9 9ZZ"
python -m agents.facts.locate_site --address "Example Farm, Sample Lane, Exampletown" --postcode "ZZ9 9ZZ"
python -m agents.facts.locate_site --file plan.pdf --file form.pdf
python -m agents.facts.locate_site --text "Grid reference SD 12345 67890"
python -m agents.facts.locate_site --en 312345 467890            # or --point 53.80,-2.70
python -m agents.facts.locate_site --uprn 100000000000 --uprn-csv osopenuprn_YYYYMM_csv.zip
python -m agents.facts.locate_site ... --inspire-gml Land_Registry_Cadastral_Parcels.gml
python -m agents.facts.locate_site ... --offline --no-polygon --brief --out result.json
```

- Exit code: 0 found, 2 not found or unavailable.
- `--brief` drops the candidate list and the polygon WKT.
- `--offline` makes no network calls; it reads documents and local files only.
- From Python: `from agents.facts.locate_site import locate` then `locate(address=..., postcode=..., files=[...], texts=[...])`. This returns the same dict as the CLI.

### Output (JSON)

| Key | Meaning |
|---|---|
| `status` | `found`, `not_found` (looked, nothing there) or `unavailable` (could not look, e.g. no inputs) |
| `method` | `point_given`, `document_en`, `document_ngr`, `uprn`, `document_latlon`, `rpa_parcel`, `address_geocode`, `postcode_centroid` |
| `confidence` | `high`, `medium`, `low` (see below) |
| `point` | `lat`, `lon` (WGS84), `easting`, `northing` (OSGB36), `precision_m`, `raw` text matched, `context`, `supporting` (how many mentions agree), `distance_from_postcode_m`, `source` |
| `polygon` | `inspire_id`, `wkt`, `crs`, `area_m2`, `contains_point`, `start_date`, `source` (entity URL, query URL, entry date) |
| `other_polygons` | further polygons returned for the same point |
| `admin` | council, ward and parish from postcodes.io (the postcode is good for these, not for position) |
| `candidates` | every location found, with source file and page, so a person can check the choice |
| `warnings` | things a surveyor must check (spread of locations, parcel not site, far from postcode) |
| `errors` | each step that failed: `step`, `status` (`not_found` / `unavailable`), `reason`, URL |

Every `source` has `dataset`, `url` (or `file` and `page`) and `retrieved` (run date). Document sources also carry `file_modified`.

## Order of evidence and confidence

The best candidate wins on confidence first, then on method. The order is: point given, document E/N, document grid ref, UPRN, document lat/lon, RPA parcel, address geocode. The postcode centroid is used only when nothing else is found.

| Method | How | Confidence |
|---|---|---|
| Point given | `--en` / `--point` from the surveyor | high |
| Document E/N | "Easting (x) … Northing (y) …" on application forms; "E: … N: …"; "312345/467890" next to easting/northing words | high (labelled) / medium (slash pair) |
| Document grid ref | `SD 12345 67890`, `SD1234567890`, `SD 1234 5678`, `SD 123 678` | high to 10 m, medium to 100 m, low coarser |
| UPRN | `UPRN: n` in a document or `--uprn`, looked up in a local OS Open UPRN file | high |
| RPA parcel | `SD1234 5678` / `SD12345678` in RLE1, SFI, CS or capital-grant papers | medium; it shows the holding, not necessarily the site |
| Address geocode | OSM Nominatim, from the full address down to shorter forms. The search is boxed to 3 km round the postcode. Every word of the property name must match, and so must the house number | medium (building, farm or house within 1.5 km of the postcode), else low |
| Postcode centroid | postcodes.io | low, always warned |

Extra rules:
- **RPA parcel IDs are not grid refs.** `SD1234 5678` is sheet SD1234 plus the parcel centroid (56, 78) in tens of metres, so it is E 312565, N 434785. Read as a grid ref it would be 22 km away. A compact 4+4 reference is read as a parcel unless "grid ref", "NGR" or similar labels it. The other reading is given in `ambiguous`.
- **Heritage and ecology tables** list features with "0.45km NE" or HER/MLA numbers beside a grid ref. These are flagged `nearby_feature` and never chosen.
- **Road-only OSM matches** are flagged `road_only` and never chosen over the centroid.
- **Several mentions:** candidates within 250 m of each other agree. The largest group wins, and a spread is warned.
- A point more than 3 km from the postcode centroid is warned. A point more than 10 km away is cut from high to medium.
- A point with precision of 100 m or coarser gets a warning that the polygon may be a neighbour's.

## Sources

| Source | Used for | URL | Notes |
|---|---|---|---|
| Documents in the job inputs | E/N, grid refs, parcels, UPRNs, lat/lon | local files (PDF via PyMuPDF or pypdf, DOCX tables included, TXT/MD/EML/HTML) | Scanned PDFs have no text layer: nothing found. Read the plan by eye (SOURCES.md §9). |
| HMLR INSPIRE Index Polygons via planning.data.gov.uk | Title polygon under the point | `https://www.planning.data.gov.uk/entity.json?dataset=title-boundary&longitude=…&latitude=…` | Live, no key. Polygon and INSPIRE ID only: no title number, no owner. |
| HMLR INSPIRE GML (per council, free) | Same, offline | `https://use-land-property-data.service.gov.uk/datasets/inspire/download` | Pass with `--inspire-gml`. Not downloaded by the tool. |
| OS Open UPRN (free, OGL) | UPRN to point | `https://www.ordnancesurvey.co.uk/products/os-open-uprn` | Whole-GB CSV, about 600 MB, read from CSV or zip with `--uprn-csv`. Not downloaded by the tool. It has **no addresses**, so it needs a UPRN. |
| OSM Nominatim (ODbL) | Address or named farm to point | `https://nominatim.openstreetmap.org/search` | 1 request a second, at most 5 queries per run. Many farms and house numbers are not in OSM. |
| postcodes.io (ONS, OGL) | Centroid and admin areas | `https://api.postcodes.io/postcodes/<pc>` | Falls back to terminated postcodes. |

## Limits

- **BNG to WGS84 uses the Helmert transform, accurate to about 5 m.** That is good enough to pick a parcel or a constraint layer, but not for setting out. OSTN15 is not used.
- **An address alone rarely gets better than the centroid in rural Lancashire.** OSM lacks most farm names and house numbers. OS Open UPRN has no address text, so it needs a UPRN. The EPC register now needs an account, so the tool does not look UPRNs up from an address.
- **RPA parcel points show a field in the holding.** A farm's papers list many parcels, and the most-mentioned parcel is not always the site. Treat the point as "medium: confirm".
- **The INSPIRE polygon is the registered extent around the point**, often a whole farm title of 10 to 20 ha. It is not the red line. Unregistered land, roads and rivers return `not_found`.
- **Documents can name other land.** Examples are a previous application, an SFI agreement for the whole holding, or a flood map grid square. Check `candidates` and `warnings`.
- **Cutoffs:** the tool does not filter documents by date. Pass only the files allowed before the case cutoff. The INSPIRE `start_date` is reported so later titles can be spotted.

## Fallback

When the result is `postcode_centroid` / `low`, or `not_found`:
1. Ask the surveyor for a grid reference or a marked plan. Ask the client to mark the land on a map or send the title plan (SOURCES.md §1).
2. Until answered, mark every location-based fact `[check — site not located]`.
3. When a grid ref arrives, re-run with `--en` or `--text`.

## Tests

`python tests/test_facts_locate_site.py` runs on invented data only, with a fake network. It covers parsing, RPA parcels against grid refs, coordinate round trips, WKT and GML polygons, the UPRN CSV and zip, choosing the point, every error and fallback path, and the CLI.

Live runs (Dec 2026) used real Lancashire job inputs in `output/blindtests/` (git-ignored). The results are kept there under `_locate_site/`.
