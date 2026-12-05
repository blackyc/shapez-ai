import json, urllib.request, time
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def get():
    req = urllib.request.Request("http://127.0.0.1:8765/api/current_state")
    d = json.loads(op.open(req, timeout=60).read())
    return d.get("state") or d
for i in range(7):
    s = get()
    g = s.get("goal") or {}
    print(f"t+{i*12}s level={s.get('level')} goal={g.get('shape')} delivered={g.get('delivered')}/{g.get('required')} entities={len(s.get('entities') or [])} rev={s.get('revision')} fps={s.get('fps')}")
    time.sleep(12)
