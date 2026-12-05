
import json, struct
p = r"E:\SteamLibrary\steamapps\common\shapez.io\resources\app.asar"
out = r"E:\shapez-AI\.scratch\bundle.js"
f = open(p, "rb")
a,b,c,d = struct.unpack("<4I", f.read(16))
hdr = json.loads(f.read(d).decode("utf-8"))
data_start = 8 + b  # header size + 8 byte prefix
def find(node, prefix=""):
    for name, meta in node.get("files", {}).items():
        path = prefix + "/" + name
        if "files" in meta:
            r = find(meta, path)
            if r: return r
        elif path == "/bundle.js":
            return meta
    return None
meta = find(hdr)
off = meta["offset"]; size = meta["size"]
f.seek(data_start + int(off))
blob = f.read(size)
open(out, "wb").write(blob)
print("wrote", len(blob))
txt = blob.decode("utf-8", "replace")
import re
print("len chars", len(txt))
for m in re.finditer(r"class MetaCutterBuilding|CutterBuilding extends|class CutterBuilding", txt):
    print(m.start(), txt[m.start():m.start()+80].replace("\n"," "))
