
import json, time, urllib.request

def rpc(action, params=None, timeout=25):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout+10) as r:
        return json.loads(r.read().decode())

def set_paused(v):
    try:
        rpc("set_ai_paused", {"paused": v})
    except Exception as e:
        print("set_paused err", e)

st = rpc("get_game_state")["result"]
print("entity sample:", json.dumps(st["entities"][0], ensure_ascii=False))
print("state keys:", sorted(st.keys()))
