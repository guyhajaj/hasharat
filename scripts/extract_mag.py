#!/usr/bin/env python3
"""Turn the downloaded magazine and special pages (tools/fetch_mag.py) into data/magazine.json,
and copy the pictures and documents they use into data/mag-files/.

    python3 scripts/extract_mag.py [folder]        # default folder: mag-download

Links are stored as tokens (review:123, artist:5, writer:7, magart:1092, issue:19, special:12,
file:<name>) that scripts/build.py turns into real addresses.
"""
import json, os, re, shutil, sys, urllib.parse
from bs4 import BeautifulSoup, Comment, NavigableString, Tag

sys.path[:0] = ["scripts", "tools"]
import extract as ex
import fetch_mag as fm

SRC = sys.argv[1] if len(sys.argv) > 1 else "mag-download"
OUT, FILES = "data/magazine.json", "data/mag-files"
# The other special_N pages are empty placeholders or junk typed in by intruders.
SPECIALS = [9, 10, 11, 12, 13, 15, 16, 17, 18, 19, 21, 23, 24, 29, 30]
MONTHS = "ינואר פברואר מרץ אפריל מאי יוני יולי אוגוסט ספטמבר אוקטובר נובמבר דצמבר".split()
AUDIO = re.compile(r"\.(mp3|wav|wma|wmv|ram|zip|rar|m3u)$", re.I)
# address of the Wayback Machine's copy of each audio file, or null (tools/check_audio.py)
with open("data/mag-audio.json", encoding="utf-8") as f:
    audio = json.load(f)
NAMED = {"maroon": "#800000", "darkred": "#8b0000", "red": "#c00000", "blue": "#0000cc", "darkblue": "#00008b",
         "green": "#006400", "navy": "#000080", "purple": "#6a006a"}

status = json.load(open(f"{SRC}/status.json", encoding="utf-8"))
stored = {}                      # picture/document key -> (path on disk, file name)
for kind in ("images", "files"):
    for key, info in status.get(kind, {}).items():
        rel = info["file"].split("/", 1)[1]
        stored[key] = (f"{SRC}/{rel}", os.path.basename(rel))
used = set()


def load(key):
    with open(f"{SRC}/pages/{key}.html", "rb") as f:
        raw = f.read().decode("cp1255", "replace")
    soup = BeautifulSoup(raw, "lxml")
    for x in soup(["embed", "iframe"]):   # video players become plain links
        m = re.search(r"youtube(?:-nocookie)?\.com/(?:v|embed)/([\w-]{11})", x.get("src", ""))
        if m:
            a = soup.new_tag("a", href=f"https://www.youtube.com/watch?v={m[1]}")
            a.string = "צפייה בסרטון ב-YouTube"
            outer = x.find_parent("object")
            (outer or x).insert_before(a)
    for x in soup(["script", "style", "form", "object", "embed", "iframe", "input", "select", "textarea"]):
        x.decompose()
    for x in soup.find_all(string=lambda s: isinstance(s, Comment)):
        x.extract()
    return raw, soup, status["pages"][key]["original"]


def file_token(url):
    key = fm.image_key(url)
    if key not in stored:
        return None
    used.add(key)
    return "file:" + stored[key][1]


