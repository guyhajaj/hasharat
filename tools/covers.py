#!/usr/bin/env python3
"""Cover upgrade for the hasharat archive: album covers from MusicBrainz + the Cover Art Archive.

Spec: tools/COVERS-PLAN.md. Runs on the owner's Mac (python.org Python 3, standard library only).
All network requests go through the system `curl`; resizing uses macOS `sips`.
It never looks at the old site's images (archive/images, tools/covers.*).

Commands (run from the repository folder):
  python3 tools/covers.py scan --trial 30                 try 30 random albums first
  python3 tools/covers.py scan                            the full run (resumable; Ctrl-C is safe)
  python3 tools/covers.py fetch-choices ~/Downloads/covers-choices.json
  python3 tools/covers.py add-manual                      pick up covers you dropped in archive/images-hires/

Outputs:
  archive/images-hires/<id>.jpg, <id>-1000.jpg, <id>-400.jpg   cover files (NOT in git; upload the folder yourself)
  archive/covers-hires.json                                    which reviews have a cover (in git; the build reads it)
  tools/covers-state.json                                      progress, so a re-run never repeats work
  tools/covers-review.html                                     page for choosing covers when there is no exact match
  tools/covers-manual.csv                                      albums still without a cover, with search links
"""
import argparse, ast, concurrent.futures, csv, difflib, hashlib, json, os, random, re, shutil, subprocess, sys, tempfile, threading, time, unicodedata, urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "hasharat-archive/1.0 (https://github.com/guyhajaj/hasharat)"
MB_SEARCH = "https://musicbrainz.org/ws/2/release-group/?query={}&fmt=json&limit=10"
CAA = "https://coverartarchive.org/release-group/{}/{}"
MAX_CANDS = 6
BASE_MAX = 1200  # the stored full-size cover
SIZES = ((1000, 80), (400, 78))  # (longest side px, JPEG quality) for the page and the grid
BASE_QUALITY = 90
MAX_GAP = 2.5  # slowest pause between requests to one host after "too many requests" answers
PAUSE = {"musicbrainz.org": 1.1, "coverartarchive.org": 1.0}
BACKOFF = (2, 4, 8, 16, 30)  # waits before retrying a 5xx/connection error (MusicBrainz fails randomly ~40% of the time)
RATE_LIMIT_FACTOR = 4  # a 429 ("too many requests") waits this many times longer
IMAGE_BACKOFF = (5, 15)  # covers: a shorter wait, then the next size is tried
RETRY_CODES = (429, 500, 502, 503, 504)
RETRY_WAIT = 120  # seconds before albums that hit server errors are tried once more at the end
WORKERS = 3  # parallel cover downloads (searches stay at 1 per second); --workers 0 turns it off
TROUBLE_STREAK = 3  # this many albums in a row hitting server errors stops the run
VARIOUS = {"various artists", "various", "va", "אמנים שונים", "שונים"}
GOOD_TYPES = ("Album", "EP")


# ---------------------------------------------------------------- paths

class Paths:
    def __init__(self, root=ROOT, site=".out"):
        self.root = root
        self.reviews = os.path.join(root, "data", "reviews.json")
        self.hires = os.path.join(root, "archive", "images-hires")
        self.index = os.path.join(root, "archive", "covers-hires.json")
        self.state = os.path.join(root, "tools", "covers-state.json")
        self.manual = os.path.join(root, "tools", "covers-manual.csv")
        self.page = os.path.join(root, "tools", "covers-review.html")
        self.site = site

    def review_link(self, rid, from_tools=False):
        """Link to a review on the built site (a URL if --site is one, else the local build folder)."""
        if re.match(r"https?://", self.site):
            return f"{self.site.rstrip('/')}/reviews/{rid}.html"
        return ("../" if from_tools else "") + f"{self.site.strip('/')}/reviews/{rid}.html"


def load_json(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(path, data, indent=1):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=indent, sort_keys=True)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def _build_title_case():
    """The site's own title_case() from scripts/build.py (read from the source, so jinja2 is not needed)."""
    try:
        with open(os.path.join(ROOT, "scripts", "build.py"), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        keep = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name == "title_case") or
                (isinstance(n, ast.Assign) and any(getattr(t, "id", "") in ("SMALL", "ACRONYMS") for t in n.targets))]
        ns = {"re": re}
        exec(compile(ast.Module(body=keep, type_ignores=[]), "build.py", "exec"), ns)
        return ns["title_case"]
    except Exception:
        return lambda s: s


title_case = _build_title_case()


# ---------------------------------------------------------------- network (system curl only)

class NetworkDown(Exception):
    """No connection at all (4 failed attempts in a row). The message says which address."""


class ServerTrouble(Exception):
    """A server kept answering 429/5xx after waiting. Not a lost connection: the album is set aside and retried."""

    def __init__(self, url, status):
        super().__init__(f"{urllib.parse.urlsplit(url).hostname} kept answering HTTP {status} for {url}")
        self.url, self.status = url, status


