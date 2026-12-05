import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=25):
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc",
        data=json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode(),
        headers={"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout + 8).read())

def ev(code, label):
    env = rpc("eval_code", {"code": code})
    res = env.get("result")
    if isinstance(res, dict) and "result" in res and "success" in res:
        res = res["result"]
    print(label, json.dumps(res, ensure_ascii=False)[:900])

ev("""
const m = root.map;
return {
  keys: Object.keys(m).slice(0, 40),
  chunkSize: m.chunkSize,
  chunkCount: m._chunks ? m._chunks.size : null,
  api: ['getChunk','getChunkContainingTileCoordinate','getPatches','getPatchAt'].filter(k => typeof m[k] === 'function'),
};
""", "MAP:")
