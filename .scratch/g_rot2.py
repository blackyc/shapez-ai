
import re
txt = open(r"E:\shapez-AI\.scratch\bundle.js", "r", encoding="utf-8", errors="replace").read()
for pat in ["function _rotateFastMultipleOf", "function _transformDirectionFr", "function _rotated"]:
    i = txt.find(pat)
    print("==", pat, i)
    print(txt[i:i+700])
    print()
