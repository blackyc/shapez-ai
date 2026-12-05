import json, sys, urllib.request
sys.path.insert(0, "E:/shapez-AI/shapez-ai/python")
from planner.router import ConveyorRouter
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=20):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout+5).read()).get("result")
st = rpc("get_game_state")
obstacles = set()
router = ConveyorRouter()
obstacles = router.obstacles_from_entities(st.get("entities") or [])
print("obstacle count:", len(obstacles))
for ms in (4000, 20000, 60000):
    p = router.find_path((71,-23), (0,2), set(obstacles), max_search=ms)
    print("max_search", ms, "->", None if p is None else len(p))
p = router.find_path((71,-23), (0,2), set(), max_search=20000)
print("no obstacles ->", None if p is None else len(p))
import inspect
src = inspect.getsource(router.find_path)
print(src[:1200])
