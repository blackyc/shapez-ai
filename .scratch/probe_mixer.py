import json, sys, time, urllib.request
sys.path.insert(0,'shapez-ai/python')
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=40):
    req = urllib.request.Request('http://127.0.0.1:8765/api/rpc',
        data=json.dumps({'action':action,'params':params or {},'timeout':timeout}).encode(),
        headers={'Content-Type':'application/json'})
    env = json.loads(op.open(req, timeout=timeout+10).read())
    r = env.get('result')
    while isinstance(r, dict) and set(r.keys()) <= {'success','result'} and 'result' in r:
        r = r['result']
    return r

# 1) progress
st = rpc('get_game_state')
g = st.get('goal') or {}
print('level', st.get('level'), g.get('shape'), f"{g.get('delivered')}/{g.get('required')}", 'entities', len(st.get('entities') or []))

# 2) mixer geometry calibration in empty desert
tests = [
    {'building':'mixer','x':80,'y':80,'rotation':0,'variant':'default','layer':'default'},
]
pf = rpc('preflight_check', {'entities': tests})
print('preflight', pf)
if pf.get('valid'):
    print('exec', rpc('execute_batch', {'entities': tests}))
    time.sleep(0.8)
    code = """
const out = [];
for (const ent of root.entityMgr.entities) {
  const sc = ent.components.StaticMapEntity;
  if (!sc) continue;
  const o = sc.origin;
  if (Math.abs(o.x - 80) > 6 || Math.abs(o.y - 80) > 6) continue;
  let id = '?'; try { id = sc.getMetaBuilding().getId(); } catch (e) {}
  const acq = ent.components.ItemAcceptor;
  const ej = ent.components.ItemEjector;
  const b = sc.getTileSpaceBounds();
  const slotsA = [], slotsE = [];
  if (acq) for (const s of acq.slots) { const w = sc.localTileToWorld(s.pos); slotsA.push({pos:[s.pos.x,s.pos.y], dir:s.direction, world:[Math.round(w.x),Math.round(w.y)], filter: String(s.filter)}); }
  if (ej) for (const s of ej.slots) { const w = sc.localTileToWorld(s.pos); slotsE.push({pos:[s.pos.x,s.pos.y], dir:s.direction, world:[Math.round(w.x),Math.round(w.y)]}); }
  out.push({id, rot: sc.rotation, origin:[Math.round(o.x),Math.round(o.y)], bounds:[b.x,b.y,b.w,b.h], acceptors: slotsA, ejectors: slotsE});
}
return out;
"""
    print(json.dumps(rpc('eval_code', {'code': code}), ensure_ascii=False))
    print('cleanup', rpc('delete_batch', {'coords':[{'x':80,'y':80}]}))
