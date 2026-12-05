
import sys
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
from planner.shape_analyzer import ShapeLayer
s = ShapeLayer("Cu----Cu")
a, b = s.cut_half()
print("cut halves of Cu----Cu:", repr(a), repr(b))
for name, lay in (("left", a), ("right", b)):
    print(name, "raw", repr(lay.get_key()) if hasattr(lay,'get_key') else lay)
try:
    print("left value", a)
    print("right value", b)
except Exception as e:
    print("err", e)
print("rotate_cw of Cu----Cu:", ShapeLayer("Cu----Cu").rotate_cw())
s2 = ShapeLayer("CuCuCuCu")
l2, r2 = s2.cut_half()
print("CuCuCuCu halves:", l2, r2)
print("rotate_cw(left):", l2.rotate_cw())
