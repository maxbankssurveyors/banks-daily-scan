# Fee proposal / quote letter to client after first meeting: facts the proposal needs

One row per fact. Source = where to read it first. Fallback = what to use if the source is missing. Who answers = question id in questions.md, with its sheet group (AGENT pre-fills; OFFICE = staff; CLIENT). Seeded 2026-12-14; extended by blind cases C1-C6; tidied by the kit finisher 2026-12-14 and 2026-12-15. Generic; no client data.

## Client and job
| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Job ref (C<n>-<m>) | Assignment / monday notification, terms prepared for the client, earlier subject lines | `[check]`; staff supply it | S2 (AGENT) |
| Client first name / salutation, email address | Client's own emails (sign-off, not account name), admin booking emails; surveyor's own salutation earlier in the thread | "Dear [check]" | S2 (AGENT) |
| Site name and address for the subject line | Client's own emails, plans in inputs. Never an introducer's signature (C2) | `[check]`; ask the client | C1 (AGENT, else CLIENT) |
| Meeting date, time and form | Admin booking emails; surveyor's arrangement email and the client's reply | "our meeting" without a date | S3 (AGENT) |
| Who attended the meeting | Booking emails or notes that name them; surveyor | Name nobody but the addressee (C5) | S3 (AGENT, else OFFICE) |
| New email or reply in a thread | An advice letter or drawings enclosed = new email with ref subject (C2, C5); short fee reply to the client's own email = reply in their thread (C4) | Ask staff | S2 (AGENT) |
| Last contact with the client (call or email) | Latest emails before the cutoff; "I have spoken to ..." notes | Use the meeting date | S15 (AGENT) |
| Earlier email to the client the same day | Surveyor's sent emails on the cutoff day, same thread | Standalone proposal; never guess an opening matter | S14 (AGENT) |
| Client is a consumer or a business | Trading name, company, farm business in signatures; terms prepared for the client | `[check]` and flag in Risks | S9 (AGENT) |
| Who introduced the client | Introduction email | Leave out | - |

## The work
| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Service and shape | Assignment title, enquiry email; surveyor | SURVEYOR box | S1 (OFFICE) |
| Route (one, or two priced) | Surveyor | Shape B, both routes, `[surveyor to choose route]` | S4 (OFFICE) |
| What the fee covers | Surveyor; playbook list for the service | Playbook list in a SURVEYOR box | S5 (OFFICE) |
| Proposed building use and size | Client emails, drawings in inputs; surveyor | `[surveyor: description]`; never invent dimensions | C2 (CLIENT) / S12 |
| What was already said (fee estimate promised, timing, savings, next steps) | Earlier firm emails in inputs; surveyor | Context in a SURVEYOR box | S12 (OFFICE; AGENT pre-fills from emails) |
| Delay and its reason | Draft date vs meeting date; surveyor | Apology in a SURVEYOR box | S13 (OFFICE) |
| Enclosures (drawings, plan, advice letter) | Surveyor | Terms only | S11 (OFFICE) |
| Timing points (rule changes, grant windows) | law.md; GOV.UK and legislation.gov.uk at the cutoff | Leave out; note in handover | S8 (OFFICE) |
| Other services raised at the meeting | Surveyor | Leave out | S7 (OFFICE) |
| Title numbers of the land (shape E advice letter) | HMLR free map search (title number and tenure only, no sign-in); client's documents | `[check]`; "I can obtain official copies" | S12 / SURVEYOR box |
| Settlement boundary, plan tier, housing land supply (shape E advice letter) | Council's adopted policies map and plan; council's latest housing land supply statement, dated before the cutoff | SURVEYOR box with what was read | S8 / SURVEYOR box |
| Site view from the meeting (access width, building use, lettings, sale order) | Surveyor only | SURVEYOR box | S12 (OFFICE) |
| Valuation date, and the event that fixes it (valuation quotes) | Client's emails; compare with any date the surveyor proposed earlier in the thread | Ask in the body: "what that date represents (for example ...)" (C6) | S17 (OFFICE) / client |
| Purpose and relying party (e.g. overseas tax authority) | Client's emails | Ask; scope limit on foreign tax advice in the body | S17 / S10 |
| Later sale: price, date, buyer connection | Client's emails | Ask; restate an unclear answer and confirm (C6) | S17 / client |
| Original purchase date and price | Client | Ask in "Information needed" (C6) | client |
| Use at the valuation date (vacant, owner-occupied, let) and works since | Client | Ask in "Information needed" (C6) | client |
| Gross floor area and red-line area (only for a council fee band or size exemption) | Client sketch, plans in inputs | No council fee in the body; bands in the handover | C4 (CLIENT) |

## Fees
| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Human-set fee already on file (figure, range, hourly rate) | **Only** staff emails to this client on this matter, or the master spreadsheet, before the cutoff | "none found" | S5a (AGENT) |
| Fee figure / range / hours view | Surveyor | `£[surveyor to set]` | S5 (OFFICE) |
| Fee basis (fixed, per route, time engaged, tariff) | Surveyor; law.md s5 for firm tariffs | Default per shape `[check]` | S5 (OFFICE) |
| Grant tariff in force | law.md s5 at the cutoff; confirmed by S5 (some clients stay on an older basis) | Ask | S5 (OFFICE) |
| Worked example result (£10,000 award) | Surveyor only | `£[surveyor to set]`; never computed | S5 (OFFICE) |
| Grant window open or closed at the cutoff | GOV.UK content API `details.change_history` on the grant's publication page | Handover: "status at cutoff not found" | S8 (OFFICE; AGENT suggests) |
| Thread to reply in, and who is copied | Client's latest email subject; S6 (admin issues terms = cc admin) | Standalone subject per playbook | S2 / S6 |
| Exclusions to list | Surveyor | None in the body; handover only | S10 (OFFICE) |
| Council application fee | Fee schedule in force at the cutoff (law.md s4). Body only if S10 asks and the band is known | Handover only | S10 / C4 |
| Who sends the terms | Surveyor | Attach and ask to sign | S6 (OFFICE) |
