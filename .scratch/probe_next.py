import json, urllib.request, sys
sys.path.insert(0,'shapez-ai/python')
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
d = json.loads(op.open('http://127.0.0.1:8765/api/current_state', timeout=30).read())
s = d.get('state') or d
g = s.get('goal') or {}
print('level', s.get('level'), 'goal', g.get('shape'), f"{g.get('delivered')}/{g.get('required')}", 'entities', len(s.get('entities') or []), 'rev', s.get('revision'))
from planner.shape_analyzer import analyze_target_goal
for t in ('RbRb----','CpCpCpCp','ScScScSc'):
    r = analyze_target_goal(t)
    print(t, '->', r.op_type, r.raw_shape, 'keep', r.keep_half, 'rot', r.rotation, 'color', r.color, 'mix', r.color_mix)
