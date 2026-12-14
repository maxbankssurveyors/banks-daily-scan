# title_reader — HM Land Registry official copies already in a job folder

Reads the register and title plan PDFs that are already in the job folder (or a blind-test `inputs/` folder) and returns JSON. It fixes four repeat misses: easements not picked up, joint ownership not noticed, pre-emption/option rights missed, and an applicant who is not the registered proprietor.

Free and local only. It never orders, buys or downloads a title (no HMLR £7 copies, no portal sign-in).

## Usage

Run from the `emailsync` folder:

```
python -m agents.facts.title_reader "<job folder>" [more folders or PDFs]
    [--applicant "Client name"]   compare with the registered proprietors
    [--cutoff YYYY-MM-DD]         blind tests: ignore copies issued after the cutoff
    [--out result.json]           write JSON to a file (default: stdout)
    [--render-plans DIR]          save title plan pages as PNG to read the red line by eye
    [--no-recurse]                only the top folder
    [--summary]                   one line per title on stderr
```

Exit code: 0 = at least one register read; 1 = nothing usable (`not_found` or `unavailable`); 2 = bad argument.

Python use (pure functions, no file access unless named):
- `parse_register_text(text, source, applicant=None)`: one register's text in, dict out.
- `parse_title_plan_text(text, source, name)`: title plan notes page.
- `proprietor_names(entry_text)`, `check_applicant(names, applicant)`, `classify(text, file_name)`.
- `combine(docs, cutoff, applicant)`: group parsed documents by title number.
- `read_paths(paths, ...)` and `read_file(path, ...)` read PDFs (PyMuPDF, then pypdf).

## What it returns

Top level: `status`, `title_numbers`, `multiple_titles`, `titles[]`, `proprietors_by_title`, `different_owners_across_titles`, `referenced_titles_not_in_folder` (for example the "Retained Land" title), `unreadable_files`, `excluded_after_cutoff`, `applicant_check`.

For each title, `register` holds:
- `title_number`, `edition_date`, `register_as_at`, `land_registry_office`, `administrative_area`, `tenure`, `property_description`, `class_of_title`, `register_type` (`registered_title` or `caution_against_first_registration`).
- `proprietors` (names plus each PROPRIETOR entry quoted, with company numbers), `joint_proprietors` (true/false, count), `tenants_in_common_restriction` (Form A).
- `price_paid` (amount, date, type `price_paid` or `value_stated`).
- Lists with `count` and `items`, each item quoting the entry: `charges` (with lender), `restrictions`, `notices`, `restrictive_covenants`, `other_covenants`, `easements_granted` (benefit), `easements_reserved` (burden, "subject to"), `pre_emption_option` (also right to buy), `overage`, `wayleaves_utilities`, `mines_minerals` (also manorial/copyhold rights), `leases`, `other_provisions` (light/air, boundary structures, party walls, s.62 exclusion, highway dedication, rentcharge), `title_plan_changes`.
- `unclassified_entries`: entries that matched no category. Read them, so nothing is missed silently.
- `entries`: every entry in full (`ref` such as B2, `date_entered`, `text`, `kinds`).
- `warnings`: joint owners, pre-emption/option, third-party rights, wayleaves, class not absolute, caution (land unregistered), text from an OCR scan, applicant mismatch.

`title_plans` holds the plan date and office. The boundary is an image, so it is always `unavailable`. Use `--render-plans` and read it by eye. `deeds` lists filed deed copies (transfer, conveyance, lease) by type and date. They are not parsed.

Every value carries `source`: `dataset`, `url` (file URL of the PDF), `file`, `retrieved` (date read), `register_as_at` and `issued` (the copy's own dates). Register-derived values also carry `quote`, the entry text word for word.

## Sources

| Source | What | Reliability |
|---|---|---|
| Official copy of the register (PDF in the job folder) | Everything above | A: statutory register, quote it. It is only correct as at its `register_as_at` date. |
| Official copy of the title plan (PDF) | Plan date and office; red line as an image | A for extent (general boundaries, s.60 LRA 2002) |
| Filed deed copies (PDF) | Listed only | A, but read the deed itself |

## Limits

- Parses the standard HMLR electronic official copy layout (A/B/C sections, numbered entries, "Schedule of …" sub-sections, caution registers). Old typed or OCR'd copies are parsed with a warning. Garbled-font copies and scanned images without text return `unavailable`.
- Categories come from keyword rules. They point to entries; they do not interpret them. A surveyor reads the quoted entry before relying on it. Read `unclassified_entries` too.
- Proprietor names are the UPPER CASE words at the start of a PROPRIETOR entry, after "and" or after a comma. Odd layouts give `status: partial`; then read the quote.
- `check_applicant` compares names only. A partial match (same surname) or a mismatch means: check authority (tenant, agent, relative, company, buyer not yet registered, wrong title).
- Registers say nothing about unregistered rights (overriding interests, prescriptive easements, unregistered wayleaves). Ask the client.
- Title numbers are 1–3 letters and 4–7 digits. Job refs such as C12 are not title numbers.
- Deep OneDrive paths over 260 characters are read with the Windows `\\?\` prefix.

## Fallback (never invent)

| Result | Meaning | Next step |
|---|---|---|
| `not_found` (no register in folder) | No official copy on file | Ask the client or their solicitor for official copies. Locate the parcel on the free INSPIRE polygons (see SOURCES.md §1). Do not buy titles. Mark title facts `[check]`. |
| `not_found` (field) | The register has no such entry, for example no price paid | State that it is not on the register. Do not guess. |
| `unavailable` (scanned or garbled) | The text cannot be read | Render the pages and read by eye, or ask for a fresh electronic copy. |
| `excluded_after_cutoff` | The copy is dated after the blind-test cutoff | Use only earlier copies. |
| Title plan boundary | Image only | `--render-plans`, then read by eye. Surveyor Q: "Is the red line right on the ground?" |

## Live test (2026-12-11)

Run over every "Official Copy (Register)" PDF in the synced client folders (135 files), plus two blind-test case folders with their cutoffs:
- 133 parsed with proprietors, class and tenure. 2 returned `unavailable` with reasons (1 scanned image, 1 garbled font).
- Areas covered: all 12 Lancashire districts plus Blackpool and Blackburn with Darwen; also Greater Manchester (Bolton, Rochdale, Wigan), Merseyside (Wirral, Knowsley), West Yorkshire (Calderdale, Kirklees) and Cheshire East. One OCR'd copy read with a broken area name ("LANCASH") and an OCR warning.
- Caught: joint owners in the older `%AND%` format, pre-emption rights in Assents, an overage unilateral notice, a caution against first registration (land unregistered), and an applicant who was not the proprietor.

Outputs are kept only in `output/blindtests/_title_reader_live/` (git-ignored).

Tests: `python tests/test_facts_title_reader.py` (invented data, no network).
