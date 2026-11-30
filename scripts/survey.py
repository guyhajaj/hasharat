#!/usr/bin/env python3
"""Survey the Wayback Machine's copy of hasharat.co.il: list captures, fetch a sample."""
import collections, csv, gzip, hashlib, json, os, re, sys, time
import urllib.error, urllib.parse, urllib.request

DOMAIN = "hasharat.co.il"
CUTOFF = os.environ.get("CUTOFF", "20161231235959")
PER_PATTERN = int(os.environ.get("PER_PATTERN", "3"))
MAX_SAMPLES = int(os.environ.get("MAX_SAMPLES", "150"))
OUT = "survey"
FIELDS = ["urlkey", "timestamp", "original", "mimetype", "statuscode", "digest", "length"]


def get(url, tries=5):
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "hasharat-archive-rebuild"})
            with urllib.request.urlopen(req, timeout=180) as r:
                body = r.read()
            return gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == tries - 1:
                raise
        except OSError:
            if attempt == tries - 1:
                raise
        time.sleep(15 * (attempt + 1))


def list_captures():
    rows, resume = [], None
    while True:
        q = {"url": DOMAIN, "matchType": "domain", "to": CUTOFF, "output": "json",
             "fl": ",".join(FIELDS), "filter": "statuscode:200",
             "limit": "20000", "showResumeKey": "true"}
        if resume:
            q["resumeKey"] = resume
        data = json.loads(get("https://web.archive.org/cdx/search/cdx?" + urllib.parse.urlencode(q)) or b"[]")
        resume = None
        if len(data) >= 2 and data[-2] == []:
            resume = urllib.parse.unquote_plus(data[-1][0])
            data = data[:-2]
        rows += [dict(zip(FIELDS, r)) for r in data[1:]]
        print(f"listed {len(rows)} captures", flush=True)
        if not resume:
            return rows
        time.sleep(2)


def pattern(url):
    """Group similar addresses, e.g. /reviews/123 and /reviews/456."""
    p = urllib.parse.urlsplit(url)
    path = re.sub(r"\d+", "N", p.path.lower())
    keys = sorted({k for k, _ in urllib.parse.parse_qsl(p.query, keep_blank_values=True)})
    return path + ("?" + "&".join(keys) if keys else "")


def main():
    os.makedirs(f"{OUT}/samples", exist_ok=True)
    rows = list_captures()
    if not rows:
        sys.exit("The archive returned no captures; nothing to survey.")

    with open(f"{OUT}/captures.csv.gz", "wb") as raw, gzip.open(raw, "wt", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)

    latest = {}
    for r in rows:
        if r["urlkey"] not in latest or r["timestamp"] > latest[r["urlkey"]]["timestamp"]:
            latest[r["urlkey"]] = r

    groups = collections.defaultdict(list)
    for r in latest.values():
        if r["mimetype"] == "text/html":
            groups[pattern(r["original"])].append(r)
    ranked = sorted(groups.items(), key=lambda kv: -len(kv[1]))

    summary = {
        "captures": len(rows),
        "unique_urls": len(latest),
        "by_type": collections.Counter(r["mimetype"] for r in latest.values()).most_common(),
        "by_year_of_latest_capture": sorted(collections.Counter(r["timestamp"][:4] for r in latest.values()).items()),
        "html_patterns": [{"pattern": k, "urls": len(v), "example": v[0]["original"]} for k, v in ranked],
    }
    with open(f"{OUT}/summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)

    # Home page once per year, then a few pages from each of the largest groups.
    homes = {}
    for r in rows:
        u = urllib.parse.urlsplit(r["original"])
        if u.path in ("", "/") and not u.query and r["mimetype"] == "text/html":
            homes[r["timestamp"][:4]] = r
    picks = list(homes.values())
    for _, items in ranked:
        items.sort(key=lambda r: r["urlkey"])
        step = max(1, len(items) // PER_PATTERN)
        picks += items[::step][:PER_PATTERN]

    index, failures = [], 0
    for r in picks[:MAX_SAMPLES]:
        # "id_" returns the page as captured, without the archive's toolbar or link rewriting.
        url = f"https://web.archive.org/web/{r['timestamp']}id_/{r['original']}"
        name = hashlib.sha1(url.encode()).hexdigest()[:12] + ".html"
        try:
            body = get(url)
            with open(f"{OUT}/samples/{name}", "wb") as f:
                f.write(body)  # raw bytes, so the Hebrew encoding can be checked
            index.append({"file": name, "original": r["original"], "timestamp": r["timestamp"]})
            failures = 0
        except Exception as e:
            index.append({"original": r["original"], "timestamp": r["timestamp"], "error": str(e)})
            failures += 1
            if failures >= 8:
                print("Too many failures in a row; stopping the sample early.")
                break
        time.sleep(3)
    with open(f"{OUT}/samples/index.json", "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
    ok = sum("file" in i for i in index)
    print(f"{summary['unique_urls']} unique addresses; {ok} of {len(index)} sample pages saved")
    if not ok:
        sys.exit("No sample pages could be downloaded.")


if __name__ == "__main__":
    main()
