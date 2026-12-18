"""Write job_rules.json (the chain daily_scan.py reads) from register/rules.py, the one place the chains are kept.
Run from the emailsync folder: python tools/gen_job_rules.py   (the same as python -m register.rules)
tests/test_rules_sync.py fails when the committed job_rules.json is not what this writes."""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from register import rules as RR

PATH = HERE / "job_rules.json"

def generate(path=PATH):
    """The job_rules.json content: the committed file's service patterns, with every chain from rules.py."""
    return RR.to_json(json.load(open(path, encoding="utf-8"))["services"])

def text(data):
    return json.dumps(data, ensure_ascii=False, indent=1)

if __name__ == "__main__":
    data = generate()
    PATH.write_text(text(data), encoding="utf-8")
    print("job_rules.json:", sum(len(v) for v in data["rules"].values()), "steps", file=sys.stderr)
