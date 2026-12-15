# Grant award letter: facts the letter needs

One row per fact: source first, fallback second, question ID if neither works (`questions.md`: A = agent pre-fills, O = office, K = client). Cleaned by the kit finisher 2026-12-14 after C1 to C3 and 2026-12-15 after R2-C4 to R2-C6. No client data.

## Client and letter
| Fact | Source | Fallback | Question |
|---|---|---|---|
| Client name as addressed | Name line of the firm's latest letter to the client (any scheme), then client emails and signature; earlier SFI letter wins if one exists. Company holder: the person the firm writes to (director or main contact), not the company name (R2-C4); form as in the latest firm letter (`Mr <Surname>` in R2-C4, first and last name in R2-C6). Title and gender only from the client's own letters, emails or forms, never assumed (R2-C6) | `[check]` with the latest firm letter's form as first option | A1 |
| Postal address | Firm's correspondence address: latest firm letter (line pattern), forms the firm filled in, client email signature | Agreement document "Address" / "Postcode" only to correct the same property (C1). Company holder with an RPA address in another town: registered office, do not use (R2-C4). Flag any conflict | A1 |
| County line | No default (C3, R2-C4 included it; R2-C5, R2-C6 left it out, as the latest firm letters did) | `[check]` yes/no, latest firm letter's choice first | A1 |
| Salutation | Firm's earlier SFI letter to the client if there is one (C3: formal even though a CS letter used the first name). No earlier SFI letter: the firm's latest letter to the client on any scheme (R2-C6: first name, as the CS advice and award letters) | `[check]` with both forms, the latest firm letter's first | A2 |
| Letter date | Written before the start date: agreement document "Date Generated" (C1, C2, R2-C4). Never earlier than the offer email or Date Generated | On or after the start date: `[surveyor to decide]` with start date, Date Generated, today (C3 used the start date) | A9, O2 |
| Job ref (capital shape only) | Job folder name | `[check]` | A3 |
| Signatory | Who handled the offer (offer email addressee, acceptance name, earlier letters); master spreadsheet job surveyor | Luke Banks BSc (Hons) MRICS FAAV `[check]` | A4 |

## From the offer (only source for figures)
| Fact | Source | Fallback | Question |
|---|---|---|---|
| Scheme, shape, agreement number | RPA offer email subject; agreement document title and p1 | none, `[check]` | A8 |
| Accepted yet? | Agreement document "Agreement Status" ("Agreement live") and acceptance line in the declaration section; firm email to the client confirming acceptance | `[surveyor to decide]` both openings | A5 |
| Accept-by date | RPA offer email ("accept or reject the offer ... by no later than <date>") | none | A5 |
| Start and end dates | Agreement document p1 "Agreement Period" | Rule: first day of the month after acceptance (law.md) `[check]` | A9 |
| Annual payment | Agreement document "Schedule of payments" | none | A6 |
| Quarterly payment | Agreement document (SFI26 documents give annual only) | Annual / 4 rounded DOWN to the penny (4 x quarter never above annual), working in handover (C1 to C3; R2-C5 proved down, not nearest) | A6 |
| Total over the agreement | Agreement document "Annual payment schedule" "Total Agreement Payment" | Annual x years `[check]` | A6 |
| Actions or items, quantities | Agreement document parcel and agreement-level action summaries (capital: item table) | none, never estimated | A6 / A7 |
| Capital total, completion and claim deadline | Agreement document | Start date + 3 years (law.md) `[check]` | A7 |

## Scheme rules (re-read for every letter)
| Fact | Source | Fallback |
|---|---|---|
| Payment timing, annual declaration, evidence, inspections | Scheme rules in force at the letter date (sources_notes.md); RPA offer email lines | law.md with date `[check]` |
| Capital: no early start, pay first, durability, claim deadline | Agreement holder's guide in force | law.md `[check]` |

## Firm
| Fact | Source | Fallback | Question |
|---|---|---|---|
| Fee wording | Playbook: "fee account will follow" (no figure) | - | - |
| Fee figure | Never in the letter. A fee figure only ever comes from a human-set value on file | blank | - |
| Who files annual declarations / claims | Emails showing the firm filed an earlier declaration or claim for the client (C2, R2-C6); engagement or advice letter; job notes | Suggest yes (yes in all 6 cases, first SFI agreements included); office confirms | O4 |
| Short form or optional block | Default short form (C1, C2, C3) | - | O1 |
| Posted as well as emailed | Office practice | Email only (all 6 cases) | O3 |
| Client's written consent to accept | Engagement or advice letter; client email (R2-C6: client email asking to move forward with the offer) | `[check]` in the handover only; not a gate for the SFI opening (R2-C4, R2-C5 had none) | O5 |

## Handover-only facts (never in the letter body)
| Fact | Source | Fallback | Question |
|---|---|---|---|
| Other live ELM agreements (SFI 2023, CS) and end dates | RPA declaration or reminder emails (agreement number in the subject); earlier agreement documents; RPA "agreement is live" emails | `[check]` | A10 |
| Start-date rule for an existing ELM revenue agreement | RPA offer email ("eligible ELM revenue agreement that ends on or before <date>") | law.md `[check]` | A10 |
| Double funding on the same parcels | Capital item codes per parcel (CS capital agreement document) vs SFI action parcels | surveyor | A10 |
| HEFER needed | RPA offer email; historic-feature actions in the agreement document | `[check]` | A10 |
| Fee basis for the invoice (old or new) | Engagement letter fee wording; acceptance date vs mid-Nov 2026 change | never drafted | - |
| First payment month, declaration windows | law.md (s11.1, s12.1) and offer email, from the start date | `[check]` | - |
