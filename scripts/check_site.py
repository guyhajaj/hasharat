"""Last check before an upload to Cloudflare Pages, where every upload replaces the whole site.
Stops the deploy if a cover or writer photo that the pages use is missing, or if a limit of the free plan is passed.
Usage: python3 scripts/check_site.py .out"""
import os
import re
import sys

MAX_FILES, MAX_BYTES = 20000, 25 * 1024 * 1024
out = sys.argv[1]
files, wanted, big = 0, set(), []
for dirpath, _, names in os.walk(out):
    for name in names:
        path = os.path.join(dirpath, name)
        files += 1
        if os.path.getsize(path) > MAX_BYTES:
            big.append(path)
        if name.endswith(".html"):
            with open(path, encoding="utf-8", errors="replace") as f:
                wanted.update(re.findall(r'src="(?:\.\./|/)*((?:covers|photos)/[^"?]+)"', f.read()))
missing = sorted(w for w in wanted if not os.path.isfile(os.path.join(out, w)))
print(f"{files} files (limit {MAX_FILES}), {len(wanted)} covers and photos used, {len(missing)} missing, {len(big)} files over 25 MB")
for p in missing[:20] + big[:20]:
    print("  ", p)
if len(wanted) < 1000:
    sys.exit("Too few pictures found in the pages: something is wrong with the build or this check.")
if missing or big or files > MAX_FILES:
    sys.exit("Not uploading.")
