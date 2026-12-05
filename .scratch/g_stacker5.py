src = open(r"E:\shapez-AI\.scratch\bundle.js", encoding="utf-8", errors="replace").read()
i = src.find("enumItemProcessorTypes.stacker", 690000)
print(i)
print(repr(src[i-2200:i+1600]))
