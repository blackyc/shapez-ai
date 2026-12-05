
import re
txt = open(r"E:\shapez-AI\.scratch\bundle.js", "r", encoding="utf-8", errors="replace").read()
idxs = [m.start() for m in re.finditer("getSlotTargetLocalTile", txt)]
print(idxs)
for i in idxs[1:]:
    print("=====", i)
    print(txt[max(0,i-1200):i+900])
