#!/usr/bin/env python3
"""Turn the saved review pages (archive/pages/reviews) into data/reviews.json (UTF-8)."""
import html as htmllib, json, os, re, sys, urllib.parse
from bs4 import BeautifulSoup, NavigableString, Tag
import warnings
from bs4 import MarkupResemblesLocatorWarning

warnings.filterwarnings("ignore", category=MarkupResemblesLocatorWarning)

SRC, OUT = "archive/pages/reviews", "data/reviews.json"
KEEP = {"b", "strong", "i", "em", "u", "a", "br", "blockquote"}
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
REMOVED = "[כתובת דוא״ל הוסרה]"


def redact(v):
    """Public text never carries email addresses, so the archive can be published."""
    if isinstance(v, str):
        return EMAIL.sub(REMOVED, v)
    if isinstance(v, list):
        return [redact(x) for x in v]
    return v


def plain(v):
    return redact(re.sub(r"\s+", " ", htmllib.unescape(str(v))).strip())


def comment_html(v):
    frag = BeautifulSoup(str(v), "lxml").body
    return redact(re.sub(r"(?:<br>\s*){3,}", "<br><br>", clean_inline(frag))) if frag else ""


PICTURE = None   # set by extract_articles.py to keep pictures; reviews are text only


def clean_inline(node, base=""):
    """Return sanitised inline HTML for a node: only a few tags, no scripts, links kept."""
    out = []
    for c in node.children:
        if isinstance(c, NavigableString):
            if type(c).__name__ in ("Comment", "Doctype"):
                continue
            out.append(str(c).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
        elif isinstance(c, Tag):
            n = c.name.lower()
            if n in ("script", "style", "table", "form", "object", "embed", "iframe", "input", "textarea", "select"):
                continue
            inner = clean_inline(c)
            if n == "br":
                out.append("<br>")
            elif n == "a" and c.get("href", "").lower().startswith(("http://", "https://")):
                href = c["href"].strip().replace('"', "%22")
                out.append(f'<a href="{href}" rel="nofollow noopener">{inner}</a>')
            elif n in KEEP - {"a", "br"}:
                out.append(f"<{n}>{inner}</{n}>")
            elif n == "img":
                if PICTURE:
                    out.append(PICTURE(c))
            else:
                out.append(inner + ("<br>" if n in ("p", "div", "li", "tr") else ""))
    return "".join(out)


def paragraphs(html):
    html = re.sub(r"(?:\s*<br>\s*){2,}", "\x00", html.strip())
    html = re.sub(r"^(?:\s*<br>)+|(?:<br>\s*)+$", "", html)
    return [p.strip() for p in html.split("\x00") if re.sub(r"<[^>]+>|\s|&nbsp;", "", p)]


def txt(el):
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True).replace("\xa0", " ")).strip() if el else ""


def qs(href, key):
    m = re.search(rf"[?&]{key}=(\d+)", href or "")
    return int(m[1]) if m else None


def js_calls(text, name="addMsg"):
    """Yield argument lists of every name(...) call, reading JS string literals properly."""
    for m in re.finditer(rf"\b{name}\s*\(", text):
        i, args, cur = m.end(), [], None
        while i < len(text):
            ch = text[i]
            if ch in "\"'":
                q, i, s = ch, i + 1, []
                while i < len(text) and text[i] != q:
                    if text[i] == "\\" and i + 1 < len(text):
                        i += 1
                        s.append({"n": "\n", "t": "\t"}.get(text[i], text[i]))
                    else:
                        s.append(text[i])
                    i += 1
                cur = "".join(s)
            elif ch in ",)":
                if cur is not None:
                    args.append(cur)
                    cur = None
                elif ch == "," and text[i - 1] not in ",( ":
                    pass
                if ch == ")":
                    break
            elif not ch.isspace():
                j = i
                while j < len(text) and text[j] not in ",)":
                    j += 1
                tok = text[i:j].strip()
                cur = int(tok) if re.fullmatch(r"-?\d+", tok) else tok
                i = j - 1
            i += 1
        yield args


