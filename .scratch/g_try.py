
import re
txt = open(r"E:\shapez-AI\.scratch\bundle.js", "r", encoding="utf-8", errors="replace").read()
idxs=[m.start() for m in re.finditer("tryAcceptItem", txt)]
print(idxs)
i = idxs[0]
# find the BeltPath class region: search backwards for "BeltPath"
j = txt.rfind('"BeltPath"', 0, idxs[-1])
print("BeltPath export at", j)
print(txt[j:j+800])
k = txt.find("function _tryAcceptItem", j)
print("--- _tryAcceptItem at", k)
print(txt[k:k+1800])
