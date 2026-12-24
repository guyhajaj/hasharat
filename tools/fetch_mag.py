#!/usr/bin/env python3
"""Fetch the magazine and special pages, then their pictures, from the Wayback Machine.

Run from the repository root:   python3 -B tools/fetch_mag.py [seconds]
Uses the system curl and the standard library. Safe to stop and re-run: finished items are skipped.
Writes only to mag-download/ (pages/, images/, status.json).
"""
import collections, concurrent.futures, hashlib, json, os, re, subprocess, sys, threading, time, urllib.parse

sys.path.insert(0, "scripts")
import download as dl

OUT = "mag-download"
STATUS = f"{OUT}/status.json"
PAGE = re.compile(r"/html/(mag_\d+|mag\d+sec\d+|special_\d+|magazine|specials|10uneed_\d+|all10uneed)\.php$")
IMG = re.compile(r"""(?:<img\b[^>]*?\bsrc|\bbackground)\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s>]+))""", re.I)
FURNITURE = re.compile(r"55x55x|albumthumb|letterbg|/site/|corner\.gif|logo\.gif|rss\.gif|emotions/|banners/|store_", re.I)


def curl(url):
    """(status, bytes). Status 0 = no answer."""
    p = subprocess.run(["curl", "-sL", "--globoff", "--max-time", "100", "-A", "hasharat-archive-rebuild",
                        "-w", "\n%{http_code}", url], capture_output=True)
    body, _, code = p.stdout.rpartition(b"\n")
    return (int(code) if p.returncode == 0 and code.strip().isdigit() else 0), body


def options(rows):
    """Newest capture before 2012 first (later ones are rewritten by 'pagespeed'), then the rest."""
    rows = sorted(rows, key=lambda r: r["timestamp"], reverse=True)
    rows.sort(key=lambda r: (r["timestamp"] >= "2012", "/demo/" in r["original"].lower()))
    seen, out = set(), []
    for r in rows:
        if r["digest"] not in seen:
            seen.add(r["digest"])
            out.append(r)
    return out[:5]


def page_key(url):
    path = re.sub(r"/+", "/", urllib.parse.urlsplit(url).path.lower()).removeprefix("/demo")
    m = PAGE.search(path)
    return m[1] if m else None


def image_key(url):
    """Path of a picture, with pagespeed renaming undone."""
    path = dl.image_key(url)
    head, _, name = path.rpartition("/")
    m = re.fullmatch(r"(?:\d*x\d*)?x(.+?)\.pagespeed\.\w+\.[\w-]+\.\w+", name)
    return f"{head}/{m[1]}" if m else path


def image_name(key):
    ext = os.path.splitext(key)[1].lower()
    return hashlib.sha1(key.encode()).hexdigest()[:16] + (ext if ext in (".jpg", ".jpeg", ".gif", ".png", ".bmp") else ".img")


def wanted_images(status):
    refs = collections.defaultdict(set)
    for key, info in status["pages"].items():
        with open(f"{OUT}/pages/{key}.html", "rb") as f:
            text = f.read().decode("cp1255", "replace")
        for m in IMG.finditer(text):
            src = next(g for g in m.groups() if g).strip()
            url = urllib.parse.urljoin(info["original"], src)
            host = (urllib.parse.urlsplit(url).hostname or "").removeprefix("www.")
            if host == "hasharat.co.il" and not FURNITURE.search(url) and "'" not in src and '"' not in src and not url.endswith("/"):
                refs[image_key(url)].add(key)
    return refs


LINK = re.compile(r"""href\s*=\s*["']?([^"'>\s]+)""", re.I)
FILE = re.compile(r"\.(jpe?g|gif|png|pdf|doc)$")


