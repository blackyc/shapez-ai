
import json, struct, sys
p = r"E:\SteamLibrary\steamapps\common\shapez.io\resources\app.asar"
f = open(p, "rb")
# asar header: 4 bytes uint32 = 4? Actually: pickle size(4) = uint32, then header json size... format:
# [uint32 4][uint32 header_size][uint32 header_size2][uint32 json_len][json bytes padded]
data = f.read(16)
a, b, c, d = struct.unpack("<4I", data)
print("header words:", a, b, c, d)
f.seek(16)
hdr = f.read(d)
try:
    j = json.loads(hdr.decode("utf-8"))
except Exception as e:
    print("json fail", e)
    sys.exit(1)

def walk(node, prefix=""):
    out = []
    for name, meta in node.get("files", {}).items():
        path = prefix + "/" + name
        if "files" in meta:
            out += walk(meta, path)
        else:
            out.append((path, meta.get("size", 0), meta.get("offset")))
    return out

files = walk(j)
files.sort(key=lambda x: -x[1])
print("file count", len(files))
for pth, size, off in files[:15]:
    print(size, pth)
