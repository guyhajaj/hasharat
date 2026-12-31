#!/usr/bin/env python3
"""Build the read-only archive site (static HTML, UTF-8, right-to-left) from data/reviews.json.

    python3 scripts/build.py                      # full site into site/
    python3 scripts/build.py --sample 80 --out preview --fragment-home
"""
import argparse, collections, datetime, hashlib, html, json, os, posixpath, random, re, shutil, unicodedata
from jinja2 import Environment, FileSystemLoader, select_autoescape
import build_clean, build_links, build_mag, build_search

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "site-src")

GENRES = [  # slug, label shown, name as the old site wrote it
    ("rock", "Rock", "Rock"), ("hebrew", "עברית", "עברית"), ("electronica", "Electronica", "Electronica"),
    ("hiphop", "Rap / Hip-Hop", "Rap\\Hip-Hop"), ("pop", "Pop", "Pop"), ("jazz", "Jazz", "Jazz"),
    ("blues", "Blues / R&B", "Blues\\R&B"), ("world", "World", "World"),
]
GENRE_SLUG = {old: slug for slug, _, old in GENRES}
GENRE_LABEL = {slug: label for slug, label, _ in GENRES} | {"other": "ללא ז'אנר"}
MONTHS = ["ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני", "יולי", "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"]
FINALS = str.maketrans("ךםןףץ", "כמנפצ")


def hdate(iso):
    if not iso:
        return ""
    y, m, d = (int(x) for x in iso[:10].split("-"))
    return f"{d} ב{MONTHS[m - 1]} {y}"


def reviews_word(n):
    return "ביקורת אחת" if n == 1 else f"{n:,} ביקורות"


def norm(s):
    return re.sub(r"\s+", " ", (s or "").lower()).strip()


def sort_key(name):
    s = unicodedata.normalize("NFKD", norm(name)).translate(FINALS)
    s = re.sub(r"^(the|a|an)\s+", "", s)
    s = re.sub(r"^[^\w]+", "", s)
    return "".join(c for c in s if not unicodedata.combining(c))


def letter_of(name):
    for c in sort_key(name):
        if "a" <= c <= "z" or "א" <= c <= "ת":
            return c.upper()
        if c.isalpha():
            return "#"
        if c.isdigit():
            return "#"
    return "#"


def az_groups(ents):
    """Names grouped by first letter: A-Z, then Hebrew alef to tav, then '#' for the rest."""
    by_letter = collections.defaultdict(list)
    for a in ents:
        by_letter[letter_of(a["name"])].append(a)
    letters_he = [chr(c) for c in range(ord("א"), ord("ת") + 1) if chr(c) not in "ךםןףץ"]
    order = [chr(c) for c in range(ord("A"), ord("Z") + 1)] + letters_he + ["#"]
    return [(l, sorted(by_letter[l], key=lambda a: sort_key(a["name"]))) for l in order if by_letter.get(l)]


def load_overrides(path):
    """Hand corrections kept apart from the extracted data (data/reviews.json stays untouched).
    "exclude": review ids not to publish (broken duplicates).
    "live": review ids that are live-show reviews, not album reviews (listed on shows.html, kept out of the album indexes).
    "fix": {review id: {"artist": ..., "album": ...}} corrected artist and/or album text, used exactly as typed (written by tools/merge_manual.py)."""
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def choose_sample(reviews, n):
    """A small slice with busy artist and reviewer pages, so the indexes look like the real thing."""
    rnd = random.Random(7)
    by_artist = collections.defaultdict(list)
    for r in reviews:
        by_artist[norm(r["artists"][0]["name"])].append(r)
    picked = {}
    skip = {"", "various artists"}
    busy = [kv for kv in sorted(by_artist.items(), key=lambda kv: (-len(kv[1]), kv[0])) if kv[0] not in skip][:9]
    for _, rs in busy:
        for r in rs[:4]:
            picked[r["id"]] = r
    by_writer = collections.Counter(r["writer"]["name"] for r in reviews if r["writer"])
    for name, _ in by_writer.most_common(5):
        pool = [r for r in reviews if r["writer"] and r["writer"]["name"] == name and r["id"] not in picked and r["body"]]
        for r in rnd.sample(pool, min(len(pool), 6)):
            picked[r["id"]] = r
    rest = [r for r in reviews if r["id"] not in picked and r["body"] and r.get("rating") and r.get("comments")]
    while len(picked) < n and rest:
        r = rest.pop(rnd.randrange(len(rest)))
        picked[r["id"]] = r
    return list(picked.values())[:n] if len(picked) > n else list(picked.values())


