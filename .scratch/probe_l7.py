import json, sys, urllib.request
sys.path.insert(0, "shapez-ai/python")
from planner.shape_analyzer import analyze_target_goal, plan_shape_chain
for code in ["CrCrCrCr", "RbRb----", "CpCpCpCp", "CgScScCg"]:
    r = analyze_target_goal(code)
    print(code, "->", r.op_type, "raw=", r.raw_shape, "color=", r.color, "chain=", r.chain)

op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
req = urllib.request.Request("http://127.0.0.1:8765/api/rpc",
    data=json.dumps({"action":"get_game_state","params":{},"timeout":20}).encode(),
    headers={"Content-Type":"application/json"})
env = json.loads(op.open(req, timeout=30).read())
st = env["result"]
if isinstance(st, dict) and "result" in st: st = st["result"]
print("level", st["level"], "goal", st["goal"])
kinds = {}
for p in st["patches"]:
    kinds[(p["type"], p["item"])] = kinds.get((p["type"], p["item"]), 0) + 1
print(json.dumps({f"{k[0]}/{k[1]}": v for k, v in kinds.items()}, ensure_ascii=False))
print("sample patches:", [p for p in st["patches"] if p["type"] != "shape"][:6])
