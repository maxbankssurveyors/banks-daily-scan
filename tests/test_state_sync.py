"""state_sync: the state never overwrites a config file the code has (no network)."""
import sys, importlib.util
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("state_sync", ROOT / "state_sync.py")
S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok = ok and bool(cond)
check("committed config wins: staff list and how-tos", S.code_config("config/staff.csv") and S.code_config("config/howto/admin.md"))
check("a config file only in the state is restored", not S.code_config("config/only_in_the_state.csv"))
check("output and register data are always restored", not S.code_config("output/last_good_run.json") and not S.code_config("register/data/x.csv"))
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
