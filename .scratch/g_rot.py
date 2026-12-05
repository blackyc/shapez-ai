
import re
txt = open(r"E:\shapez-AI\.scratch\bundle.js", "r", encoding="utf-8", errors="replace").read()
for pat in ["localToWorld", "rotateVector", "getItemBeltDirection", "enumDirection="]:
    idxs = [m.start() for m in re.finditer(pat, txt)]
    print("==", pat, len(idxs), idxs[:8])
i = txt.find("localToWorld")
print(txt[max(0,i-1500):i+1500])
