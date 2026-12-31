"""Packs the covers (400 and 1000 px) and writer photos, which are not in git, into site-pictures.zip.
The Cloudflare deploy takes them from there: attach the zip to the GitHub release "pictures", replacing the old one.
Run in the project folder on the owner's Mac: python3 tools/pack_pictures.py
A cover in covers-to-upload/ wins over one with the same name in archive/images-hires/."""
import os
import re
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
files = {}
for folder in ("archive/images-hires", "covers-to-upload"):
    for name in os.listdir(os.path.join(ROOT, folder)):
        if re.fullmatch(r"\d+-(400|1000)\.jpg", name):
            files["covers/" + name] = os.path.join(ROOT, folder, name)
for name in os.listdir(os.path.join(ROOT, "writer-photos")):
    if re.search(r"\.(jpe?g|png|gif|bmp)$", name, re.I):
        files["photos/" + name] = os.path.join(ROOT, "writer-photos", name)
target = os.path.join(ROOT, "site-pictures.zip")
with zipfile.ZipFile(target, "w", zipfile.ZIP_STORED) as z:
    for name in sorted(files):
        z.write(files[name], name)
print(f"{len(files)} pictures, {os.path.getsize(target) / 1e6:.0f} MB -> {target}")
