
import sys
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
from planner.shape_analyzer import analyze_target_goal
for t in ["Cu------", "CuCuCuCu", "RuRuRuRu"]:
    r = analyze_target_goal(t)
    print(t, {k: v for k, v in vars(r).items()})