SMALL = {"a", "an", "the", "and", "but", "or", "nor", "for", "on", "at", "to", "from", "by", "of", "in", "with", "as", "vs", "vs.", "per", "via"}
ACRONYMS = {"dj", "mc", "pj", "tk", "uk", "usa", "tv", "ep", "lp", "cd", "dvd", "ii", "iii", "iv", "vi", "vii", "viii", "ix", "nyc", "mtv", "bbc", "nme", "r&b", "u2", "ufo", "uk."}


def title_case(s):
    """Title-case English names that the old site stored in lowercase. Hebrew, and words
    that already carry capitals (MF DOOM, McCartney), are left exactly as written."""
    if not s or not re.search(r"[A-Za-z]", s):
        return s
    parts = re.split(r"(\s+)", s)
    out, first = [], True
    for tok in parts:
        if not tok.strip():
            out.append(tok); continue
        m = re.match(r"^([^A-Za-z]*)([A-Za-z][A-Za-z'\u2019.&-]*)(.*)$", tok)
        if not m:
            out.append(tok)
            if tok in ("-", "\u2013", "\u2014"):
                first = True
            continue
        pre, word, post = m.groups()
        if word != word.lower():
            new = word
        elif word == "ac/dc":
            new = "AC/DC"
        elif word in ACRONYMS:
            new = word.upper()
        elif word in SMALL and not first and not (pre and pre[-1] in "([\"") :
            new = word
        else:
            new = re.sub(r"(^|[-/.])([a-z])", lambda k: k.group(1) + k.group(2).upper(), word)
        out.append(pre + new + post)
        first = post.endswith(":")
    res = re.sub(r"(?i)\bac/dc\b", "AC/DC", "".join(out))
    # a trailing small word still gets a capital ("What It Is For" style)
    return re.sub(r"\b([a-z])([a-z]*)(\W*)$", lambda k: k.group(1).upper() + k.group(2) + k.group(3), res) if re.search(r"[A-Za-z]$", res) and res.split()[-1] in SMALL else res


def fix_quotes(t):
    return re.sub(r"''(.+?)''", "\u201c\\1\u201d", t) if t else t


DAILY_EPOCH = datetime.date(2026, 1, 1)


def israel_today():
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo("Asia/Jerusalem")).date()
    except Exception:
        return (datetime.datetime.utcnow() + datetime.timedelta(hours=2)).date()


def daily_order(reviews, seed=2001):
    """One review per day, cycling through all of them. A writer does not repeat within
    3 days and an artist not within 30 (the 'various artists' compilations are exempt).
    Writers are drawn in proportion to how many reviews they still have, so the prolific
    ones don't pile up at the end of the cycle."""
    rng = random.Random(seed)
    pool = collections.defaultdict(list)          # writer id -> reviews not yet used
    for r in sorted(reviews, key=lambda x: x["id"]):
        pool[r["writer_ent"]["id"]].append(r)
    for lst in pool.values():
        rng.shuffle(lst)
    order, recent_w, recent_a = [], [], []
    left = sum(len(v) for v in pool.values())
    while left:
        banned_w = set(recent_w[-3:])
        banned_a = set(recent_a[-30:])
        weights, picks = [], []
        for w, lst in pool.items():
            if not lst or w in banned_w:
                continue
            # first review of this writer whose artist is not on cooldown
            for i, r in enumerate(lst):
                k = norm(r["artist"]["name"])
                if k == "various artists" or k not in banned_a:
                    picks.append((w, i)); weights.append(len(lst)); break
        if not picks:                             # only possible near the very end: relax the rules
            picks = [(w, 0) for w, lst in pool.items() if lst]
            weights = [len(pool[w]) for w, _ in picks]
        w, i = rng.choices(picks, weights)[0]
        r = pool[w].pop(i)
        left -= 1
        order.append(r["id"])
        recent_w.append(w); recent_a.append(norm(r["artist"]["name"]))
    return order


