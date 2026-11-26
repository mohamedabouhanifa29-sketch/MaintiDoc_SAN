import json
from pathlib import Path
p=Path(__file__).resolve().parent.parent/"data/extracted/elements.json"
for x in json.loads(p.read_text(encoding="utf-8")):
    if x.get("type") != "image":
        text=str(x.get("content","")).replace("\n"," ")
        print(x["id"], "PAGE", x["page"], repr(text[:420]))
