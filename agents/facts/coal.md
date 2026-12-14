# coal.py: coal mining risk at a site

Answers two questions for a point or a site polygon:

- **Development High Risk Area (DHRA)?** If yes, a planning application needs a Coal Mining Risk Assessment (unless the application type is exempt).
- **Coal mining reporting area?** If yes, a CON29M coal mining report is advised on a purchase.

Every value carries its source, the layer's data date and the date retrieved.

## Use

Run from the `emailsync` folder. Output is JSON on stdout. Add `--out file.json` to save it too.

```
python -m agents.facts.coal --lat 53.789 --lon -2.248
python -m agents.facts.coal --en 383700 432500
python -m agents.facts.coal --polygon "383700,432500;383760,432500;383760,432550"   # BNG site edge
python -m agents.facts.coal --latlng "53.789,-2.248;53.7895,-2.248;53.7895,-2.247"  # WGS84 site edge
python -m agents.facts.coal --postcode "BB11 1AA"                                    # centroid: screening only
python -m agents.facts.coal --lat 53.70 --lon -2.30 --near 250                       # near check at 250 m
```

`--near M` (default 100): when the site is outside an area, the tool also says whether one lies within M metres. Use `--near 0` to turn this off.

Exit code: 0 = ok or partial, 2 = unavailable, 3 = not_found.

## Sources

1. **Mining Remediation Authority** (the Coal Authority until 2025) ArcGIS Online feature layers, published by the authority's own account. Licence: OGL v3.
   - `DevelopmentHighRiskArea`: https://services-eu1.arcgis.com/Qn4lKcPDVHNivEyr/arcgis/rest/services/DevelopmentHighRiskArea/FeatureServer/0
   - `DevelopmentLowRiskArea`: https://services-eu1.arcgis.com/Qn4lKcPDVHNivEyr/arcgis/rest/services/DevelopmentLowRiskArea/FeatureServer/0
   - The data date comes from each layer's `dataLastEditDate`. On 11 Dec 2026 this was 27 Apr 2026.
2. **Fallback:** the same data on the BGS MapServer `CoalAuthority/coalauthority_planning_policy_constraints`. The tool finds its layers by name. On 11 Dec 2026 BGS showed a maintenance page, so this path has only been tested with invented replies.
3. **If neither answers:** the status is `unavailable`. The output gives the manual map: https://mapapps2.bgs.ac.uk/coalauthority/home.html

**Reporting area rule:** the coalfield is made up of the High Risk Area and the Low Risk Area together. The tool reads it like this:

- Inside the High Risk Area: in the reporting area.
- Inside the Low Risk Area: in the reporting area.
- Outside both: not in the reporting area.

If the high risk layer cannot be read, the tool never says "not in the reporting area".

Guidance: https://www.gov.uk/guidance/planning-applications-coal-mining-risk-assessments

## Output (abridged)

```json
{"status": "ok",
 "development_high_risk_area": {"value": "yes", "feature_types": ["..."], "source": "Mining Remediation Authority ...",
   "url": "...", "data_date": "2026-04-27", "retrieved": "2026-12-11"},
 "coal_mining_reporting_area": {"value": "yes", "basis": "inside a Development High Risk Area ...", ...},
 "advice": ["Site is in a Development High Risk Area: a Coal Mining Risk Assessment is needed ..."]}
```

## Limits

- The tool reports only whether a point or polygon touches an area, not how much of the site is inside it. For a polygon, one corner inside is enough for "yes".
- Postcode input is a centroid: screening only. This is flagged in `advice`.
- The tool does not report individual hazards such as shafts, adits, opencast sites or workings. These need a CON29M report or the interactive map.

## Live test (11 Dec 2026, Lancashire)

| Location | DHRA | Reporting area |
|---|---|---|
| Burnley town centre | yes | yes |
| Skelmersdale | yes | yes |
| Garstang | no | no |
| Rossendale (53.70, -2.30) | no | yes (low risk) |

Tests: `python tests/test_facts_coal.py` (invented data, no network).
