import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=25):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout+8).read()).get("result")
code = r"""
const sv = root.savegame || {};
return {
  savegameKeys: Object.keys(sv),
  currentKeys: sv.current ? Object.keys(sv.current) : null,
  mapKeys: Object.keys(root.map),
  entityMgrKeys: Object.keys(root.entityMgr || {}),
  logicKeys: Object.keys(root.logic || {}).slice(0, 60),
  gmAll: Object.keys(root.gameMode || {})
};
"""
print(json.dumps(rpc("eval_code", {"code": code}), ensure_ascii=False)[:2500])
