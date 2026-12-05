
import re
txt = open(r"E:\shapez-AI\.scratch\bundle.js", "r", encoding="utf-8", errors="replace").read()
print("--- around enumDirectionToVector")
print(txt[1698:2600])
i = txt.find("rotateFastMultipleOf90")
print("--- rotateFastMultipleOf90 first at", i)
idxs=[m.start() for m in re.finditer("rotateFastMultipleOf90", txt)]
print(idxs[:6])
print(txt[idxs[0]-900:idxs[0]+900])
