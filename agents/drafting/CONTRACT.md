# Drafting engine: contract

The shared engine that service agents (planning first) use to draft documents for a surveyor to check.
Plan: website repo `docs/agents/shared.md` ("The drafting engine", "The review loop", "RICS AI rules").

## Hard rules
- This repo is public. No client data in git: no names, addresses, job text, exemplar text. Tests use invented data.
- Nothing is sent, submitted or signed. Output goes to the job folder's `Drafts for review/` (draft mode) or `output/drafts/<ref>/` (dry-run, the default).
- Values, opinions, declarations and statements of truth are never generated: the engine writes `[surveyor to decide]`.
- Every fact carries its source. A fact with no source becomes `[check]`. Claude writes prose only from the facts given; any number, date, ref or policy code in Claude's text that is not in the facts gets `[check]` (same idea as `register/briefs.py`).
- Claude is called headless exactly like `register/briefs.claude_runner` (no tools, no MCP, no settings, no session). Reuse it; do not add an API key.

## Package layout (`agents/drafting/`)
- `catalogue.csv`: `doc_type,service,title,template_path,trigger,review_level`. `template_path` is a SharePoint path under the Banks drive, e.g. `Banks Chartered surveyors/Templates/REPORT TEMPLATE.docx`.
- `facts.py`: `Fact(value, source)` and `gather(src, ref, today) -> dict[str, Fact]`. Wraps `cards.digest.build` (job and client facts) and adds anything else known. Sources are short labels: `master:Jobs`, `master:Clients`, `job card`, `site check`, `questionnaire`.
- `jobdocs.py`: the job folder's own documents as evidence: the job card PDF first, then drawings and assessments (needs assessment, heritage, ecology, BNG, flood, highways). Never an existing planning report or statement, earlier drafts, money files, spreadsheets or photos. Text capped per document and in total. Draft mode reads SharePoint (read only); dry-run takes `--docs <local folder>`. Passed to modules as `extra["documents"]`; the guard accepts numbers found in them, and the reliability record lists each one read.
- `blocks.py`: the document model every service module returns. A list of dicts:
  - `{"type": "title", "text": ...}`, `{"type": "heading", "level": 1|2, "text": ...}`, `{"type": "para", "text": ...}`,
  - `{"type": "bullets", "items": [...]}`, `{"type": "table", "header": [...], "rows": [[...]]}`, `{"type": "page_break"}`.
  - Text may contain `[check]` and `[surveyor to decide]` markers; the renderer highlights them (yellow and grey).
  - Optional `"fixed": True` on a block the module wrote itself (not Claude's text): the engine's `[check]` guard skips it, and the reliability record does not list it as AI-drafted. Every other block is guarded.
- `render.py`: `render(blocks, template_docx: Path|None, out: Path)`. Opens the house template (keeps its styles, header, footer, letterhead), clears the body, writes the blocks with the template's Heading/Normal/List styles. No template: plain Arial document, and the review list says so. Uses `python-docx` (add to requirements.txt).
- `record.py`: `reliability_record(job_ref, doc_title, surveyor, facts_used, ai_sections, checks) -> blocks`. The RICS AI reliability record: what was AI-drafted, which facts and sources, the `[check]` list, and a signature line for the job's surveyor (`owner` fact). Never signed by the engine.
- `store.py`: `save(ref, files, mode, sp=None, job_folder=None)`. Dry-run writes to `output/drafts/<ref>/`. Draft mode uploads to `<job folder>/Drafts for review/` with `register/sp_sync.SP.upload_small`, file name `C<n>-<m> - <Title> (draft v<k>).docx`, never overwriting (next v). Draft mode refuses unless `shared.agents.mode(<agent>) == "draft"`.
- `run.py`: CLI `python -m agents.drafting.run --ref C378-1 --doc planning_statement [--dry-run] [--site path/to/site.json]`. Looks the doc up in the catalogue, gathers facts, calls the service module `agents/<service>/<doc_type>.py: draft(facts, extra, run_claude) -> blocks`, renders the doc and the reliability record, saves both, prints the `[check]` list.

## Service module contract (`agents/<service>/<doc_type>.py`)
`draft(facts: dict[str, Fact], extra: dict, run_claude) -> list[block]`. `extra` holds optional inputs (e.g. `site`: the planning site check's `site.json`/`rules.json`). `run_claude(prompt) -> str` may be a stub in tests. The module owns its prompt and its fixed text.
