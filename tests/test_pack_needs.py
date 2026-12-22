"""Pack needs: the template check (who answers, where the agent looks) and each question's starting status. No network."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from register import pack_needs as N  # noqa: E402

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok = ok and bool(cond)

def tpl(*qs):
    return {"type": "demo", "report": "Demo", "questions": list(qs), "photos": []}

good = tpl({"id": "owner", "q": "Registered owner", "who": "client", "get": [{"from": "master", "key": "client.name"}, {"from": "evidence"}]},
           {"id": "flood", "q": "Flood zone", "who": "surveyor", "get": [{"from": "public", "topic": "flood"}]},
           {"id": "docs", "q": "Agreement number", "who": "office", "get": [{"from": "documents", "words": "agreement|offer"}]},
           {"id": "price", "q": "Guide price", "who": "surveyor", "judgement": True},
           {"id": "use", "q": "Use of the building on 24 July 2023", "who": "client", "get": []})

# test_validate_ok
check("a good template has no problems", N.validate(good) == [])
# test_unknown_master_key
p = N.validate(tpl({"id": "a", "q": "A", "who": "office", "get": [{"from": "master", "key": "client.shoe_size"}]}))
check("an unknown master key is a problem", any("client.shoe_size" in x for x in p))
# test_unknown_public_topic
p = N.validate(tpl({"id": "a", "q": "A", "who": "office", "get": [{"from": "public", "topic": "weather"}]}))
check("an unknown public topic is a problem", any("weather" in x for x in p))
# unknown source kind
p = N.validate(tpl({"id": "a", "q": "A", "who": "office", "get": [{"from": "google"}]}))
check("an unknown source kind is a problem", any("google" in x for x in p))
# test_judgement_with_get
p = N.validate(tpl({"id": "a", "q": "Market value", "who": "surveyor", "judgement": True, "get": [{"from": "evidence"}]}))
check("judgement with a source is a problem", any("judgement" in x.lower() for x in p))
# test_fee_words_with_get
p = N.validate(tpl({"id": "a", "q": "Fee for the work", "who": "office", "get": [{"from": "evidence"}]}))
check("a fee question the agent would look up is a problem", any("fee" in x.lower() for x in p))
p = N.validate(tpl({"id": "a", "q": "Rent passing", "who": "client", "get": [{"from": "documents", "words": "lease"}]}))
check("a rent question the agent would look up is a problem", any("rent" in x.lower() for x in p))
p = N.validate(tpl({"id": "a", "q": "Is building recording likely?", "who": "surveyor", "get": [{"from": "evidence"}]}))
check("a question asking for a decision the agent would look up is a problem", any("decision" in x for x in p))
p = N.validate(tpl({"id": "a", "q": "Print the acreage or not?", "who": "surveyor", "get": [{"from": "evidence"}]}))
check("an 'or not?' question with sources is a problem", any("decision" in x for x in p))
p = N.validate(tpl({"id": "a", "q": "Is the client's consent to accept the offer on file?", "who": "office", "get": [{"from": "evidence"}]}))
check("a plain fact about acceptance is fine", p == [])
# test_missing_who
p = N.validate(tpl({"id": "a", "q": "A", "get": []}))
check("a question without who is a problem", any("who" in x for x in p))
p = N.validate(tpl({"id": "a", "q": "A", "who": "agent", "get": []}))
check("who must be office, surveyor or client", any("who" in x for x in p))
# test_duplicate_id
p = N.validate(tpl({"id": "a", "q": "A", "who": "office", "get": []}, {"id": "a", "q": "B", "who": "office", "get": []}))
check("a repeated question id is a problem", any("a" in x and "twice" in x for x in p))
p = N.validate(tpl({"id": "a", "q": "", "who": "office", "get": []}))
check("an empty question is a problem", bool(p))

# options and pick: 2 to 9 different answers of at most 40 characters; pick one or many, only with options
def opts(o, **kw):
    return tpl({"id": "a", "q": "Sole, joint or sub-agent?", "who": "surveyor", "get": [], "options": o, **kw})
check("good options are accepted", N.validate(opts(["Sole agent", "Joint agent"])) == [])
check("five options with pick many are accepted", N.validate(opts(["A", "B", "C", "D", "E"], pick="many")) == [])
check("pick one is accepted", N.validate(opts(["Yes", "No"], pick="one")) == [])
check("a 40-character option is accepted", N.validate(opts(["x" * 40, "y"])) == [])
check("one option is a problem", any("options must be" in x for x in N.validate(opts(["Only one"]))))
check("ten options are a problem", any("options must be" in x for x in N.validate(opts(list("abcdefghij")))))
check("options must be a list", any("options must be" in x for x in N.validate(opts("Yes"))))
check("a 41-character option is a problem", any("41 characters" in x for x in N.validate(opts(["x" * 41, "y"]))))
check("a repeated option is a problem, whatever the case", any("twice" in x for x in N.validate(opts(["Yes", " yes "]))))
check("an empty option is a problem", any("non-empty" in x for x in N.validate(opts(["Yes", "  "]))))
check("pick without options is a problem",
      any("pick needs options" in x for x in N.validate(tpl({"id": "a", "q": "A", "who": "office", "get": [], "pick": "many"}))))
check("pick must be one or many", any("pick must be one or many" in x for x in N.validate(opts(["Yes", "No"], pick="some"))))
check("options on a judgement question are checked",
      any("options must be" in x for x in N.validate(tpl({"id": "a", "q": "Guide price", "who": "surveyor", "judgement": True, "options": ["one"]}))))

# start_status and derived_group
S = N.start_status
check("start: judgement", S({"q": "Value", "who": "surveyor", "judgement": True}) == "judgement")
check("start: agent when it has sources", S({"q": "A", "who": "client", "get": [{"from": "evidence"}]}) == "agent")
check("start: who when no sources", S({"q": "A", "who": "client", "get": []}) == "client")
check("start: surveyor", S({"q": "A", "who": "surveyor", "get": []}) == "surveyor")
# test_start_status_legacy
check("legacy agent with prefill", S({"group": "agent", "prefill": "client.name", "q": "A"}) == "agent")
check("legacy agent without prefill", S({"group": "agent", "q": "A"}) == "agent")
check("legacy office", S({"group": "office", "q": "A"}) == "office")
check("legacy client", S({"group": "client", "q": "A"}) == "client")
G = N.derived_group
check("group: agent", G({"q": "A", "who": "client", "get": [{"from": "evidence"}]}) == "agent")
check("group: surveyor -> office", G({"q": "A", "who": "surveyor", "get": []}) == "office")
check("group: judgement -> office", G({"q": "A", "who": "surveyor", "judgement": True}) == "office")
check("group: client", G({"q": "A", "who": "client", "get": []}) == "client")

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
