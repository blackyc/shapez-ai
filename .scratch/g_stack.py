import re
src = open(r"E:\shapez-AI\.scratch\bundle.js", encoding="utf-8", errors="replace").read()
for m in re.finditer(r"shapeActionStack", src):
    print(m.start(), repr(src[m.start()-120:m.start()+260]))
    print("---")