def link(href, base):
    """Token or outside address for a link; None = show the words without a link."""
    href = (href or "").strip()
    if not href or href.startswith(("#", "javascript:", "mailto:")) or "@" in href.split("?")[0].rsplit("/", 1)[-1]:
        return None
    try:
        url = urllib.parse.urljoin(base, href)
        u = urllib.parse.urlsplit(url)
    except ValueError:
        return None
    if u.scheme not in ("http", "https"):
        return None
    if (u.hostname or "").removeprefix("www.") != "hasharat.co.il":
        return url.replace('"', "%22")
    if AUDIO.search(u.path):
        to = audio.get(fm.dl.image_key(url))
        return to.replace('"', "%22") if to else "missing:audio"
    path = re.sub(r"/+", "/", u.path).removeprefix("/demo")
    q = urllib.parse.parse_qs(u.query)
    for pattern, token in ((r"/html/article_(\d+)\.php", "review"), (r"/html/mag\d+sec(\d+)\.php", "magart"),
                           (r"/html/mag_(\d+)\.php", "issuefile"), (r"/html/special_(\d+)\.php", "special"),
                           (r"/html/10uneed_(\d+)\.php", "guide"),
                           (r"/html/live_(\d+)\.php", "review")):
        m = re.fullmatch(pattern, path)
        if m:
            return f"{token}:{m[1]}"
    for page, key, token in (("/html/articlek.php", "id", "single"), ("/html/articleK.php", "id", "single"),
                             ("/html/artist.php", "id", "artist"), ("/html/writer.php", "writerid", "writer")):
        if path == page and q.get(key, [""])[0].isdigit():
            return f"{token}:{q[key][0]}"
    return file_token(url)


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def look(el):
    """The colour, size and weight the old page gave a piece of text, from a fixed list of values."""
    css = el.get("style", "").lower()
    color = re.search(r"(?<![-\w])color\s*:\s*(#[0-9a-f]{3,6}|[a-z]+)", css)
    color = color[1] if color else el.get("color", "").strip().lower()
    color = NAMED.get(color, color if re.fullmatch(r"#[0-9a-f]{3,6}", color) else None)
    px = re.search(r"font-size\s*:\s*(\d+)px", css)
    px = int(px[1]) if px else {"medium": 14, "large": 16, "4": 15, "5": 18, "6": 22}.get(el.get("size", ""))
    out = []
    if color and color not in ("#000", "#000000"):
        out.append(f"color:{color}")
    if px and px >= 13:
        out.append(f"font-size:{min(px / 12, 1.6):.2f}em")
    # interview questions (maroon, small) and headings stand out in bold
    if (px and px >= 14) or color in ("#800000", "#8b0000") or re.search(r"font-weight\s*:\s*bold", css):
        out.append("font-weight:700")
    return ";".join(out)


def clean(node, base):
    """Sanitised HTML of a node's children: text, a few tags, pictures we have, rewritten links."""
    out = []
    for c in node.children:
        if isinstance(c, NavigableString):
            out.append(esc(str(c)))
            continue
        n = c.name.lower()
        if n == "br":
            out.append("<br>")
        elif n == "hr":
            out.append("<hr>")
        elif n == "img":
            try:
                token = file_token(urllib.parse.urljoin(base, c.get("src", "")))
            except ValueError:
                token = None
            if token:
                out.append(f'<img src="{token}" alt="" loading="lazy">')
        elif n == "a":
            inner, to = clean(c, base), link(c.get("href"), base)
            if to == "missing:audio":
                out.append(inner + ' <small class="gone">(הקובץ לא זמין בארכיון)</small>' if inner.strip() else inner)
            else:
                out.append(f'<a href="{to}">{inner}</a>' if to and inner.strip() else inner)
        elif n in ("b", "strong", "i", "em", "u", "strike", "blockquote"):
            out.append(f"<{n}>{clean(c, base)}</{n}>")
        elif n in ("table", "tr", "td"):
            inner = clean(c, base)
            if re.sub(r"<br>|<hr>|\s", "", inner):
                out.append(f'<div class="m-{n}">{inner}</div>')
        elif n in ("p", "div", "center", "li"):
            inner = clean(c, base)
            if inner.strip():
                out.append(f"<div>{inner}</div>")
        else:
            inner, style = clean(c, base), look(c)
            if style and inner.strip():
                out.append(f'<span style="{style}">{inner}</span>')
            elif "sub_headline" in " ".join(c.get("class", [])):
                out.append(f"<b>{inner}</b>")
            else:
                out.append(inner)
    return "".join(out)


def tidy(html):
    html = re.sub(r"[ \t\r\n\xa0]+", " ", html)
    html = re.sub(r"(?:<br> ?){3,}", "<br><br>", html)
    html = re.sub(r"^(?:\s|<br>|<hr>)+|(?:\s|<br>|<hr>)+$", "", html)
    return ex.redact(html)


