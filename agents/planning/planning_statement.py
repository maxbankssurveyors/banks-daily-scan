"""
planning_statement.py - the Planning Statement service module for the drafting engine (agents/drafting/CONTRACT.md).

  draft(facts, extra, run_claude) -> list of blocks

Facts come only from `facts` ({name: Fact(value, source)}) and `extra`:
  extra["site"]      the planning site check's site.json (LPA, designations, flood zone, flags)
  extra["rules"]     its rules.json (documents needed, pass/fail/check/info results)
  extra["proposal"]  optional proposal text from the job context; extra["brief"] optional planning brief
  extra["playbook"]  optional path to a playbook; default agents/planning/playbook.md (read if present)

One Claude call writes the prose as JSON. Planning judgement stays the Applicant's case with [surveyor to decide];
any number, date, ref or policy code Claude wrote that is not in the facts, site check or rules gets [check].
If Claude fails or replies with junk, a skeleton with the headings and [check] paragraphs is returned.
"""
import json
import datetime as dt
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))

CHECK, DECIDE = "[check]", "[surveyor to decide]"
PLAYBOOK = Path(__file__).resolve().parent / "playbook.md"
NPPF = "NPPF published 17 August 2026, updated 29 September 2026 (policy codes, no paragraph numbers)"
# Fixed reference text the engine's [check] guard accepts in Claude's prose (statutes and the NPPF edition).
REFERENCE = (NPPF + "; section 38(6) of the Planning and Compulsory Purchase Act 2004; Town and Country Planning Act "
             "1990; Town and Country Planning (General Permitted Development) (England) Order 2015")

from agents.drafting.facts import Fact, guard as _guard   # noqa: E402  the engine's [check] guard

# The research (docs/forms/research/planning.md, section 2 and "How to cite policy"), distilled, with the reason.
RULES = [
    "Do not number paragraphs or headings: the document numbers them. Why: double numbering.",
    "Cite the development plan first (plan name, adoption date, policy number); the NPPF is a material consideration after it. Why: s38(6) makes the plan the starting point.",
    f"Cite the NPPF by edition and policy code ({NPPF}). Never use paragraph numbers from older editions. Why: old numbers are wrong and cost credibility.",
    "Never invent a policy number, plan name, date or reference: if it is not in FACTS, write what is needed and [check]. Why: a wrong reference cannot be fixed at a Part 1 appeal.",
    "Mirror the officer's report: principle first, then each issue, then the balance. Why: the officer can adopt the text.",
    "One Assessment sub-section per issue, each ending with the Applicant's view on compliance. Why: the decision-maker must reach a view on each.",
    f"Planning judgement (acceptable, complies, 'reasonably necessary', weight, harm against benefit) is the Applicant's case, written as 'The Applicant considers ...' and followed by {DECIDE}. Why: a surveyor makes that call, not the drafter.",
    "Do not overclaim: never call harm 'none' when it may be 'limited'; benefits only from real figures in FACTS. Why: one inflated claim discounts the whole document.",
    "Plain British English, short paragraphs, concise. Why: officers have heavy caseloads; padding hides the case.",
    "Describe the proposal exactly as FACTS give it, the same wording every time. Why: a mismatch with the form invalidates the application.",
    "Say where each fact came from (site check open data, client, site visit). Why: weight follows provenance.",
    "Deal head-on with the likely refusal reasons (open countryside, landscape, need, siting, access, amenity, ecology, flood). Why: ignoring them looks evasive.",
    "Agricultural need in hard numbers only when FACTS give them (stock, hectares, tonnage, existing buildings); otherwise ask for them with [check]. Why: need is a factual question.",
    "Mention a fallback (Class Q, Part 6, extant permission) only if FACTS show one, and say it needs evidence of a real prospect. Why: an unsupported fallback is discounted.",
    "Paraphrase policy tests; do not quote policy at length or argue the council's policy is wrong (argue weight). Why: the officer has the plan and must apply it.",
    "No personal or commercial data (accounts, personal circumstances). Why: the statement goes on the public register.",
]

SECTIONS = ["Introduction", "The Application Site", "Planning History",
            "The Agricultural Business and the Need for the Building", "The Proposal", "Planning Policy",
            "Planning Assessment", "Suggested Conditions", "Planning Balance and Conclusion"]
