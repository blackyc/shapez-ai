
import re
txt = open(r"E:\shapez-AI\.scratch\bundle.js", "r", encoding="utf-8", errors="replace").read()
for pat in [r"components\.ItemEjector", r"components\.ItemAcceptor", r"components\.Belt\b"]:
    idxs=[m.start() for m in re.finditer(pat, txt)]
    print("==", pat, len(idxs), idxs[:12])
