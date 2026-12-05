import sys
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
from planner.shape_analyzer import analyze_target_goal, plan_shape_chain, apply_chain
for shape in ["CgScScCg", "CbCbCbRb:CwCwCwCw", "ScScScSc", "CpCpCpCp", "Cu------"]:
    req = analyze_target_goal(shape)
    print(shape, "->", req.op_type, "raw=", req.raw_shape, "keep=", req.keep_half, "rot=", req.rotation, "color=", req.color, "mix=", req.color_mix, "chain=", req.chain)