HINTS = {   # by the section's kind (see kind())
    "introduction": "Who instructed the firm (Banks Chartered Surveyors are instructed by <Applicant> (the Applicant)), the proposal in one sentence with the Site, the documents submitted, and the author line.",
    "site": "Location relative to roads and settlements, holding size (ha with acres in brackets), existing buildings and access, flood zone and designations; say what the Site is not within.",
    "history": "Previous applications: reference, description, decision (date); prior approvals, LDCs, enforcement; whether pre-application advice was sought.",
    "agricultural": "The business and the need for the building in hard numbers (stock, hectares, existing against required m², staff), and why planning permission is required.",
    "proposal": "The proposal exactly as described: frame and use, a dimensions bullet block (length, width, eaves, ridge, GEA), materials, access, trees and hedges.",
    "policy": "s38(6) paragraph; development plan named with adoption date, policy code and title; then the NPPF (August 2026) by policy code.",
    "assessment": "One sub-section per issue below, each ending with the Applicant's view on compliance naming the policy.",
    "conditions": "Optional: suggested condition wording in quotes with its reason; omit the section if none.",
    "conclusion": "Restate the Applicant's case issue by issue and the balance, then: The Council is respectfully invited to grant planning permission.",
}
AGRI = re.compile(r"agricultur|farm|livestock|barn|cattle|sheep|dairy|grain|silage|slurry|poultry", re.I)

def kind(head):
    h = _norm(head)
    for k, w in (("agricultural", "agricultur"), ("conditions", "condition"), ("conclusion", "conclusion"),
                 ("assessment", "assessment"), ("policy", "policy"), ("history", "history"), ("proposal", "proposal"),
                 ("site", "site"), ("introduction", "introduction")):
        if w in h: return k
    return h

ISSUES = [  # (sub-section, site check flags that make it relevant; None = always), in the officer's order
    ("Principle of Development", None),
    ("Heritage", {"conservation_area", "conservation_area_nearby", "listed_building", "listed_building_nearby",
                  "scheduled_monument", "park_and_garden", "battlefield", "world_heritage_site"}),
    ("Design and Visual Impact", None),
    ("Landscape", {"national_landscape", "national_park", "green_belt"}),
    ("Residential Amenity", None),
    ("Highways and Access", None),
    ("Flood Risk and Drainage", {"flood_zone_2_or_3"}),
    ("Ecology and Biodiversity Net Gain", {"sssi", "sac", "spa", "ramsar", "ancient_woodland", "nutrient_neutrality"}),
]
COMPLIANCE = re.compile(r"\b(compl(?:y|ies|iant|iance)|accords?|in accordance|acceptable|consistent with|satisf(?:y|ies)|"
                        r"meets?|conforms?|no (?:material )?harm|should be (?:approved|granted)|approv(?:e|al) is)\b", re.I)


# ---------------------------------------------------------------- inputs
def _val(facts, *keys):
    """First fact with a value and a source, as text; [check] when none."""
    for k in keys:
        f = facts.get(k)
        v, src = getattr(f, "value", None), getattr(f, "source", "")
        if v not in (None, "", [], {}) and src:
            return "; ".join(map(str, v)) if isinstance(v, (list, tuple)) else str(v)
    return CHECK

def _norm(s):
    return re.sub(r"[^a-z ]", "", re.sub(r"^\s*\d+[.)]?\s*", "", str(s or "").lower())).strip()

def read_playbook(path=None):
    p = Path(path or PLAYBOOK)
    try: return p.read_text(encoding="utf-8").strip() if p.is_file() else ""
    except OSError: return ""

def playbook_sections(text):
    """The full-application section order from the playbook: its table rows '| 1.0 | INTRODUCTION | ...' under the
    first heading naming a full application or Planning Statement. [] when not found (3 or more needed)."""
    out, inside = [], False
    for line in (text or "").splitlines():
        s = line.strip()
        if s.startswith("#"):
            if out: break
            inside = bool(re.search(r"full planning application|planning statement", s, re.I)); continue
        m = re.match(r"^\|\s*\d+\.0\s*\|\s*([^|]+?)\s*\|", s) if inside else None
        if m: out.append(m.group(1).strip().title().replace(" And ", " and ").replace(" The ", " the ").replace(" For ", " for "))
    return out if len(out) >= 3 else []

