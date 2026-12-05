import json, urllib.request
from collections import defaultdict, Counter
import sys
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
from planner.route_validator import outbound_tile
from bridge.protocol import EntitySpec

op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=40):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout+10).read()).get("result")

st = rpc("get_game_state")
st = st.get("result", st)
ents = st.get("entities") or []
belts = {(e["x"], e["y"]): e for e in ents if e["building"] == "belt"}
graph = {}
for t, e in belts.items():
    graph[t] = outbound_tile(EntitySpec(**{k: e.get(k) for k in ("building","x","y","rotation","rotationVariant","variant","layer") if e.get(k) is not None}))
# targets that are belts
targets = Counter(graph.values())
print("belts", len(belts), "distinct targets", len(targets))
missing = [(t, d) for t, d in graph.items() if d not in belts and d not in {(e["x"], e["y"]) for e in ents}]
print("dangling into empty", len(missing), missing[:5])
multi = [(d, c) for d, c in targets.items() if c > 1 and d in belts]
print("merged targets (2+ belts into one)", len(multi), multi[:6])

# cycle detection
state = {}
cycles = []
def dfs(n, stack):
    state[n] = 1
    stack.append(n)
    nxt = graph.get(n)
    if nxt in graph:
        if state.get(nxt) == 1:
            i = stack.index(nxt)
            cycles.append(stack[i:] + [nxt])
        elif state.get(nxt) is None:
            dfs(nxt, stack)
    stack.pop()
    state[n] = 2
for n in list(graph):
    if state.get(n) is None:
        dfs(n, [])
print("cycles", len(cycles), [c[:8] for c in cycles[:3]])
lens = sorted(len(c) for c in cycles)
print("cycle lens", lens[:10])