def text(el):
    return ex.redact(ex.txt(el)) if el else ""


def comments(raw, sec):
    out = []
    for a in ex.js_calls(raw):
        if len(a) >= 7 and isinstance(a[0], int):   # the 5th value is an email address: never published
            out.append({"id": a[0], "parent": a[1] if a[1] != sec else None, "title": ex.plain(a[2]),
                        "nick": ex.plain(a[3]), "text": ex.comment_html(a[5]), "date": ex.date_iso(str(a[6]), True)})
    return out


def article(sec, key):
    raw, soup, base = load(key)
    head = soup.select_one("span.headline_maroon")
    cell = head.find_parent("td")
    a = {"id": sec, "title": text(head)}
    sub = cell.select_one("span.sub_headline_blue")
    a["subtitle"] = text(sub)
    by = cell.select_one("span.bold_medium")
    stand = by.find_previous("span") if by else None
    while stand is not None and stand.name == "span" and stand.get("class"):
        stand = None
    a["standfirst"] = text(stand)
    pictures = ""
    a["author"] = None
    if by:
        # some bylines also hold the article's picture: keep it at the top of the text
        for el in by.find_all(["table", "img"]):
            if el.find_parent("table") in by.find_all("table"):
                continue
            box = soup.new_tag("div")
            box.append(el.extract())
            pictures += tidy(clean(box, base)) + "<br>"
        name = re.sub(r"^מאת\s*:?\s*", "", text(by))
        if name:
            wl = next((w for w in by.select("a[href*='writer.php']") if text(w)), None)
            out_link = next((w for w in by.select("a[href^='http']") if text(w) and "hasharat.co.il" not in w["href"]), None)
            a["author"] = {"id": ex.qs(wl.get("href"), "writerid") if wl else None, "name": name,
                           "url": None if wl or not out_link else out_link["href"]}
    hrs = sub.find_all_previous("hr", limit=1) + sub.find_all_next("hr", limit=1) if sub else []
    for el in [head, sub, stand, by] + hrs:
        if el is not None and cell in el.parents:
            el.decompose()
    a["body"] = tidy(pictures + tidy(clean(cell, base)))
    a["comments"] = comments(raw, sec)
    return a


def issue(n):
    raw, soup, base = load(f"mag_{n}")
    label = text(soup.select_one("span.magazine_num"))
    m = re.search(r"(\d+)\s*,\s*(\S+)\s+(\d{4})", label)
    if not m or int(m[1]) == 0:
        return None
    it = {"n": int(m[1]), "file": n, "when": f"{m[2]} {m[3]}", "cover": None, "articles": []}
    num = soup.select_one("span.magazine_num")
    cover = num.find_previous("img") if num else None
    if cover:
        it["cover"] = file_token(urllib.parse.urljoin(base, cover.get("src", "")))
    seen = {}
    for a in soup.select("a[href]"):
        m = re.search(r"mag%dsec(\d+)\.php" % n, a["href"])
        if not m:
            continue
        sec = int(m[1])
        seen.setdefault(sec, None)
        img = a.find("img")
        if img and not seen[sec]:
            seen[sec] = file_token(urllib.parse.urljoin(base, img.get("src", "")))
    for k in status["pages"]:        # any article the issue page does not link
        m = re.fullmatch(r"mag%dsec(\d+)" % n, k)
        if m:
            seen.setdefault(int(m[1]), None)
    for sec, thumb in seen.items():
        key = f"mag{n}sec{sec}"
        if key in status["pages"]:
            it["articles"].append(article(sec, key) | {"thumb": thumb})
    return it