def issues(site):
    flags = {k for k, v in ((site or {}).get("flags") or {}).items() if v}
    return [name for name, need in ISSUES if need is None or flags & need]

def site_summary(site, rules):
    site, rules = site or {}, rules or {}
    lines = [f"Local planning authority: {(site.get('lpa') or {}).get('name') or CHECK}",
             f"Flood zone: {site.get('flood_zone') if site.get('flood_zone') is not None else 'unknown ' + CHECK}"]
    for d in site.get("designations") or []:
        lines.append(f"{d.get('label')}: {d.get('name') or ''} ({d.get('reference') or ''}), {str(d.get('relation') or '').replace('_', ' ')}")
    lines += [f"Source unavailable, answer unknown: {u}" for u in site.get("unavailable") or []]
    lines += [f"Rule {r.get('status')}: {r.get('text')}" for r in rules.get("results") or []]
    lines += [f"Document needed: {d.get('doc')} ({d.get('why')})" for d in rules.get("documents") or []]
    return "\n".join(lines)

def proposal_text(facts, extra):
    p = extra.get("proposal") or ((extra.get("brief") or {}).get("proposal") or {}).get("description")
    return str(p) if p else _val(facts, "proposal", "monday_description", "job_name")


# ---------------------------------------------------------------- Claude
# Facts a Planning Statement may use. Contact details, money, chasing state and staff notes are left out: the
# statement goes on the public register, and Claude needs nothing it must not repeat.
PROMPT_FACTS = ("job_ref", "client", "client_other_names", "job_name", "service", "job_type", "monday_description",
                "client_type", "client_enterprise", "client_land", "client_tenure", "references", "owner",
                "site_address", "proposal", "stages_reached", "today")

def job_documents(docs):
    """The job folder's own documents (job card, drawings, assessments) as prompt text, each under its file name."""
    if not docs: return "JOB DOCUMENTS: none read. Dimensions, stock, need and reports are needed [check]."
    return ("JOB DOCUMENTS (text extracted from the job folder; use them for dimensions, materials, stock, hectares, "
            "need, history and reports, and name the document as the source, e.g. '(Agricultural Needs Assessment)'. "
            "Personal and financial details in them stay out of the statement. A document is evidence, not wording to "
            "copy):\n" + "\n\n".join(f"=== {d['name']} ===\n{d['text']}" for d in docs))

def build_prompt(facts, extra, order, assess, playbook):
    fx = {k: {"value": getattr(f, "value", f), "source": getattr(f, "source", "")} for k, f in facts.items()
          if k in PROMPT_FACTS}
    shape = {"sections": [{"heading": "...", "paragraphs": ["..."],
                          "subsections": [{"heading": "...", "paragraphs": ["..."]}]}]}
    return "\n\n".join(filter(None, [
        "You draft a Planning Statement for Banks Chartered Surveyors (a rural practice in England) supporting a full "
        "planning application. A chartered surveyor checks and finishes it. Write only from FACTS, SITE CHECK, PROPOSAL "
        "and JOB DOCUMENTS.",
        "RULES:\n" + "\n".join(f"{i}. {r}" for i, r in enumerate(RULES, 1)),
        f"Anything you need that is not given: say what is needed and put {CHECK} after it. In the Conclusion every "
        f"sentence about compliance, acceptability or the balance ends {DECIDE}.",
        "SECTIONS, in this order (headings exactly as given, without numbers):\n"
        + "\n".join(f"- {s}: {HINTS.get(kind(s), HINTS.get(_norm(s), ''))}" for s in order),
        "ASSESSMENT sub-sections (only these, in this order; put them in 'subsections' of Assessment):\n"
        + "\n".join(f"- {a}" for a in assess),
        "FIRM PLAYBOOK (follow it where it is more specific than the rules):\n" + playbook if playbook else "",
        "PROPOSAL:\n" + proposal_text(facts, extra),
        "SITE ADDRESS (planning brief): " + str(((extra.get("brief") or {}).get("site") or {}).get("address") or "not given [check]"),
        "SITE CHECK (open data, planning.data.gov.uk and Environment Agency):\n" + site_summary(extra.get("site"), extra.get("rules")),
        job_documents(extra.get("documents")),
        "FACTS (each with its source; nothing else is known):\n" + json.dumps(fx, ensure_ascii=False, indent=1, default=str),
        "Reply with ONE JSON object only (no prose, no code fences), in this shape:\n" + json.dumps(shape)]))

