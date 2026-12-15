# Form of Appointment: data source notes

Additions to SOURCES.md for this kit. Seeded 2026-12-14; used in C1 to C6 (round 1 and round 2).

| Need | Source | How | Rel. |
|---|---|---|---|
| Statutory section text at the cutoff | legislation.gov.uk | `https://www.legislation.gov.uk/ukpga/1991/56/section/159/<yyyy-mm-dd>` (point-in-time) | A |
| NSIP / DCO status and promoter | Planning Inspectorate National Infrastructure projects | `https://national-infrastructure-consenting.planninginspectorate.gov.uk/` search by project name; check stage at the cutoff | A |
| Promoter's project pages | Promoter's consultation website | Name of the applicant/promoter and scheme name; web archive for the cutoff | B |
| Owner name | Title register in inputs; `agents.facts.title_reader` on a title PDF in inputs | No paid HMLR downloads | A |
| Firm master and ToB | SharePoint Templates folder | Read-only | A |
| Water company works notices | Notice letter in inputs | The notice cites the section and notice period | A |
| RICS CPO standard edition in force | rics.org land standards page; 2nd edition PDF (Sept 2024) | Free; compare the effective date with the cutoff | A |
| Promoter's full scheme name | Promoter drawing title / notice heading in inputs | Forwarded promoter emails often lose attachments in the mail extract: list them as missing and ask (S8) | A |

C1 notes (2026-12-14): inputs gave only the short scheme name; the full name came from the surveyor. No notice had been served on the client at the cutoff, so the power was not cited.

C2 notes (2026-12-14): the notice and covering letter in the inputs gave authority, scheme, power, works description and notice date; all came out right. WIA 1991 s159 read at legislation.gov.uk (point-in-time URL works as `.../section/159/<yyyy-mm-dd>`; the `/data.xml` form is hard to strip, use the HTML page). Firm practice on claimant, address, basis and footer differed from C1: these need the OFFICE answers (S2, S5, S10, S11), not a default.

C3 notes (2026-12-14): DCO/NSIP at pre-application, no notice served. The promoter's land agent wrote all emails; the promoter is the acquiring authority. Promoter scheme name came from email subjects and the consultation website; the firm's form used its own shorter job name. The PINS register / project site confirm NSIP status (enough to cite "Development consent order for NSIP"). Licence packs sent by post or attached are often missing from the mail extract: list as missing.

C4 notes (2026-12-15, R2): DCO/NSIP offshore wind transmission cables, pre-application, existing licences. Final is a PDF with FreeText overlays; `page.get_text()` shows the master labels even where the issued form hides them under white Square annotations. Always list `page.annots()` (type, fill colour, rect) and render the page before saying a field was "blank". The firm's job name was the job folder name, not the Banks letter heading. PINS register category "Electric Lines" for the onshore cables; still a DCO case, not Electricity Act Sch 4.

C5 notes (2026-12-15, R2): two forms for one job, one per ownership set; finals are FreeText overlays (`page.annots()`), no hiding boxes. Owner names were in no pre-cutoff input (no title, no notice): K1 only. `output/files_index.csv` lists folder paths with dates; folder names (client and job) are metadata and give the firm's job name and footer client name without opening any file. The client folder name and the footer name differed only in spacing of initials.

C6 notes (2026-12-15, R2 rerun): utility sewer scheme, no notice. The promoter's full scheme name was in no input (email subjects, minutes and attachment names gave a short form; the drawing was missing from the mail extract), so A5 is [check] and O3 decides. Final is FreeText overlays, no hiding boxes. WIA 1991 s155 and s159 read point-in-time (`.../section/155/<cutoff date>`): s159(1)(c) incidental works; s155 for land compulsorily purchased.
