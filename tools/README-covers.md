# Fetch the album covers (for another agent)

Task: download the cover images in `tools/covers.json` from archive.org and commit them to this repo.
Needs network access to `web.archive.org`. Python 3 standard library only. Do not use GitHub Actions.

1. `git clone https://github.com/guyhajaj/hasharat && cd hasharat`
2. `python3 tools/fetch_covers.py`
   - 2,226 pictures, about 1 request per second, so roughly 40-60 minutes. Safe to stop and re-run; it skips finished files.
   - Writes `archive/images/*` and updates `archive/manifest.json`. It prints progress every 50 pictures.
   - If archive.org answers 429 the script waits and retries. Do not raise the request rate.
3. Commit in batches so a failure loses little (for example every 500 files):
   `git add archive && git commit -m "Add cover images (batch N)" && git pull --rebase && git push`
4. When it finishes, report the "saved" and "failed" counts. Failed items are recorded in the manifest with no file; do not retry them by hand.

Reference list: `tools/covers.csv` has one row per review (review_id, artist, album, file, url, fallback_urls) if a human wants to check.
48 reviews have no archived cover (`tools/covers-missing.json`); nothing to do for those.
