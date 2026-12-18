"""
run_chase.py - the automatic chaser. run_all.py calls chase_step() after the scan and before the register is built,
so the Chase log tab and the Jobs "Auto chasing" column go out with the same register upload.

Who is chased, when, and the address all come from the live master spreadsheet only: the job Timelines say who we
are waiting on (Jobs, Timeline, Job contacts and Chase log tabs; see candidates.py). The mailbox is used only to send, and to stop a chase if someone
has replied since the master was built.

Settings tab "auto_chase":  off      nothing is sent (the Jobs column still shows who is due a chase)
                            dry-run  nothing is sent; the Chase log tab lists what would have been sent today
                            on       chases are sent (only from the GitHub run, or a machine with
                                     CHASE_SEND_FROM_THIS_MACHINE=yes in settings.env)
Nothing is sent at weekends or on England and Wales bank holidays, or before the start date (config.CHASE_START,
Settings chase_start_date). For the first 10 working days from it, at most chase_daily_cap chases are sent a run.
Settings tab "chase_terms" on: unsigned terms of business on BanksSign are chased too, to the pending signer only
(candidates.find_terms), read from output/banksign_agreements.json - see README "Unsigned terms".

By hand (never sends):  python chasing/run_chase.py [--live path\\to\\register.xlsx]
"""
import csv, json, os, sys, datetime as dt
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import config as C, candidates, wording
from send import Graph, SkipChase, send_time

LOG_COLS = ["run_at", "mode", "job_ref", "mailbox", "to", "role", "chase_no", "first_unanswered", "send_at", "subject", "text", "note",
            "chased_message_id", "chase_message_id"]
KEEP_MODES = ("sent", "failed")   # older "would send" / "not sent" rows are replaced each run


def read_csv(p):
    p = Path(p)
    if not p.exists(): return []
    with open(p, encoding="utf-8", newline="") as f: return list(csv.DictReader(f))

def write_csv(p, cols, rows):
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)

def _tab(wb, name):
    if name not in wb.sheetnames: return []
    it = wb[name].iter_rows(values_only=True); h = [str(x or "").strip() for x in next(it, ())]
    return [{h[i]: r[i] for i in range(min(len(h), len(r))) if h[i]} for r in it if r and any(v not in (None, "") for v in r)]

def _s(v): return "" if v is None else str(v).strip().lstrip("'")

def read_master(live):
    """The live master spreadsheet -> what candidates.find() needs. None when there is no master to read."""
    if not live or not Path(live).exists(): return None
    from openpyxl import load_workbook
    wb = load_workbook(live, read_only=True)
    if "Jobs" not in wb.sheetnames: return None
    jobs = {}
    for r in _tab(wb, "Jobs"):
        ref = _s(r.get("Job ref"))
        if not ref: continue
        cur = jobs.get(ref)
        if cur is None or (_s(r.get("Job status")) == "Active" and _s(cur.get("Job status")) != "Active"): jobs[ref] = r   # shared refs: Active wins
        elif _s(r.get("Pause chasing")) and not _s(cur.get("Pause chasing")): cur["Pause chasing"] = r.get("Pause chasing")
    timeline = {}   # the job's emails: who we wrote to, who wrote back, drafts
    for r in _tab(wb, "Timeline"):
        ev = _s(r.get("Event"))
        if ev not in ("email out", "email in", "draft"): continue
        if ev == "email out" and (_s(r.get("isDraft")).lower() == "true" or not _s(r.get("Message id"))): continue
        timeline.setdefault(_s(r.get("Job ref")), []).append(dict(event=ev, date=candidates.day(r.get("Date")), party=_s(r.get("Who / party")),
                                                                  mailbox=_s(r.get("Mailbox")), folder=_s(r.get("Folder")),
                                                                  message_id=_s(r.get("Message id")), detail=_s(r.get("Detail"))))
    contacts, names = {}, {}
    for r in _tab(wb, "Job contacts"):
        em = _s(r.get("email")).lower()
        if not em: continue
        contacts.setdefault(_s(r.get("job_ref")), []).append(dict(email=em, role=_s(r.get("role")), last_seen=_s(r.get("last_seen"))))
        if _s(r.get("name")): names.setdefault(em, _s(r.get("name")))
    log = [{k: _s(v) for k, v in r.items()} for r in _tab(wb, "Chase log")]
    return dict(jobs=jobs, timeline=timeline, contacts=contacts, names=names, log=log)

