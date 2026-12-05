import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def http(path, body=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request('http://127.0.0.1:8765' + path, data=data, headers={'Content-Type':'application/json'}, method='POST' if data else 'GET')
    return json.loads(op.open(req, timeout=timeout).read())
print(http('/api/pause', {'paused': False}))
