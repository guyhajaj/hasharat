"""Clean the slashes the old site put before quote marks.

The old site escaped every quote mark (' became \\'), sometimes again on each save, so a text could end up with
15 slashes before one mark. The data files keep the text as it was extracted; every script that builds pages
reads them through load(), which removes the slashes. Slashes that people typed (4\\4, pop\\mainstream) stay.
"""
import json, re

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