def special(n):
    raw, soup, base = load(f"special_{n}")
    head = soup.select_one("div.headline")
    cell = head.parent
    s = {"id": n, "title": text(head), "items": []}
    for table in cell.find_all("table"):
        note = table.select_one("td.textbold")
        first = True
        for a in table.select("a.urlheadline"):
            m = re.search(r"article_(\d+)\.php", a.get("href", ""))
            s["items"].append({"review": int(m[1]) if m else None, "heading": text(a),
                               "note": text(note) if first else ""})
            first = False
    for el in cell.find_all("table"):
        el.decompose()
    head.decompose()
    s["intro"] = tidy(clean(cell, base))
    s["intro"] = re.sub(r"(?:<div>(?:\s|<br>)*</div>|<br>|\s)+$", "", s["intro"])
    s["comments"] = comments(raw, n)
    return s


def picture(img, base):
    try:
        return file_token(urllib.parse.urljoin(base, img.get("src", ""))) if img else None
    except ValueError:
        return None


def guides():
    """The "10 you need" genre guides, in the order of the old index page."""
    _, index, ibase = load("all10uneed")
    listed = {}
    for a in index.select("a[href]"):
        m = re.fullmatch(r"10uneed_(\d+)\.php", a["href"])
        if m:
            g = listed.setdefault(int(m[1]), {"title": "", "logo": None})
            g["title"] = g["title"] or text(a)
            g["logo"] = g["logo"] or picture(a.find("img"), ibase)
    nums = sorted(int(k[8:]) for k in status["pages"] if re.fullmatch(r"10uneed_\d+", k))
    out = []
    for n in nums:
        raw, soup, base = load(f"10uneed_{n}")
        heads = soup.select("div.headline")
        albums = heads[0]
        by = intro = None
        box = soup.new_tag("div")
        for el in [c for c in albums.parent.children if c is not albums]:
            if el is albums:
                break
        before = list(albums.previous_siblings)[::-1]
        for el in before:
            wl = el.select_one("a[href*='writer.php']") if el.name else None
            if wl and by is None and text(el).startswith("By"):
                by = wl
                continue
            box.append(el.extract())
        name = re.sub(r"^By\s*:\s*", "", text(by)) if by else ""
        meta = listed.get(n, {})
        title = meta.get("title") or text(soup.title).split(":", 1)[-1].strip()
        g = {"id": n, "title": title, "logo": meta.get("logo"), "intro": tidy(clean(box, base)), "items": [],
             "author": {"id": ex.qs(by.get("href"), "writerid"), "name": name} if name else None,
             "more_title": "", "more": ""}
        listing = albums.find_next_sibling("div")
        for table in listing.find_all("table"):
            a = table.select_one("a.urlheadline")
            if not a:
                continue
            to = link(a.get("href"), base)
            note = table.select_one("td.textbold")
            m = re.fullmatch(r"review:(\d+)", to or "")
            for own in note.select("a[href*='article_']") if note and not m else []:
                m = m or re.fullmatch(r"review:(\d+)", link(own.get("href"), base) or "")
            g["items"].append({"review": int(m[1]) if m else None,
                               "url": to if to and to.startswith("http") else None,
                               "heading": text(a), "note": text(note),
                               "img": picture(table.find("img"), base)})
        if len(heads) > 1:
            tail = heads[-1].find_next_sibling("div")
            if tail and text(tail) and "הכותב לא סיפק" not in text(tail):
                g["more_title"], g["more"] = text(heads[-1]), tidy(clean(tail, base))
        g["comments"] = comments(raw, n)
        out.append(g)
    return out


def main():
    issues = [issue(int(k[4:])) for k in status["pages"] if re.fullmatch(r"mag_\d+", k)]
    issues = sorted((i for i in issues if i), key=lambda i: -i["n"])
    specials = [special(n) for n in SPECIALS]
    ten = guides()
    shutil.rmtree(FILES, ignore_errors=True)
    os.makedirs(FILES)
    for key in sorted(used):
        path, name = stored[key]
        shutil.copy(path, f"{FILES}/{name}")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"issues": issues, "specials": specials, "guides": ten}, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(ten)} guides, {sum(len(g['items']) for g in ten)} guide albums")
    print(f"{len(issues)} issues, {sum(len(i['articles']) for i in issues)} articles, {len(specials)} specials, "
          f"{sum(len(s['items']) for s in specials)} special items, {len(used)} files")


if __name__ == "__main__":
    main()
