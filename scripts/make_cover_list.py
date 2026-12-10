#!/usr/bin/env python3
"""List one cover per review with its archive.org direct link (largest size captured). Offline: uses survey/captures.csv.gz."""
import collections, csv, hashlib, json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
import download as dl

def main():
    rows = dl.load_captures()
    avail = collections.defaultdict(list)
    for r in rows:
        host = (dl.urllib.parse.urlsplit(r["original"]).hostname or "").removeprefix("www.")
        if host == "hasharat.co.il" and r["mimetype"].startswith("image/"):
            avail[dl.image_key(r["original"])].append(r)
    reviews = json.load(open("data/reviews.json", encoding="utf-8"))
    out, seen, missing = [], {}, []
    for rv in reviews:
        cover = rv.get("cover") or ""
        if not re.search(r"\.\w+$", cover) or cover.endswith("/images/"):
            missing.append((rv["id"], "no cover on page")); continue
        key = dl.image_key(dl.urllib.parse.urljoin("http://hasharat.co.il/html/x.php", cover))
        variants = dl.size_variants(key)
        found = [v for v in variants if v in avail]
        if not found:
            missing.append((rv["id"], key)); continue
        top = variants[0]  # one file per picture, named after the largest size
        ext = os.path.splitext(top)[1] if re.search(r"\.(jpe?g|gif|png|bmp)$", top) else ".img"
        fname = hashlib.sha1(top.encode()).hexdigest()[:16] + ext
        urls = [dl.raw_url(c) for v in found for c in dl.candidates(avail[v])]
        a = (rv.get("artists") or [{}])[0].get("name", "")
        out.append({"review_id": rv["id"], "artist": a, "album": rv.get("album") or "", "image_key": top,
                    "file": fname, "url": urls[0], "fallback_urls": "|".join(urls[1:]), "size_found": found[0]})
        seen.setdefault(top, urls)
    os.makedirs("tools", exist_ok=True)
    with open("tools/covers.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    json.dump([{"key": k, "file": hashlib.sha1(k.encode()).hexdigest()[:16] + (os.path.splitext(k)[1] if re.search(r"\.(jpe?g|gif|png|bmp)$", k) else ".img"), "urls": u} for k, u in seen.items()],
              open("tools/covers.json", "w"), indent=0)
    json.dump(missing, open("tools/covers-missing.json", "w"), indent=0)
    print(len(out), "reviews with a cover;", len(seen), "unique pictures;", len(missing), "without an archived cover")

main()
