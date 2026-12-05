
import re
txt = open(r"E:\shapez-AI\.scratch\bundle.js", "r", encoding="utf-8", errors="replace").read()
i = txt.find('"MetaTrashBuilding"')
print("trash at", i)
print(txt[i:i+1200])
j = txt.find('"MetaHubBuilding"')
print("hub at", j)
print(txt[j:j+2500])
