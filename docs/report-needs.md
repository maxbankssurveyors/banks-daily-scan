# What the agent gets itself, and what it asks

Made by `tools/report_needs_report.py` from `config/report_packs/*.json`. Before any job is researched:
**Agent tries** = needs the agent looks for itself (master, the job's emails and files, its documents,
public records); anything it cannot find on a job moves to the person named in the template.
**Office / Surveyor / Client** = needs only a person can answer, from the start.
**Surveyor decides** = fees, values, opinions and other judgement: never drafted.
**If not found, asks** = who gets each need when the agent finds nothing on the job.

| Kit | Needs | Agent tries | Office | Surveyor | Client | Surveyor decides | If not found, asks office / surveyor / client |
|---|---|---|---|---|---|---|---|
| accountants_letter | 20 | 19 | 0 | 0 | 0 | 1 | 12 / 5 / 2 |
| class_q | 49 | 39 | 0 | 1 | 1 | 8 | 2 / 25 / 14 |
| cs_advice_letter | 23 | 16 | 0 | 3 | 0 | 4 | 3 / 9 / 7 |
| cs_annual_revenue_letter | 18 | 14 | 4 | 0 | 0 | 0 | 15 / 0 / 3 |
| csf_support_request | 19 | 16 | 3 | 0 | 0 | 0 | 6 / 4 / 9 |
| expert_witness | 37 | 27 | 0 | 3 | 0 | 7 | 3 / 11 / 16 |
| fee_proposal | 28 | 17 | 0 | 5 | 1 | 5 | 6 / 11 / 6 |
| fetf_claim_pack | 43 | 36 | 1 | 6 | 0 | 0 | 16 / 12 / 15 |
| form_of_appointment | 21 | 13 | 2 | 5 | 0 | 1 | 10 / 7 / 3 |
| grant_award_letter | 20 | 18 | 0 | 1 | 0 | 1 | 17 / 1 / 1 |
| part6_prior_approval | 43 | 36 | 0 | 2 | 0 | 5 | 1 / 19 / 18 |
| planning_statement | 52 | 45 | 1 | 0 | 0 | 6 | 3 / 25 / 18 |
| rle1_answers | 28 | 27 | 0 | 1 | 0 | 0 | 3 / 15 / 10 |
| sales_particulars | 39 | 34 | 1 | 1 | 0 | 3 | 4 / 19 / 13 |
| sfi_advice_letter | 33 | 26 | 0 | 1 | 0 | 6 | 2 / 11 / 14 |
| terms_of_business | 19 | 19 | 0 | 0 | 0 | 0 | 8 / 5 / 6 |
| valuation_redbook | 52 | 42 | 1 | 2 | 0 | 7 | 9 / 16 / 20 |

## Where the agent looks

How many questions list each source (a question can list several).

| Kit | Master | Emails and files | Documents | Public data | Firm standard | Earlier jobs | Visit notes | Client form | Photos |
|---|---|---|---|---|---|---|---|---|---|
| accountants_letter | 5 | 16 | 6 | 1 | 4 | 7 | 1 | 5 | 0 |
| class_q | 5 | 23 | 25 | 15 | 0 | 9 | 11 | 14 | 0 |
| cs_advice_letter | 5 | 8 | 1 | 3 | 3 | 7 | 4 | 7 | 0 |
| cs_annual_revenue_letter | 4 | 12 | 10 | 0 | 2 | 9 | 0 | 4 | 0 |
| csf_support_request | 9 | 13 | 13 | 1 | 2 | 10 | 4 | 10 | 0 |
| expert_witness | 2 | 17 | 13 | 5 | 0 | 5 | 8 | 16 | 0 |
| fee_proposal | 4 | 15 | 4 | 0 | 1 | 5 | 5 | 7 | 0 |
| fetf_claim_pack | 5 | 32 | 20 | 5 | 2 | 5 | 3 | 15 | 0 |
| form_of_appointment | 3 | 13 | 7 | 0 | 0 | 7 | 1 | 5 | 0 |
| grant_award_letter | 5 | 15 | 8 | 2 | 2 | 5 | 1 | 3 | 0 |
| part6_prior_approval | 7 | 22 | 12 | 16 | 0 | 8 | 13 | 19 | 0 |
| planning_statement | 5 | 27 | 30 | 15 | 0 | 8 | 10 | 19 | 0 |
| rle1_answers | 6 | 22 | 12 | 7 | 3 | 7 | 8 | 11 | 0 |
| sales_particulars | 2 | 30 | 20 | 8 | 0 | 6 | 8 | 17 | 0 |
| sfi_advice_letter | 7 | 15 | 2 | 6 | 3 | 10 | 4 | 14 | 0 |
| terms_of_business | 4 | 17 | 3 | 1 | 3 | 11 | 0 | 8 | 0 |
| valuation_redbook | 2 | 34 | 27 | 14 | 0 | 11 | 10 | 24 | 0 |

## Sources the kits name that no code reads yet

The agent never claims these. Facts that depend only on them go to a person.

- **class_q**: HM Land Registry titles (paid) and INSPIRE polygons; Aerial imagery; Council websites
- **cs_annual_revenue_letter**: Rural Payments service / Land Viewer (parcel areas and covers)
- **csf_support_request**: HM Land Registry titles (paid) and INSPIRE polygons
- **expert_witness**: HM Land Registry titles (paid) and INSPIRE polygons; Valuation Office (VOA)
- **fee_proposal**: HM Land Registry titles (paid) and INSPIRE polygons
- **planning_statement**: HM Land Registry titles (paid) and INSPIRE polygons; Aerial imagery
- **rle1_answers**: HM Land Registry titles (paid) and INSPIRE polygons
- **sales_particulars**: HM Land Registry titles (paid) and INSPIRE polygons; Valuation Office (VOA); Aerial imagery; Council websites
- **sfi_advice_letter**: HM Land Registry titles (paid) and INSPIRE polygons
- **valuation_redbook**: HM Land Registry titles (paid) and INSPIRE polygons; Valuation Office (VOA); Aerial imagery
