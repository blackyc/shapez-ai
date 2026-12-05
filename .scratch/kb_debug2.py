import sys, traceback
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import kb
d = ROOT / "knowledge" / "designs" / "chain" / "level6-cut-rotate-cut"
try:
    rec = kb.load_design(d)
    print("loaded", list(rec), len(rec["layout"]["objects"]))
except Exception:
    traceback.print_exc()
