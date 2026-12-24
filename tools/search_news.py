#!/usr/bin/env python3
"""Fetch the old news-archive pages into mag-download/news/ and print lines that announce a special.

    python3 -B tools/search_news.py [seconds]     (re-run until "left 0")
"""
import collections, concurrent.futures, json, os, re, subprocess, sys, time

sys.path[:0] = ["scripts", "tools"]
import download as dl

OUT = "mag-download/news"
stop = time.time() + float(sys.argv[1]) if len(sys.argv) > 1 else float("inf")
os.makedirs(OUT, exist_ok=True)
pages = collections.defaultdict(list)
for r in dl.load_captures():
    m = re.search(r"/html/newsarchive(\d+)\.php$", r["original"])
    if m and r["statuscode"] == "200":
        pages[int(m[1])].append(r)


def get(n):
    path = f"{OUT}/{n}.html"
    if os.path.exists(path) or time.time() >= stop:
        return
    rows = sorted(pages[n], key=lambda r: (r["timestamp"] >= "2012", r["timestamp"]))
    p = subprocess.run(["curl", "-sfL", "--globoff", "--max-time", "25", dl.raw_url(rows[0])], capture_output=True)
    if p.returncode == 0 and b"</html>" in p.stdout.lower():
        dl.write(path, p.stdout)
    else:
        time.sleep(3)


with concurrent.futures.ThreadPoolExecutor(3) as pool:
    list(pool.map(get, sorted(pages)))
print(f"pages {len(os.listdir(OUT))}/{len(pages)}, left {len(pages) - len(os.listdir(OUT))}")
