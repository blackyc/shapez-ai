import json, time, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def get():
    d = json.loads(op.open('http://127.0.0.1:8765/api/current_state', timeout=30).read())
    return d.get('state') or d
for i in range(9):
    s = get(); g = s.get('goal') or {}
    print(f"t+{i*30}s level={s.get('level')} {g.get('shape')} {g.get('delivered')}/{g.get('required')} ents={len(s.get('entities') or [])} state={s.get('ai_state') or s.get('state_name') or ''}")
    if (g.get('delivered') or 0) >= (g.get('required') or 1) or s.get('level') != 7:
        print('LEVEL TRANSITION or done'); break
    time.sleep(30)