def date_iso(s, with_time=False):
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{2,4})(?:\s+(\d{1,2}):(\d{2}))?", s or "")
    if not m:
        return None
    d, mo, y = int(m[1]), int(m[2]), int(m[3])
    y += 2000 if y < 100 and y <= 30 else 1900 if y < 100 else 0
    if not (1 <= mo <= 12 and 1 <= d <= 31):
        return None
    return f"{y:04d}-{mo:02d}-{d:02d}" + (f"T{m[4].zfill(2)}:{m[5]}" if with_time and m[4] else "")


def parse(rid, raw):
    text = raw.decode("cp1255", "replace")
    s = BeautifulSoup(text, "lxml")
    r = {"id": rid}
    head = s.select_one("div.headline")
    if not head:
        return None
    r["artists"] = [{"id": qs(a.get("href"), "id"), "name": txt(a)} for a in head.select("a[href*='artist.php']")]
    title = txt(head)
    for a in r["artists"]:
        title = title.replace(a["name"], "", 1)
    r["album"] = re.sub(r"^\s*(?:::|:)?\s*|\s+$", "", title)
    r["artist_text"] = txt(head).split("::")[0].strip() if not r["artists"] else None
    g = next((txt(x) for x in s.select("span.redtitle") if txt(x).startswith("מתוך")), "")
    r["genre"] = re.sub(r"^מתוך\s*:?\s*", "", g) or None
    row = head.find_parent("tr")
    img = row.find("img") if row else None
    r["cover"] = img.get("src") if img else None
    lab = row.select_one("div.grey_normal") if row else None
    la = lab.select_one("a[href*='label.php']") if lab else None
    r["label"] = {"id": qs(la.get("href"), "labelid"), "name": txt(la)} if la else None
    y = re.search(r"\b(19\d\d|20\d\d)\b", lab.get_text(" ") if lab else "")
    r["year"] = int(y[1]) if y else None
    at = row.select_one("span.albumType") if row else None
    r["type"] = txt(at).strip("[] ") if at else None
    sub = row.select_one("div.subtitle") if row else None
    r["teaser"] = clean_inline(sub) if sub else None
    by = next((d for d in row.select("div.grey_bold") if "מאת" in d.get_text()), None) if row else None
    wa = by.select_one("a[href*='writer.php']") if by else None
    r["writer"] = {"id": qs(wa.get("href"), "writerid"), "name": txt(wa)} if wa else None
    ds = by.select_one("span.grey_normal") if by else None
    r["date"] = date_iso(txt(ds)) if ds else None
    m = re.search(r"דירוג המבקר:\s*([\d.]+)", s.get_text(" "))
    r["rating"] = float(m[1]) if m and m[1].replace(".", "").isdigit() and m[1].count(".") < 2 else None
    m = re.search(r"דירוג הגולשים:\s*([\d.]+)\s*\((\d+)", s.get_text(" "))
    r["readers"] = {"rating": float(m[1]), "votes": int(m[2])} if m and m[1].count(".") < 2 else None
    t = s.select_one("span.article_title")
    r["title"] = txt(t) or None
    body = t.parent.find_next_sibling("div") if t else None
    r["body"] = paragraphs(clean_inline(body)) if body else []
    r["links"] = [{"url": a["href"].strip(), "text": txt(a)} for a in s.select("a.red_small[href^='http']")]
    r["comments"] = []
    for a in js_calls(text):
        if len(a) >= 7 and isinstance(a[0], int):
            # addMsg(id, parent, title, nick, <hidden>, text, date, ...): the 5th value is never published
            r["comments"].append({"id": a[0], "parent": a[1] if a[1] != rid else None, "title": plain(a[2]),
                                  "nick": plain(a[3]), "text": comment_html(a[5]), "date": date_iso(str(a[6]), True)})
    for k in ("teaser", "title", "body"):
        r[k] = redact(r[k])
    return r


def main():
    os.makedirs("data", exist_ok=True)
    reviews, skipped = [], []
    for f in sorted(os.listdir(SRC), key=lambda x: int(x.split(".")[0])):
        rid = int(f.split(".")[0])
        r = parse(rid, open(f"{SRC}/{f}", "rb").read())
        (reviews if r else skipped).append(r or rid)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(reviews, f, ensure_ascii=False, separators=(",", ":"))
    print(len(reviews), "reviews;", len(skipped), "skipped", skipped[:10])


if __name__ == "__main__":
    main()
