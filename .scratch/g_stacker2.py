import re
src = open(r"E:\shapez-AI\.scratch\bundle.js", encoding="utf-8", errors="replace").read()
for pat in ["stacker", "Stacker"]:
    hits = [m.start() for m in re.finditer(pat, src)]
    print(pat, len(hits))
print("--- context around first 'stacker'")
for h in [m.start() for m in re.finditer("stacker", src)][:6]:
    print(repr(src[max(0,h-260):h+180]))
    print("=====")
