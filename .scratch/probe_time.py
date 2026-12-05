
import json, time, urllib.request
def rpc(action, params=None, timeout=25):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout+10) as r:
        return json.loads(r.read().decode())
for i in range(4):
    st = rpc("get_game_state")["result"]
    print("gameTime", st.get("gameTime"), "fps", st.get("fps"), "revision", st.get("revision"), "entities", len(st["entities"]))
    time.sleep(3)
