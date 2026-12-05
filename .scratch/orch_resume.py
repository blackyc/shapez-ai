import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
req = urllib.request.Request("http://127.0.0.1:8765/api/pause", data=json.dumps({"paused": False}).encode(), headers={"Content-Type":"application/json"}, method="POST")
print(op.open(req, timeout=15).read().decode()[:300])