class Net:
    """One request at a time, at most ~1 per second per host. Waits and retries on 429/5xx, then raises
    ServerTrouble; raises NetworkDown after 4 failed connections in a row."""

    def __init__(self, sleep=time.sleep, clock=time.monotonic):
        self.last = {}
        self.fails = 0
        self.sleep, self.clock = sleep, clock
        self.requests = 0
        self.retries = 0   # answers/failures that made us wait and try again
        self.busy = 0.0    # seconds spent waiting for servers to answer
        self.paced = 0.0   # seconds spent keeping to the request limit
        self.waited = 0.0  # seconds spent waiting after errors
        self.delay = {}    # current pause between requests, per host: grows after errors, shrinks back slowly
        self.codes = {}    # what went wrong, e.g. {"503": 12, "429": 3, "connection": 1}

    def raw(self, url, accept):
        """Returns (status, body) or (None, b"") when the connection failed."""
        p = subprocess.run(["curl", "-sS", "-L", "--max-time", "60", "-A", UA, "-H", "Accept: " + accept,
                            "-w", "\n%{http_code}", url], capture_output=True)
        body, _, code = p.stdout.rpartition(b"\n")
        if p.returncode != 0 or not code.strip().isdigit() or code.strip() == b"000":
            return None, b""
        return int(code), body

    def slower(self, host, what, grow=True):
        """Count an error. Only rate-limit answers (429) and lost connections lengthen the pause between requests:
        MusicBrainz also answers 503 at random whatever the pace, and for those a quick retry is cheaper."""
        base = PAUSE.get(host, 1.0)
        self.codes[what] = self.codes.get(what, 0) + 1
        if grow:
            self.delay[host] = min(MAX_GAP, max(base, self.delay.get(host, base)) * 1.6)

    def faster(self, host):
        base = PAUSE.get(host, 1.0)
        if self.delay.get(host, base) > base:
            self.delay[host] = max(base, self.delay[host] * 0.97)

    def get(self, url, accept="application/json", backoff=BACKOFF):
        host = urllib.parse.urlsplit(url).hostname or ""
        for attempt in range(len(backoff) + 1):
            wait = self.delay.get(host, PAUSE.get(host, 1.0)) - (self.clock() - self.last.get(host, -1e9))
            if wait > 0:
                self.paced += wait
                self.sleep(wait)
            self.last[host] = self.clock()
            self.requests += 1
            t0 = self.clock()
            status, body = self.raw(url, accept)
            self.busy += self.clock() - t0
            if status is None:
                self.fails += 1
                if self.fails >= 4:
                    raise NetworkDown(f"could not connect to {host} (4 failed attempts in a row), last address: {url}")
                self.retries += 1
                self.waited += 5
                self.slower(host, "connection")
                self.sleep(5)
                continue
            self.fails = 0
            if status in RETRY_CODES:
                self.slower(host, str(status), grow=(status == 429))
                if attempt < len(backoff):
                    wait_s = backoff[attempt] * (RATE_LIMIT_FACTOR if status == 429 else 1)
                    self.retries += 1
                    self.waited += wait_s
                    self.sleep(wait_s)
                    continue
                raise ServerTrouble(url, status)
            self.faster(host)
            return status, body
        raise NetworkDown(f"could not connect to {host}, last address: {url}")


def net_stats(label, nets):
    """One line saying where the time went: requests, average answer time, retries, waiting after errors."""
    nets = list(nets)
    req = sum(n.requests for n in nets)
    if not req:
        return f"{label}: no requests yet"
    busy, paced, waited = (sum(getattr(n, k) for n in nets) for k in ("busy", "paced", "waited"))
    codes = {}
    for n in nets:
        for k, v in n.codes.items():
            codes[k] = codes.get(k, 0) + v
    errors = ", ".join(f"{k} x{v}" for k, v in sorted(codes.items(), key=lambda kv: -kv[1])) or "none"
    pause = max((max(n.delay.values()) for n in nets if n.delay), default=0.0)
    return (f"{label}: {req} requests, server answered in {busy / req:.1f}s on average, "
            f"{sum(n.retries for n in nets)} retries, {waited / 60:.0f} min waiting after errors, {paced / 60:.0f} min keeping to the limit; "
            f"errors: {errors}; pause between requests now {pause:.1f}s")


# ---------------------------------------------------------------- text matching

def strip_edition(s):
    return re.sub(r"\s*[\(\[][^\)\]]*[\)\]]\s*$", "", s or "")


def norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = s.replace("&", " and ")
    s = re.sub(r"[^\w\s]|_", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^the ", "", s)
    return "various artists" if s in VARIOUS else s


def variants(s):
    return {v for v in (norm(s), norm(strip_edition(s))) if v}


def same(a, b):
    return bool(variants(a) & variants(b))


def sim(a, b):
    return max((difflib.SequenceMatcher(None, x, y).ratio() for x in variants(a) for y in variants(b)), default=0.0)


def is_hebrew(s):
    return bool(re.search("[֐-׿]", s or ""))


def fix_quotes(t):
    return re.sub(r"''(.+?)''", "\u201c\\1\u201d", t) if t else t


def excerpt(r, artist, album):
    """What the picking page shows of a review: the editor's title (when it differs from artist/album, as on the
    site) and the standfirst (the review's teaser), else the first paragraph. Plain text, at most ~450 characters."""
    title = title_case(fix_quotes((r.get("title") or "").strip()))
    if title.lower() in (album.lower(), artist.lower()):
        title = ""
    text = (r.get("teaser") or "").strip() or ((r.get("body") or [""])[0]).strip()
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fix_quotes(text))).strip()
    if len(text) > 450:
        text = text[:450].rsplit(" ", 1)[0].rstrip(",.;:-\u2013 ") + "\u2026"
    return {"id": r["id"], "title": title, "text": text}


def album_key(artist, album):
    return norm(artist) + "|" + norm(album)


def lucene(s):
    """Search terms for a Lucene field: lowercase (so and/or/not are not operators), specials escaped."""
    s = (s or "").lower()
    s = re.sub(r'([+\-!(){}\[\]^"~*?:\\/&|])', r"\\\1", s)
    return re.sub(r"\s+", " ", s).strip()


def credit_names(rg):
    """Every name a release group's artist could be matched on: the full credit, each credited name, aliases."""
    credit = rg.get("artist-credit") or []
    names = ["".join((c.get("name") or c.get("artist", {}).get("name", "")) + (c.get("joinphrase") or "") for c in credit)]
    for c in credit:
        a = c.get("artist") or {}
        names += [c.get("name") or "", a.get("name") or ""]
        names += [al.get("name") or "" for al in a.get("aliases") or []]
    return [n for n in names if n.strip()], names[0] if names else ""


def candidate(rg, artist, album, year):
    names, credit = credit_names(rg)
    title = rg.get("title") or ""
    date = rg.get("first-release-date") or ""
    cyear = int(date[:4]) if date[:4].isdigit() else None
    primary = rg.get("primary-type") or "Other"
    secondary = rg.get("secondary-types") or []
    a_sim = max((sim(artist, n) for n in names), default=0.0)
    t_sim = sim(album, title)
    return {
        "mbid": rg["id"], "title": title, "artist": credit, "year": cyear,
        "primary": primary, "type": " + ".join([primary] + secondary),
        "exact": any(same(artist, n) for n in names) and same(album, title),
        "a_sim": round(a_sim, 3), "t_sim": round(t_sim, 3),
        "_rank": (-(0.6 * t_sim + 0.4 * a_sim), abs(cyear - year) if cyear and year else 99),
    }


