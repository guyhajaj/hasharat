# Cover upgrade plan (agreed with the owner)

Why: the old site only stored covers up to 200 px (many 70 px). Archive.org has nothing bigger. Replace them with proper covers from
MusicBrainz + the Cover Art Archive (CAA), at 1200 px.

## Rules
- Source: MusicBrainz release-group search, then `https://coverartarchive.org/release-group/<mbid>/front-1200` (fall back to `front-500`, then original; `front` redirects to archive.org, so follow redirects).
- MusicBrainz asks for max 1 request per second and a descriptive User-Agent (e.g. `hasharat-archive/1.0 (owner contact)`; ask the owner for the contact).
- Input: `data/reviews.json` (artist = `artists[0].name`, album = `album`; Hebrew names are common, many will have no match).
- Auto-accept ONLY when: normalized artist AND normalized album title both match exactly (case, punctuation, "the", accents ignored), and exactly one clear release group of type Album/EP matches.
- Do NOT use the already-downloaded old covers to verify matches (the owner does not want that).
- Everything else (several candidates, near matches) goes to a REVIEW PAGE, a single self-contained HTML file the owner opens in a browser: one row per album with the artist, album, review link, and each candidate as a thumbnail (CAA 250 px) with title, year, type, country and label, radio buttons, and always a "None of these" choice. The owner clicks through at their own pace and saves choices to a JSON file (download button). A second script step reads that file and fetches the chosen covers.
- "None of these" and "no candidates found" albums are collected in a running list `tools/covers-manual.csv` (review id, artist, album, link to the review page, a MusicBrainz search link) so the owner can find them by hand later. Keep it across runs (append, no duplicates).
- Save upgraded covers in their own folder (e.g. `archive/images-hires/`, named by the same `<sha1(key)[:16]>.jpg` as the old file) and keep the old 200 px files as fallback. Update `scripts/build.py` (`find_covers`) so the hi-res file is preferred when it exists, and resize responsively in the build (grid size and a large size on the review page).
- Include a TRIAL MODE: `--trial 30` processes 30 albums only, so the owner can see the match rate before the full run (~1 to 1.5 hours at 1 request per second).
- Resumable: remember processed reviews in a file so a re-run skips them. Use `curl` for HTTP (python urllib hit a certificate error on the owner's Mac); no third-party packages if possible.
- Possible second source for gaps if many are unmatched: Apple's iTunes Search API (no key, large artwork URLs). Add only if the owner asks.
- The script runs on the owner's Mac (macOS, Terminal), not in GitHub Actions and not in Claude's sandbox (the sandbox has no access to musicbrainz.org). Test matching logic offline with mocked responses.

## Hand-off
When done: owner runs the trial, then the full run, uses the review page, then `git add`, commit and push the hi-res folder, manifest and manual list. Then rebuild the site and check that covers appear.