def dirof(name):
    """Direction of a name from its first letter: Hebrew reads right to left, everything else left to right."""
    for ch in name or "":
        if ch.isalpha():
            return "rtl" if "\u0590" <= ch <= "\u05ff" else "ltr"
    return "rtl"


def placeholder_art(rid):
    """Stand-in cover: a variant number and a few numbers the stylesheet turns into a gradient sleeve.
    Same id always gives the same sleeve, in Python and, from search.json, in the browser."""
    rng = random.Random(rid * 7919 + 13)
    h1 = rng.randrange(360)
    h2 = (h1 + rng.choice([30, 60, 150, 180, 210, 300])) % 360
    return f"{rng.randrange(10)},{h1},{h2},{rng.randrange(30, 71)},{rng.randrange(25, 60)}"


class Site:
    def __init__(self, reviews, comments=True, covers=None, live=(), fixed=None):
        self.reviews = {}
        self.artists, self.writers = {}, {}
        self._comment_authors = []
        alias_artist, alias_writer = {}, {}
        for r in sorted(reviews, key=lambda x: x["id"]):
            r["live"] = r["id"] in live
            a = dict(r["artists"][0])
            a["name"] = title_case(a["name"].strip()) or "ללא אמן מוגדר"
            key = norm(a["name"])
            r["album"] = title_case((r["album"] or "").strip()) or None
            fx = (fixed or {}).get(r["id"])
            if fx:   # hand correction from data/overrides.json: used exactly as typed (no title-casing)
                if fx.get("artist", "").strip():
                    a["name"] = fx["artist"].strip()
                    key = norm(a["name"])
                if "album" in fx:
                    r["album"] = fx["album"].strip() or None
            r["body"] = [fix_quotes(p) for p in r["body"]]
            r["teaser"] = fix_quotes(r["teaser"])
            r["title"] = title_case(fix_quotes((r["title"] or "").strip())) or None
            if r["live"]:
                # a show, not an album: no artist page, no album, the editor's title is the heading
                r["album"] = None
                ent = {"id": 0, "name": r["title"] or "הופעה", "reviews": []}
            else:
                ent = self.artists.setdefault(key, {"id": a["id"], "name": a["name"], "reviews": []})
                ent["id"] = min(ent["id"], a["id"]) if a["id"] else ent["id"]
                alias_artist[(a["id"], key)] = ent
            w = dict(r["writer"] or {"id": 0, "name": ""})
            w["name"] = w["name"].strip() or "כותב לא ידוע"
            wk = norm(w["name"])
            went = self.writers.setdefault(wk, {"id": w["id"], "name": w["name"], "reviews": []})
            went["id"] = min(went["id"], w["id"]) if w["id"] else went["id"]
            went.setdefault("ids", set()).add(w["id"])
            r["artist"], r["writer_ent"] = ent, went
            r["heading"] = ent["name"] + (" \u2013 " + r["album"] if r["album"] else "")
            r["editorial"] = None if r["live"] else r["title"] if r["title"] and r["title"].lower() != (r["album"] or "").lower() and r["title"].lower() != ent["name"].lower() else None
            if r["date"] and r["date"][:4] < "2000":
                r["date"] = None  # the old site stored a placeholder date for a few pages
            slug = GENRE_SLUG.get(r["genre"], "other")
            r["gslug"], r["glabel"] = (("live", "הופעה") if r["live"] else (slug, GENRE_LABEL[slug]))
            r["has_cover"] = r["id"] in (covers or ()) and not r["live"]
            r["art"] = placeholder_art(r["id"])
            r["art_v"] = r["art"].split(",")[0]
            v, h1, h2, ax, ay = r["art"].split(",")
            r["art_style"] = f"--h1:{h1};--h2:{h2};--x:{ax};--y:{ay}"
            r["has_comments"] = bool(r["comments"]) and comments
            r["comment_tree"] = self.tree(r["comments"]) if comments else []
            self._comment_authors.append(r["comment_tree"])
            r["ncomments"] = len(r["comments"]) if comments else 0
            self.reviews[r["id"]] = r
            ent["reviews"].append(r)
            went["reviews"].append(r)
        # A commenter whose nickname is the same as a writer's links to that writer's page.
        def link_nicks(items):
            for c in items:
                w = self.writers.get(norm(c["nick"])) if c.get("nick") else None
                c["writer_ent"] = w if w and w["id"] else None
                link_nicks(c["replies"])
        for tree in self._comment_authors:
            link_nicks(tree)
        for ent in list(self.artists.values()) + list(self.writers.values()):
            ent["reviews"].sort(key=lambda x: (x["date"] or "", x["id"]), reverse=True)
        self.by_genre = collections.defaultdict(list)
        self.by_year = collections.defaultdict(list)
        self.labels, self.by_release = {}, collections.defaultdict(list)
        self.live = sorted((r for r in self.reviews.values() if r["live"]), key=lambda x: (x["date"] or "", x["id"]), reverse=True)
        albums = [r for r in self.reviews.values() if not r["live"]]
        for r in self.live:
            r["label_ent"] = r["type_ent"] = None
        types = collections.Counter(r["type"] for r in albums if r["type"])
        self.types = {t: {"id": i + 1, "name": t, "reviews": []} for i, (t, _) in enumerate(types.most_common())}
        for r in sorted(albums, key=lambda x: (x["date"] or "", x["id"]), reverse=True):
            if r["label"] and r["label"]["name"].strip():
                nm = title_case(r["label"]["name"].strip())
                lab = self.labels.setdefault(norm(nm), {"id": r["label"]["id"], "name": nm, "reviews": []})
                lab["reviews"].append(r)
                r["label_ent"] = lab
            else:
                r["label_ent"] = None
            r["type_ent"] = self.types.get(r["type"]) if r["type"] else None
            if r["type_ent"]:
                r["type_ent"]["reviews"].append(r)
            if r.get("year") and r["year"] >= 1920:
                self.by_release[r["year"]].append(r)
        for r in sorted(albums, key=lambda x: (x["date"] or "", x["id"]), reverse=True):
            self.by_genre[r["gslug"]].append(r)
            self.by_year[(r["date"] or "0000")[:4]].append(r)

    @staticmethod
    def tree(comments):
        ids = {c["id"] for c in comments}
        kids = collections.defaultdict(list)
        for c in sorted(comments, key=lambda c: (c["date"] or "", c["id"])):
            kids[c["parent"] if c["parent"] in ids else None].append(c)

        def build(parent, depth):
            return [{**c, "depth": min(depth, 4), "replies": build(c["id"], depth + 1)} for c in kids[parent]]

        return build(None, 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="site")
    ap.add_argument("--sample", type=int, default=0)
    ap.add_argument("--fragment-home", action="store_true", help="write index.html without <html>/<head> (for the artifact preview)")
    ap.add_argument("--no-comments", action="store_true")
    ap.add_argument("--copy-covers", action="store_true",
                    help="also copy the cover files from archive/images-hires into <out>/covers (for a local preview; the real covers are uploaded to the server separately)")
    ap.add_argument("--data", default=os.path.join(ROOT, "data", "reviews.json"))
    args = ap.parse_args()

    with open(args.data, encoding="utf-8") as f:
        reviews = build_clean.load_reviews(f)
    overrides = load_overrides(os.path.join(ROOT, "data", "overrides.json"))
    skip = set(overrides.get("exclude", []))
    shows_path = os.path.join(os.path.dirname(args.data), "live.json")  # concert reviews (scripts/extract_articles.py)
    shows = []
    if os.path.exists(shows_path):
        with open(shows_path, encoding="utf-8") as f:
            shows = build_clean.load(f)
        for r in shows:
            r["artists"] = r["artists"] or [{"id": 0, "name": ""}]
        known = {r["id"] for r in reviews}
        shows = [r for r in shows if r["id"] not in known]
    reviews = reviews + shows
    live = set(overrides.get("live", [])) | {r["id"] for r in shows}
    reviews = [r for r in reviews if r["body"] and r["artists"] and r["id"] not in skip]
    if args.sample:
        reviews = choose_sample(reviews, args.sample)

    covers = find_covers(reviews, os.path.join(ROOT, "archive"))
    photos = {}  # writer id -> file name; the files themselves live in photos/ on the server, not in git
    ppath = os.path.join(ROOT, "archive", "writer-photos.json")
    if os.path.exists(ppath):
        with open(ppath, encoding="utf-8") as f:
            photos = json.load(f)
    profiles = {}
    wpath = os.path.join(ROOT, "data", "writers.json")
    if os.path.exists(wpath):
        with open(wpath, encoding="utf-8") as f:
            profiles = {w["id"]: w for w in build_clean.load(f)}
    bpath = os.path.join(ROOT, "data", "bios.json")  # bios from older captures, for writers whose newest page has none
    if os.path.exists(bpath):
        with open(bpath, encoding="utf-8") as f:
            for i, b in build_clean.load(f).items():
                p = profiles.setdefault(int(i), {"id": int(i), "name": b["name"], "bio": None, "home": None, "photo": None})
                p["bio"] = p["bio"] or b["bio"]
    site = Site(reviews, comments=not args.no_comments, covers=covers, live=live,
                fixed={int(k): v for k, v in overrides.get("fix", {}).items()})
    for w in site.writers.values():
        found = [profiles[i] for i in sorted(w["ids"]) if i in profiles]
        w["profile"] = next((x for x in found if x["bio"] or x["home"]), None)
        w["photo"] = next((photos[str(i)] for i in sorted(w["ids"]) if str(i) in photos), None)
    out = args.out
    shutil.rmtree(out, ignore_errors=True)
    for d in ("reviews", "artists", "writers", "genres", "years", "labels", "types", "released", "assets"):
        os.makedirs(os.path.join(out, d))
    shutil.copytree(os.path.join(SRC, "static"), os.path.join(out, "assets"), dirs_exist_ok=True)
    if args.copy_covers:
        copy_covers(covers, os.path.join(ROOT, "archive", "images-hires"), os.path.join(out, "covers"))

    env = Environment(loader=FileSystemLoader(os.path.join(SRC, "templates")), autoescape=select_autoescape(["html"]),
                      trim_blocks=True, lstrip_blocks=True)
    env.filters.update(dirof=dirof, hdate=hdate, reviews_word=reviews_word, format_num=lambda n: f"{n:,}")
    env.globals.update(ver=version(args.data), genre_label=GENRE_LABEL, genres=GENRES, site_stats={
        "reviews": len(site.reviews), "artists": len(site.artists), "writers": len(site.writers),
        "comments": sum(r["ncomments"] for r in site.reviews.values())})
    n_pages = 0

    def render(tpl, path, root="", **ctx):
        nonlocal n_pages
        html = env.get_template(tpl).render(root=root, fragment=False, **ctx)
        with open(os.path.join(out, path), "w", encoding="utf-8") as f:
            f.write(html)
        n_pages += 1

    allr = sorted(site.reviews.values(), key=lambda r: (r["date"] or "", r["id"]), reverse=True)
    top = sorted((r for r in allr if r.get("rating")), key=lambda r: (-r["rating"], -r["ncomments"], r["id"]))[:18]
    years = sorted(y for y in site.by_year if y != "0000")
    peak = max((len(site.by_year[y]) for y in years), default=1)

    daily = daily_order([r for r in site.reviews.values() if not r["live"]])
    with open(os.path.join(out, "daily.json"), "w", encoding="utf-8") as f:
        json.dump({"epoch": DAILY_EPOCH.isoformat(), "tz": "Asia/Jerusalem", "ids": daily}, f, separators=(",", ":"))
    today = israel_today()
    featured = site.reviews[daily[(today - DAILY_EPOCH).days % len(daily)]]
    home_ctx = dict(featured=featured, today=today.isoformat(), initial=[r for r in allr if not r["live"]][:24], n_live=len(site.live))
    env_home = env.get_template("home.html")
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
        f.write(env_home.render(root="", fragment=args.fragment_home, **home_ctx))
    n_pages += 1

    for r in site.reviews.values():
        more_artist = [] if r["live"] else [x for x in r["artist"]["reviews"] if x["id"] != r["id"]][:4]
        more_writer = [x for x in r["writer_ent"]["reviews"] if x["id"] != r["id"]][:4]
        render("review.html", f"reviews/{r['id']}.html", "../", r=r, more_artist=more_artist, more_writer=more_writer)

    render("artists.html", "artists.html", "", groups=az_groups(site.artists.values()))
    for a in site.artists.values():
        render("artist.html", f"artists/{a['id']}.html", "../", a=a)

    render("writers.html", "writers.html", "", groups=az_groups(site.writers.values()))
    for w in site.writers.values():
        yrs = sorted((r["date"] or "")[:4] for r in w["reviews"] if r["date"])
        render("writer.html", f"writers/{w['id']}.html", "../", w=w, span=(yrs[0], yrs[-1]) if yrs else None)

    render("genres.html", "genres.html", "", counts={s: len(site.by_genre.get(s, [])) for s, _, _ in GENRES})
    for slug, label, _ in GENRES + [("other", GENRE_LABEL["other"], "")]:
        if site.by_genre.get(slug):
            render("list.html", f"genres/{slug}.html", "../", heading=label, kind="ז'אנר", items=site.by_genre[slug], gslug=slug)
    render("years.html", "years.html", "", years=years, by_year=site.by_year, peak=peak)
    for y in years:
        render("list.html", f"years/{y}.html", "../", heading=y, kind="שנה", items=site.by_year[y], gslug=None)
    labels_sorted = sorted(site.labels.values(), key=lambda l: (-len(l["reviews"]), sort_key(l["name"])))
    render("labels.html", "labels.html", "", labels=labels_sorted)
    for l in labels_sorted:
        render("list.html", f"labels/{l['id']}.html", "../", heading=l["name"], kind="לייבל", items=l["reviews"], gslug=None,
               crumb=("לייבלים", "labels.html", "labels"))
    for t in site.types.values():
        render("list.html", f"types/{t['id']}.html", "../", heading=t["name"], kind="סוג", items=t["reviews"], gslug=None,
               crumb=("ביקורות לפי סוג", "index.html", "home"))
    for y, items in site.by_release.items():
        render("list.html", f"released/{y}.html", "../", heading=f"אלבומים שיצאו ב-{y}", kind="שנת הוצאה", items=items, gslug=None,
               crumb=("שנים", "years.html", "years"))
    render("list.html", "shows.html", "", heading="הופעות", kind="הופעות", items=site.live, gslug=None,
           crumb=("כל הביקורות", "index.html", "home"), lede="ביקורות על הופעות ופסטיבלים")
    build_mag.build(ROOT, out, site, render)
    build_search.build(ROOT, out, site)
    render("search.html", "search.html", "")
    render("about.html", "about.html", "")
    render("404.html", "404.html", "/")  # shown at any address, so its links start at the top of the site

    records = [[r["id"], r["artist"]["name"], r["album"] or "", r["editorial"] or "", r["writer_ent"]["name"], r["gslug"],
                int((r["date"] or "0")[:4]), r.get("rating"),
                r["year"] if r.get("year") and r["year"] >= 1920 else 0, 1 if r.get("has_cover") else 0, r["date"] or "", r["art"], r["glabel"], 1 if r["live"] else 0] for r in allr]
    with open(os.path.join(out, "search.json"), "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, separators=(",", ":"))
    build_links.fix(ROOT, out, site, SITE_URL)
    clean_links(out)
    add_share_tags(out, {f"reviews/{r['id']}.html": (r["teaser"], f"covers/{r['id']}-1000.jpg" if r["has_cover"] else None, review_data(r))
                         for r in site.reviews.values()})
    write_seo(out, n_pages)
    print(f"{len(site.reviews)} reviews, {len(site.artists)} artists, {len(site.writers)} writers, {n_pages} pages -> {out}/")


def version(data):
    """Short stamp of everything the scripts, styles and search files depend on. Added to their addresses (?v=...),
    because the server lets browsers keep those files for a day or two."""
    h = hashlib.sha1()
    paths = [data] + [os.path.join(ROOT, "data", n) for n in ("magazine.json", "overrides.json", "articles.json", "live.json", "captions.json")] + \
            [os.path.join(ROOT, "archive", "covers-hires.json")] + \
            [os.path.join(HERE, n) for n in ("build.py", "build_clean.py", "build_mag.py", "build_search.py")] + \
            [os.path.join(SRC, "static", n) for n in ("app.js", "style.css", "janitor.png")]
    for p in paths:
        if os.path.exists(p):
            with open(p, "rb") as f:
                h.update(f.read())
    return h.hexdigest()[:8]


SITE_URL = "https://hasharat.haoneg.com/"


def address(rel):
    """A built page's public address: without .html, and nothing at all for index.html."""
    return "" if rel == "index.html" else rel.removesuffix(".html")


def clean_links(out):
    """Cloudflare Pages serves reviews/1.html at reviews/1 and redirects the longer address, so links between the
    site's own pages drop .html. The templates keep writing file names; only links to a page that exists are changed."""
    pages, dead = set(), set()
    for dirpath, _, files in os.walk(out):
        pages.update(os.path.relpath(os.path.join(dirpath, fn), out).replace(os.sep, "/") for fn in files if fn.endswith(".html"))
    for rel in pages:
        path = os.path.join(out, rel)
        with open(path, encoding="utf-8") as f:
            page = f.read()

        def clean(m):
            link, rest = m[1], m[2]
            target = posixpath.normpath(posixpath.join("/", posixpath.dirname(rel), link)).lstrip("/")
            if target not in pages:
                dead.add(link)
                return m[0]
            link = link[:-len("index.html")] or "./" if target == "index.html" else link[:-len(".html")]
            return f'href="{link}{rest}"'
        page = re.sub(r'href="(?![a-z][a-z0-9+.-]*:|//)([^"#?]*\.html)([^"]*)"', clean, page)
        with open(path, "w", encoding="utf-8") as f:
            f.write(page)
    if dead:
        print(f"links to pages that do not exist: {sorted(dead)[:10]}")


def shorten(text, n):
    text = " ".join(text.split())
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0].rstrip(" ,;:-\u2013") + "\u2026"


