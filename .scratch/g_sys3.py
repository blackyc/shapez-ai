
import re
txt = open(r"E:\shapez-AI\.scratch\bundle.js", "r", encoding="utf-8", errors="replace").read()
for pat in ["BeltSystem", "ItemEjectorSystem", "BeltUnderlaysSystem", "getLowerLayerContentXY", "setLowerLayerContent", "getIsBeltEmpty"]:
    idxs=[m.start() for m in re.finditer('"'+pat+'"', txt)]
    print(pat, idxs[:5])
