import sys, json
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
from planner.design_selector import DesignSelector, RuntimeCompatibility
from planner.shape_analyzer import analyze_target_goal

req = analyze_target_goal("Cu------")
compat = RuntimeCompatibility.from_game_state({
    "entities": [{"x": 1, "y": 2}],
    "unlockedBuildings": ["belt","miner","cutter","rotater","trash","hub"],
    "goal": {"shape": "Cu------"},
    "hub": {"x": -2, "y": -2, "width": 4, "height": 4},
    "level": 6,
})
sel = DesignSelector()
res = sel.select("Cu------", compat, requirement=req, anchor=(-40, 40))
print("summary:", res.summary())
print("fallback:", res.fallback_reason)
print("history:", json.dumps(res.history_payload(), ensure_ascii=False)[:600])
for c in res.candidates:
    print(" -", c.describe())
