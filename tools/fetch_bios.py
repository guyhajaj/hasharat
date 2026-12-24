#!/usr/bin/env python3
"""Look for older Wayback captures of the writer pages whose saved (newest) copy has no bio.

Run from the repository root:   python3 -B tools/fetch_bios.py <folder> [--min 5] [--seconds 150]
Needs only the system curl and the standard library. Safe to stop and re-run: finished writers are skipped.
For every writer with at least --min published reviews and no bio in data/writers.json: check the oldest
capture, then a few spread over the years, then narrow down to the LAST capture that still had a bio.
Writes <folder>/<writer id>.html (that capture, original bytes) and <folder>/found.json (what was checked).
scripts/extract_bios.py turns the folder into data/bios.json.
"""
import argparse, collections, json, os, re, subprocess, sys, time

sys.path.insert(0, "scripts")
import download as dl

HEAD = re.compile(r'class="red_big">(.*?)</td></tr>', re.S)
BIO = re.compile(r'<td class="boldblue">(.*?)</td>', re.S)


def fetch(url):
    """Bytes, None if this capture is not there; raises dl.NetworkTrouble if the archive cannot be reached."""
    for attempt in range(6):   # the archive refuses connections for a while when asked too often
        p = subprocess.run(["curl", "-sL", "--compressed", "--globoff", "--max-time", "40", "-A", "hasharat-archive-rebuild",
                            "-w", "\n%{http_code}", url], capture_output=True)
        body, _, code = p.stdout.rpartition(b"\n")
        status = int(code) if p.returncode == 0 and code.strip().isdigit() else 0
        if status == 200:
            return body
        if 400 <= status < 500 and status != 429:
            return None
        if attempt < 5:
            time.sleep(20 * (attempt + 1))
    raise dl.NetworkTrouble(url)


def bio_of(body):
    """Plain bio text, '' if the page has an empty bio, None if this is not a usable writer page."""
    t = body.decode("cp1255", "replace") if body else ""
    if not HEAD.search(t):
        return None
    m = BIO.search(t)
    return re.sub(r"<[^>]+>|&nbsp;|\s", "", m[1]) if m else ""


def captures(rows):
    """Oldest first, one per distinct content."""
    seen, out = set(), []
    for r in sorted(rows, key=lambda r: r["timestamp"]):
        if r["digest"] not in seen:
            seen.add(r["digest"])
            out.append(r)
    return out


def search(rows, cache):
    caps, got = captures(rows), {}

    def has(i):
        if i not in got:
            path = os.path.join(cache, caps[i]["digest"] + ".html")
            if os.path.exists(path):
                with open(path, "rb") as f:
                    body = f.read()
            else:
                body = fetch(dl.raw_url(caps[i])) or b""
                dl.write(path, body)
                time.sleep(2)
            got[i] = (bio_of(body), body)
        return bool(got[i][0])

    n = len(caps)
    spread = sorted({0, n // 4, n // 2, 3 * n // 4} & set(range(n)))   # the newest copy is known to have no bio
    for i in spread:
        has(i)
    with_bio = [i for i in got if got[i][0]]
    if with_bio:
        lo = max(with_bio)                                    # last one known to have a bio
        hi = min([i for i in got if i > lo], default=n)       # first one known not to
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if has(mid):
                lo = mid
            else:
                hi = mid
        gone = next((caps[i]["timestamp"] for i in sorted(got) if i > lo and got[i][0] == ""), None)
    log = {caps[i]["timestamp"]: None if got[i][0] is None else len(got[i][0]) for i in sorted(got)}
    if not with_bio:
        return {"bio": False, "checked": log}, None
    return {"bio": True, "timestamp": caps[lo]["timestamp"], "original": caps[lo]["original"], "gone_by": gone, "checked": log}, got[lo][1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--min", type=int, default=5)
    ap.add_argument("--seconds", type=float, default=0)
    a = ap.parse_args()
    stop = time.time() + a.seconds if a.seconds else None
    os.makedirs(a.folder, exist_ok=True)
    index = os.path.join(a.folder, "found.json")
    found = json.load(open(index)) if os.path.exists(index) else {}
    with open("data/writers.json", encoding="utf-8") as f:
        have = {w["id"] for w in json.load(f) if w["bio"]}
    with open("data/reviews.json", encoding="utf-8") as f:
        count = collections.Counter(r["writer"]["id"] for r in json.load(f) if r["body"] and r["writer"])
    want = [i for i, n in count.most_common() if i and n >= a.min and i not in have]
    pages = dict(dl.page_queue(dl.load_captures()))
    down = 0
    for wid in want:
        if str(wid) in found:
            continue
        if stop and time.time() > stop:
            break
        try:
            info, body = search(pages.get(("writers", str(wid)), []), os.path.join(a.folder, "cache"))
            down = 0
        except dl.NetworkTrouble as e:
            print("network trouble:", e, flush=True)
            down += 1
            if down >= 3:
                sys.exit("Cannot reach the Wayback Machine. Run this again later.")
            continue
        if body:
            dl.write(os.path.join(a.folder, f"{wid}.html"), body)
        found[str(wid)] = info
        with open(index, "w") as f:
            json.dump(found, f, indent=0, sort_keys=True)
    done = [found[str(i)] for i in want if str(i) in found]
    print(f"{len(done)} of {len(want)} writers checked, {sum(d['bio'] for d in done)} bios found")


if __name__ == "__main__":
    main()
