#!/usr/bin/env python3
"""Make tools/manual-covers.html: a self-contained page listing every published review that has no
upgraded cover yet (not in archive/covers-hires.json), with the data embedded. Open it in Chrome.
Segment 1 of the manual-cover tool; see STATUS.md."""
import argparse, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import build  # noqa: E402


def collect(reviews, covered_ids, overrides=None):
    overrides = overrides or {}
    skip = set(overrides.get("exclude", []))
    live = set(overrides.get("live", []))
    reviews = [r for r in reviews if r["id"] not in skip]
    site = build.Site(reviews, comments=False, live=live)
    rows = []
    for r in sorted(site.reviews.values(), key=lambda x: x["id"]):
        if str(r["id"]) in covered_ids or r["id"] in live:
            continue
        year = r.get("year") if r.get("year") and r["year"] >= 1920 else 0
        rows.append({"id": r["id"], "artist": r["artist"]["name"], "album": r["album"] or "",
                     "year": year or "", "genre": r["glabel"]})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default="https://hasharat.haoneg.com")
    ap.add_argument("--out", default=os.path.join(ROOT, "tools", "manual-covers.html"))
    args = ap.parse_args()
    with open(os.path.join(ROOT, "data", "reviews.json"), encoding="utf-8") as f:
        reviews = [r for r in json.load(f) if r["body"] and r["artists"]]
    with open(os.path.join(ROOT, "archive", "covers-hires.json"), encoding="utf-8") as f:
        covered = set(json.load(f))
    rows = collect(reviews, covered, build.load_overrides(os.path.join(ROOT, "data", "overrides.json")))
    with open(os.path.join(ROOT, "tools", "manual-page-template.html"), encoding="utf-8") as f:
        tpl = f.read()
    data = json.dumps({"site": args.site.rstrip("/"), "rows": rows}, ensure_ascii=False).replace("</", "<\\/")
    assert "/*DATA*/null" in tpl
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(tpl.replace("/*DATA*/null", data))
    print(f"{len(rows)} reviews without a cover -> {args.out}")


if __name__ == "__main__":
    main()
