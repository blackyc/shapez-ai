import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shapez-ai" / "python"))
from planner.design_selector import DesignSelector
sel = DesignSelector()
entries = sel._entries()
print("entries:", [e.get("id") for e in entries])
for e in entries:
    rec = sel._load(e)
    print(" load", e.get("id"), "->", None if rec is None else list(rec.keys()))
    if rec is not None:
        print("   layout objects", len((rec.get("layout") or {}).get("objects") or []),
              "ports", json.dumps((rec.get("design") or {}).get("ports"), ensure_ascii=False)[:200])
