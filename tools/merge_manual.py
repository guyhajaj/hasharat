#!/usr/bin/env python3
"""Merge the work file written by tools/manual-covers.html (covers-manual-work.json) into the repository:
  - covers      -> archive/covers-hires.json   (how: "manual")
  - edits       -> data/overrides.json "fix"   (artist/album text, used exactly as typed by scripts/build.py)
Only published reviews are taken. Run: python3 tools/merge_manual.py PATH/covers-manual-work.json"""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))


def merge(work, index, overrides, published):
    """Returns (index, overrides, report). Pure function so it can be tested."""
    rep = {"covers_new": 0, "covers_updated": 0, "covers_skipped": [], "fix_new": 0, "fix_updated": 0, "fix_skipped": []}
    for rid, c in sorted(work.get("covers", {}).items(), key=lambda kv: int(kv[0])):
        if int(rid) not in published:
            rep["covers_skipped"].append(rid); continue
        old = index.get(rid)
        entry = {"mbid": None, "how": "manual", "source": "manual", "size": max(c.get("w", 0), c.get("h", 0)), "sha1": c.get("sha1", "")}
        index[rid] = entry
        rep["covers_updated" if old else "covers_new"] += 1
    fix = overrides.setdefault("fix", {})
    for rid, e in work.get("edits", {}).items():
        if int(rid) not in published:
            rep["fix_skipped"].append(rid); continue
        clean = {k: e[k].strip() for k in ("artist", "album") if k in e and isinstance(e[k], str)}
        if not clean:
            continue
        rep["fix_updated" if rid in fix else "fix_new"] += 1
        fix[rid] = clean
    if not fix:
        overrides.pop("fix", None)
    return index, overrides, rep


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    import build
    with open(sys.argv[1], encoding="utf-8") as f:
        work = json.load(f)
    ipath, opath = (os.path.join(ROOT, "archive", "covers-hires.json"), os.path.join(ROOT, "data", "overrides.json"))
    with open(ipath, encoding="utf-8") as f:
        index = json.load(f)
    overrides = build.load_overrides(opath)
    with open(os.path.join(ROOT, "data", "reviews.json"), encoding="utf-8") as f:
        published = {r["id"] for r in json.load(f) if r["body"] and r["artists"]}
    index, overrides, rep = merge(work, index, overrides, published)
    with open(ipath, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=1, sort_keys=True)
    with open(opath, "w", encoding="utf-8") as f:
        json.dump(overrides, f, ensure_ascii=False, indent=2)
    print(f"covers: {rep['covers_new']} new, {rep['covers_updated']} replaced, {len(rep['covers_skipped'])} skipped (not published)")
    print(f"corrections: {rep['fix_new']} new, {rep['fix_updated']} changed, {len(rep['fix_skipped'])} skipped; total covers {len(index)}")


if __name__ == "__main__":
    main()
