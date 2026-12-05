
import json, time, urllib.request

URL = "http://127.0.0.1:8765/api/rpc"
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def rpc(action, params=None, timeout=25):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode("utf-8")
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
    with opener.open(req, timeout=timeout + 10) as r:
        return json.loads(r.read().decode("utf-8"))

def ok(res):
    if not res.get("success"):
        raise SystemExit("RPC FAIL: " + json.dumps(res)[:600])
    return res["result"]

st = ok(rpc("get_game_state"))
ents = st.get("entities", [])
print("level", st.get("level"), "goal", st.get("goal"), "entities", len(ents), "rev", st.get("revision"))
kill = [{"x": e["x"], "y": e["y"]} for e in ents if not str(e.get("building", "")).lower().startswith("hub")
        and str(e.get("building", "")) != "SkHubBuilding"]
print("to delete", len(kill))
if kill:
    print("delete ->", json.dumps(ok(rpc("delete_batch", {"coords": kill}))))
time.sleep(0.5)
st = ok(rpc("get_game_state"))
print("after cleanup entities", len(st.get("entities", [])), "rev", st.get("revision"))

r = 0
specs = [
    {"building": "miner", "x": -9, "y": 7, "rotation": 0},
    {"building": "belt", "x": -9, "y": 6, "rotation": 0},
    {"building": "cutter", "x": -9, "y": 5, "rotation": 0, "rotationVariant": 0},
    {"building": "trash", "x": -8, "y": 4, "rotation": 0},
    {"building": "belt", "x": -9, "y": 4, "rotation": 0},
    {"building": "belt", "x": -9, "y": 3, "rotation": 0},
    {"building": "rotater", "x": -9, "y": 2, "rotation": 0, "rotationVariant": 0},
    {"building": "belt", "x": -9, "y": 1, "rotation": 0},
    {"building": "cutter", "x": -9, "y": 0, "rotation": 0, "rotationVariant": 0},
    {"building": "trash", "x": -9, "y": -1, "rotation": 0},
    {"building": "belt", "x": -8, "y": -1, "rotation": 90},
    {"building": "belt", "x": -7, "y": -1, "rotation": 90},
    {"building": "belt", "x": -6, "y": -1, "rotation": 90},
    {"building": "belt", "x": -5, "y": -1, "rotation": 90},
    {"building": "belt", "x": -4, "y": -1, "rotation": 90},
    {"building": "belt", "x": -3, "y": -1, "rotation": 90},
]
pf = ok(rpc("preflight_check", {"entities": specs}))
print("preflight", json.dumps(pf)[:400])
res = rpc("execute_batch", {"entities": specs, "expectedRevision": st.get("revision"), "force": True})
print("execute", json.dumps(res)[:600])
time.sleep(2.0)

verify_js = """
const coords = [[-9,7],[-9,6],[-9,5],[-8,5],[-8,4],[-9,4],[-9,3],[-9,2],[-9,1],[-9,0],[-8,0],[-9,-1],[-8,-1],[-7,-1],[-6,-1],[-5,-1],[-4,-1],[-3,-1],[-2,-1]];
const out = [];
for (const c of coords) {
  const x = c[0], y = c[1];
  const e = root.map.getLayerContentXY(x, y, "regular");
  const sc = e && e.components.StaticMapEntity;
  const o = { x: x, y: y, b: sc ? sc.getMetaBuilding().getId() : null };
  if (sc) { o.r = sc.rotation; o.v = sc.rotationVariant; o.o = sc.origin.x + "," + sc.origin.y; }
  const belt = e && e.components.Belt;
  if (belt) {
    const p = belt.assignedPath;
    o.path = p ? p.entityPath.length : 0;
    o.items = p ? p.items.length : 0;
    o.acc = p ? !!p.boundAcceptor : false;
    o.dest = p ? (p.boundAcceptor ? "acc" : (p.spacingToFirstItem !== undefined ? "none" : "?")) : "nopath";
  }
  out.push(o);
}
return out;
"""
v = ok(rpc("eval_code", {"code": verify_js}))
for row in v:
    print(json.dumps(row, ensure_ascii=False))
st = ok(rpc("get_game_state"))
print("delivered", st.get("goal"), "entities", len(st.get("entities", [])), "rev", st.get("revision"))
