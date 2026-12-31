"""Links to the old site (hasharat.co.il) inside reviews and comments: point them to the same page here.
Runs on the built pages, so the files in data/ keep the addresses as they were written. Page numbers are the old site's own.
A link with no page here keeps its words and loses the link. Old addresses typed as plain text become links if there is
a page for them, and stay as they are if not. Copies in the Wayback Machine (the magazine's audio) are left alone."""
import html
import json
import os
import re
import urllib.parse

OLD = r"(?:https?:/*)+(?:www\.)?hasharat\.co\.il/+"
# Addresses without a number to go by. unsung.php was the index of the yearly specials; the last three are from before 2002.
BY_HAND = {
    "html/unsung.php": "articles.html#specials",
    "html/all10uneed.php": "articles.html#guides",
    "html/letter.php?le=m": "artists.html",
    "frusciante_record.html": "reviews/2064.html",
    "godspeed_fists.html": "reviews/1881.html",
    "10_grunge.html": "guides/15.html",
}


def fix(root_dir, out, site, site_url):
    artists, shows, writers = {}, {}, {}
    for r in site.reviews.values():
        for a in r["artists"][:1]:
            if a["id"]:
                (shows.setdefault(a["id"], f"reviews/{r['id']}.html") if r["live"] else artists.setdefault(a["id"], f"artists/{r['artist']['id']}.html"))
    for w in site.writers.values():
        writers.update({i: f"writers/{w['id']}.html" for i in w["ids"] if i and w["id"]})
    with open(os.path.join(root_dir, "data", "mag-audio.json"), encoding="utf-8") as f:
        audio = json.load(f)

    def target(url):
        """Page here for an old address, a Wayback copy for its audio files, or None."""
        path = re.sub("^" + OLD, "", url).removeprefix("demo/")
        path = re.sub(r"^https?://(?=article_|artist\.php)", "html/", path)
        if path in BY_HAND:
            return BY_HAND[path]
        if path.startswith("mag/"):
            return audio.get("/" + urllib.parse.unquote(path).lower())
        for pattern, page in ((r"html/(?:article|live)_(\d+)\.php", lambda i: f"reviews/{i}.html"),
                              (r"html/mag\d+sec(\d+)\.php", lambda i: f"mag/{i}.html"),
                              (r"html/special_(\d+)\.php", lambda i: f"specials/{i}.html"),
                              (r"html/10uneed_(\d+)\.php", lambda i: f"guides/{i}.html"),
                              (r"html/artist\.php\?id=(\d+)", lambda i: artists.get(i) or shows.get(i)),
                              (r"html/writer\.php\?writerid=(\d+)", writers.get)):
            m = re.match(pattern, path)
            if m:
                page = page(int(m[1]))
                return page if page and os.path.isfile(os.path.join(out, page)) else None
        return None

    n = {"links": 0, "unlinked": 0, "typed": 0}
    gone = []
    old_link = re.compile(r'<a\b[^>]*?href="((?:' + OLD + r'|https?://(?:article_\d+\.php|artist\.php\?id=))[^"]*)"[^>]*>(.*?)</a>', re.S)
    typed = re.compile(OLD + r"[^\s<>\"]*[\w=]")
    for dirpath, _, files in os.walk(out):
        for fn in files:
            if not fn.endswith(".html"):
                continue
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, out).replace(os.sep, "/")
            root = "../" * rel.count("/")
            with open(path, encoding="utf-8") as f:
                page = f.read()

            def link(m):
                to = target(html.unescape(m[1]))
                if not to:
                    n["unlinked"] += 1
                    gone.append(f"{rel}: {m[1]}")
                    return m[2]
                n["links"] += 1
                if to.startswith("http"):
                    return f'<a href="{html.escape(to)}" rel="nofollow noopener">{m[2]}</a>'
                return f'<a href="{root}{to}">{m[2]}</a>'

            def text(m):
                to = target(html.unescape(m[0]))
                if not to or to.startswith("http"):
                    return m[0]
                n["typed"] += 1
                return f'<a href="{root}{to}" dir="ltr">{site_url}{to.replace(".html", "")}</a>'

            new = old_link.sub(link, page)
            parts = re.split(r"(<(?:a|script|title)\b.*?</(?:a|script|title)>|<[^>]+>)", new, flags=re.S)
            new = "".join(p if i % 2 else typed.sub(text, p) for i, p in enumerate(parts))
            if new != page:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(new)
    print(f"old-site links: {n['links']} pointed to pages here, {n['typed']} typed addresses linked, {n['unlinked']} without a page unlinked")
    for g in gone:
        print("  no page:", g)
