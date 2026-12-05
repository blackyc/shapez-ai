import json, sys, urllib.request
sys.path.insert(0,'shapez-ai/python')
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def http(path, body=None, timeout=90):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request('http://127.0.0.1:8765'+path, data=data, headers={'Content-Type':'application/json'}, method='POST' if data else 'GET')
    return json.loads(op.open(req, timeout=timeout).read())
print('pause:', http('/api/pause', {'paused': True}))
def rpc(action, params=None, timeout=40):
    env = http('/api/rpc', {'action':action,'params':params or {},'timeout':timeout})
    r = env.get('result')
    while isinstance(r, dict) and set(r.keys()) <= {'success','result'} and 'result' in r:
        r = r['result']
    return r
code = """
const out = [];
for (const ent of root.entityMgr.entities) {
  if (ent.destroyed) continue;
  const sc = ent.components.StaticMapEntity;
  if (!sc) continue;
  let id='?'; try { id = sc.getMetaBuilding().getId(); } catch(e) {}
  if (id === 'hub' || id === 'SkHubBuilding') continue;
  const b = sc.getTileSpaceBounds();
  const rec = {id, x: Math.round(sc.origin.x), y: Math.round(sc.origin.y), rot: sc.rotation, bounds:[b.x,b.y,b.w,b.h]};
  const ej = ent.components.ItemEjector;
  if (ej) rec.ej = ej.slots.map(s => {
    const w = sc.localTileToWorld(s.pos);
    const tw = {x: Math.round(w.x), y: Math.round(w.y)};
    return {dir: s.direction, at: [tw.x, tw.y], item: s.item ? s.item.getAsCopyableKey() : null};
  });
  const acq = ent.components.ItemAcceptor;
  if (acq) rec.acq = acq.slots.map(s => {
    const w = sc.localTileToWorld(s.pos);
    return {dir: s.direction, at: [Math.round(w.x), Math.round(w.y)], filter: String(s.filter).slice(0,10)};
  });
  out.push(rec);
}
return out;
"""
ents = rpc('eval_code', {'code': code})
st = rpc('get_game_state')
g = st.get('goal') or {}
print('level', st.get('level'), g.get('shape'), g.get('delivered'))
for e in sorted(ents, key=lambda e: (e['id'], e['y'], e['x'])):
    print(json.dumps(e, ensure_ascii=False))
