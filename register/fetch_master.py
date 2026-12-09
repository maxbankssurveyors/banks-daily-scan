"""
fetch_master.py - downloads a read-only copy of the live master spreadsheet, for the "Job board only" run.
    python -m register.fetch_master output/register/board_master.xlsx
It only reads: nothing is ever uploaded or changed in SharePoint.
"""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "cards"))
from common import settings                 # noqa: E402
from run_cards import make_sp               # noqa: E402

REGISTER = ("Banks Chartered surveyors/Clients/Banks Client Records List/BANKS CLIENT MASTER SPREADSHEET/"
            "Banks Client Register - (MASTER SPREADSHEET).xlsx")


def main(dest):
    cfg = settings()
    sp = make_sp(cfg, lambda s: print(s, flush=True))
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    if not sp.download(cfg.get("REGISTER_PATH") or REGISTER, dest):
        sys.exit("The master spreadsheet was not found in SharePoint")
    print(f"master copied to {dest} (read only)")


if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit(__doc__)
    main(sys.argv[1])
