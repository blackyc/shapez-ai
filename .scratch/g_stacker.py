import re
src = open(r"E:\shapez-AI\.scratch\bundle.js", encoding="utf-8", errors="replace").read()
for m in re.finditer(r"processItems|StackerSystem|MetaStackerBuilding", src):
    pass
idx = [m.start() for m in re.finditer(r"class MetaStackerBuilding", src)]
print("MetaStackerBuilding at", idx)
for i in idx[:1]:
    print(src[i:i+2600])