def search(net, query):
    status, body = net.get(MB_SEARCH.format(urllib.parse.quote(query)))
    if status in (400, 404):
        return []  # a query MusicBrainz cannot parse: treat as no match
    if status != 200:
        raise ServerTrouble(MB_SEARCH.format(urllib.parse.quote(query)), status)
    try:
        return json.loads(body.decode("utf-8")).get("release-groups") or []
    except ValueError:
        return []


def lookup(net, artist, album, year):
    """Returns (candidates best first, which query found them)."""
    a, t = lucene(artist), lucene(album)
    how = "artist+title"
    rgs = search(net, f"releasegroup:({t}) AND (artist:({a}) OR artistname:({a}))") if a and t else []
    if not rgs and t:
        how = "title"
        rgs = search(net, f"releasegroup:({t})")
    cands = [candidate(rg, artist, album, year) for rg in rgs if rg.get("id")]
    if how == "title":  # nothing found with the artist: only keep near-identical titles
        cands = [c for c in cands if c["exact"] or c["t_sim"] >= 0.8]
    else:
        cands = [c for c in cands if c["exact"] or c["t_sim"] >= 0.4]
    good = [c for c in cands if c["primary"] in GOOD_TYPES]
    if good:
        cands = good  # Single/Other only when there is no Album/EP at all
    seen, out = set(), []
    for c in sorted(cands, key=lambda c: c["_rank"]):
        if c["mbid"] not in seen:
            seen.add(c["mbid"])
            out.append({k: v for k, v in c.items() if k != "_rank"})
    return out, how


# ---------------------------------------------------------------- images

def image_kind(b):
    if b[:3] == b"\xff\xd8\xff":
        return "jpg"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    return None


