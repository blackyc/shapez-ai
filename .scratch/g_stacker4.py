import re
src = open(r"E:\shapez-AI\.scratch\bundle.js", encoding="utf-8", errors="replace").read()
for pat in ["stackWith", "processorType===o.stacker", "processorType===c.enumItemProcessorTypes.stacker", "enumItemProcessorTypes.stacker"]:
    hits = [m.start() for m in re.finditer(re.escape(pat), src)]
    print(pat, len(hits), hits[:5])
i = src.find("processorType===")
print(repr(src[i-600:i+900]))
