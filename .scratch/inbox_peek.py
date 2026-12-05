import json, glob, os
for f in sorted(glob.glob(os.path.join(r"E:\shapez-AI\knowledge\inbox", "*.json"))):
    d = json.load(open(f, encoding="utf-8"))
    name = os.path.basename(f)
    if isinstance(d, dict):
        print(name, "dict keys:", list(d.keys())[:14])
    elif isinstance(d, list):
        print(name, "list len:", len(d), "first:", (list(d[0].keys())[:10] if d and isinstance(d[0], dict) else type(d[0]).__name__))
    print("   size", os.path.getsize(f))