def image_size(path):
    """Longest side in pixels, read from the JPEG/PNG header (no libraries)."""
    with open(path, "rb") as f:
        b = f.read(2_000_000)
    if b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) >= 24:
        return max(int.from_bytes(b[16:20], "big"), int.from_bytes(b[20:24], "big"))
    i = 2
    while i + 9 < len(b) and b[:2] == b"\xff\xd8":
        if b[i] != 0xFF:
            i += 1
            continue
        marker = b[i + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        seg = int.from_bytes(b[i + 2:i + 4], "big")
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            return max(int.from_bytes(b[i + 5:i + 7], "big"), int.from_bytes(b[i + 7:i + 9], "big"))
        i += 2 + seg
    return 0


class Imaging:
    """JPEG conversion and resizing with macOS `sips`. Without sips (not a Mac) it only copies, and says so once."""

    def __init__(self):
        self.sips = shutil.which("sips")
        self.warned = False

    def make(self, src, dst, maxpx=None, quality=BASE_QUALITY):
        if not self.sips:
            if not self.warned:
                print("note: `sips` not found (not a Mac?), so covers are copied without resizing.")
                self.warned = True
            shutil.copyfile(src, dst)
            return
        cmd = ["sips", "-s", "format", "jpeg", "-s", "formatOptions", str(quality)]
        if maxpx and image_size(src) > maxpx:
            cmd += ["-Z", str(maxpx)]
        p = subprocess.run(cmd + [src, "--out", dst], capture_output=True)
        if p.returncode != 0 or not os.path.exists(dst):
            raise RuntimeError("sips failed on " + src + ": " + p.stderr.decode(errors="replace")[-300:])


def sha1_file(path):
    with open(path, "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()


def install_cover(paths, img, rids, src_file, entry):
    """Turn one image file into <id>.jpg + sized copies for every review id; record them in the index."""
    os.makedirs(paths.hires, exist_ok=True)
    first = rids[0]
    base = os.path.join(paths.hires, f"{first}.jpg")
    tmp = base + ".tmp.jpg"
    img.make(src_file, tmp, BASE_MAX, BASE_QUALITY)
    os.replace(tmp, base)
    for px, q in SIZES:
        img.make(base, os.path.join(paths.hires, f"{first}-{px}.jpg"), px, q)
    size = image_size(base)
    digest = sha1_file(base)
    out = {}
    for rid in rids:
        if rid != first:
            for suffix in [""] + [f"-{px}" for px, _ in SIZES]:
                shutil.copyfile(os.path.join(paths.hires, f"{first}{suffix}.jpg"), os.path.join(paths.hires, f"{rid}{suffix}.jpg"))
        out[str(rid)] = dict(entry, size=size, sha1=digest)
    return out


def fetch_cover(net, mbid):
    """(bytes, url) of the best front cover for a release group, or (None, None)."""
    trouble = None
    for size in ("front-1200", "front-500", "front"):
        url = CAA.format(mbid, size)
        try:
            status, body = net.get(url, accept="image/*", backoff=IMAGE_BACKOFF)
        except ServerTrouble as e:  # this size is struggling (often archive.org): try the next one
            trouble = e
            continue
        if status == 200 and image_kind(body):
            return body, url
        if status not in (200, 400, 404, 405):
            trouble = ServerTrouble(url, status)
    if trouble:
        raise trouble  # nothing could be downloaded and a server was in trouble: not the same as "no cover art"
    return None, None


def fetch_and_install(net, img, paths, mbid, how, rids):
    """Download the best cover and write its files. Touches no shared state, so it can run in a worker thread.
    Returns the index entries to record, or None when there is no cover art."""
    body, url = fetch_cover(net, mbid)
    if not body:
        return None
    fd, tmp = tempfile.mkstemp(suffix="." + image_kind(body))
    with os.fdopen(fd, "wb") as f:
        f.write(body)
    try:
        return install_cover(paths, img, rids, tmp, {"mbid": mbid, "how": how, "source": url})
    finally:
        os.remove(tmp)


# ---------------------------------------------------------------- reviews, state

def load_albums(paths):
    """Published reviews grouped by album (same artist + album = one lookup)."""
    with open(paths.reviews, encoding="utf-8") as f:
        reviews = [r for r in json.load(f) if r.get("body")]
    albums = {}
    for r in sorted(reviews, key=lambda r: r["id"]):
        a = r["artists"][0]["name"].strip() if r.get("artists") else ""
        a = title_case(a or (r.get("artist_text") or "").strip())  # the same cleanup the site build does
        b = title_case((r.get("album") or "").strip())
        key = album_key(a, b) if a else f"no-artist|{r['id']}"
        al = albums.setdefault(key, {"artist": a, "album": b, "year": r.get("year") or None,
                                     "type": r.get("type") or "", "writer": (r.get("writer") or {}).get("name", "").strip(),
                                     "reviews": [], "excerpts": []})
        al["reviews"].append(r["id"])
        al["excerpts"].append(excerpt(r, a, b))
    return albums


def new_state():
    return {"version": 1, "albums": {}}


def has_cover(index, rids):
    return all(str(r) in index for r in rids)


# ---------------------------------------------------------------- manual list

MANUAL_COLS = ["review_id", "artist", "album", "reason", "review_link", "musicbrainz_search", "google_images"]


def sync_manual(paths, albums, state, index):
    """Keep tools/covers-manual.csv: every review with no cover and a final 'no' outcome; no duplicates;
    rows disappear once a cover exists. Existing rows keep their order."""
    old = []
    if os.path.exists(paths.manual):
        with open(paths.manual, encoding="utf-8-sig", newline="") as f:
            old = list(csv.DictReader(f))
    want = {}
    for key, al in albums.items():
        st = state["albums"].get(key)
        if not st or st.get("outcome") not in ("nothing", "none"):
            continue
        for rid in al["reviews"]:
            if str(rid) in index:
                continue
            q = f'{al["artist"]} {al["album"]}'.strip()
            want[str(rid)] = {
                "review_id": str(rid), "artist": al["artist"], "album": al["album"], "reason": st.get("reason", ""),
                "review_link": paths.review_link(rid),
                "musicbrainz_search": "https://musicbrainz.org/search?type=release_group&method=indexed&query=" + urllib.parse.quote(q) if q else "",
                "google_images": "https://www.google.com/search?tbm=isch&q=" + urllib.parse.quote(q + " album cover") if q else "",
            }
    rows, seen = [], set()
    for row in old:
        rid = row.get("review_id", "")
        if rid in seen or str(rid) in index:
            continue
        if rid in want:
            row = want[rid]
        elif rid.isdigit() and any(int(rid) in al["reviews"] for al in albums.values()):
            continue  # its album was re-decided (e.g. a cover was chosen later)
        seen.add(rid)
        rows.append({c: row.get(c, "") for c in MANUAL_COLS})
    for rid in sorted(want, key=int):
        if rid not in seen:
            seen.add(rid)
            rows.append(want[rid])
    with open(paths.manual, "w", encoding="utf-8-sig", newline="") as f:  # BOM so Excel shows Hebrew
        w = csv.DictWriter(f, fieldnames=MANUAL_COLS)
        w.writeheader()
        w.writerows(rows)
    return len(rows)


# ---------------------------------------------------------------- review page

PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Hasharat covers: choose</title>
<style>
:root{--bg:#15151a;--card:#202028;--line:#33333d;--ink:#ececf1;--dim:#9a9aa8;--acc:#f2b84b;--ok:#5fc48a}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 -apple-system,system-ui,"Segoe UI",Arial,sans-serif}
header{position:sticky;top:0;z-index:5;background:#101014ee;backdrop-filter:blur(6px);border-bottom:1px solid var(--line);padding:12px 20px;display:flex;flex-wrap:wrap;gap:16px;align-items:center}
h1{font-size:17px;margin:0 8px 0 0}.count{font-variant-numeric:tabular-nums}.count b{color:var(--acc)}
button{background:var(--acc);color:#111;border:0;border-radius:6px;padding:8px 14px;font-weight:600;cursor:pointer}
.help{color:var(--dim);font-size:13px;padding:10px 20px 0;max-width:1100px}
main{padding:8px 20px 80px}.row{border-bottom:1px solid var(--line);padding:16px 0}.row.done{opacity:.55}.row.done:hover{opacity:1}
.only .row.done{display:none}
.meta{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:baseline;margin-bottom:10px}.meta .name{font-size:17px;font-weight:600}
.meta small{color:var(--dim)}.meta a{color:var(--acc)}
.ex{max-width:900px;margin:0 0 10px;padding:8px 12px;background:#1a1a21;border-radius:6px;color:#c9c9d4;font-size:14px}
.ex b{display:block;margin-bottom:2px;color:var(--ink)}.ex small{display:block;margin-top:4px;color:var(--dim)}
.cards{display:flex;flex-wrap:wrap;gap:12px}
label.card{width:158px;background:var(--card);border:2px solid transparent;border-radius:8px;padding:8px;cursor:pointer;display:flex;flex-direction:column;gap:4px;font-size:13px}
label.card:has(input:checked){border-color:var(--acc)}
label.card input{position:absolute;opacity:0;pointer-events:none}
.thumb{width:138px;height:138px;border-radius:4px;background:#2a2a33;display:flex;align-items:center;justify-content:center;color:var(--dim);font-size:12px;overflow:hidden}
.thumb img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}.card:not(.ok) .thumb img{visibility:hidden}
.card .t{font-weight:600}.card .d{color:var(--dim)}.card a{color:var(--dim);font-size:12px}
.thumb{position:relative}.card .retry{display:none}
.card.failed{opacity:.55}.card.failed .thumb::after{content:"no image loaded"}
.card.failed .retry{display:block;position:absolute;bottom:6px;z-index:2;color:var(--acc);font-size:12px}
.card.none .thumb{font-size:30px;color:var(--dim)}
.tag{font-size:11px;padding:1px 6px;border-radius:9px;background:#2d2d38;color:var(--dim)}.tag.ok{background:#1f3a2b;color:var(--ok)}
</style></head><body>
<header><h1>Choose covers</h1><span class="count">answered <b id="ans">0</b> / <span id="tot">0</span></span>
<label><input type="checkbox" id="only"> only unanswered</label>
<button id="save">Save choices</button><span id="saved" class="help" style="padding:0"></span></header>
<p class="help">Pick the right cover for each album, or "None of these". Clicks are kept in this browser, so you can close the page and come back.
When done (or any time), press <b>Save choices</b>; it downloads <code>covers-choices.json</code>. Then run
<code>python3 tools/covers.py fetch-choices ~/Downloads/covers-choices.json</code>. Greyed-out candidates have no cover art.</p>
<main id="list"></main>
<script id="data" type="application/json">__DATA__</script>
<script>
(function(){
var DATA=JSON.parse(document.getElementById('data').textContent), KEY='hasharat-covers-choices-v1';
var choices={};try{choices=JSON.parse(localStorage.getItem(KEY)||'{}')||{}}catch(e){}
var list=document.getElementById('list'), cleared=0;
Object.keys(choices).forEach(function(k){if(choices[k]==='noart'){delete choices[k];cleared++}});  // the old page could record these by mistake
function store(){try{localStorage.setItem(KEY,JSON.stringify(choices))}catch(e){}count()}
function count(){var n=0;DATA.forEach(function(a){if(choices[a.key])n++});document.getElementById('ans').textContent=n;document.getElementById('tot').textContent=DATA.length;
 DATA.forEach(function(a){if(a._row)a._row.classList.toggle('done',!!choices[a.key])})}
function el(tag,cls,txt){var e=document.createElement(tag);if(cls)e.className=cls;if(txt!=null)e.textContent=txt;return e}
function bdi(txt){var b=el('bdi',null,txt);b.dir='auto';return b}
var MAXPAR=6, active=0, queue=[];  // at most 6 thumbnails loading at once, so archive.org is not flooded
function pump(){while(active<MAXPAR&&queue.length){active++;queue.shift()()}}
function enqueue(job){queue.push(job);pump()}
var io=('IntersectionObserver' in window)?new IntersectionObserver(function(es){es.forEach(function(e){
 if(e.isIntersecting){io.unobserve(e.target);e.target._start.forEach(function(f){f()})}})},{rootMargin:'800px 0px'}):null;
DATA.forEach(function(a,i){
 var row=el('section','row');row._start=[];a._row=row;
 var m=el('div','meta');var nm=el('span','name');nm.appendChild(bdi(a.artist));nm.appendChild(document.createTextNode(' – '));nm.appendChild(bdi(a.album));m.appendChild(nm);
 var sm=el('small');[a.year,a.type,a.writer].forEach(function(v,i){if(!v)return;if(sm.childNodes.length)sm.appendChild(document.createTextNode(' · '));
  if(i===2)sm.appendChild(document.createTextNode('review by '));sm.appendChild(bdi(String(v)))});m.appendChild(sm);
 var g=el('a',null,'Google \u2197');g.href=a.google;g.target='_blank';m.appendChild(g);
 row.appendChild(m);
 a.excerpts.forEach(function(x){if(!x.title&&!x.text)return;var ex=el('div','ex');ex.dir='auto';
  if(x.title){var t=el('b');t.appendChild(bdi(x.title));ex.appendChild(t)}
  if(x.text){var p=el('span',null,x.text);ex.appendChild(p)}
  var idl=el('small',null,'review '+x.id);idl.dir='ltr';ex.appendChild(idl);row.appendChild(ex)});var cards=el('div','cards');row.appendChild(cards);
 a.cands.forEach(function(c){
  var lab=el('label','card');var r=el('input');r.type='radio';r.name=a.key;r.value=c.mbid;r.checked=choices[a.key]===c.mbid;lab.appendChild(r);
  var th=el('div','thumb');var im=new Image();im.alt='';th.appendChild(im);lab.appendChild(th);
  var base='https://coverartarchive.org/release-group/'+c.mbid+'/front-250',tries=0;
  function attempt(){im.onload=function(){active--;pump();lab.classList.remove('failed');lab.classList.add('ok')};
   im.onerror=function(){active--;pump();tries++;   // never decides "no cover art": it may just be a busy server. Retry, then offer a manual retry
    if(tries<=3)setTimeout(function(){enqueue(attempt)},3000*tries);else lab.classList.add('failed')};
   im.src=base+(tries?'?r='+tries:'')}
  var rt=el('a','retry','retry');rt.href='#';rt.onclick=function(e){e.preventDefault();e.stopPropagation();tries=0;lab.classList.remove('failed');enqueue(attempt)};th.appendChild(rt);
  row._start.push(function(){enqueue(attempt)});
  var t=el('div','t');t.appendChild(bdi(c.title));lab.appendChild(t);
  var d=el('div','d');d.appendChild(bdi(c.artist));lab.appendChild(d);
  var d2=el('div','d',[c.year||'?',c.type].join(' · '));if(c.exact){d2.appendChild(document.createTextNode(' '));d2.appendChild(el('span','tag ok','exact'))}lab.appendChild(d2);
  var mb=el('a',null,'MusicBrainz ↗');mb.href='https://musicbrainz.org/release-group/'+c.mbid;mb.target='_blank';lab.appendChild(mb);
  r.onchange=function(){choices[a.key]=c.mbid;store()};cards.appendChild(lab)});
 var lab=el('label','card none');var r=el('input');r.type='radio';r.name=a.key;r.value='none';r.checked=choices[a.key]==='none';lab.appendChild(r);
 lab.appendChild(el('div','thumb','✕'));lab.appendChild(el('div','t','None of these'));lab.appendChild(el('div','d','goes to the manual list'));
 r.onchange=function(){choices[a.key]='none';store()};cards.appendChild(lab);
 list.appendChild(row);if(io)io.observe(row);else row._start.forEach(function(f){f()})});
document.getElementById('only').onchange=function(e){document.body.classList.toggle('only',e.target.checked)};
document.getElementById('save').onclick=function(){
 var out={};DATA.forEach(function(a){var v=choices[a.key];if(v)a.ids.forEach(function(id){out[id]=v})});
 var blob=new Blob([JSON.stringify(out,null,1)],{type:'application/json'});var u=URL.createObjectURL(blob);
 var k=document.createElement('a');k.href=u;k.download='covers-choices.json';document.body.appendChild(k);k.click();k.remove();
 document.getElementById('saved').textContent='saved '+Object.keys(out).length+' review choices';setTimeout(function(){URL.revokeObjectURL(u)},5000)};
count();
if(cleared)document.getElementById('saved').textContent='cleared '+cleared+' album(s) the old page had wrongly marked "no cover art": please choose again';
})();
</script></body></html>
"""


def write_page(paths, albums, state):
    rows = []
    for key, al in albums.items():
        st = state["albums"].get(key)
        if not st or st.get("outcome") != "review":
            continue
        rows.append({
            "key": key, "ids": al["reviews"], "artist": al["artist"], "album": al["album"], "year": al["year"],
            "type": al["type"], "writer": al["writer"],
            "excerpts": al["excerpts"],
            "google": "https://www.google.com/search?q=" + urllib.parse.quote(f'{al["artist"]} {al["album"]}'.strip()),
            "cands": [{k: c[k] for k in ("mbid", "title", "artist", "year", "type", "exact")} for c in st["candidates"][:MAX_CANDS]],
        })
    rows.sort(key=lambda r: r["ids"][0])
    data = json.dumps(rows, ensure_ascii=False).replace("</", "<\\/")
    with open(paths.page, "w", encoding="utf-8") as f:
        f.write(PAGE.replace("__DATA__", data))
    return len(rows)


# ---------------------------------------------------------------- the steps

def search_step(net, al):
    """Search MusicBrainz for one album. Returns (record, job): job is (mbid, review ids) when exactly one exact
    Album/EP was found and its cover should be fetched. A record that already has an 'outcome' is final."""
    if not al["artist"]:
        return {"outcome": "nothing", "reason": "no-artist"}, None
    cands, how = lookup(net, al["artist"], al["album"], al["year"])
    rec = {"query": how, "candidates": cands[:MAX_CANDS]}
    exact = [c for c in cands if c["exact"] and c["primary"] in GOOD_TYPES]
    return rec, ((exact[0]["mbid"], list(al["reviews"])) if len(exact) == 1 else None)


def settle(rec, job, entries):
    """The album's final state record, once its cover fetch (if any) is known."""
    if "outcome" in rec:
        return rec
    cands = rec["candidates"]
    if job and entries:
        return dict(rec, outcome="auto", mbid=job[0])
    if job and len(cands) == 1:
        return dict(rec, outcome="nothing", reason="no-cover-art")
    if cands:
        return dict(rec, outcome="review")
    return dict(rec, outcome="nothing", reason="no-candidates")


def decide(net, img, paths, index, al):
    """Look one album up and settle it, one step after the other (used for the end-of-run retries)."""
    rec, job = search_step(net, al)
    entries = fetch_and_install(net, img, paths, job[0], "auto", job[1]) if job else None
    if entries:
        index.update(entries)
    return settle(rec, job, entries)


def pick_trial(pending, albums, n, rng):
    """A random mix with roughly a third Hebrew-named albums (as many as exist)."""
    heb = [k for k in pending if is_hebrew(albums[k]["artist"] + albums[k]["album"])]
    other = [k for k in pending if k not in set(heb)]
    nh = min(len(heb), max(1, n // 3)) if heb else 0
    picked = rng.sample(heb, nh) + rng.sample(other, min(len(other), n - nh))
    if len(picked) < n:
        rest = [k for k in pending if k not in set(picked)]
        picked += rng.sample(rest, min(len(rest), n - len(picked)))
    rng.shuffle(picked)
    return picked


def tally(state, keys=None):
    c = {"auto": 0, "review": 0, "nothing": 0, "chosen": 0, "none": 0, "manual": 0}
    for k, st in state["albums"].items():
        if keys is None or k in keys:
            c[st.get("outcome", "nothing")] = c.get(st.get("outcome", "nothing"), 0) + 1
    return c


def cmd_scan(args, paths, net=None, img=None, out=print, clock=time.monotonic, net_factory=None):
    net, img = net or Net(), img or Imaging()
    workers = max(0, getattr(args, "workers", 0))
    albums = load_albums(paths)
    state = load_json(paths.state, new_state())
    index = load_json(paths.index, {})
    add_manual(paths, albums, state, index, img, out=out)
    for key, al in albums.items():  # covers you added by hand: nothing to look up
        if key not in state["albums"] and has_cover(index, al["reviews"]):
            state["albums"][key] = {"outcome": "manual"}
    pending = [k for k in albums if k not in state["albums"]]
    if args.trial:
        todo = pick_trial(pending, albums, args.trial, random.Random(args.seed))
    else:
        todo = pending
    out(f"{len(albums)} albums in {sum(len(a['reviews']) for a in albums.values())} reviews; "
        f"{len(albums) - len(pending)} already done; doing {len(todo)} now"
        + (f" ({workers} cover downloads in parallel)." if workers else "."))
    t0 = last_print = last_save = clock()
    done = 0

    # Searching (MusicBrainz, 1 request/second) happens here in the main thread. Cover downloads go to a few
    # worker threads, each with its own connection pacing, so they overlap with the next searches. Workers never
    # touch `state` or `index`: results are collected and recorded here, in the main thread.
    img_nets, local = [], threading.local()

    def image_net():
        if getattr(local, "net", None) is None:
            local.net = (net_factory or Net)()
            img_nets.append(local.net)
        return local.net

    pool = concurrent.futures.ThreadPoolExecutor(workers) if workers else None
    inflight = {}  # key -> (future, record, job)
    deferred, still, streak, last_trouble = [], [], [0], [None]

    def trouble(key):
        deferred.append(key)
        streak[0] += 1
        return streak[0] >= TROUBLE_STREAK

    def collect(key, final=False):
        """Record the result of one finished cover download. Returns True when the run should stop."""
        fut, rec, job = inflight.pop(key)
        try:
            entries = fut.result()
        except ServerTrouble as e:
            last_trouble[0] = e
            return False if final else trouble(key)  # when stopping, it simply stays unrecorded
        except concurrent.futures.CancelledError:
            return False
        if entries:
            index.update(entries)
        state["albums"][key] = settle(rec, job, entries)
        streak[0] = 0
        return False

    def stats():
        return [net_stats("  MusicBrainz", [net]), net_stats("  cover downloads", img_nets or [net])]

    def finish_workers():
        if pool:
            pool.shutdown(wait=True, cancel_futures=True)
            for key in list(inflight):
                if inflight[key][0].done():
                    collect(key, final=True)

    def flush():
        save_json(paths.state, state)
        save_json(paths.index, index)

    try:
        for key in todo:
            if pool:
                for k in [k for k, v in inflight.items() if v[0].done()]:
                    if collect(k):
                        raise last_trouble[0]
                while len(inflight) >= workers * 2:  # keep the queue short: wait for the oldest download
                    k = next(iter(inflight))
                    inflight[k][0].exception()
                    if collect(k):
                        raise last_trouble[0]
            try:
                rec, job = search_step(net, albums[key])
                if job and pool:
                    inflight[key] = (pool.submit(lambda j=job: fetch_and_install(image_net(), img, paths, j[0], "auto", j[1])),
                                     rec, job)
                else:
                    entries = fetch_and_install(net, img, paths, job[0], "auto", job[1]) if job else None
                    if entries:
                        index.update(entries)
                    state["albums"][key] = settle(rec, job, entries)
                    streak[0] = 0
            except ServerTrouble:  # set aside, tried again at the end; not recorded, so a re-run would too
                if trouble(key):
                    raise
            done += 1
            now = clock()
            if now - last_save > 30:
                flush(); last_save = now
            if now - last_print > 60:
                c = tally(state, set(todo))
                eta = (now - t0) / done * (len(todo) - done)
                out(f"  {done}/{len(todo)}  auto {c['auto']}  review {c['review']}  nothing {c['nothing']}  "
                    f"~{int(eta // 60)} min left")
                for line in stats():
                    out(line)
                last_print = now
        for key in list(inflight):
            inflight[key][0].exception()
            if collect(key):
                raise last_trouble[0]
        if deferred:
            out(f"{len(deferred)} album(s) hit server errors. Waiting {RETRY_WAIT // 60} minutes, then trying them once more.")
            net.sleep(RETRY_WAIT)
            for key in deferred:
                try:
                    state["albums"][key] = decide(net, img, paths, index, albums[key])
                except ServerTrouble as e:
                    still.append((key, e))
    except (NetworkDown, ServerTrouble) as e:
        finish_workers()
        flush()
        out(f"\nStopped: {e}\n"
            "Check the network or VPN, or wait a while if the server is busy, then run the same command again; "
            "it continues where it stopped.")
        return 2
    except KeyboardInterrupt:
        out("\nStopping: saving progress ...")
        finish_workers()
        flush()
        out("Stopped. Run the same command again to continue where it stopped.")
        return 130
    finish_workers()
    flush()
    c = tally(state, set(todo))
    nrev = write_page(paths, albums, state)
    nman = sync_manual(paths, albums, state, index)
    label = "Trial" if args.trial else "Run"
    n = len(todo) - len(still)
    out(f"\n{label} finished: {n} albums -> auto {c['auto']}, need your choice {c['review']}, nothing {c['nothing']}.")
    if n:
        out(f"Match rate: {100 * c['auto'] // n}% automatic, {100 * (c['auto'] + c['review']) // n}% with at least one candidate.")
    if still:
        out(f"{len(still)} album(s) kept hitting server errors and were NOT recorded; run the same command again later. "
            f"First one: {still[0][1]}")
    out(f"Review page: tools/covers-review.html ({nrev} albums to choose). Manual list: tools/covers-manual.csv ({nman} reviews).")
    out(f"Covers so far: {len(index)} reviews. {net.requests + sum(n.requests for n in img_nets)} requests.")
    for line in stats():
        out(line)
    return 0


def cmd_fetch_choices(args, paths, net=None, img=None, out=print, clock=time.monotonic, net_factory=None):
    net, img = net or Net(), img or Imaging()
    workers = max(0, getattr(args, "workers", 0))
    albums = load_albums(paths)
    state = load_json(paths.state, new_state())
    index = load_json(paths.index, {})
    with open(os.path.expanduser(args.file), encoding="utf-8") as f:
        choices = {str(k): v for k, v in json.load(f).items()}
    n = {"got": 0, "none": 0, "noart": 0, "stale": 0, "skipped": 0}
    jobs = []  # (key, album, picked release group) whose cover has to be downloaded
    for key, al in albums.items():
        st = state["albums"].get(key)
        if not st or st.get("outcome") != "review":
            continue
        pick = next((choices[str(r)] for r in al["reviews"] if str(r) in choices), None)
        if not pick:
            continue
        if pick == "none":
            st.update(outcome="none", reason="none-chosen"); n["none"] += 1
        elif pick == "noart":
            n["stale"] += 1  # the old review page could mark an album this way when thumbnails failed to load: ask again
        else:
            jobs.append((key, al, pick))
    out(f"{len(jobs)} chosen cover(s) to fetch"
        + (f" ({workers} downloads in parallel)." if workers else ".") + (" This can take a while; progress is shown every minute." if jobs else ""))

    img_nets, local = [], threading.local()

    def image_net():
        if getattr(local, "net", None) is None:
            local.net = (net_factory or Net)()
            img_nets.append(local.net)
        return local.net

    def work(job):
        return fetch_and_install(image_net() if workers else net, img, paths, job[2], "chosen", job[1]["reviews"])

    pool = concurrent.futures.ThreadPoolExecutor(workers) if workers else None
    futs, handled, last_error, streak = {}, set(), [None], [0]

    def record(fut, final=False):
        """Record one finished download (main thread only). Returns True when the run should stop."""
        handled.add(fut)
        key, al, pick = futs[fut]
        st = state["albums"][key]
        try:
            entries = fut.result()
        except ServerTrouble as e:  # left as "still to choose"; the same command fetches it next time
            n["skipped"] += 1
            last_error[0] = e
            streak[0] += 1
            return streak[0] >= TROUBLE_STREAK and not final
        except concurrent.futures.CancelledError:
            return False
        streak[0] = 0
        if entries:
            index.update(entries)
            st.update(outcome="chosen", mbid=pick); n["got"] += 1
        else:
            st.update(outcome="nothing", reason="no-cover-art"); n["noart"] += 1
        return False

    def finish_workers():
        if pool:
            pool.shutdown(wait=True, cancel_futures=True)
        for fut in futs:
            if fut not in handled and fut.done() and not fut.cancelled():
                try:
                    record(fut, final=True)
                except NetworkDown:
                    pass

    def flush():
        save_json(paths.state, state)
        save_json(paths.index, index)

    def done_future(job):
        f = concurrent.futures.Future()
        try:
            f.set_result(work(job))
        except Exception as e:  # ServerTrouble / NetworkDown, raised again where the result is read
            f.set_exception(e)
        return f

    t0 = last_print = last_save = clock()
    stop = None
    try:
        for job in jobs:
            futs[pool.submit(work, job) if pool else done_future(job)] = job
        finished = 0
        for fut in concurrent.futures.as_completed(list(futs)):
            try:
                stop_now = record(fut)
            except NetworkDown as e:
                stop, stop_now = e, True
            finished += 1
            now = clock()
            if stop_now:
                stop = stop or last_error[0]
                break
            if now - last_save > 30:
                flush(); last_save = now
            if now - last_print > 60:
                eta = (now - t0) / finished * (len(jobs) - finished)
                out(f"  {finished}/{len(jobs)} done: {n['got']} covers, {n['noart']} without art, {n['skipped']} server errors, "
                    f"~{int(eta // 60)} min left")
                out(net_stats("  cover downloads", img_nets or [net]))
                last_print = now
    except KeyboardInterrupt:
        out("\nStopping: saving progress ...")
        finish_workers()
        flush()
        out("Stopped. Run the same command again to continue where it stopped.")
        return 130
    except Exception:
        finish_workers()
        flush()
        raise
    finish_workers()
    flush()
    if stop:
        out(f"Stopped: {stop}\nRun the same command again; finished albums are kept.")
        return 2
    left = write_page(paths, albums, state)
    nman = sync_manual(paths, albums, state, index)
    out(f"Covers fetched {n['got']}, 'none' {n['none']}, no cover art {n['noart']}. Still to choose: {left}. Manual list: {nman} reviews.")
    if n["stale"]:
        out(f"{n['stale']} album(s) in the file were marked 'no cover art' by the old review page, which could be wrong "
            f"(thumbnails that failed to load). They were left alone and are still on the review page: choose again.")
    if n["skipped"]:
        out(f"{n['skipped']} chosen cover(s) could not be downloaded (server errors). Run the same command again later.")
    if jobs:
        out(net_stats("  cover downloads", img_nets or [net]))
    return 0


def add_manual(paths, albums, state, index, img, out=print):
    """Covers dropped into archive/images-hires/ as <review id>.jpg/.jpeg/.png. They always win."""
    if not os.path.isdir(paths.hires):
        return 0
    rid_album = {rid: key for key, al in albums.items() for rid in al["reviews"]}
    n = 0
    for name in sorted(os.listdir(paths.hires)):
        m = re.fullmatch(r"(\d+)\.(jpe?g|png)", name, re.I)
        if not m or int(m[1]) not in rid_album:
            continue
        rid, path = int(m[1]), os.path.join(paths.hires, name)
        known = index.get(str(rid))
        if name == f"{rid}.jpg" and known and known.get("sha1") == sha1_file(path):
            continue
        tmp = path + ".src"
        os.replace(path, tmp)
        try:
            index.update(install_cover(paths, img, [rid], tmp, {"mbid": None, "how": "manual", "source": "manual"}))
        finally:
            os.remove(tmp)
        n += 1
    if n:
        out(f"Added {n} cover(s) you placed by hand.")
        save_json(paths.index, index)
        sync_manual(paths, albums, state, index)
    return n


def cmd_add_manual(args, paths, img=None, out=print):
    albums = load_albums(paths)
    state = load_json(paths.state, new_state())
    index = load_json(paths.index, {})
    n = add_manual(paths, albums, state, index, img or Imaging(), out=out)
    if not n:
        out("No new hand-placed covers found in archive/images-hires/ (name them <review id>.jpg).")
    write_page(paths, albums, state)
    sync_manual(paths, albums, state, index)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Album covers from MusicBrainz + Cover Art Archive (see tools/COVERS-PLAN.md).")
    ap.add_argument("--site", default=".out", help="built site folder (relative to the repo) or its URL, for review links")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan", help="look albums up and fetch exact matches")
    s.add_argument("--trial", type=int, default=0, help="only this many random albums")
    s.add_argument("--seed", type=int, default=None, help="fix the trial's random pick")
    s.add_argument("--workers", type=int, default=WORKERS, help="parallel cover downloads (default %d; 0 = one thing at a time)" % WORKERS)
    f = sub.add_parser("fetch-choices", help="fetch the covers chosen on the review page")
    f.add_argument("file")
    f.add_argument("--workers", type=int, default=WORKERS, help="parallel downloads (default %d; 0 = one at a time)" % WORKERS)
    sub.add_parser("add-manual", help="pick up covers placed by hand in archive/images-hires/")
    args = ap.parse_args(argv)
    paths = Paths(site=args.site)
    if not shutil.which("curl") and args.cmd != "add-manual":
        sys.exit("curl was not found; it is needed for downloads.")
    if args.cmd == "scan":
        return cmd_scan(args, paths)
    if args.cmd == "fetch-choices":
        return cmd_fetch_choices(args, paths)
    return cmd_add_manual(args, paths)


if __name__ == "__main__":
    sys.exit(main())
