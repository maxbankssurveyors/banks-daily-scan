# FETF / capital grant claim pack: facts the pack needs

Cleaned 2026-12-14 by the kit finisher after blind cases C1 to C3; tidied 2026-12-15 after round 2 (C4, C5 FETF 2025; C6 CS capital). One row per fact. Source = where to read it first. Fallback = what to use if the source is missing. Question = the row in `questions.md` that settles it (A = agent pre-fills, O = office, K = client). Generic; no client data.

## Agreement and claim
| Fact | Source | Fallback | Question |
|---|---|---|---|
| Scheme and agreement year (CS Capital Grants 20xx, FETF <year> theme) | Agreement document cover ("Agreement Document Type", "Agreement Name"); GFA | Award letter; agreement offer email | A1 |
| Agreement holder name (exact, in full) | Agreement document s1 / GFA | Award letter | A1 |
| SBI | Agreement document cover / GFA | Earlier Banks emails to RPA (subject line) | A1 |
| Agreement number and version / FETF reference | Agreement document cover / GFA | Award letter, RPA emails | A1 |
| Agreement start and end dates | Agreement document s3 | Award letter | A1 |
| Farm name and postal address (verbatim) | Award or offer letter address block, copied line by line; name the source | Agreement s1 often has postcode only. Invoice addressee is NOT a source. Sources disagree: `[check]` | A2 |
| Items agreed: code, parcel, quantity, unit, rate, value | Agreement document s4 (summary) and s5 (schedule with completion and claim-by dates); GFA item list | Agreement summary PDF; options map | A3 |
| Agreement free-text conditions per item | Agreement document notes against items (page 2) | None: read every page | A3, A11 |
| CSF approval form "Additional requirements" (e.g. EA SSAFO letter) | CSF approval form in inputs | `[surveyor: is the letter on file?]` | A11 |
| Completion and claim-by dates; extension | Agreement document s5; RPA extension letter or email | Notes of a request: never assume granted | A4 |
| Late-claim band | Claim-by date vs today; law.md s1 | Flag in handover | A4 |
| Earlier claims on this agreement (claim no., date, items, parcels, quantities) | Earlier claim packs and RPA emails on file | `[surveyor: check RPS]` | A5, O2 |
| Remaining quantity per item and parcel | Agreed (s4/s5) minus earlier claims | RPS claim print "Quantity remaining to complete" (does not reflect claims still being paid) | A5, O2 |
| Items, parcels and quantity in this claim; part or final per item | Client confirmation of remaining quantities; contractor invoice | Photo count is NOT a measure | K1, O1 |
| Parcel of each claim line | RPS claim as keyed (surveyor) | Client's marked schedule; a photo label is NOT a source | O1 |
| Item allowed in the parcel a unit is placed in | Agreement s5 (code + parcel) | Boundary units may go to the neighbouring agreement parcel that has the item | A14, O9 |
| Units per opening (double gates) | Photo or client; item page rule | One unit per opening | A14, K3 |
| Lengths / units in this claim are new | Earlier pack captions and maps; client | Ask the client | K4 |
| Claim number | RPS once the claim is created | `[surveyor: from RPS]`; never the earlier claim's number | O3 |
| Date submitted on RPS | Surveyor | `[surveyor]` | O3 |
| RPS form tick-boxes: claim profile text, supporting documents | Surveyor | `[surveyor]` | O7 |
| Other public funding | Client | Ask | K7 |

## Works and spend
| Fact | Source | Fallback | Question |
|---|---|---|---|
| Invoice details (number, supplier, date, addressee, VAT no., lines, net, VAT, gross) | Invoice in inputs, read line by line | List as missing | A6, K5 |
| FETF invoice: make, model, FETF code per item | Invoice | Missing: RPA rejection risk | A6 |
| Payment (date, payee, amount, method, deposit) | Bank statement or screenshot in inputs; "Pd" marking on invoice | List as missing | A7, K5 |
| Paid before the claim date | Invoice and bank proof | Client confirmation; held on file for standard-cost items | A7, K5 |
| Purchase, order or start date vs agreement start | Invoice and payment dates | Client | A8, K5 |
| Own labour | Invoice labour lines | Signed timesheets from the client | A9, K6 |
| Consent needed; decision notice on file | Planning files in inputs; council register (before cutoff) | `[surveyor: check consent needed]` | A10 |
| Consent's described use and building vs item | Decision notice description; planning reports; emails instructing the application | Flag mismatch | A10, O10 |
| Gateway on a public right of way (RP1 and similar) | Client (K12); Highways Authority advice where a path passes through | `agents.facts.prow` near the gateway as support only; never the confirmation | A10, K12 |
| Bank details on any attachment | Every statement and invoice, image pages included | Flag "REDACT" | A12 |
| Works specification ("The works") | Invoice lines; planning drawings for dimensions | Client | A6 |
| Floor or base condition (roofing items) | Invoice; photos; drawings | Client | K9 |
| Item evidence needs | Item page "Evidence you must keep" (version at cutoff); FETF item spec | AHG photo section | A11 |

