import json, urllib.request, time
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=30):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout+10).read()).get("result")

state = rpc("get_game_state")
patches = state.get("result", state).get("patches") or []
def occupied(x, y):
    r = rpc("inspect_tile", {"x": x, "y": y})
    r = r.get("result", r)
    low = (r or {}).get("lower") or {}
    return bool(low.get("type") or low.get("key"))

picked = None
for p in patches:
    px, py = p["tileX"], p["tileY"]
    cells = [(px, py-1), (px, py-2), (px, py-3), (px, py-4), (px+1, py-2), (px+2, py-2)]
    if any(occupied(cx, cy) for cx, cy in cells):
        continue
    picked = (px, py)
    break
print("PICKED", picked, "item", [ (p["tileX"], p["tileY"]) for p in patches if (p["tileX"], p["tileY"]) == picked ][:1])
if not picked:
    raise SystemExit("no free patch")
px, py = picked
ents = [
    {"building":"miner","x":px,"y":py,"rotation":0},
    {"building":"belt","x":px,"y":py-1,"rotation":0},
    {"building":"balancer","x":px,"y":py-2,"rotation":0,"variant":"splitter"},
    {"building":"belt","x":px,"y":py-3,"rotation":0},
    {"building":"trash","x":px,"y":py-4,"rotation":0},
    {"building":"belt","x":px+1,"y":py-2,"rotation":90},
    {"building":"trash","x":px+2,"y":py-2,"rotation":0},
]
print("PRE", rpc("preflight_check", {"entities": ents}))
print("EXEC", rpc("execute_batch", {"entities": ents}))
code = """
const pts = [[%d,%d],[%d,%d],[%d,%d],[%d,%d]];
const out = [];
for (const p of pts) {
  const e = root.map.getTileContent({x: p[0], y: p[1]}, "regular");
  if (!e) { out.push(p[0]+","+p[1]+": empty"); continue; }
  const b = e.components.Belt;
  out.push(p[0]+","+p[1]+(b && b.assignedPath ? " items="+(b.assignedPath.items||[]).length : " no-belt"));
}
return out;
""" % (px, py-1, px, py-3, px+1, py-2, px+2, py-2)
for i in range(3):
    time.sleep(8)
    print("S", i, json.dumps(rpc("eval_code", {"code": code}).get("result"), ensure_ascii=False))
print("CLEAN", rpc("delete_batch", {"coords": [{"x":e["x"],"y":e["y"]} for e in ents], "force": True}))
