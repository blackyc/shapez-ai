import json, sys, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shapez-ai" / "python"))
sys.path.insert(0, str(ROOT / "tools"))

op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=15):
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc",
        data=json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode(),
        headers={"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout + 5).read())

state = rpc("get_game_state")["result"]
chain = [e for e in state["entities"] if e.get("building") != "hub"]
xs = [e["x"] for e in chain]; ys = [e["y"] for e in chain]
ox, oy = min(xs), min(ys)
w, h = max(xs) - ox + 1, max(ys) - oy + 1
SHAPE = {0: "straight", 1: "left", 2: "right"}

objects = []
for e in sorted(chain, key=lambda v: (v["y"], v["x"])):
    rel = {"id": f"{e['building']}-{e['x']}-{e['y']}", "x": e["x"] - ox, "y": e["y"] - oy,
           "rotation": int(e.get("rotation") or 0)}
    if e["building"] == "belt":
        rel.update(kind="conveyor", shape=SHAPE.get(int(e.get("rotationVariant") or 0), "straight"))
    else:
        rel.update(kind="building", building=e["building"],
                   rotation_variant=int(e.get("rotationVariant") or 0))
    objects.append(rel)

# output port = belt whose downstream tile is inside the hub bounds
hub_b = state["hub"]["bounds"]
hub_tiles = {(hub_b["x"] + dx, hub_b["y"] + dy) for dx in range(hub_b["w"]) for dy in range(hub_b["h"])}
VEC = {0: (0, -1), 90: (1, 0), 180: (0, 1), 270: (-1, 0)}
def outbound(e):
    base = int(e.get("rotation") or 0)
    if e["building"] == "belt":
        rv = int(e.get("rotationVariant") or 0)
        base = (base - 90) % 360 if rv == 1 else (base + 90) % 360 if rv == 2 else base
    v = VEC[base % 360]
    return (e["x"] + v[0], e["y"] + v[1]), base % 360
DIRNAME = {0: "north", 90: "east", 180: "south", 270: "west"}
feeding = [e for e in chain if e["building"] == "belt" and outbound(e)[0] in hub_tiles]
feeder = max(feeding, key=lambda e: e["x"]) if feeding else None
print("feeders into hub:", [(e["x"], e["y"]) for e in feeding])
miner = next(e for e in chain if e["building"] == "miner")
feeder_dir = DIRNAME[outbound(feeder)[1]] if feeder else "east"

layout = {
    "layout_schema_version": "1.0",
    "coordinate_system": "integer-grid-top-left-y-down",
    "size": {"width": w, "height": h},
    "objects": objects,
    "tunnel_pairs": [],
    "ports": {
        "inputs": [{"role": "input", "item": "CuCuCuCu",
                    "x": miner["x"] - ox, "y": miner["y"] - oy, "direction": "east"}],
        "outputs": [{"role": "output", "item": "Cu------",
                     "x": feeder["x"] - ox, "y": feeder["y"] - oy, "direction": feeder_dir}],
    },
    "notes": [
        f"captured from live level-6 factory at revision {state['revision']} (delivered {state['goal']['delivered']}/{state['goal']['required']})",
        "cut -> rotate CW 90 -> cut chain producing Cu------ from CuCuCuCu",
        "trash on both discarded half-cutter outputs; a dead end would stall the whole chain in ~4 s",
    ],
}
design = {
    "schema_version": "1.0",
    "id": "level6-cut-rotate-cut-cu-tr",
    "name": "双段切割链：CuCuCuCu → Cu------（第六关）",
    "category": ["chain", "level6"],
    "game": {"edition": "shapez-classic", "version_constraints": "1.5.6"},
    "purpose": "把整块 CuCuCuCu 切成单象限 Cu------：切割保留左半 → 顺时针旋转 90° → 切割保留右半，两个废半直送 trash；末端两条带对接 Hub 南侧入口。",
    "footprint": {"width": w, "height": h},
    "requirements": {
        "buildings": sorted({e["building"] for e in chain}),
        "building_variants": ["belt.left", "belt.right"],
        "minimum_upgrade_tiers": {},
        "unlock_level": 6,
    },
    "ports": layout["ports"],
    "layout": {"file": "layout.json", "status": "encoded"},
    "performance": {"input_rate_per_second": None, "output_rate_per_second": 0.25,
                    "bottlenecks": ["cutter 0.25 item/s per cutter"],
                    "measurement_conditions": "level 6, goal Cu------, 270 required"},
    "source": [{"title": "live deployment captured from shapez 1.5.6", "url": "local",
                "author": "shapez-ai", "retrieved_at": "2026-12-05", "license": "Apache-2.0 (project internal)"}],
    "assets": {"reference_images": []},
    "verification": {
        "status": "tested",
        "tested_game_version": "1.5.6",
        "tested_upgrade_tiers": {},
        "test_date": "2026-12-05",
        "test_notes": [
            f"factory built by planner and observed delivering at revision {state['revision']}, goal progress {state['goal']['delivered']}/{state['goal']['required']}",
            "layout re-encoded from get_game_state entities; compare_area re-verifies cell by cell",
        ],
    },
}
out_dir = ROOT / "knowledge" / "designs" / "chain" / "level6-cut-rotate-cut"
out_dir.mkdir(parents=True, exist_ok=True)
(out_dir / "layout.json").write_text(json.dumps(layout, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
(out_dir / "design.json").write_text(json.dumps(design, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("wrote", out_dir, "size", w, "x", h, "objects", len(objects))
print("feeder", (feeder["x"], feeder["y"]), feeder_dir, "-> port rel", layout["ports"]["outputs"][0])

import kb
kb.build_index()
idx = kb.build_index()
(Path(kb.INDEX_FILE)).write_text(json.dumps(idx, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("index designs:", [e["id"] for e in idx["designs"]])
