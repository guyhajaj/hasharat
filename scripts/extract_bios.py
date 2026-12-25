#!/usr/bin/env python3
"""Turn the older writer pages found by tools/fetch_bios.py into data/bios.json (UTF-8).

    python3 scripts/extract_bios.py <folder>
Kept apart from data/writers.json, so re-running extract_writers.py does not lose them. scripts/build.py uses
a bio from here only when writers.json has none. To hide one, set its "bio" to null in data/bios.json.
"""
import json, os, re, sys
from extract import redact, comment_html
from extract_writers import BIO, HEAD, plain

folder = sys.argv[1]
with open(os.path.join(folder, "found.json")) as f:
    found = json.load(f)
out = {}
for wid, info in sorted(found.items(), key=lambda kv: int(kv[0])):
    if not info["bio"]:
        continue
    with open(os.path.join(folder, f"{wid}.html"), "rb") as f:
        text = f.read().decode("cp1255", "replace")
    bio = re.sub(r"^(?:<br>\s*)+|(?:<br>\s*)+$", "", comment_html(BIO.search(text)[1]).strip())
    name = re.search(r'class="red_big">(.*?)</td></tr>', text, re.S)
    out[wid] = {"name": plain(name[1]), "bio": redact(bio), "from": info["timestamp"][:8], "gone_by": (info["gone_by"] or "")[:8] or None}
with open("data/bios.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print(len(out), "bios ->", "data/bios.json")
