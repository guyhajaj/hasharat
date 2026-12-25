#!/usr/bin/env python3
"""Single articles (old articleK pages) and concert reviews (old live_N pages) that were never recovered
with the reviews. Reads the downloaded pages and pictures, writes data/articles.json, data/live.json and
data/art-files/.

    python3 scripts/extract_articles.py art-download   # pages/, images/, images.json
"""
import json, os, re, shutil, sys
from bs4 import BeautifulSoup

sys.path[:0] = ["scripts", "tools"]
SRC = sys.argv[1] if len(sys.argv) > 1 else "art-download"
BASE = "http://hasharat.co.il/html/x.php"
# ראיונות; everything else is under מאמרים. 3 is only the notice that opened the section, left out.
INTERVIEWS = {8, 21, 23, 27, 29, 30, 31, 51, 53, 55, 56, 58, 68, 94, 95, 96, 111, 115, 127, 174}
SKIP = {3}
# the "so what do you say? register to comment" line under every piece
TALKBACK = re.compile(r"<div>(?:(?!<div>).)*?נרשם בשביל להוסיף תגובה.*?</div>\s*$", re.S)

# extract_mag cleans the pages; hand it the list of files in the form it expects
pages = sorted(f[:-5] for f in os.listdir(f"{SRC}/pages") if f.endswith(".html"))
with open(f"{SRC}/images.json", encoding="utf-8") as f:
    images = json.load(f)
with open(f"{SRC}/status.json", "w", encoding="utf-8") as f:
    json.dump({"pages": {k: {"original": BASE} for k in pages},
               "images": {k: {"file": f"x/images/{v}"} for k, v in images.items()}, "files": {}}, f)
sys.argv = [sys.argv[0], SRC]
import extract as ex
import extract_mag as mg


def single(key):
    n = int(key[1:])
    raw, soup, base = mg.load(key)
    head = soup.select_one("div.headline")
    row = head.find_parent("tr")
    by = row.select_one("div.grey_bold")
    writer = by.select_one("a[href*='writer.php']")
    main = row.select_one("img[src*='article_mainimage']")
    cell = soup.find("td", style=re.compile(r"padding:15px; padding-left:0px"))
    for x in cell.find_all("div", style=re.compile("dir:rtl")):   # the share buttons
        x.decompose()
    name = mg.text(writer) if writer else re.sub(r"^מאת\s*:?\s*|\s*בתאריך.*$", "", mg.text(by))
    return {"id": n, "kind": "interview" if n in INTERVIEWS else "article", "title": mg.text(head),
            "subtitle": mg.text(row.select_one("div.subtitle")),
            "author": {"id": ex.qs(writer.get("href"), "writerid") if writer else None, "name": name} if name else None,
            "date": ex.date_iso(mg.text(by.select_one("span.grey_normal"))),
            "thumb": mg.picture(main, base), "body": mg.tidy(TALKBACK.sub("", mg.clean(cell, base))),
            "comments": mg.comments(raw, n)}


def picture_tag(img):
    token = mg.picture(img, BASE)
    return f'<img src="../art-files/{token[5:]}" alt="" loading="lazy">' if token else ""


def live(key):
    n = int(key[1:])
    with open(f"{SRC}/pages/{key}.html", "rb") as f:
        raw = f.read()
    ex.PICTURE = picture_tag
    r = ex.parse(n, raw)
    ex.PICTURE = None
    teaser = BeautifulSoup(raw.decode("cp1255", "replace"), "lxml").select_one("div.headline ~ div.bold_small")
    r["teaser"] = ex.redact(ex.txt(teaser)) or None
    r["cover"] = None
    return r


def main():
    arts = [single(k) for k in pages if k[0] == "a" and int(k[1:]) not in SKIP]
    arts.sort(key=lambda a: (a["date"] or "", a["id"]), reverse=True)
    shows = [live(k) for k in sorted((k for k in pages if k[0] == "l"), key=lambda k: int(k[1:]))]
    files = {a["thumb"][5:] for a in arts if a["thumb"]}
    for a in arts:
        files |= set(re.findall(r'src="file:([^"]+)"', a["body"]))
    for r in shows:
        files |= set(re.findall(r"\.\./art-files/([\w.]+)", " ".join(r["body"])))
    shutil.rmtree("data/art-files", ignore_errors=True)
    os.makedirs("data/art-files")
    for name in sorted(files):
        shutil.copy(f"{SRC}/images/{name}", f"data/art-files/{name}")
    for path, data in (("data/articles.json", arts), ("data/live.json", shows)):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{sum(a['kind'] == 'interview' for a in arts)} interviews, {sum(a['kind'] == 'article' for a in arts)} articles, "
          f"{len(shows)} concert reviews, {len(files)} pictures, {sum(len(a['comments']) for a in arts)} article comments, "
          f"{sum(len(r['comments']) for r in shows)} concert comments")


if __name__ == "__main__":
    main()
