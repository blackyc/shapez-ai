
import re
txt = open(r"E:\shapez-AI\.scratch\bundle.js", "r", encoding="utf-8", errors="replace").read()
idxs = [m.start() for m in re.finditer(r"case 180", txt)]
print("case180 hits:", idxs)
for i in idxs:
    if 140000 < i < 175000:
        print("=====", i)
        print(txt[max(0,i-1400):i+700])
