import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import kb
d = ROOT / "knowledge" / "designs" / "chain" / "level6-cut-rotate-cut"
p = d / "design.json"
doc = json.loads(p.read_text(encoding="utf-8"))
doc["id"] = d.name
p.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
idx = kb.build_index()
Path(kb.INDEX_FILE).write_text(json.dumps(idx, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("ids:", [(e["id"], e["status"], e["buildings"]) for e in idx["designs"]])
print("find:", bool(kb.find_design(d.name)))
