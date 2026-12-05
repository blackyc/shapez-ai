import re
src = open(r"E:\shapez-AI\.scratch\bundle.js", encoding="utf-8", errors="replace").read()
hits = [m.start() for m in re.finditer('"stacker"', src)]
print(len(hits))
best = []
for h in hits:
    window = src[max(0,h-1200):h+1200]
    if "ItemAcceptor" in window or "ItemEjector" in window:
        best.append(h)
print("candidate sites", best[:6])
for h in best[:2]:
    print(repr(src[max(0,h-1500):h+900]))
    print("==========")
