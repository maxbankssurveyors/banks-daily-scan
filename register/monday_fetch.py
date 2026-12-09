"""
monday_fetch.py - read-only pull from monday (no writes, ever).
Needs MONDAY_TOKEN in settings.env (monday: avatar > Developers > My access tokens).
Writes output/monday.json (same shape as the first-pass snapshot, so the register build uses live data),
       output/monday_updates.csv (every update and reply, with author, date and full text, linked to job/client),
       output/monday_tasks.csv (Tasks board incl. Lease Diary), output/monday_state.json,
       output/monday_extra.csv (task subitems, Job Tasks, To Do lists), output/monday_items_cache.json.
Items: only new or changed items (by updated_at) are fetched in full; the rest come from the cache.
A daily run uses roughly 10-20 API calls; the first run more, to collect update history.
"""
import json, csv, re, time, datetime as dt
import requests
API = "https://api.monday.com/v2"
BOARDS = dict(instructions=5097940491, clients=5097940492, tasks=5101703916)   # Grant Hub boards deliberately excluded (test data)
REF_COL = dict(instructions="text_mm41g3xb", tasks="text_mm7r1t0", clients="numeric_mm7954hb")
# Read for the job cards (read-only): task subitems, Job Tasks timelines (Tasks workspace) and the personal To Do lists.
EXTRA = dict(instruction_tasks=5097940507, task_subitems=5105891652, job_tasks=5106879376,
             todo_jb=5094927366, todo_lb=5095462523, todo_ms=5095945998)
SUBITEM_BOARDS = {"instruction_tasks", "task_subitems"}
JOBREF = re.compile(r"\bC\s?(\d{1,3})\s?-\s?(\d{1,2})\b", re.I)

