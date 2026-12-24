#!/usr/bin/env python3
"""Fetch the missing writer/letter pages and all writer photos from the Wayback Machine.

Run from the repository root:   python3 -B tools/fetch_writers.py [seconds]
Uses the system curl and the standard library. Safe to stop and re-run: finished items are skipped.
With [seconds] it stops starting new items after that long (for callers with a time limit).
Writes only to writers-download/ (pages + status.json) and writer-photos/<writer id>.<ext>.
"""
import collections, glob, json, os, re, subprocess, sys, time, urllib.parse

sys.path.insert(0, "scripts")
import download as dl

OUT, PHOTOS = "writers-download", "writer-photos"
STATUS = f"{OUT}/status.json"
PHOTO = re.compile(r'<img src="\.\./(images/user_[^"]+)"')


def curl_fetch(url):
    """Bytes, or None if this capture is not there. Raises dl.NetworkTrouble if the archive cannot be reached."""
    for attempt in range(3):
        p = subprocess.run(["curl", "-sL", "--globoff", "--max-time", "40", "-A", "hasharat-archive-rebuild",
                            "-w", "\n%{http_code}", url], capture_output=True)
        body, _, code = p.stdout.rpartition(b"\n")
        status = int(code) if p.returncode == 0 and code.strip().isdigit() else 0
        if status == 200:
            return body
        if 400 <= status < 500 and status != 429:
            return None
        if attempt < 2:
            time.sleep(30 if status == 429 else 5)
    raise dl.NetworkTrouble(url)


dl.fetch = curl_fetch
dl.PAUSE = 1.0


class Job:
    def __init__(self, budget):
        self.stop_at = time.time() + budget if budget else None
        self.down = 0
        self.status = {"pages": {}, "photos": {}, "unavailable": [], "finished": False}
        if os.path.exists(STATUS):
            with open(STATUS, encoding="utf-8") as f:
                self.status.update(json.load(f))

    def save(self):
        os.makedirs(OUT, exist_ok=True)
        with open(STATUS, "w", encoding="utf-8") as f:
            json.dump(self.status, f, ensure_ascii=False, indent=0, sort_keys=True)

    def time_up(self):
        return self.stop_at is not None and time.time() >= self.stop_at

    def attempt(self, key, work):
        """Run one download. work() returns True if saved, False if the archive does not have it."""
        try:
            if not work():
                self.status["unavailable"].append(key)
            self.down = 0
        except dl.NetworkTrouble as e:
            print("network trouble:", e, flush=True)
            self.down += 1
            if self.down >= 4:
                self.save()
                sys.exit("Cannot reach the Wayback Machine (4 errors in a row). Run this again later.")
        self.save()


def missing_pages(rows):
    for (kind, ident), group in dl.page_queue(rows):
        if kind in ("writers", "letters") and not os.path.exists(f"archive/pages/{kind}/{ident}.html"):
            yield kind, ident, group


def photo_refs():
    """writer id -> image key, from the writer pages in the repo and the ones just downloaded."""
    refs = {}
    for path in glob.glob("archive/pages/writers/*.html") + glob.glob(f"{OUT}/pages/writers/*.html"):
        with open(path, "rb") as f:
            m = PHOTO.search(f.read().decode("cp1255", "replace"))
        if m:
            refs[os.path.basename(path)[:-5]] = dl.image_key(urllib.parse.urljoin("http://hasharat.co.il/", m[1]))
    return refs


def extension(body):
    for magic, ext in ((b"\xff\xd8", ".jpg"), (b"GIF8", ".gif"), (b"\x89PNG", ".png"), (b"BM", ".bmp")):
        if body.startswith(magic):
            return ext


def main():
    job = Job(float(sys.argv[1]) if len(sys.argv) > 1 else None)
    rows = dl.load_captures()

    for kind, ident, group in missing_pages(rows):
        key = f"{kind}/{ident}"
        path = f"{OUT}/pages/{kind}/{ident}.html"
        if os.path.exists(path) or key in job.status["unavailable"]:
            continue
        if job.time_up():
            break

        def work():
            s, body, r = dl.get_page(kind, group)
            if not s:
                return False
            dl.write(path, body)
            job.status["pages"][key] = {"original": r["original"], "timestamp": r["timestamp"], "warnings": s == 1}
            return True

        job.attempt(key, work)

    images = collections.defaultdict(list)
    for r in rows:
        if r["mimetype"].startswith("image/"):
            images[dl.image_key(r["original"])].append(r)
    refs = photo_refs()
    for wid, image in sorted(refs.items(), key=lambda kv: int(kv[0])):
        key = f"photo/{wid}"
        if wid in job.status["photos"] or key in job.status["unavailable"]:
            continue
        if job.time_up():
            break

        def work():
            for r in dl.candidates(images.get(image, [])):
                body = curl_fetch(dl.raw_url(r))
                time.sleep(dl.PAUSE / 2)
                if body and extension(body):
                    name = wid + extension(body)
                    dl.write(f"{PHOTOS}/{name}", body)
                    job.status["photos"][wid] = name
                    return True
            return False

        job.attempt(key, work)

    done = lambda k: k in job.status["unavailable"]
    left_pages = sum(not os.path.exists(f"{OUT}/pages/{k}/{i}.html") and not done(f"{k}/{i}") for k, i, _ in missing_pages(rows))
    left_photos = sum(w not in job.status["photos"] and not done(f"photo/{w}") for w in photo_refs())
    job.status["finished"] = not (left_pages or left_photos)
    job.save()
    print(f"pages saved {len(job.status['pages'])}, photos saved {len(job.status['photos'])}, "
          f"not in archive {len(job.status['unavailable'])}; left: {left_pages} pages, {left_photos} photos")


if __name__ == "__main__":
    main()
