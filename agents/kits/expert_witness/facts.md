# Expert witness report: facts the report needs

One row per fact. "A" = court expert report; "B" = Red Book matrimonial valuation; "Both" = either. Never invent: missing = the fallback text.

## Instructions and parties
| Fact | Variant | Source | Fallback | Who answers |
|---|---|---|---|---|
| Report variant (A or B) | Both | Instruction letter / order / terms of engagement purpose | `[surveyor to decide]` | Surveyor |
| Court, claim no., parties as pleaded | A | Claim form / solicitor email / order | `[TO BE INSERTED BY INSTRUCTING SOLICITOR]` | Solicitor |
| Proceedings issued; directions on experts; SJE or party | A | Solicitor; order | `[check]` | Solicitor |
| Instruction letter: date, refs, fee earner, operative wording, DRAFT or final | A | Letter (quote exactly) | Earlier enquiry emails, marked as such | Solicitor |
| Scope, heads of loss, loss period | A | Instruction letter + later written confirmation | `[surveyor to decide]`; ask solicitor to confirm in writing | Solicitor / surveyor |
| Documents said to be enclosed | A | Letter "Documents" list | Each missing one: "listed but not received" | Solicitor |
| Other experts' reports (author, firm, ref, date, discipline) | A | The reports | `[check]` | Solicitor |
| Relevance of each document (relied / reviewed only / excluded) | Both | Read each one | `[surveyor to decide]` | Surveyor |
| Client and other intended users | B | Signed terms of engagement | `[check]`; firm default users "The Clients professional advisors" | Surveyor |
| Date terms signed | B | Typed date or covering email | `[check]` (handwriting unreliable) | Admin |
| Purpose, basis of value | B | Terms of engagement | `[check]` | Surveyor |
| Valuation date | B | Terms; else inspection date | `[surveyor to confirm]` | Surveyor |
| Lots | B | Solicitor / surveyor | "as a whole" `[surveyor to decide]` | Surveyor |

## Expert
| Fact | Variant | Source | Fallback | Who answers |
|---|---|---|---|---|
| Name, post-nominals, firm and address as signed on expert reports | Both | Surveyor | House template block marked `[check]` | Surveyor |
| Our reference | Both | Job register | `[check]` | Admin |
| Qualifications, experience, training, CV | Both | Surveyor's CV dated before the report | Blanks | Surveyor |
| Conflict, prior involvement with either party | Both | Surveyor; firm records | Fixed text `[surveyor to confirm]` | Surveyor |
| RICS PS edition | A (and B declaration) | law.md by report date | Rule text, both editions | Surveyor |
| Red Book edition | B | law.md by valuation date | `[check edition]` | Surveyor |
| Report date | Both | Surveyor at signing | Blank | Surveyor |
| Proportion of fees from client (<5%) | B | Admin / Xero (read-only) | `[surveyor to confirm]` | Surveyor |

## Title, land and planning
| Fact | Variant | Source | Fallback | Who answers |
|---|---|---|---|---|
| Title no., description, proprietors, entry dates, deeds, price | Both | Official copies supplied | Never buy; `[check]` | Solicitor |
| How titles adjoin; gaps (unregistered strips, tracks) | Both | Title plans; HMLR INSPIRE polygons (free) | `[check]`; ask client | Surveyor / client |
| Restrictive covenants limiting use | B | Register (quote verbatim) | `[check — deed not supplied]` | Solicitor |
| Length of ownership / occupation | A | Register entry or deed date | Letters, flagged as secondary | Client |
| Who wrote each statement; relationship to party | A | Statement header / email | `[check]` | Solicitor |
| Planning history (neighbour's land for A; whole holding for B) with outcomes | Both | LPA public register (browser) | `[check — planning register not searched]` + fatal-risk flag | Surveyor |
| Unconsented features on site | B | Register vs inspection photos | Planning-risk flag `[surveyor to decide]` | Surveyor |
| Land area by OS parcel | Both | Title plans; INSPIRE; surveyor measurement | `[check — measure]`; never planning statements | Surveyor |
| NGR, field numbers | A | Surveyor; OS / RPA mapping (free) | `[check — at inspection]` | Surveyor |
| Buildings as built: use, size, construction, completeness | B | Inspection photos + surveyor; client sizes stated as such | `[check — at inspection]` | Surveyor / client |
| House accommodation, works since EPC | B | Client | Blank | Client |
| Dwelling type (detached/semi/terrace), walls, roof, origin, garage, curtilage area | B | Surveyor / client (Client 9b, Surveyor 19); EPC "built form" (free) | `[check — dwelling type]`; never assumed | Surveyor / client |
| Land condition at inspection (lie, use, good heart, surface water, drainage) | B | Surveyor (Surveyor 18) | Blank; never from photos | Surveyor |
| Total land area (summary, 1.5, 2.2) | B | Surveyor parcel answer (Surveyor 18) | `[check — total area]`; INSPIRE in handover only | Surveyor |
| PII sentence | B | Playbook fixed text | – | – |
| Required verification | B | Surveyor (Surveyor 20) | "None." | Surveyor |
| House floor area | B | Measured; else EPC register (free) | `[check]` | Surveyor |
| Council tax band | B | VOA (free) | `[check]` | Admin |
| MAGIC designations and schemes; flood zone; radon; ALC | B (A only if an issue) | MAGIC; EA Flood Map for Planning; UKradon; planning.data.gov.uk | `[check]` | Admin |
| Tenancies; services; sporting and mineral rights | B | Client | Assumptions stated | Client |

## Inspection and loss (Variant A)
| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Inspection date, attendees, weather, findings | Surveyor | Blanks (never from photos) | Surveyor |
| Date works done / harm started | Client dated photos; other experts' reports | `[check]` | Client |
| Area affected | Surveyor measurement; other expert's estimate (say whose) | `[check]` | Surveyor |
| Farming system, stock, cuts, yields, inputs | Client questionnaire | Blanks; benchmark only if stated as such | Client |
| Scheme payments on the land | MAGIC + client | Assume none, stated as an assumption | Client |
| Rainfall for the period | UKCEH/BGS Hydrological Summary; EA summaries (free) | `[check]` | Surveyor |
| Prices, costs, rates | Surveyor (pocketbook, invoices, contractors) | Blank: opinion | Surveyor |
| Yield unit and conversion factor | Client (unit); pocketbook schedule (ratio) | `[check — unit]`; no arithmetic | Client / surveyor |
| Reduced-yield year: which area, what cause | Client | `[check]`; do not choose a basis | Client |
