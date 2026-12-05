import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def get(path):
    return json.loads(op.open("http://127.0.0.1:8765" + path, timeout=20).read())
s = get("/api/session")
print(json.dumps(s, ensure_ascii=False)[:1200])