def extras(status, rows, run, stop):
    """Pictures, PDFs and Word files that the pages link to."""
    status.setdefault("files", {})
    av = collections.defaultdict(list)
    for r in rows:
        if r["statuscode"] == "200":
            av[dl.image_key(r["original"])].append(r)
    refs = set()
    for key, info in status["pages"].items():
        with open(info["file"], "rb") as f:
            text = f.read().decode("cp1255", "replace")
        for m in LINK.finditer(text):
            url = urllib.parse.urljoin(info["original"], m[1])
            k = image_key(url)
            if "hasharat.co.il" in url and FILE.search(k) and "banners" not in k and k not in status["images"]:
                refs.add(k)
    good = lambda b: dl.looks_like_image(b) or b.startswith((b"%PDF", b"\xd0\xcf\x11\xe0"))
    for k in sorted(refs):
        if time.time() >= stop:
            break
        if k in av:
            name = hashlib.sha1(k.encode()).hexdigest()[:16] + os.path.splitext(k)[1]
            run("files", k, av[k], good, f"{OUT}/files/{name}")
        elif f"files/{k}" not in status["unavailable"]:
            status["unavailable"].append(f"files/{k}")
    left = sum(k not in status["files"] and f"files/{k}" not in status["unavailable"] for k in refs)
    print(f"files saved {len(status['files'])}/{len(refs)}, left {left}", flush=True)


def main():
    stop = time.time() + float(sys.argv[1]) if len(sys.argv) > 1 else float("inf")
    status = {"pages": {}, "images": {}, "unavailable": []}
    if os.path.exists(STATUS):
        with open(STATUS, encoding="utf-8") as f:
            status.update(json.load(f))
    rows = dl.load_captures()
    down = 0
    lock = threading.RLock()

    def save():
        os.makedirs(OUT, exist_ok=True)
        with open(STATUS, "w", encoding="utf-8") as f:
            json.dump(status, f, ensure_ascii=False, indent=0, sort_keys=True)

    def fetch(group, good):
        """(body, row) for the first good capture, (None, None) if the archive has none; raises on trouble."""
        for r in options(group):
            code, body = curl(dl.raw_url(r))
            time.sleep(0.5)
            if code == 200 and good(body):
                return body, r
            if code == 0 or code == 429 or code >= 500 or b"temporarily offline" in body:
                raise dl.NetworkTrouble(f"{code} {r['original']}")
        return None, None

    def run(kind, key, group, good, path):
        nonlocal down
        label = f"{kind}/{key}"
        if key in status[kind] or label in status["unavailable"]:
            return
        try:
            body, r = fetch(group, good)
            down = 0
        except dl.NetworkTrouble as e:
            print("trouble:", e, flush=True)
            down += 1
            if down >= 8:
                save()
                sys.exit("4 errors in a row; run again later.")
            time.sleep(10)
            return
        with lock:
            if body is None:
                status["unavailable"].append(label)
            else:
                dl.write(path, body)
                status[kind][key] = {"original": r["original"], "timestamp": r["timestamp"], "file": path}
            save()

    pages = collections.defaultdict(list)
    images = collections.defaultdict(list)
    for r in rows:
        if r["mimetype"] == "text/html" and page_key(r["original"]):
            pages[page_key(r["original"])].append(r)
        elif r["mimetype"].startswith("image/"):
            images[image_key(r["original"])].append(r)

    for key in sorted(pages):
        if time.time() >= stop:
            break
        run("pages", key, pages[key], lambda b: b"</html>" in b.lower(), f"{OUT}/pages/{key}.html")

    left = sum(k not in status["pages"] and f"pages/{k}" not in status["unavailable"] for k in pages)
    if not left:
        refs = wanted_images(status)
        def one(key):
            if time.time() >= stop:
                return
            if key not in images:
                with lock:
                    if f"images/{key}" not in status["unavailable"]:
                        status["unavailable"].append(f"images/{key}")
                return
            run("images", key, images[key], dl.looks_like_image, f"{OUT}/images/{image_name(key)}")

        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            list(pool.map(one, sorted(refs)))
        left_img = sum(k not in status["images"] and f"images/{k}" not in status["unavailable"] for k in refs)
    else:
        left_img = "?"
    if not left:
        extras(status, rows, run, stop)
    save()
    print(f"pages saved {len(status['pages'])}/{len(pages)}, images saved {len(status['images'])}, "
          f"not in archive {len(status['unavailable'])}; left: {left} pages, {left_img} images")


if __name__ == "__main__":
    main()
