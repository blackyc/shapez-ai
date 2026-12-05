import sys, json
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
from planner.shape_analyzer import analyze_target_goal, plan_shape_assembly, stack_shape_codes, single_quadrant_code, paint_shape_code
for goal in ["CgScScCg", "CbCbCbRb:CwCwCwCw", "ScScScSc", "Cu------", "RbRb----"]:
    r = analyze_target_goal(goal)
    print(goal, "->", r.op_type, r.raw_shape, "atoms" , (len(r.assembly["atoms"]) if r.assembly else None))
a = plan_shape_assembly("CgScScCg")
for at in a["atoms"]:
    print(at["layer"], at["quadrant"], at["shape_code"], at["color_code"], at["raw"], at["chain"])
print("merge", a["merge_order"])
b = plan_shape_assembly("CbCbCbRb:CwCwCwCw")
print("L12 atoms", len(b["atoms"]), "merges", len(b["merge_order"]))