def review_data(r):
    """schema.org description of a review: what was reviewed, who wrote it, when, and the score if there is one."""
    d = {"author": {"@type": "Person", "name": r["writer_ent"]["name"], "url": f"{SITE_URL}writers/{r['writer_ent']['id']}"},
         "inLanguage": "he"}
    if r["date"]:
        d["datePublished"] = r["date"]
    if r["live"]:
        return {"@type": "Article", "headline": r["heading"], **d}
    album = {"@type": "MusicAlbum", "name": r["album"] or r["heading"], "byArtist": {"@type": "MusicGroup", "name": r["artist"]["name"]}}
    if r["has_cover"]:
        album["image"] = f"{SITE_URL}covers/{r['id']}-1000.jpg"
    if r.get("year") and r["year"] >= 1920:
        album["datePublished"] = str(r["year"])
    if r.get("rating"):
        d["reviewRating"] = {"@type": "Rating", "ratingValue": r["rating"], "bestRating": 10, "worstRating": 0}
    if r["editorial"]:
        d["headline"] = r["editorial"]
    return {"@type": "Review", "itemReviewed": album, **d}


def add_share_tags(out, extra):
    """For search engines and for links shared on WhatsApp, Facebook etc., added to every built page from its own
    title and description: description, the page's one address (canonical), schema.org data, preview tags.
    extra: {page: (better description or None, picture or None, schema.org data or None)}; pages without
    a picture of their own get assets/share.png."""
    for dirpath, _, files in os.walk(out):
        for fn in files:
            if not fn.endswith(".html") or fn == "404.html":
                continue
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, out).replace(os.sep, "/")
            with open(path, encoding="utf-8") as f:
                page = f.read()
            title = re.search(r"<title>(.*?)</title>", page, re.S)
            desc = re.search(r'<meta name="description" content="(.*?)">', page, re.S)
            if not title or not desc:
                continue
            better, picture, data = extra.get(rel, (None, None, None))
            text = shorten(html.unescape(re.sub(r"<[^>]+>", " ", better or "")) or html.unescape(desc[1]), 200)
            url = SITE_URL + address(rel)
            by = (data or {}).get("author", {}).get("name")
            search_text = shorten((f"מאת {by}: " if better and by else "") + text, 200)
            meta = f'<meta name="description" content="{html.escape(search_text)}">\n<link rel="canonical" href="{url}">'
            if data is None and rel == "index.html":
                data = {"@type": "WebSite", "name": "השרת העיוור", "url": SITE_URL, "inLanguage": "he"}
            elif data is None and rel.split("/")[0] in ("mag", "articles"):
                data = {"@type": "Article", "headline": html.unescape(title[1]).split(" | ")[0], "inLanguage": "he"}
            if data:
                data = {"@context": "https://schema.org", **data, "url": url}
                if data["@type"] != "WebSite":
                    data["publisher"] = {"@type": "Organization", "name": "השרת העיוור", "url": SITE_URL}
                meta += '\n<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace("<", "\\u003c") + "</script>"
            tags = [("og:site_name", "השרת העיוור"), ("og:locale", "he_IL"),
                    ("og:type", "article" if rel.split("/")[0] in ("reviews", "mag", "articles") else "website"),
                    ("og:title", html.unescape(title[1])), ("og:description", text),
                    ("og:url", url),
                    ("og:image", SITE_URL + (picture or "assets/share.png"))]
            block = "".join(f'<meta property="{k}" content="{html.escape(v)}">\n' for k, v in tags)
            block += f'<meta name="twitter:card" content="{"summary" if picture else "summary_large_image"}">\n'
            with open(path, "w", encoding="utf-8") as f:
                f.write(page[:desc.start()] + meta + "\n" + block + page[desc.end():].lstrip("\n"))


