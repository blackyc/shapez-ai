import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=40):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout+10).read()).get("result")
s = json.loads(op.open("http://127.0.0.1:8765/api/session", timeout=20).read())
specs = s["active_lines"]["line_lvl_10_ScScScSc"]["specs"]
plan = {(x["x"], x["y"]): x for x in specs}
st = rpc("get_game_state"); st = st.get("result", st)
live = {(e["x"], e["y"]): e for e in st["entities"]}
rows = []
for t, p in plan.items():
    l = live.get(t)
    if not l:
        rows.append((t, p["building"], p.get("rotation"), "MISSING", None))
        continue
    if p["building"] != l["building"] or int(p.get("rotation", 0)) != int(l.get("rotation", 0)):
        rows.append((t, p["building"], p.get("rotation"), l["building"], l.get("rotation")))
print("mismatched plan vs live:", len(rows))
for r in rows[:15]:
    print(" ", r)
print("plan@8,-10", plan.get((8, -10)), "live@8,-10", {k: live.get((8,-10), {}).get(k) for k in ("building","rotation","rotationVariant")})
print("plan@5,-10", plan.get((5, -10)), "live@5,-10", {k: live.get((5,-10), {}).get(k) for k in ("building","rotation")})
