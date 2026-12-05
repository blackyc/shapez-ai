
import sys, json
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
from planner.router import ConveyorRouter
from planner.shape_analyzer import analyze_target_goal, apply_chain
req = analyze_target_goal("Cu------")
r = ConveyorRouter()
specs = r.plan_chain_and_conveyor((-9, 7), (-3, -1), 90, set(), req.chain, spine_dir=0)
if specs is None:
    print("NO PLAN")
else:
    for s in specs:
        print(s.building, s.x, s.y, "rot", s.rotation, "variant", s.variant)
    print("count", len(specs))
    print("dup-tiles", len(specs) - len({(s.x, s.y) for s in specs}))
    print("shape replay", apply_chain(req.raw_shape, req.chain))
    auto = r.plan_chain_and_conveyor((-9, 7), (-3, -1), 90, set(), req.chain)
    print("auto-spine count", len(auto) if auto else None)
    print("auto spine first", auto[0].building, auto[0].rotation if auto else None)
