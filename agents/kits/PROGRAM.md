# Blind drafting programme

Goal: for every report type, find which parts the drafter can produce to pass standard (a surveyor would sign them unedited) every time, and build the kit that makes that repeatable.

This folder is in a public repo. **No client data here**: no names, addresses, job refs, figures from a job. Client material lives only in `output/blindtests/` (git-ignored) and SharePoint.

## Kit per report type: `agents/kits/<type>/`
- `law.md` — current law, rules and fees, read from the source, dated.
- `playbook.md` — section order, fixed wording, tables, how the firm argues.
- `facts.md` — every fact the report needs: source, fallback, who answers if no source.
- `dos_donts.md` — rules learnt from blind tests (generic).
- `questions.md` — client questionnaire and surveyor questionnaire.
- `scores.md` — blind test results by case code (C1, C2…), never job refs.

Shared: `agents/kits/SOURCES.md` (reliable sources, how to query, fallbacks).

## Roles (each a separate agent, fresh context)
1. **Case builder.** Picks a completed, sent report. Sets the cutoff: the moment drafting started (earliest of: report or drafts created, drawings made for it, "report written" note). Copies to `output/blindtests/<type>/<case>/inputs/` only files and email extracts dated before the cutoff, minus the report, its drafts, and anything made for it. Writes `case.json`: type, cutoff, why, allowed sources, excluded files. Puts the final report path in `answer.txt` (the drafter never opens it).
2. **Drafter.** Sees only `inputs/`, the kit, `SOURCES.md` and public online sources dated before the cutoff. Never opens `answer.txt`, the job folder or anything after the cutoff. Writes `draft.md` with every fact sourced, `[check]` where unsure, `[surveyor to decide]` for judgement.
3. **Grader.** Reads the draft and the final. Scores each section (see Scoring). Lists every difference with its cause: law, source missing, source wrong, fact unknowable before cutoff, judgement, style. Writes `grade.md` in the case folder.
4. **Learner.** Turns the grade into generic kit changes (dos_donts, facts, sources, playbook, questions). No client facts. Notes what changed in `scores.md`.

Then the next case runs with the improved kit. A drafter never sees a case it, or the kit, has been graded on.

## Re-running a case (when no unseen jobs are left)
When a type runs out of unseen jobs, an old case may be re-run. It must be done as a true blind run:
1. **Fresh drafter.** A new agent with no memory of the case. It sees only `inputs/`, `answers.md`, the kit, the tools and public sources. Never earlier drafts, grades or `answer.txt` for that case.
2. **Leak check first.** Before the re-run, a separate agent reads the final report and searches the kit and `SOURCES.md` for anything specific to that job: names, places, postcodes, figures, dates, refs, or a rule so narrow it only fits that job. Move each hit out of the kit, or reword it as a general rule. Record what was removed in the case folder (`leak_check.md`), never in the kit.
3. **Mark it** `"blind": false, "rerun_of": "<case>"` in `case.json` and "rerun" in `scores.md`. It still counts towards the 3-in-a-row rule, but at least one of the 3 cases must be a never-seen job.

The aim is to prove the kit and tools can rebuild the report to standard from the inputs alone, not from memory of the answer.

## Scoring (per section)
- **Pass**: a surveyor would sign it unedited (wording may differ; facts, law and conclusion right; nothing missing the final relied on).
- **Pass with input**: passes once a listed client/surveyor answer is filled in (the questionnaire covers it).
- **Fail**: wrong fact, wrong law, missed issue, or invented content.
Report % of words in Pass, Pass with input, Fail. Also: fatal issues found / missed; facts wrong.

## Go-live standard (see Live drafting mode below)
A section counts as **automatable** only if it scored Pass in every one of the last 3 cases in a row, with no facts wrong. "Pass with input" sections are automatable only with the questionnaire answered. Anything else stays with the surveyor. Only automatable sections are reported as done.

## Test runs vs live (decided by Maxwell, Dec 2026)
**Blind test runs: the drafter attempts every section**, including surveyor-only ones (layout, judgement, opinions as reasoned text; value figures still blank). That is how sections earn a mode. Modes below apply to **live drafts only**.

## Live drafting mode
The live drafter writes **only what it has proven it gets right every time**. Nothing else is attempted.

Each section in `coverage.md` gets one mode:
- **WRITE**: passed unedited in every blind case, no wrong facts. The drafter writes it in full.
- **WRITE AFTER ANSWERS**: passed in every case once the listed questionnaire answers were in. The drafter writes it only if those answers are on file; otherwise it is treated as SURVEYOR.
- **SURVEYOR**: anything else. The drafter does not write it. It puts a box in its place: "SURVEYOR TO WRITE: <section>", the facts it gathered for that section (with sources), and exactly what is needed.

Every draft starts with a **handover sheet** (removed before issue):
1. **Done for you**: sections written, each with the sources used.
2. **For you to do**: sections left to the surveyor, decisions to make, answers still missing, checks to run (site, title, engineer, ecology).
3. **Risks found**: any possible fatal issue, with the evidence.

**Answers are fact** (live drafts and test runs). Before finishing, run `python -m agents.facts.answers_check draft.md answers.md` and fill every answered marker; doubts go to the handover sheet, not the body. Never describe photographs that are not in the inputs. Cross-refer drawings rather than leave blank tables.

A section moves up a mode only after 3 more clean blind cases in a row. A section that fails a later case drops back to SURVEYOR until it earns its way back.

## Rules for every agent
- Free sources only. No sign-ups, no paid searches (no HMLR £7 titles).
- Read-only on email, calendar, SharePoint. Never send, move or edit.
- Never invent a figure, name, date or reference. Missing = `[check]` + the fallback in SOURCES.md.
- Value opinions, compensation figures and expert opinions are never drafted: left blank for the surveyor.
- Respect the cutoff even for online data (e.g. aerial imagery dates, register entries after the cutoff).
