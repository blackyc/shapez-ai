
import re
txt = open(r"E:\shapez-AI\.scratch\bundle.js", "r", encoding="utf-8", errors="replace").read()
for pat in ['"MetaRotaterBuilding"', '"rotater"', '"cutter"', '"trash"']:
    print(pat, [m.start() for m in re.finditer(re.escape(pat), txt)][:6])
i = txt.find('"MetaRotaterBuilding"')
print(txt[i:i+3000])