## Photos
| Fact | Source | Fallback | Question |
|---|---|---|---|
| Photos held: count, batch, date | Files in inputs; EXIF; WhatsApp file name or message date | Saved date `[check]` | A13 |
| Duplicate images | Image-hash check over all batches (16x16 greyscale correlation = 1.00, rotations too) | List pairs | A13, O8 |
| Photos per unit vs units agreed | Count against agreement | Ask the client | A13, K3 |
| Completed photo per claim line (item + parcel) | Captions after K2, checked against O1 | Client request per missing line | A14, K3 |
| Parcel per photo | Client's reply to the numbered-photo request; field written on the photo | `[client to confirm]` | K2 |
| Stage per photo (before / during / completed) | Client's answer only | Leave blank. The drafter's own reading is not a fact. | K2 |
| Part-done photo (posts only, item not fitted) | The image | Flag "leave out"; client decides | A13, K2 |
| FETF: item out of packaging, serial plate | Client photos | Ask | K8 |
| Photo format accepted by RPA | law.md s1 (PDF, Word, Excel, JPEG, PNG, GIF, Zip) | Convert HEIC to JPEG, deck to PDF | A13 |

## Firm
| Fact | Source | Fallback | Question |
|---|---|---|---|
| Sender and attachment set (sets the email form) | Surveyor | Job surveyor `[check]` | O4 |
| Photo document layout / builder | Surveyor | Playbook default rule | O5 |
| Map page wanted | Surveyor | Omit | O6 |
| Job ref for subject and cover | Job folder code with suffix (e.g. `Cnnn-n`), from the job folder or file prefix | Client number alone is NOT the job ref | A1 |
| Banks claim fee | Not in the pack. Invoiced separately from a human-set value only | Never drafted | - |

## FETF (C4; read the GFA year's guidance)
| Fact | Source | Fallback | Question |
|---|---|---|---|
| Scheme year rules (address, deadline, code year) | Claim guidance for the GFA's year; GFA email; RPA reminder emails | law.md s2 / s2a | A1 |
| Serial number needed per item | Item spec line "You must provide this item's serial number" (spec list for the GFA year) | Ask | A11, K8 |
| Serial number / plate photo | Client photo of the maker's plate, certificate of conformity or manual | Ask the same day; never a stock or order number | K8 |
| Make and model per item | Invoice; else plate photo or supplier spec sheet | Ask supplier; Risk | A6, K10 |
| Invoice addressee = GFA business | Invoice vs GFA "Business name" | Re-issued invoice from supplier | A6, K10 |
| Grant rate and cost basis | Spec "Percentage paid towards item" and expected average cost; GFA table | Never inferred | A6 |
| Supplier VAT number | Supplier letterhead or footer | Not the "invoice to" block | A6 |
| Photo date | EXIF DateTimeOriginal (Exif sub-IFD) | Email date | A13 |
| Claim form hand entries | Surveyor | Draft from invoice, statement and spec; surveyor confirms | O7 |

## Query reply (C5; FETF tested, CS the same in principle)
| Fact | Source | Fallback | Question |
|---|---|---|---|
| Points queried, reply address, deadline | RPA "we need more information" email (verbatim) | None: the letter is the brief | A11 |
| What each new client file shows (item, code, make, plate readable) | Staff viewing the file | Client label is NOT a source; `[not yet viewed]` | O11, K11 |
| File for each RPA point | Pre-send table point / file / shows / met | Hold or say what follows | O11 |
| Serial where no plate is fitted | Photo of the number where marked; supplier's written statement | Ask supplier; RPA allows "state and show" | K8 |
| Which part of a two-part system is shown | Viewing the photo against the item spec | Ask the client with a description of each part | K8, O11 |
| Business name for a query reply | RPA letter header "Business name" | Agreement holder | O3 |
