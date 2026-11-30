#!/usr/bin/env python3
"""Download the archive in priority order, saving progress so a later run can resume.

1. reviews  2. writer pages and letter indexes  3. images used by the reviews
"""
import collections, csv, gzip, hashlib, json, os, re, subprocess, sys, time
import urllib.error, urllib.parse, urllib.request

OUT = "archive"
MANIFEST = f"{OUT}/manifest.json"
SAVE_EVERY = 600   # seconds between commits
PAUSE = 1.5
MAX_TRIES = 4      # different captures to try for one page
MAX_FAILS = 10     # network failures in a row before giving up, to save minutes


# Sidebar thumbnails and page furniture.
DECORATION = re.compile(r"^/images/($|albumthumb|emotions/|banners/|store_|(bottom_)?corner\.gif|logo\.gif|ozen\d*\.gif)|_70\.\w+$")


class NetworkTrouble(Exception):
    pass


def fetch(url):
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "hasharat-archive-rebuild"})
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read()
            return gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504):
                return None  # this capture is unavailable; another may work
            wait = 60 if e.code == 429 else 10
        except (OSError, EOFError, ValueError) as e:
            wait = 10
        if attempt < 2:
            time.sleep(wait * (attempt + 1))
    raise NetworkTrouble(url)


def load_captures():
    with gzip.open("survey/captures.csv.gz", "rt", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def page_key(url):
    u = urllib.parse.urlsplit(url)
    if (u.hostname or "").removeprefix("www.") != "hasharat.co.il":
        return None
    path = re.sub(r"/+", "/", u.path.lower()).removeprefix("/demo")
    m = re.fullmatch(r"/html/article_(\d+)\.php", path)
    if m:
        return "reviews", m[1]
    q = urllib.parse.parse_qs(u.query, encoding="cp1255")
    if path == "/html/writer.php" and q.get("writerid", [""])[0].isdigit():
        return "writers", q["writerid"][0]
    if path == "/html/letter.php" and re.fullmatch(r"\w{1,4}", q.get("le", [""])[0]):
        return "letters", q["le"][0].lower()
    return None


def page_queue(rows):
    pages = collections.defaultdict(list)
    for r in rows:
        key = page_key(r["original"])
        if key and r["mimetype"] == "text/html":
            pages[key].append(r)
    order = {"reviews": 0, "writers": 1, "letters": 1}
    return sorted(pages.items(), key=lambda kv: (order[kv[0][0]], kv[0][0], kv[0][1].zfill(8)))


def candidates(rows):
    """Newest first, main site before the /demo copy, skipping identical content."""
    ordered = sorted(rows, key=lambda r: r["timestamp"], reverse=True)
    ordered.sort(key=lambda r: "/demo/" in r["original"].lower())
    seen, out = set(), []
    for r in ordered:
        if r["digest"] not in seen:
            seen.add(r["digest"])
            out.append(r)
    if len(out) > MAX_TRIES:  # keep the oldest too: it predates later server errors
        out = out[:MAX_TRIES - 1] + [out[-1]]
    return out


def score(kind, body):
    """0 = unusable, 1 = usable but shows server warnings, 2 = clean."""
    if b"Blind Janitor" not in body or b"</html>" not in body.lower():
        return 0
    if kind == "reviews" and b"writer.php?writerid=" not in body:
        return 0
    return 1 if re.search(rb"<b>(Warning|Fatal error)</b>", body) else 2


def raw_url(r):
    # "id_" (pages) and "im_" (images) return the file as captured.
    mod = "id_" if r["mimetype"] == "text/html" else "im_"
    return f"https://web.archive.org/web/{r['timestamp']}{mod}/{urllib.parse.quote(r['original'], safe=':/?&=%#+,;@!()[]~$')}"


def get_page(kind, rows):
    best = (0, None, None)
    options = candidates(rows)
    for i, r in enumerate(options):
        if best[0] == 1 and i != len(options) - 1:
            continue  # already have a usable copy: only check the oldest for a clean one
        body = fetch(raw_url(r))
        time.sleep(PAUSE)
        s = score(kind, body) if body else 0
        if s > best[0]:
            best = (s, body, r)
        if best[0] == 2:
            break
    return best


def image_key(url):
    path = urllib.parse.unquote(urllib.parse.urlsplit(url).path, errors="replace").lower()
    return re.sub(r"/+", "/", path).removeprefix("/demo")


def referenced_images(manifest):
    """Images used by saved reviews, leaving out sidebar thumbnails and site decoration."""
    refs = collections.Counter()
    for item in manifest.values():
        if item.get("kind") != "reviews" or "file" not in item:
            continue
        with open(item["file"], "rb") as f:
            text = f.read().decode("cp1255", "replace")
        found = set()
        for m in re.finditer(r"""<img\b[^>]*?\bsrc\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s>]+))""", text, re.I):
            key = image_key(urllib.parse.urljoin(item["original"], next(g for g in m.groups() if g).strip()))
            if key.startswith("/images/") and not DECORATION.search(key):
                found.add(key)
        refs.update(found)
    # Anything on more than 20 reviews is part of the page design or a shared sidebar.
    # Main covers (named *_200) first.
    return sorted((k for k, n in refs.items() if n <= 20), key=lambda k: ("_200." not in k, k))


def looks_like_image(body):
    return body.startswith((b"\xff\xd8", b"GIF8", b"\x89PNG", b"BM"))


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


class Run:
    def __init__(self, deadline, commit=True):
        self.deadline, self.commit, self.fails = deadline, commit, 0
        self.last_save = time.time()
        self.manifest = {}
        if os.path.exists(MANIFEST):
            with open(MANIFEST, encoding="utf-8") as f:
                self.manifest = json.load(f)
        self.totals = {}

    def save(self):
        write(MANIFEST, json.dumps(self.manifest, ensure_ascii=False, indent=0, sort_keys=True).encode())
        stats = {}
        for kind, total in self.totals.items():
            items = [v for v in self.manifest.values() if v["kind"] == kind]
            stats[kind] = {"total": total, "saved": sum("file" in v for v in items),
                           "unavailable": sum("file" not in v for v in items)}
        write(f"{OUT}/progress.json", json.dumps(stats, indent=1).encode())
        print(json.dumps(stats), flush=True)
        if self.commit:
            subprocess.run(["sh", "scripts/save.sh"], check=False, timeout=180)
        self.last_save = time.time()

    def step(self, key, work):
        """Run one item. Returns False when the run should stop."""
        if time.time() >= self.deadline:
            return False
        if key in self.manifest:
            return True
        try:
            self.manifest[key] = work()
            self.fails = 0
        except NetworkTrouble as e:
            print("network trouble:", e, flush=True)  # not recorded, so a later run retries it
            self.fails += 1
            if self.fails >= MAX_FAILS:
                raise SystemExit("The archive keeps failing; stopping to save minutes.")
        if time.time() - self.last_save >= SAVE_EVERY:
            self.save()
        return True

    def page(self, kind, ident, rows):
        def work():
            s, body, r = get_page(kind, rows)
            if not s:
                return {"kind": kind, "original": rows[0]["original"]}
            path = f"{OUT}/pages/{kind}/{ident}.html"
            write(path, body)  # original bytes; UTF-8 conversion happens when the site is built
            return {"kind": kind, "file": path, "original": r["original"],
                    "timestamp": r["timestamp"], "warnings": s == 1}
        return self.step(f"{kind}/{ident}", work)

    def image(self, key, rows):
        def work():
            for r in candidates(rows):
                body = fetch(raw_url(r))
                time.sleep(PAUSE / 2)
                if body and looks_like_image(body):
                    ext = os.path.splitext(key)[1] if re.search(r"\.(jpe?g|gif|png|bmp)$", key) else ".img"
                    path = f"{OUT}/images/{hashlib.sha1(key.encode()).hexdigest()[:16]}{ext}"
                    write(path, body)
                    return {"kind": "images", "file": path, "source": key, "original": r["original"]}
            return {"kind": "images", "source": key}
        return self.step("images" + key, work)

    def go(self, rows):
        pages = page_queue(rows)
        self.totals = dict(collections.Counter(k[0] for k, _ in pages))
        try:
            for (kind, ident), group in pages:
                if not self.page(kind, ident, group):
                    return
            images = collections.defaultdict(list)
            for r in rows:
                host = (urllib.parse.urlsplit(r["original"]).hostname or "").removeprefix("www.")
                if host == "hasharat.co.il" and r["mimetype"].startswith("image/"):
                    images[image_key(r["original"])].append(r)
            wanted = referenced_images(self.manifest)
            self.totals["images"] = len(wanted)
            write(f"{OUT}/images-not-in-archive.json",
                  json.dumps([k for k in wanted if k not in images], ensure_ascii=False, indent=0).encode())
            for key in wanted:
                if key in images and not self.image(key, images[key]):
                    return
        finally:
            self.save()


if __name__ == "__main__":
    minutes = float(sys.argv[1])
    # Stop two minutes early so the last save finishes before the hard time limit.
    Run(time.time() + max(0, minutes - 2) * 60).go(load_captures())
