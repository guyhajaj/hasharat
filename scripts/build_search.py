"""Full-text search index: reviews, magazine articles, specials and interviews and articles, the עשרה שצריך guides (not reader comments).

Writes <out>/search/:
  manifest.json   {"first": [first word of every piece], "docs": [magazine / specials / guides records]}
  p000.json ...   {word: [document number gap, count, gap, count, ...]}
The words are sorted and cut into pieces, so the browser (site-src/static/app.js) downloads only the
piece or two that hold the words being searched. Document numbers: a review is its own id, the other
kinds are OFFSET[kind] + id. norm() here and norm() in app.js must stay identical.
"""
import collections, html, json, math, os, re, unicodedata
import build_clean, build_mag

OFFSET = {"m": 100000, "s": 200000, "g": 300000, "a": 400000}   # magazine article, special, guide, single article
PIECE_BYTES = 90_000
FINALS = str.maketrans("ךםןףץ", "כמנפצ")
QUOTES = re.compile("[\"'\u05F3\u05F4\u2018\u2019\u201C\u201D`]")
# a word is a run of Hebrew letters, or a run of Latin letters / digits ("לRadiohead" gives two words)
WORD = re.compile(r"[\u05D0-\u05EA]+|[a-z0-9]+")
PREFIX = re.compile("^[והבלמשכ]{1,3}")
SHORT = {"גז"}   # two-letter words worth finding behind a prefix (הג'ז)
TAG = re.compile(r"<[^>]+>")


def norm(s):
    s = unicodedata.normalize("NFD", s.lower())
    s = re.sub("[\u0300-\u036f\u0591-\u05C7]", "", s)
    return QUOTES.sub("", s).translate(FINALS)


def words(*texts):
    out = []
    for t in texts:
        if t:
            out += WORD.findall(norm(html.unescape(TAG.sub(" ", t))))
    return out


def collect(root_dir, site):
    """(document number -> words, list of records for the documents that are not in search.json)"""
    docs, records = {}, []
    for r in site.reviews.values():
        docs[r["id"]] = words(r["teaser"], r["editorial"] or (r["title"] if r["live"] else ""), *r["body"])
    path = os.path.join(root_dir, "data", "magazine.json")
    if not os.path.exists(path):
        return docs, records
    with open(path, encoding="utf-8") as f:
        mag = build_clean.load(f)

    def add(kind, item, title, sub, author, where, image, texts):
        n = OFFSET[kind] + item["id"]
        docs[n] = words(title, sub, *texts)
        records.append([n, title, sub or "", (author or {}).get("name") or "", where, (image or "")[5:]])

    for i in mag["issues"]:
        for a in i["articles"]:
            sub = a["subtitle"] if a["subtitle"] != a["title"] else ""
            add("m", a, a["title"], sub, a["author"], f"מגזין {i['n']}, {i['when']}", a["thumb"], [a["standfirst"], a["body"]])
    for s in mag["specials"]:
        add("s", s, s["title"], "", None, "", "", [s["intro"]] + [t for it in s["items"] for t in (it["heading"], it["note"])])
    for g in mag.get("guides", []):
        add("g", g, g["title"], "", g["author"], "", g["logo"],
            [g["intro"], g["more_title"], g["more"]] + [t for it in g["items"] for t in (it["heading"], it["note"])])
    for a in build_mag.load_singles(root_dir):
        add("a", a, a["title"], a["subtitle"] if a["subtitle"] != a["title"] else "", a["author"],
            "ראיון" if a["kind"] == "interview" else "מאמר", a["thumb"], [a["body"]])
    return docs, records


def build(root_dir, out, site):
    docs, records = collect(root_dir, site)
    vocab = {w for ws in docs.values() for w in ws}
    index = collections.defaultdict(dict)
    for n in sorted(docs):
        ws = docs[n]
        count = collections.Counter(ws)
        for w, c in list(count.items()):
            # "ובאלבום" is also filed under "באלבום" and "אלבום", when those are words of their own
            m = PREFIX.match(w) if "א" <= w[0] <= "ת" else None
            for k in range(1, len(m[0]) + 1) if m else ():
                if (len(w) - k >= 3 or w[k:] in SHORT) and w[k:] in vocab:
                    count[w[k:]] += c
        # long texts repeat words more: soften the count by length, keep it a small whole number
        soft = 1 + math.log(1 + len(ws) / 400)
        for w, c in count.items():
            if len(w) > 1:
                index[w][n] = max(1, round(10 * (1 + math.log(c)) / soft))

    folder = os.path.join(out, "search")
    os.makedirs(folder, exist_ok=True)
    first, piece, size = [], [], 0

    def flush():
        nonlocal piece, size
        if piece:
            first.append(piece[0][0])
            with open(os.path.join(folder, f"p{len(first) - 1:03d}.json"), "w", encoding="utf-8") as f:
                f.write("{" + ",".join(f'"{w}":{p}' for w, p in piece) + "}")
        piece, size = [], 0

    for w in sorted(index):
        last, nums = 0, []
        for n, c in index[w].items():
            nums += [n - last, c]
            last = n
        p = json.dumps(nums, separators=(",", ":"))
        piece.append((w, p))
        size += len(w.encode()) + len(p) + 4
        if size >= PIECE_BYTES:
            flush()
    flush()
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump({"first": first, "docs": records}, f, ensure_ascii=False, separators=(",", ":"))
    print(f"search: {len(docs)} texts, {len(index)} words, {len(first)} pieces")
