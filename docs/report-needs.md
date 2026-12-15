# What the agent gets itself, and what it asks

Made by `tools/report_needs_report.py` from `config/report_packs/*.json`. Before any job is researched:
**Agent tries** = needs the agent looks for itself (master, the job's emails and files, its documents,
public records); anything it cannot find on a job moves to the person named in the template.
**Office / Surveyor / Client** = needs only a person can answer, from the start.
**Surveyor decides** = fees, values, opinions and other judgement: never drafted.
**If not found, asks** = who gets each need when the agent finds nothing on the job.

| Kit | Needs | Agent tries | Office | Surveyor | Client | Surveyor decides | If not found, asks office / surveyor / client |
|---|---|---|---|---|---|---|---|
| accountants_letter | 20 | 16 | 2 | 1 | 0 | 1 | 12 / 5 / 2 |
| class_q | 49 | 37 | 0 | 3 | 1 | 8 | 2 / 25 / 14 |
| cs_advice_letter | 23 | 8 | 1 | 8 | 2 | 4 | 3 / 9 / 7 |
| cs_annual_revenue_letter | 18 | 10 | 6 | 0 | 2 | 0 | 15 / 0 / 3 |
| csf_support_request | 19 | 14 | 4 | 1 | 0 | 0 | 6 / 4 / 9 |
| expert_witness | 37 | 24 | 1 | 5 | 0 | 7 | 3 / 11 / 16 |
| fee_proposal | 28 | 15 | 1 | 6 | 1 | 5 | 6 / 11 / 6 |
| fetf_claim_pack | 43 | 32 | 1 | 8 | 2 | 0 | 16 / 12 / 15 |
| form_of_appointment | 21 | 13 | 2 | 5 | 0 | 1 | 10 / 7 / 3 |
| grant_award_letter | 20 | 14 | 3 | 1 | 1 | 1 | 17 / 1 / 1 |
| part6_prior_approval | 43 | 31 | 0 | 7 | 0 | 5 | 1 / 19 / 18 |
| planning_statement | 52 | 43 | 1 | 2 | 0 | 6 | 3 / 25 / 18 |
| rle1_answers | 28 | 23 | 2 | 3 | 0 | 0 | 3 / 15 / 10 |
| sales_particulars | 39 | 34 | 1 | 1 | 0 | 3 | 4 / 19 / 13 |
| sfi_advice_letter | 33 | 16 | 2 | 7 | 2 | 6 | 2 / 11 / 14 |
| terms_of_business | 19 | 17 | 2 | 0 | 0 | 0 | 8 / 5 / 6 |
| valuation_redbook | 52 | 39 | 3 | 2 | 1 | 7 | 9 / 16 / 20 |

## Sources the kits name that no code reads yet

The agent never claims these. Facts that depend only on them go to a person.

- **accountants_letter**: GOV.UK pages (scheme rules, rates)
- **class_q**: HM Land Registry (titles, INSPIRE polygons); MAGIC map (designations); Historic England list (listed buildings, monuments); planning.data.gov.uk; GOV.UK pages (scheme rules, rates); postcodes.io; Aerial imagery; Natural England; Council websites
- **cs_advice_letter**: GOV.UK pages (scheme rules, rates)
- **cs_annual_revenue_letter**: Rural Payments service / Land Viewer
- **csf_support_request**: HM Land Registry (titles, INSPIRE polygons)
- **expert_witness**: EPC register; HM Land Registry (titles, INSPIRE polygons); MAGIC map (designations); planning.data.gov.uk; GOV.UK pages (scheme rules, rates); Valuation Office (VOA)
- **fee_proposal**: HM Land Registry (titles, INSPIRE polygons); GOV.UK pages (scheme rules, rates)
- **part6_prior_approval**: MAGIC map (designations); Historic England list (listed buildings, monuments); planning.data.gov.uk; GOV.UK pages (scheme rules, rates); Companies House; Natural England
- **planning_statement**: HM Land Registry (titles, INSPIRE polygons); MAGIC map (designations); Historic England list (listed buildings, monuments); planning.data.gov.uk; GOV.UK pages (scheme rules, rates); postcodes.io; Aerial imagery
- **rle1_answers**: HM Land Registry (titles, INSPIRE polygons); MAGIC map (designations)
- **sales_particulars**: EPC register; HM Land Registry (titles, INSPIRE polygons); Historic England list (listed buildings, monuments); planning.data.gov.uk; GOV.UK pages (scheme rules, rates); Valuation Office (VOA); postcodes.io; Aerial imagery; Council websites
- **sfi_advice_letter**: HM Land Registry (titles, INSPIRE polygons); MAGIC map (designations); GOV.UK pages (scheme rules, rates)
- **terms_of_business**: Companies House
- **valuation_redbook**: EPC register; HM Land Registry (titles, INSPIRE polygons); MAGIC map (designations); Historic England list (listed buildings, monuments); planning.data.gov.uk; GOV.UK pages (scheme rules, rates); Valuation Office (VOA); postcodes.io; Companies House; Aerial imagery
