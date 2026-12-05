
import json, time, urllib.request

def rpc(action, params=None, timeout=25):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout+10) as r:
        return json.loads(r.read().decode())

st = rpc("get_game_state")["result"]
ents = {(e["x"], e["y"]) for e in st["entities"]}
patch_tiles = set()
for p in st["patches"]:
    s = p.get("size", 1)
    for dx in range(s):
        for dy in range(s):
            patch_tiles.add((p["tileX"]+dx, p["tileY"]+dy))

def free(tiles):
    for t in tiles:
        if t in ents or t in patch_tiles:
            return False
    return True

cands = [(p["tileX"], p["tileY"]) for p in st["patches"] if p.get("item") == "CuCuCuCu"]
chosen = None
for (px, py) in cands:
    need = [(px,py),(px+1,py),(px+2,py),
            (px+2,py-1),(px+3,py-1),
            (px+2,py-2),(px+3,py-2),
            (px+1,py-1),(px+4,py-1),(px+1,py-2),(px+4,py-2)]
    if free(need):
        chosen = (px, py, need)
        break
print("chosen patch:", chosen[:2] if chosen else None, "cands:", cands)
if not chosen:
    raise SystemExit("no site")
px, py, need = chosen

specs = [
    {"building":"miner","x":px,"y":py,"rotation":90},
    {"building":"belt","x":px+1,"y":py,"rotation":90},
    {"building":"belt","x":px+2,"y":py,"rotation":0},
    {"building":"cutter","x":px+2,"y":py-1,"rotation":0,"variant":"default"},
    {"building":"belt","x":px+2,"y":py-2,"rotation":0},
    {"building":"belt","x":px+3,"y":py-2,"rotation":0},
    {"building":"belt","x":px+1,"y":py-1,"rotation":90},
    {"building":"belt","x":px+4,"y":py-1,"rotation":270},
    {"building":"belt","x":px+1,"y":py-2,"rotation":90},
    {"building":"belt","x":px+4,"y":py-2,"rotation":270},
]
pre = rpc("preflight_check", {"entities": specs})
print("preflight:", pre)
res = rpc("execute_batch", {"entities": specs})
print("execute:", json.dumps(res)[:400])

def sample(tag):
    cells = {}
    for y in range(py-4, py+3):
        for x in range(px-1, px+6):
            r = rpc("inspect_tile", {"x":x,"y":y})["result"]
            e = r.get("entity")
            key = (r.get("lower") or {}).get("key")
            if key or e:
                cells[(x,y)] = (e.get("building") if e else None, e.get("rotation") if e else None, key)
    print("---", tag)
    for y in range(py-4, py+3):
        row = []
        for x in range(px-1, px+6):
            v = cells.get((x,y))
            row.append(("." if not v else (str(v[0])[:4]+("r"+str(v[1]) if v[1] is not None else "")+(":"+str(v[2]) if v[2] else ""))))
        print("y=%4d " % y + " | ".join("%-18s" % c for c in row))

sample("t=0 placed")
for i in range(4):
    time.sleep(10)
    sample("t=%ds" % (10*(i+1)))
