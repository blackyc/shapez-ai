import json, urllib.request, urllib.error
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def get(path):
    try:
        return json.loads(op.open("http://127.0.0.1:8765" + path, timeout=10).read())
    except Exception as e:
        return {"error": str(e)}
print("session:", json.dumps(get("/api/session"), ensure_ascii=False)[:600])
print("state:", json.dumps(get("/api/current_state"), ensure_ascii=False)[:500])