def parse(text):
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(text or "").strip())
    i, j = t.find("{"), t.rfind("}")
    obj = json.loads(t[i:j + 1]) if 0 <= i < j else None
    secs = obj.get("sections") if isinstance(obj, dict) else None
    if not isinstance(secs, list) or not any(isinstance(s, dict) and s.get("paragraphs") for s in secs):
        raise ValueError("no sections in the reply")
    return secs

def long_date(v):
    try: d = dt.date.fromisoformat(str(v)); return f"{d.day} {d.strftime('%B %Y')}"
    except ValueError: return v

def _paras(v):
    v = [v] if isinstance(v, str) else v if isinstance(v, list) else []
    v = [re.sub(r"\s+", " ", p).strip() for p in v if isinstance(p, str) and p.strip()]
    return [re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", p) for p in v]       # the module numbers paragraphs, not Claude

def mark_decide(text):
    """Append [surveyor to decide] to any sentence asserting compliance that is not already marked."""
    parts = re.split(r"(?<=[.!?])\s+", text)
    out = []
    for s in parts:
        if COMPLIANCE.search(s) and DECIDE not in s:
            m = re.match(r"^(.*?)([.!?]?)$", s, re.S)
            s = f"{m.group(1).rstrip()} {DECIDE}{m.group(2)}"
        out.append(s)
    return " ".join(out)


# ---------------------------------------------------------------- blocks
def appendix(site, rules):
    site, rules = site or {}, rules or {}
    rows = [["Local planning authority", (site.get("lpa") or {}).get("name") or CHECK, "site check"]]
    fz = site.get("flood_zone")
    rows.append(["Flood zone", f"Flood Zone {fz}" if fz is not None else f"unknown {CHECK}", "site check (Environment Agency)"])
    for d in site.get("designations") or []:
        name = " ".join(x for x in (d.get("name"), f"({d['reference']})" if d.get("reference") else "") if x)
        rows.append([d.get("label") or d.get("dataset") or CHECK, f"{name}, {str(d.get('relation') or '').replace('_', ' ')}".strip(", "),
                     f"site check ({d.get('source') or 'open data'})"])
    rows += [[f"Source unavailable: {u}", f"unknown {CHECK}", "site check"] for u in site.get("unavailable") or []]
    for r in rules.get("results") or []:
        st = str(r.get("status") or "")
        rows.append([r.get("id") or "rule", f"{st.upper()}: {r.get('text') or ''}" + (f" {CHECK}" if st in ("check", "fail") and CHECK not in str(r.get("text")) else ""),
                     "site check rules"])
    das = rules.get("das")
    if das: rows.append(["Design and Access Statement", ("needed: " if das.get("required") else "not needed: ") + str(das.get("why") or ""), "site check rules"])
    docs = [str(d.get("doc")) for d in rules.get("documents") or [] if d.get("doc")] or [f"Documents list {CHECK}"]
    return [{"type": "page_break"}, {"type": "heading", "level": 1, "text": "APPENDIX 1 – CONSTRAINTS AND CHECKS", "fixed": True},
            {"type": "table", "header": ["Constraint or check", "Result", "Source"], "rows": rows, "fixed": True},
            {"type": "heading", "level": 1, "text": "APPENDIX 2 – DOCUMENTS SUBMITTED", "fixed": True},
            {"type": "bullets", "items": docs, "fixed": True}]

BULLET = re.compile(r"^[-•*]\s+")

def numbered(paras, prefix):
    """Number paragraphs prefix1, prefix2 ...; lines Claude wrote as '- item' become one bullet list, unnumbered."""
    out, j = [], 0
    for p in paras:
        if BULLET.match(p):
            item = BULLET.sub("", p)
            if out and out[-1]["type"] == "bullets": out[-1]["items"].append(item)
            else: out.append({"type": "bullets", "items": [item]})
        else:
            j += 1
            out.append({"type": "para", "text": f"{prefix}{j} {p}"})
    return out

def fixed(text):
    return {"type": "para", "text": text, "fixed": True}

def draft(facts, extra, run_claude):
    extra = extra or {}
    site, rules = extra.get("site") or {}, extra.get("rules") or {}
    playbook = read_playbook(extra.get("playbook"))
    agri = bool(AGRI.search(" ".join([proposal_text(facts, extra), _val(facts, "service", "job_type", "client_enterprise")])))
    order = [h for h in playbook_sections(playbook) or SECTIONS if agri or kind(h) != "agricultural"]
    assess = issues(site)
    known = {k: Fact(getattr(f, "value", f), getattr(f, "source", "") or "given") for k, f in facts.items()}
    known.update({"_site": Fact(json.dumps(site, default=str), "site check"), "_rules": Fact(json.dumps(rules, default=str), "site check"),
                  "_proposal": Fact(proposal_text(facts, extra), "job"), "_nppf": Fact(NPPF, "module"),
                  "_documents": Fact(" ".join(d.get("text", "") for d in extra.get("documents") or []), "job folder")})
    known["_reference"] = Fact(REFERENCE + " " + " ".join(f"section {i}" for i in range(1, len(order) + 1)), "module")
    g = lambda t: _guard(t, known)

    try:
        got = {_norm(s.get("heading")): s for s in parse(run_claude(build_prompt(facts, extra, order, assess, playbook)))
               if isinstance(s, dict)}
        ai, why = True, ""
    except Exception as e:                               # Claude failed or replied with junk: skeleton
        got, ai, why = {}, False, str(e)[:120]

    lpa = (site.get("lpa") or {}).get("name") or CHECK
    address = _val(facts, "site_address") if facts.get("site_address") else (
        ((extra.get("brief") or {}).get("site") or {}).get("address") or CHECK)
    out = [{"type": "title", "text": "Planning Statement", "fixed": True},
           {"type": "para", "text": f"Site: {address}", "fixed": True},
           {"type": "para", "text": f"Local planning authority: {lpa}", "fixed": True},
           {"type": "para", "text": f"Applicant: {_val(facts, 'client')}", "fixed": True},
           {"type": "para", "text": f"Prepared by: {_val(facts, 'owner')}, Banks Chartered Surveyors, on behalf of the Applicant", "fixed": True},
           {"type": "para", "text": f"Date: {long_date(_val(facts, 'today'))}", "fixed": True},
           {"type": "para", "text": f"Job reference: {_val(facts, 'job_ref')}", "fixed": True}]
    if not ai: out.append({"type": "para", "text": f"{CHECK} Claude did not draft this statement ({why or 'no reply'}): headings only, to be written.", "fixed": True})
    out.append({"type": "page_break"})

    n = 0
    for head in order:
        k, sec = kind(head), got.get(_norm(head)) or next((v for h, v in got.items() if kind(h) == kind(head)), {})
        paras = [g(p) for p in _paras(sec.get("paragraphs"))]
        if k == "conditions" and not paras: continue                    # optional: only when Claude wrote some
        n += 1
        out.append({"type": "heading", "level": 1, "text": f"{n}.0 {head.upper()}", "fixed": True})
        if k == "conclusion": paras = [mark_decide(p) for p in paras]
        if k == "assessment":                                           # one opening paragraph, then 7.2, 7.3 ...
            out += numbered(paras[:1], f"{n}.")
            subs = {_norm(x.get("heading")): x for x in sec.get("subsections") or [] if isinstance(x, dict)}
            for i, a in enumerate(assess, 1 + bool(paras)):
                out.append({"type": "heading", "level": 2, "text": f"{n}.{i} {a}", "fixed": True})
                sp = [g(p) for p in _paras(subs.get(_norm(a), {}).get("paragraphs"))]
                if not sp: out.append(fixed(f"{n}.{i}.1 {CHECK} The Applicant's case on {a.lower()}, ending with a view {DECIDE}."))
                out += numbered(sp, f"{n}.{i}.")
            continue
        if not paras: out.append(fixed(f"{n}.1 {CHECK} {HINTS.get(k, 'To be written.')}"))
        out += numbered(paras, f"{n}.")
    return out + appendix(site, rules)