def read_agreements(out_dir):
    """BanksSign's agreements for the terms chase: output/banksign_agreements.json, the answer of the desk Worker's
    GET /api/agreements?status=all ({agreements: [Envelope]}). None when the file is missing or unreadable."""
    p = Path(out_dir) / C.TERMS_FEED
    if not p.exists(): return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d.get("agreements") if isinstance(d, dict) else d if isinstance(d, list) else None
    except (OSError, ValueError):
        return None

def bank_holidays():
    try:
        import requests
        d = requests.get("https://www.gov.uk/bank-holidays.json", timeout=15).json()
        return {dt.date.fromisoformat(e["date"]) for e in d["england-and-wales"]["events"]}
    except Exception:
        return set()


def chase_step(out_dir, cfg_dir, live, cfg, token_fn, log, now=None, allow_send=None, graph=None):
    out_dir, cfg_dir = Path(out_dir), Path(cfg_dir)
    now = now or dt.datetime.now(dt.timezone.utc); today = now.date()
    added = C.ensure_config(cfg_dir)
    if added: log("  chase config added: " + ", ".join(added))
    s = C.settings(cfg_dir); mode = (s.get("auto_chase") or "dry-run").strip().lower()
    holidays = bank_holidays()
    working = today.weekday() < 5 and today not in holidays
    if allow_send is None:
        allow_send = os.environ.get("GITHUB_ACTIONS") == "true" or cfg.get("CHASE_SEND_FROM_THIS_MACHINE", "no").lower() == "yes"
        allow_send = allow_send and not os.environ.get("RUN_ALL_OFFLINE")
    master = read_master(live)
    local_log = read_csv(out_dir / "chase_log.csv")
    # the log kept from now on: the master's Chase log plus any local sent/failed row the master is missing
    # (a run whose upload failed); only these rows are carried, today's dry-run rows are rebuilt
    history, seen = [], set()
    for r in (master["log"] if master else []) + local_log:
        k = (r.get("run_at"), r.get("job_ref"), (r.get("to") or "").lower())
        if r.get("mode") in KEEP_MODES and k not in seen: seen.add(k); history.append(r)
    due, status, skipped = [], {}, []
    if master:
        dnc = [r.get("entry", "") for r in C.dict_rows(cfg_dir, "do_not_chase")]
        mailboxes = [m.strip() for m in cfg.get("MAILBOXES", "").split(",") if m.strip()]
        due, status, skipped = candidates.find(master, C.cadence(cfg_dir), s, mailboxes, today, cfg.get("OWN_DOMAIN", "banks-surveyors.co.uk"),
                                               dnc, holidays, extra_log=local_log)
        if (s.get("chase_terms") or "off").strip().lower() == "on":
            ags = read_agreements(out_dir)
            if ags is None:
                log(f"  chasing terms: on, but no BanksSign feed ({C.TERMS_FEED}): no terms chased")
            else:
                t_due, t_status, t_skipped = candidates.find_terms(master, ags, s, mailboxes, today, cfg.get("OWN_DOMAIN", "banks-surveyors.co.uk"),
                                                                   dnc, holidays, extra_log=local_log)
                due = sorted(due + t_due, key=lambda d: (-d["priority"], d["first_unanswered"])); skipped += t_skipped
                for k, v in t_status.items(): status.setdefault(k, []).extend(v)
    wording_rows, sender_rows = C.dict_rows(cfg_dir, "chase_wording"), C.dict_rows(cfg_dir, "chase_senders")
    start = C.start_date(s)
    started = today >= start
    really = mode == "on" and started and allow_send and working and master is not None
    cap = C.run_cap(s, today, holidays, live=really)
    send, held = candidates.apply_caps(due, s, cap=cap)
    why_not = ("" if really else "auto_chase is off" if mode == "off" else "dry run" if mode != "on" else
               f"dry run until {start:%d %B %Y}" if not started else
               "not a working day" if not working else "master spreadsheet not read" if master is None else "sending is only done from the GitHub run")
    log(f"  chasing: {len(due)} due, {len(send)} this run (cap {cap or 'none'}), {len(held)} held by the caps; " + ("SENDING" if really else f"not sending ({why_not})"))
    at = send_time(now, int(s.get("chase_send_hour") or 9))
    # Read-only check of each thread even in a dry run (when Graph can be reached), so the dry run shows the real chase:
    # our own questions quoted back, and any chase the before-send check would drop.
    g = graph or (Graph(token_fn, cfg.get("OWN_DOMAIN", "banks-surveyors.co.uk"), read_only=not really) if (really or token_fn) else None)
    new_rows, run_at = [], now.strftime("%Y-%m-%dT%H:%M:%SZ")
    for d in (send if mode != "off" else []):
        checked, skip = None, ""
        if g is not None:
            try: checked = g.check(d["mailbox"], d)
            except SkipChase as e: skip = str(e)
            except PermissionError: raise
            except Exception as e:
                if really: skip = "thread could not be read: " + str(e)[:200]
        text, html = wording.render(d, wording_rows, sender_rows)
        nth = f"{d['chase_no']} of {d['max_chases']}" if d.get("max_chases") else str(d["chase_no"])
        row = dict(run_at=run_at, job_ref=d["job_ref"], mailbox=d["mailbox"], to=d["to"], role=d["role"], chase_no=nth,
                   first_unanswered=d["first_unanswered"], send_at=(at or now).strftime("%Y-%m-%d %H:%M GMT"), subject=d["subject"], text=text,
                   chased_message_id=d["chased_message_id"], note="")
        if skip:
            row["mode"] = "not sent" if really else "would not send"; row["note"] = skip
        elif not really:
            row["mode"] = "would send"; row["note"] = why_not
        else:
            try:
                row["chase_message_id"] = g.send(d["mailbox"], d, html, at, checked=checked); row["mode"] = "sent"
                for r in d.get("status_refs") or [d["job_ref"]]:
                    status.setdefault(r, []).append(f"Chase {nth} sent to {d['who']} {today.isoformat()}")
            except SkipChase as e:
                row["mode"] = "not sent"; row["note"] = str(e)
            except PermissionError as e:
                row["mode"] = "failed"; row["note"] = str(e); new_rows.append(row); log("  chasing stopped: " + str(e)); break
            except Exception as e:
                row["mode"] = "failed"; row["note"] = str(e)[:300]
        new_rows.append(row)
        if row["mode"] in KEEP_MODES:   # written straight away: a crash later in the run must not lead to a second chase
            write_csv(out_dir / "chase_log.csv", LOG_COLS, history + new_rows)
    for d in held:
        nth = f"{d['chase_no']} of {d['max_chases']}" if d.get("max_chases") else str(d["chase_no"])
        for r in d.get("status_refs") or [d["job_ref"]]:
            status.setdefault(r, []).append(f"Chase {nth} due to {d['who']} (held to tomorrow by the daily cap)")
    write_csv(out_dir / "chase_log.csv", LOG_COLS, history + new_rows)
    write_csv(out_dir / "chase_status.csv", ["job_ref", "chasing"], [dict(job_ref=k, chasing=" | ".join(v)) for k, v in sorted(status.items()) if v])
    write_csv(out_dir / "chase_skipped.csv", ["job_ref", "reason"], [dict(job_ref=a, reason=b) for a, b in skipped])
    counts = {m: sum(1 for r in new_rows if r["mode"] == m) for m in ("sent", "would send", "not sent", "failed")}
    log("  chasing: " + ", ".join(f"{v} {k}" for k, v in counts.items() if v) if any(counts.values()) else "  chasing: nothing to send")
    return dict(counts, due=len(due), held=len(held), mode=mode, sending=really)


if __name__ == "__main__":
    live = sys.argv[sys.argv.index("--live") + 1] if "--live" in sys.argv else ROOT / "output" / "register" / "live.xlsx"
    sys.path.insert(0, str(ROOT / "cards")); from common import settings as env_settings
    res = chase_step(ROOT / "output", ROOT / "config", live, env_settings(), None, print, allow_send=False)
    print(res)
