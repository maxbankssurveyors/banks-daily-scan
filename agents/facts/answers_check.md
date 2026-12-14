# answers_check: markers the questionnaire already answers

Answers one question: "does this draft still have a `[check]`, blank or open box on something the client or surveyor already answered?"

Why it exists: blind tests found drafts that left `[check]` and `___` on facts the questionnaire answers settled. Answers are fact. A marker on an answered question is a drafting error, not caution. Doubts about an answer go on the handover sheet, not in the body.

## Usage

Run from the `emailsync` folder:

```
python -m agents.facts.answers_check draft.md answers.md
  options: --out result.json   --min-overlap 2   --include-handover
```

Exit code 0 means no answered marker remains, 1 means at least one does, and 2 means a file could not be read. Output is JSON on stdout.

From Python:

```python
from agents.facts import answers_check as A
res = A.check(draft_text, answers_text)      # pure, no network
A.parse_answers(text); A.find_markers(text); A.match(marker, answers)
```

## What it finds in the draft

- `[check ...]`, `[surveyor to decide ...]`, `[surveyor to add ...]` (any note after the word).
- Blanks: three or more underscores (`___`) and empty brackets `[ ]`.
- Empty table cells. Header rows, separator rows and all-empty spacer rows are ignored.
- Skipped: fenced code blocks, and everything under a heading that contains "handover" (use `--include-handover` to check it too).

## How it reads the answers

- Table rows whose first cell is a question id (`C1`, `S3`, `T-C1`, `U10`, `Q2a`). Columns are taken from the header (`ID | Question | Answer | Source`); extra columns are ignored.
- Lines such as `- S1: question? answer` or `**C4.** answer`. The id must be followed by `.`, `:` or `)`, so prose like "C3 dwellinghouses" is not read as an answer.
- Status: `unanswered` if the answer is empty or starts with unknown, n/a, not applicable, not known, not answered, TBC or a dash. `partial` if "unknown" appears later in the answer (part is settled, so the marker still counts). Otherwise `answered`.

## How it matches

1. By id: a question id written inside the marker, e.g. `[check – C4]`. This always wins.
2. By keywords: content words (stop words dropped, simple stemming) shared between the marker's line plus its section heading and the question text. Needs at least `--min-overlap` shared words (default 2) and 20% of the question's content words. The best score wins.

Keyword matching is a screen, not proof. It can pair a marker with the wrong question. Read each `answered_markers` entry before filling it. Raise `--min-overlap` to 3 for fewer, surer matches.

## Output

- `status`: `fill_needed` or `ok`.
- `answered_markers[]`: markers on an answered or partly answered question. Each has `line`, `kind`, `text`, `context`, `heading`, `question_id`, `question`, `answer`, `answer_status`, `matched_by` (`id` or `keywords`) and `score`. Fill each one from the answer.
- `allowed_markers[]`: markers with no answered match. `why_allowed` is "no matching question" or "matched question has no answer".
- `body_blanks[]`: every blank and empty cell in the body, in either bucket. Cross-refer drawings rather than leave blank tables.
- `counts`, and `answers[]` (id, status, question) as read.

## Limits

- Value opinions, compensation figures and expert opinions stay blank by rule, even when a question about them is answered. Their blanks can show as answered markers: leave them and say so on the handover sheet.
- It does not check that a filled value is right, only that nothing answered is left open.
- Free, offline, no client data in this file. Tests use invented data: `python tests/test_facts_answers_check.py`.
