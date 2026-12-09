# Job cards

Every live job gets a card on the master register (Job cards tab) and, when switched on, a PDF
"00 Job card - <ref>.pdf" in its SharePoint job folder. Written for someone with no surveying knowledge.

## Daily (06:00, Windows Task Scheduler "Banks job cards" -> run_daily.bat -> register/run_all.py)
1. Reads only what changed since the last good run: SharePoint files (delta link), mailboxes (since last scan),
   Monday (changed items + new updates), Planning Tracker (only if its eTag changed).
2. Builds the register, then `cards/run_cards.py:cards_step`:
   digest.py (evidence per job, noise removed, hashed) -> ai_step.py (only jobs whose hash changed, max
   `cards_ai_per_run` a day (100; only jobs with Job status "Active" on the master, highest priority first), Claude Code headless on the firm's plan, always Sonnet at medium effort, no tools) -> validate.py -> to_register.py.
3. Uploads the register in place over the master (eTag check, re-merge if someone saved meanwhile), then the
   changed card PDFs into their job folders.

## On demand
    python cards/run_cards.py C18-7 C197-1 --pack     refresh these now, update the master, make a PDF pack
    python cards/run_cards.py --pack-all-live          pack of every card (no AI calls)
    add --offline to test from output/register/live.xlsx without touching SharePoint

## Switches (settings.env)
WRITE_TO_SHAREPOINT=yes (register), WRITE_CARDS_TO_SHAREPOINT=yes (PDFs), CLAUDE_CODE_OAUTH_TOKEN (from `claude setup-token`).

## Staff corrections
Yellow columns on the Job cards tab: Override: waiting on, Override: next action, Human note. Never overwritten.
Glossary tab (yellow): plain meanings printed on cards.

## Tests
    python tests/test_cards.py
