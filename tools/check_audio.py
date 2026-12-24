#!/usr/bin/env python3
"""Which audio/archive files linked from the magazine does the Wayback Machine really hold?

    python3 -B tools/check_audio.py [seconds]      (after tools/fetch_mag.py)
Writes mag-download/audio.json: {path: playable address, or null if missing or empty}. Re-run until "left 0".
"""
import collections, concurrent.futures, json, os, re, subprocess, sys, time, urllib.parse

sys.path[:0] = ["scripts", "tools"]
import download as dl

OUT = "mag-download/audio.json"
AUDIO = re.compile(r"\.(mp3|wav|wma|wmv|ram|zip|rar|m3u)$", re.I)

stop = time.time() + float(sys.argv[1]) if len(sys.argv) > 1 else float("inf")
status = json.load(open("mag-download/status.json", encoding="utf-8"))
done = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {}
captures = collections.defaultdict(list)
for r in dl.load_captures():
    if r["statuscode"] == "200" and AUDIO.search(r["original"]):
        captures[dl.image_key(r["original"])].append(r)
wanted = set()
for info in status["pages"].values():
    text = open(info["file"], "rb").read().decode("cp1255", "replace")
    for m in re.finditer(r"""href\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s>]+))""", text, re.I):
        url = urllib.parse.urljoin(info["original"], next(g for g in m.groups() if g).strip())
        if "hasharat.co.il" in url and AUDIO.search(url.split("?")[0]):
            wanted.add(dl.image_key(url))


def check(key):
    for r in sorted(captures.get(key, []), key=lambda r: -int(r["length"] or 0))[:3]:
        if time.time() >= stop:
            return
        url = dl.raw_url(r).replace("im_/", "id_/")
        p = subprocess.run(["curl", "-sL", "--globoff", "--max-time", "25", "-r", "0-4095", "-o", "/dev/null",
                            "-w", "%{http_code} %{size_download} %{content_type}", url], capture_output=True, text=True)
        code, size, kind = (p.stdout.split(" ", 2) + ["", ""])[:3]
        if code in ("200", "206") and int(float(size or 0)) >= 1024 and "text/html" not in kind:
            done[key] = url
            return
        if code in ("000", "429") or code.startswith("5"):
            time.sleep(5)
            return                    # trouble, not an answer: try again on the next run
    done[key] = None


todo = [k for k in sorted(wanted) if k not in done]
with concurrent.futures.ThreadPoolExecutor(3) as pool:
    for n, _ in enumerate(pool.map(lambda k: check(k) if time.time() < stop else None, todo)):
        pass
json.dump(done, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=0, sort_keys=True)
print(f"wanted {len(wanted)}, available {sum(bool(v) for v in done.values())}, "
      f"missing {sum(v is None for v in done.values())}, left {len(wanted - set(done))}")
