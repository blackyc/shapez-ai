import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
body = json.dumps({"action":"get_game_state","params":{},"timeout":20}).encode()
req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type":"application/json"})
st = json.loads(op.open(req, timeout=30).read()).get("result")
print("level", st.get("level"), "goal", st.get("goal"), "entities", st.get("entitiesCount"), "rev", st.get("revision"))
