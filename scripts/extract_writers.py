#!/usr/bin/env python3
"""Turn the saved writer pages (archive/pages/writers) into data/writers.json (UTF-8)."""
import glob, html as htmllib, json, os, re
from extract import redact, comment_html

SRC, OUT = "archive/pages/writers", "data/writers.json"
HEAD = re.compile(r'class="red_big">(.*?)</td></tr><tr><td colspan="2"><hr></td></tr>(.*?)<tr><td colspan="2"><hr></td></tr>', re.S)
BIO = re.compile(r'<td class="boldblue">(.*?)</td>', re.S)
HOME = re.compile(r'עמוד אישי:\s*<a href="([^"]+)"')
PHOTO = re.compile(r'<img src="\.\./images/(user_[^"]+)"')


def plain(s):
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def main():
    out = {}
    for path in sorted(glob.glob(f"{SRC}/*.html")):
        wid = int(os.path.basename(path)[:-5])
        text = open(path, "rb").read().decode("cp1255", "replace")
        m = HEAD.search(text)
        if not m:
            continue
        mid = m[2]
        bio = BIO.search(mid)
        bio_html = comment_html(bio[1]).strip() if bio else ""
        bio_html = re.sub(r"^(?:<br>\s*)+|(?:<br>\s*)+$", "", bio_html)
        home = HOME.search(mid)
        photo = PHOTO.search(mid)
        rec = {"id": wid, "name": plain(m[1]), "bio": redact(bio_html) or None,
               "home": home[1] if home and home[1].startswith("http") else None,
               "photo": photo[1] if photo else None}
        out[wid] = rec
    os.makedirs("data", exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(list(out.values()), f, ensure_ascii=False, indent=0)
    print(len(out), "writers;", sum(bool(r["bio"]) for r in out.values()), "with a profile text;",
          sum(bool(r["home"]) for r in out.values()), "with a link;", sum(bool(r["photo"]) for r in out.values()), "with a photo")


if __name__ == "__main__":
    main()
