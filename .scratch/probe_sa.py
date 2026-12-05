
import sys
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
import planner.shape_analyzer as sa
print(sa.__file__)
sl = sa.ShapeLayer.from_string("CuCuCuCu")
left, right = sl.cut_half()
print("left", left.to_code(), "right", right.to_code())
print("left.cw", left.rotate_cw().to_code())
print("target", repr("Cu------"), len("Cu------"))
print("match", "Cu------" == left.rotate_cw().to_code())
print("pure_raw", sa.ParsedShape.from_code("Cu------").is_pure_raw())
r = sa.analyze_target_goal("Cu------")
print(r.op_type, r.raw_shape, r.keep_half, r.rotation)
print([n for n in dir(sa) if "analy" in n])
