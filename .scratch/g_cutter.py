
import re
txt = open(r"E:\shapez-AI\.scratch\bundle.js", "r", encoding="utf-8", errors="replace").read()
idx = [m.start() for m in re.finditer(r"cutter", txt, re.I)]
print("cutter mentions:", len(idx))
for i in idx[:25]:
    print("---", i, txt[max(0,i-120):i+120].replace("\n", " "))
