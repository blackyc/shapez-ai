import re
src = open(r"E:\shapez-AI\.scratch\bundle.js", encoding="utf-8", errors="replace").read()
i = src.find("MetaPainterBuilding")
print("idx", i, "len", len(src))
print(src[i:i+200])
# find setupEntityComponents for painter
j = src.find("painter", i)
seg = src[i:i+9000]
k = seg.find("setupEntityComponents")
print("--- setup @", k)
print(seg[k:k+2500])
