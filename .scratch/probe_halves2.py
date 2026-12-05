
import sys
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
from planner.shape_analyzer import ShapeLayer
def show(tag, lay):
    print(tag, lay.to_code())
s = ShapeLayer.from_string("Cu----Cu")
a, b = s.cut_half()
show("Cu----Cu left ", a); show("Cu----Cu right", b)
show("Cu----Cu cw    ", s.rotate_cw())
q = ShapeLayer.from_string("CuCuCuCu")
l, r = q.cut_half()
show("raw left       ", l); show("raw right      ", r)
show("raw left cw    ", l.rotate_cw())
show("cw then left   ", l.rotate_cw().cut_half()[0])
show("cw then right  ", l.rotate_cw().cut_half()[1])
