"""The כתבות section: magazine issues and specials, from data/magazine.json (scripts/extract_mag.py)."""
import json, os, re, shutil
import build_clean

LINK = re.compile(r'<a href="([^"]*)">(.*?)</a>', re.S)
IMG = re.compile(r'<img src="file:([^"]+)"')
TOKEN = re.compile(r"(review|artist|writer|magart|issuefile|special|guide|single|file):(.+)")
# pieces of the old articles section that also ran in magazine issue 20: listed under מאמרים, same page
ALSO_IN_MAGAZINE = {1209: "2010-08-09", 1211: "2010-08-21", 1213: "2010-08-21", 1214: "2010-08-22",
                    1215: "2010-09-12", 1218: "2010-08-21"}
GROUPS = [("interview", "ראיונות", "ראיון"), ("article", "מאמרים", "מאמר")]


def build(root_dir, out, site, render):
    path = os.path.join(root_dir, "data", "magazine.json")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        data = build_clean.load(f)
    issues, specials = data["issues"], data["specials"]
    writers = {i: w["id"] for w in site.writers.values() for i in w["ids"] if i and w["id"]}
    artists = {r["artists"][0]["id"]: r["artist"]["id"] for r in site.reviews.values() if not r["live"] and r["artists"][0]["id"]}
    arts = {a["id"] for i in issues for a in i["articles"]}
    files = {i["file"]: i["n"] for i in issues}
    special_ids = {s["id"] for s in specials}
    guides = data.get("guides", [])
    guide_ids = {g["id"] for g in guides}
    singles = load_singles(root_dir)
    single_ids = {a["id"] for a in singles}

    def address(to, root):
        """Real address for a stored link; None if the target is not part of the site."""
        m = TOKEN.fullmatch(to)
        if not m:
            return to
        kind, v = m[1], m[2]
        if kind == "file":
            return f"{root}mag-files/{v}"
        v = int(v)
        if kind == "review" and v in site.reviews:
            return f"{root}reviews/{v}.html"
        if kind == "artist" and v in artists:
            return f"{root}artists/{artists[v]}.html"
        if kind == "writer" and v in writers:
            return f"{root}writers/{writers[v]}.html"
        if kind == "magart" and v in arts:
            return f"{root}mag/{v}.html"
        if kind == "issuefile" and v in files:
            return f"{root}articles.html#issue-{files[v]}"
        if kind == "special" and v in special_ids:
            return f"{root}specials/{v}.html"
        if kind == "single" and v in single_ids:
            return f"{root}articles/{v}.html"
        if kind == "guide" and v in guide_ids:
            return f"{root}guides/{v}.html"
        return None

    def resolve(html, root):
        def one(m):
            to = address(m[1], root)
            if to is None:
                return m[2]
            rel = ' rel="nofollow noopener"' if to.startswith("http") else ""
            return f'<a href="{to}"{rel}>{m[2]}</a>'
        return IMG.sub(lambda m: f'<img src="{root}mag-files/{m[1]}"', LINK.sub(one, html))

    def comment_tree(items):
        tree = site.tree(items)

        def nicks(level):
            for c in level:
                w = site.writers.get(" ".join(c["nick"].lower().split())) if c.get("nick") else None
                c["writer_ent"] = w if w and w["id"] else None
                nicks(c["replies"])
        nicks(tree)
        return tree

    def src(token):
        return token[5:] if token else None

    for d in ("mag", "specials", "guides"):
        os.makedirs(os.path.join(out, d), exist_ok=True)
    shutil.copytree(os.path.join(root_dir, "data", "mag-files"), os.path.join(out, "mag-files"), dirs_exist_ok=True)

    for issue in issues:
        issue["cover_file"] = src(issue["cover"])
        for a in issue["articles"]:
            a["thumb_file"] = src(a["thumb"])
            a["writer_id"] = writers.get(a["author"]["id"]) if a["author"] else None
    for g in guides:
        g["logo_file"] = src(g["logo"])
    groups = []
    os.makedirs(os.path.join(out, "articles"), exist_ok=True)
    if singles:
        shutil.copytree(os.path.join(root_dir, "data", "art-files"), os.path.join(out, "art-files"), dirs_exist_ok=True)
    in_mag = {a["id"]: a for i in issues for a in i["articles"]}
    for kind, group, label in GROUPS:
        own = [a for a in singles if a["kind"] == kind]
        for a in own:
            a.update(group=group, label=label, thumb_file=src(a["thumb"]),
                     writer_id=writers.get(a["author"]["id"]) if a["author"] else None)
        items = [{"href": f"articles/{a['id']}.html", "a": a, "date": a["date"] or "",
                  "pic": f"art-files/{a['thumb_file']}" if a["thumb_file"] else None} for a in own]
        if kind == "article":
            items += [{"href": f"mag/{i}.html", "a": in_mag[i], "date": d,
                       "pic": f"mag-files/{in_mag[i]['thumb_file']}" if in_mag[i]["thumb_file"] else None}
                      for i, d in ALSO_IN_MAGAZINE.items() if i in in_mag]
        items.sort(key=lambda x: x["date"], reverse=True)
        groups.append({"anchor": kind + "s", "title": group, "entries": items})
        for n, a in enumerate(own):
            body = resolve(a["body"].replace('<img src="file:', f'<img src="../art-files/'), "../")
            render("single.html", f"articles/{a['id']}.html", "../", a=a, body=body,
                   prev=own[n - 1] if n else None, next=own[n + 1] if n + 1 < len(own) else None,
                   tree=comment_tree(a["comments"]), ncomments=len(a["comments"]))
    render("articles.html", "articles.html", "", groups=groups, issues=issues, guides=guides, specials=sorted(specials, key=lambda s: (-year_of(s), -s["id"])))
    for issue in issues:
        for n, a in enumerate(issue["articles"]):
            render("mag_article.html", f"mag/{a['id']}.html", "../", issue=issue, a=a, body=resolve(a["body"], "../"),
                   prev=issue["articles"][n - 1] if n else None,
                   next=issue["articles"][n + 1] if n + 1 < len(issue["articles"]) else None,
                   tree=comment_tree(a["comments"]), ncomments=len(a["comments"]))
    for s in specials:
        items = [dict(it, r=site.reviews.get(it["review"])) for it in s["items"]]
        render("special.html", f"specials/{s['id']}.html", "../", s=s, items=items, intro=resolve(s["intro"], "../"),
               tree=comment_tree(s["comments"]), ncomments=len(s["comments"]))

    for g in guides:
        items = [dict(it, r=site.reviews.get(it["review"]), img_file=src(it["img"])) for it in g["items"]]
        render("guide.html", f"guides/{g['id']}.html", "../", g=g, items=items, intro=resolve(g["intro"], "../"), more=resolve(g["more"], "../"),
               writer_id=writers.get(g["author"]["id"]) if g["author"] else None,
               tree=comment_tree(g["comments"]), ncomments=len(g["comments"]))


def load_singles(root_dir):
    """Interviews and articles that were published on their own (scripts/extract_articles.py)."""
    path = os.path.join(root_dir, "data", "articles.json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return build_clean.load(f)


def year_of(s):
    m = re.search(r"(20\d\d)$", s["title"])
    return int(m[1]) if m else 0
