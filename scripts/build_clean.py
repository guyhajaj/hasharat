"""Clean the slashes the old site put before quote marks.

The old site escaped every quote mark (' became \\'), sometimes again on each save, so a text could end up with
15 slashes before one mark. The data files keep the text as it was extracted; every script that builds pages
reads them through load(), which removes the slashes. Slashes that people typed (4\\4, pop\\mainstream) stay.
"""
import json, os, re

QUOTE = ("[\"'`\u00B4\u05F3\u05F4\u2018-\u201F\u2032\u2033\u00AB\u00BB]"
         "|&(?:quot|apos|[lr][sd]quo|[sb]dquo|#0*3[49]|#x0*2[27]|#821[6-9]|#822[0-2]|#152[34]);")
BEFORE_QUOTE = re.compile(r"\\+(?=" + QUOTE + ")", re.I)
CUT_NAME = re.compile(r"\\{2,}\s*$")   # a commenter's name that was cut right after the slashes
NO_NAME = "אנונימי"


def clean(x):
    if isinstance(x, str):
        return BEFORE_QUOTE.sub("", x)
    if isinstance(x, list):
        return [clean(v) for v in x]
    if isinstance(x, dict):
        x = {k: clean(v) for k, v in x.items()}
        if isinstance(x.get("nick"), str) and CUT_NAME.search(x["nick"]):
            x["nick"] = CUT_NAME.sub("", x["nick"]) or NO_NAME
    return x


def load(f):
    return clean(json.load(f))


# --- photo captions in the album reviews -------------------------------------------------------------------
# The old reviews had pictures with a caption under them. The pictures were not recovered (small, about 450px),
# so data/captions.json lists every caption by place: paragraph number, position in it, and its text.
# With "headline" the caption is shown as a headline of its own (it makes sense without the picture, in a review
# of more than 800 words); without it the caption is hidden. data/reviews.json keeps the full text: remove an
# entry, or the whole file, and the text shows again as it was.
TEXT = re.compile(r"<[^>]+>|&nbsp;|\s")
ENDS = re.compile(r"^(?:\s|<br>)+|(?:\s|<br>)+$")


def open_tags(s):
    return sum(-1 if t.startswith("/") else 1 for t in re.findall(r"<(/?\w+)", s) if t != "br")


def place_captions(review, captions):
    body = review["body"]
    for c in sorted(captions, key=lambda c: (c["p"], c["at"]), reverse=True):   # from the end, so places stay right
        p = body[c["p"]]
        before, after = p[:c["at"]], p[c["at"] + len(c["html"]):]
        if p[c["at"]:c["at"] + len(c["html"])] != c["html"]:
            raise SystemExit(f"data/captions.json does not match review {review['id']}, paragraph {c['p']}")
        if TEXT.sub("", after) == ".":   # the full stop of the sentence before, or a second one
            before, after = ENDS.sub("", before), ""
            if not re.search(r"[.!?:,;\"']$", TEXT.sub("", before)):
                before += "."
        head = [f"<b>{c['headline']}</b>"] if c.get("headline") else []
        if open_tags(before):   # inside italics etc.: stay in one paragraph
            parts = ["<br>".join([ENDS.sub("", before), *head, ENDS.sub("", after)])]
        else:
            parts = [ENDS.sub("", before), *head, ENDS.sub("", after)]
        body[c["p"]:c["p"] + 1] = [x for x in parts if TEXT.sub("", x)]


def load_reviews(f):
    reviews = json.load(f)
    path = os.path.join(os.path.dirname(f.name), "captions.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as c:
            captions = json.load(c)
        for r in reviews:
            place_captions(r, captions.get(str(r["id"]), []))
    return clean(reviews)
