import sys, json
from pathlib import Path
sys.path.insert(0, ".")
from planner.router import ConveyorRouter
from planner.blueprints import Blueprint, BLUEPRINTS_ROOT, compare_blueprint
from planner.route_validator import validate_route

router = ConveyorRouter()
specs = router.plan_cut_and_paint_line(
    shape_patch_tile=(6, -7), color_patch_tile=(11, 52),
    hub_entry_tile=(1, 2), entry_direction=0, obstacles=set(), keep_half=1, rotation=0,
)
bp = Blueprint.capture("smoke_lvl8_RbRb----", [s.model_dump() for s in specs],
                       meta={"level": 8, "target_shape": "RbRb----", "entities": len(specs)})
path = bp.save(root=BLUEPRINTS_ROOT / "lines")
print("SAVED", path, "parts", len(bp.entities), "origin", bp.origin)
loaded = Blueprint.load("smoke_lvl8_RbRb----", root=BLUEPRINTS_ROOT / "lines")
print("ROUNDTRIP", len(loaded.entities) == len(bp.entities))
pasted = loaded.to_specs(bp.origin)
diff = compare_blueprint(loaded, [s.model_dump() for s in pasted], anchor=bp.origin)
print("COMPARE", diff["ok"], diff["checked"], diff["missing"][:3], diff["mismatched"][:3])
print("VALID", validate_route(pasted, router.hub_tiles)["ok"])
rot = loaded.transformed(rotate=180)
print("ROTATED parts", len(rot.entities), "max", max(e["x"] for e in rot.entities), max(e["y"] for e in rot.entities))
Path(path).unlink()
print("CLEANED", not Path(path).exists())
