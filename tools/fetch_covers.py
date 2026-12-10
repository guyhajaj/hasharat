#!/usr/bin/env python3
"""Download the cover images listed in tools/covers.json from archive.org. Standard library only.

Run from the repository root:   python3 tools/fetch_covers.py
Safe to stop and re-run: finished pictures are skipped. Writes archive/images/<file> and records each one in
archive/manifest.json (the format scripts/build.py reads), so the site picks the covers up with no other step.
Be polite to archive.org: one request at a time, a short pause, and a long wait if it answers 429.
"""
import gzip, json, os, sys, time, urllib.error, urllib.request

PAUSE = 1.0
MAGIC = (b"\xff\xd8", b"GIF8", b"\x89PNG", b"BM")


def fetch(url):
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "hasharat-archive-rebuild"})
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read()
            return gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body
        except urllib.error.HTTPError as e:
            if e.code in (404, 403, 400):
                return None
            time.sleep(90 if e.code == 429 else 10 * (attempt + 1))
        except (OSError, EOFError):
            time.sleep(10 * (attempt + 1))
    return None


def main():
    items = json.load(open("tools/covers.json"))
    mpath = "archive/manifest.json"
    manifest = json.load(open(mpath, encoding="utf-8")) if os.path.exists(mpath) else {}
    os.makedirs("archive/images", exist_ok=True)
    done = failed = 0
    last_save = time.time()

    def save():
        with open(mpath, "w", encoding="utf-8") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=0, sort_keys=True)

    for n, it in enumerate(items, 1):
        mkey = "images" + it["key"]
        if manifest.get(mkey, {}).get("file") and os.path.exists(manifest[mkey]["file"]):
            continue
        path = "archive/images/" + it["file"]
        ok = False
        for url in it["urls"]:
            body = fetch(url)
            time.sleep(PAUSE)
            if body and body.startswith(MAGIC):
                with open(path, "wb") as f:
                    f.write(body)
                manifest[mkey] = {"kind": "images", "file": path, "source": it["key"], "original": url}
                ok = True
                break
        done += ok
        failed += not ok
        if not ok:
            manifest[mkey] = {"kind": "images", "source": it["key"]}  # none of the captures worked
        if n % 50 == 0 or time.time() - last_save > 120:
            save(); last_save = time.time()
            print(f"{n}/{len(items)}  saved {done}  failed {failed}", flush=True)
    save()
    print(f"finished: saved {done}, failed {failed}")


if __name__ == "__main__":
    main()