def write_seo(out, _n):
    """robots.txt (everything may be indexed) and sitemap.xml listing every page in the build."""
    urls = []
    for dirpath, _, files in os.walk(out):
        for fn in sorted(files):
            if fn.endswith(".html") and fn != "404.html":
                rel = os.path.relpath(os.path.join(dirpath, fn), out).replace(os.sep, "/")
                urls.append(SITE_URL + address(rel))
    urls.sort(key=lambda u: (u.count("/"), u))
    with open(os.path.join(out, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
        for u in urls:
            f.write(f"<url><loc>{u}</loc></url>\n")
        f.write("</urlset>\n")
    with open(os.path.join(out, "robots.txt"), "w", encoding="utf-8") as f:
        f.write(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}sitemap.xml\n")
    shutil.copy(os.path.join(out, "assets", "favicon.ico"), os.path.join(out, "favicon.ico"))


def find_covers(reviews, archive):
    """Set of review ids that have an upgraded cover, from archive/covers-hires.json (written by tools/covers.py).
    The images themselves are not in the repository: pages link to covers/<id>-400.jpg (grids, rows) and
    covers/<id>-1000.jpg (review page, review of the day), which are uploaded to the server's covers/ folder."""
    path = os.path.join(archive, "covers-hires.json")
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as f:
        index = json.load(f)
    return {r["id"] for r in reviews if str(r["id"]) in index}


def copy_covers(ids, src, dst):
    """Local preview only: copy the two sizes used by the site for the reviews that have a cover."""
    os.makedirs(dst, exist_ok=True)
    n = 0
    for rid in sorted(ids):
        for size in (400, 1000):
            f = os.path.join(src, f"{rid}-{size}.jpg")
            if os.path.exists(f):
                shutil.copy(f, dst)
                n += 1
    print(f"copied {n} cover files to {dst}/")


if __name__ == "__main__":
    main()