def run(cfg, out_dir, log, post=None):
    post = post or requests.post
    hdr = {"Authorization": cfg["MONDAY_TOKEN"], "API-Version": "2024-10", "Content-Type": "application/json"}
    calls = [0]
    def q(query, variables=None):
        for a in range(5):
            calls[0] += 1
            r = post(API, headers=hdr, json={"query": query, "variables": variables or {}}, timeout=120)
            if r.status_code == 429 or (r.status_code == 200 and "ComplexityException" in r.text): time.sleep(20 * (a + 1)); continue
            r.raise_for_status(); j = r.json()
            if j.get("errors"): raise RuntimeError(str(j["errors"])[:200])
            return j["data"]
        raise RuntimeError("monday rate limit")
    state_p = out_dir / "monday_state.json"
    state = json.loads(state_p.read_text()) if state_p.exists() else {}
    since = state.get("updates_since", "2000-01-01T00:00:00Z")
    ITEM = "id name url created_at updated_at group { title } column_values { id text ... on BoardRelationValue { linked_items { id name board { id } } } }"
    # Changes only: a light pass lists every item's id and updated_at; full column values are fetched only for items that are
    # new or changed since the last run. Everything else comes from the cache, so monday.json stays a complete snapshot.
    cache_p = out_dir / "monday_items_cache.json"
    cache = json.loads(cache_p.read_text(encoding="utf-8")) if cache_p.exists() else {}
    def shape(it):
        it["column_values"] = {c["id"]: ([dict(id=x["id"], name=x["name"], board=dict(id=(x.get("board") or {}).get("id"))) for x in c["linked_items"]]
                                         if c.get("linked_items") is not None else c["text"]) for c in it["column_values"] if c.get("text") or c.get("linked_items")}
        return it
    def board_items(key, bid, sub=False):
        ids = []
        d = q("query($b:[ID!]) { boards(ids:$b) { items_page(limit:500) { cursor items { id updated_at } } } }", {"b": [bid]})
        page = d["boards"][0]["items_page"] if d["boards"] else {"items": [], "cursor": None}
        ids += page["items"]; cur = page.get("cursor")
        while cur:
            d = q("query($c:String!) { next_items_page(limit:500, cursor:$c) { cursor items { id updated_at } } }", {"c": cur})
            ids += d["next_items_page"]["items"]; cur = d["next_items_page"].get("cursor")
        old = {it["id"]: it for it in cache.get(key, [])}
        need = [x["id"] for x in ids if x["id"] not in old or old[x["id"]].get("updated_at") != x["updated_at"]]
        full = {}
        fields = ITEM + (" parent_item { id name }" if sub else "")
        for i in range(0, len(need), 100):
            d = q(f"query($i:[ID!]) {{ items(ids:$i, limit:100) {{ {fields} }} }}", {"i": need[i:i + 100]})
            for it in d["items"] or []: full[it["id"]] = shape(it)
        items = [full.get(x["id"]) or old[x["id"]] for x in ids if x["id"] in full or x["id"] in old]
        cache[key] = items
        return items, len(need)
    snap, refs = {}, {}
    for key, bid in BOARDS.items():
        items, n_new = board_items(key, bid)
        for it in items:
            rv = (it["column_values"].get(REF_COL[key]) or "").strip()
            if key == "clients" and rv:
                try: rv = f"C{int(float(rv))}"
                except ValueError: rv = ""
            refs[it["id"]] = (key, it["name"], rv)
        snap[key] = items
        log(f"  monday {key}: {len(items)} items ({n_new} new or changed)")
    # Extra boards for the job cards: task subitems, the Job Tasks timelines and the old personal to-do lists.
    extra_rows = []
    for key, bid in EXTRA.items():
        try:
            titles = {c["id"]: c["title"] for c in (q("query($b:[ID!]) { boards(ids:$b) { columns { id title } } }", {"b": [bid]})["boards"] or [{"columns": []}])[0]["columns"]}
            items, n_new = board_items(key, bid, sub=key in SUBITEM_BOARDS)
        except Exception as e:
            log(f"  monday {key}: skipped ({str(e)[:120]})"); continue
        for it in items:
            cols = {titles.get(k, k): v for k, v in it["column_values"].items() if not isinstance(v, list)}
            parent = it.get("parent_item") or {}
            pk, pname, prv = refs.get(str(parent.get("id")), ("", parent.get("name", ""), ""))
            rv = (cols.get("Job ref") or "").strip() or prv
            job = rv if JOBREF.fullmatch(rv or "") else ""
            if not job:
                m = JOBREF.search(" ".join([it["name"], (it.get("group") or {}).get("title", ""), pname] + [str(v) for v in cols.values()]))
                if m: job = f"C{int(m.group(1))}-{int(m.group(2))}"
            refs[it["id"]] = (key, it["name"], job or rv)
            extra_rows.append(dict(board=key, item_id=it["id"], name=it["name"], group=(it.get("group") or {}).get("title", ""), parent_item_id=parent.get("id", ""),
                                   parent_name=pname, job_ref=job, client_ref=(job or rv).split("-")[0] if (job or rv) else "", updated_at=(it.get("updated_at") or "")[:19],
                                   columns=json.dumps(cols, ensure_ascii=False)))
        log(f"  monday {key}: {len(items)} items ({n_new} new or changed)")
    with open(out_dir / "monday_extra.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["board", "item_id", "name", "group", "parent_item_id", "parent_name", "job_ref", "client_ref", "updated_at", "columns"])
        w.writeheader(); w.writerows(extra_rows)
    cache_p.write_text(json.dumps(cache), encoding="utf-8")
    (out_dir / "monday.json").write_text(json.dumps({"cl": snap["clients"], "ins": snap["instructions"], "tasks": snap["tasks"]}), encoding="utf-8")
    # updates and replies, newest first, until we reach what we already have
    up_p = out_dir / "monday_updates.csv"
    have = {r["update_id"]: r for r in csv.DictReader(open(up_p, encoding="utf-8"))} if up_p.exists() else {}
    newest = since
    board_since = state.get("board_since", {})
    for key, bid in list(BOARDS.items()) + list(EXTRA.items()):
        bsince = board_since.get(key) or (since if key in BOARDS else "2000-01-01T00:00:00Z")   # a newly added board collects its history once
        bnewest = bsince
        for page in range(1, 200):
            d = q("query($b:[ID!],$p:Int!) { boards(ids:$b) { updates(limit:100, page:$p) { id item_id text_body created_at creator { name } "
                  "replies { id text_body created_at creator { name } } } } }", {"b": [bid], "p": page})
            ups = d["boards"][0]["updates"] if d["boards"] else []
            if not ups: break
            for u in ups:
                k, nm, rv = refs.get(str(u.get("item_id")), (key, "", ""))
                job = rv if JOBREF.fullmatch(rv or "") else ""
                if not job:
                    m = JOBREF.search(u.get("text_body") or "")
                    if m: job = f"C{int(m.group(1))}-{int(m.group(2))}"
                cl = (job.split("-")[0] if job else (rv.split("-")[0] if rv else ""))
                for x, parent in [(u, "")] + [(r, u["id"]) for r in (u.get("replies") or [])]:
                    have[str(x["id"])] = dict(board=key, item_id=u.get("item_id"), item_name=nm, job_ref=job, client_ref=cl, update_id=x["id"], reply_to=parent,
                                              author=(x.get("creator") or {}).get("name", ""), date=(x.get("created_at") or "")[:19], text=(x.get("text_body") or "")[:4000])
                    newest = max(newest, x.get("created_at") or ""); bnewest = max(bnewest, x.get("created_at") or "")
            if min((u.get("created_at") or "") for u in ups) < bsince: break   # older than the last run: done
        board_since[key] = bnewest
    rows = sorted(have.values(), key=lambda r: r["date"], reverse=True)
    with open(up_p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["board", "item_id", "item_name", "job_ref", "client_ref", "update_id", "reply_to", "author", "date", "text"]); w.writeheader(); w.writerows(rows)
    with open(out_dir / "monday_tasks.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["item_id", "name", "group", "ref", "columns"])
        for it in snap["tasks"]:
            w.writerow([it["id"], it["name"], (it.get("group") or {}).get("title", ""), it["column_values"].get(REF_COL["tasks"], ""), json.dumps(it["column_values"])])
    state.update(updates_since=newest, board_since=board_since, last_run=dt.datetime.now().isoformat(timespec="seconds"), calls_last_run=calls[0])
    state_p.write_text(json.dumps(state), encoding="utf-8")
    log(f"  monday: {len(rows)} updates/replies stored; {calls[0]} API calls this run")
    return dict(updates=len(rows), calls=calls[0])
