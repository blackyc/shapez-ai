
import re
txt = open(r"E:\shapez-AI\.scratch\bundle.js", "r", encoding="utf-8", errors="replace").read()
for pat in ['"StaticMapEntity"', '"enumDirectionToVector"', '"ItemEjectorComponent"', '"ItemAcceptorComponent"']:
    i = txt.find(pat)
    print("==", pat, i)
i = txt.find('"ItemEjectorComponent"')
print(txt[i:i+2600])
