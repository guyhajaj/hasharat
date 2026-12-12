# Cover upgrade: complete spec (agreed with the owner)

Read this whole file before saying anything. If anything here is unclear, ask the owner (always offer "Let Claude guess" as an option).
Do not write code or files until the owner says "build". Build in segments.

## 1. What and why
Every review should show a proper album cover. The old site's own images are tiny (at most 200 px, many 70 px), so they are NOT used.
Covers come from MusicBrainz + the Cover Art Archive (CAA), at 1200 px, one cover per review.
Reviews without a cover keep the generated placeholder art that the site already has (`placeholder_art()` in `scripts/build.py`). That is the only fallback.

## 2. Explicit non-goals (do not do any of these)
- Do NOT download, read, depend on or compare against any images from the Wayback Machine / archive.org, or the old-site images in `archive/images/`, `tools/covers.csv`, `tools/covers.json`, `tools/covers-missing.json`, `tools/fetch_covers.py`. These belong to an abandoned side-track. Ignore them. Do not modify or delete them.
- Do NOT verify matches by comparing pictures. Matching is by text only (rules below), plus the owner's own eyes on the review page.
- Do NOT use GitHub Actions or anything that costs Actions minutes. Do not edit workflows or `scripts/budget.py`.
- Do NOT run anything in Claude's sandbox against musicbrainz.org or coverartarchive.org (the sandbox cannot reach them). Test logic offline with mocked responses.
- Do NOT ask the owner for passwords or tokens.

## 3. Where things run
A script the owner runs in Terminal on their Mac (macOS, Python 3 from python.org). Python's own HTTPS failed there with `CERTIFICATE_VERIFY_FAILED`
(self-signed certificate in chain), so ALL network requests must go through the system `curl` (via subprocess), not urllib/requests.
Standard library only (no pip installs). Image resizing, if any, uses macOS `sips`. Chrome/Safari open the review page.

## 4. Inputs
`data/reviews.json`: list of reviews. Per review use `id`, `artists[0].name` (also `artist_text` if present), `album`, `year` (release year, may help rank candidates), `type`.
Facts: 2,284 reviews; 14 have no artist; 2,283 are published by the build (review 2077 has no body and is excluded: skip reviews with an empty `body`).
Many artists and albums are in Hebrew. Reviews of "various artists" compilations exist. The same album can appear in more than one review.
Mirror the build's artist/album cleanup when matching (English names are shown in title case; matching is case-insensitive anyway).

## 5. Matching rules
Per review: query MusicBrainz release groups (`https://musicbrainz.org/ws/2/release-group/?query=...&fmt=json&limit=10`), searching artist AND title together (Lucene fields `artist:` and `releasegroup:`), and also try a second query by title only if the first returns nothing.
Normalization for comparing (both sides): Unicode NFKD, strip accents, lowercase, `&` = `and`, drop punctuation, drop a leading "the", collapse spaces. Also compare with a trailing parenthetical/edition suffix removed ("(remastered)", "(deluxe edition)"). Hebrew compared as-is after punctuation cleanup. MusicBrainz search also matches artist aliases; keep that.
Release-group primary type must be Album or EP (also accept Single/Other only if no Album/EP candidate exists and the owner picks it on the review page).
Outcomes:
1. AUTO: artist and album both match exactly after normalization AND exactly one release group qualifies AND CAA has a front image -> accept without asking.
2. REVIEW: anything else that has candidates (several exact matches, near matches, title matches with a different artist spelling, etc.) -> goes to the review page, up to 6 candidates, best first (rank by text similarity, then release year closest to the review's `year`).
3. NOTHING: no candidates at all, no artist, or the candidate has no cover art in CAA -> straight to the manual list, no prompt.
The same artist+album reviewed twice is looked up once and the result is shared.

## 6. Cover fetching
For an accepted release group: `https://coverartarchive.org/release-group/<mbid>/front-1200`, falling back to `front-500`, then `front` (original). Follow redirects (they go to archive.org). Check the response is a real JPEG/PNG (magic bytes), not an HTML error.
Cap the stored size and compress so that the git repo stays reasonable (see open decision O3). Use `sips` for resizing/recompression.
Politeness: MusicBrainz max 1 request per second, with a User-Agent like `hasharat-archive/1.0 (https://github.com/guyhajaj/hasharat)` (see O1). On HTTP 429/503, wait and retry (back off). CAA: keep to about 1 request per second as well.

## 7. The review page (owner picks when there is no exact match)
One self-contained HTML file, `tools/covers-review.html`, that the owner opens in a browser. Hebrew UI labels are fine, but the page must handle RTL artist names well (use `<bdi>`).
One row per REVIEW-outcome album: artist, album, release year of the review, a link to the review (relative link to the built site or its URL), then up to 6 candidates as cards: CAA 250 px thumbnail (loaded live from coverartarchive.org by the owner's browser), release-group title, artist credit, year, type, and a link to the MusicBrainz page. Each row has radio buttons and ALWAYS a "None of these" choice.
Top of page: counts (answered / total), a filter to show only unanswered rows. A "Save choices" button downloads `covers-choices.json` ({review_id: mbid or "none"}); also keep progress in the browser's localStorage so closing the page does not lose clicks.
The owner works through it at their own pace. Then a second script step reads `covers-choices.json` and fetches the chosen covers (a separate command, e.g. `python3 tools/covers.py fetch-choices covers-choices.json`).

## 8. Manual list
`tools/covers-manual.csv` keeps a running list of every album with no cover: "None of these" picks, NOTHING outcomes, and reviews with no artist.
Columns: review_id, artist, album, reason (none-chosen / no-candidates / no-artist / no-cover-art), review link, a ready-made MusicBrainz search link, a ready-made Google Images search link.
Append across runs, never duplicate a review_id, and drop a row once a cover for that review exists. The owner will find those covers by hand later and drop them in as `archive/images-hires/<review_id>.jpg`, which the build must pick up like any other (manual files win).

## 9. Output layout
- `archive/images-hires/<review_id>.jpg`: one file per review, named by REVIEW ID (not by any old file name). Albums shared by several reviews are copied under each review id (or resolved in the manifest, but the build only needs the review-id lookup).
- `archive/covers-hires.json`: `{review_id: {"mbid": ..., "how": "auto"|"chosen"|"manual", "size": px, "source": url}}`.
- `tools/covers-state.json`: resume state (processed review ids, candidates found, outcomes). A re-run skips finished reviews and never asks the owner the same question twice.

## 10. Commands (the owner runs these in Terminal in the cloned repo)
- `python3 tools/covers.py scan --trial 30`: a trial on 30 albums, a RANDOM mix that includes some Hebrew-named ones, so the match rate is realistic. Prints how many were auto / need review / nothing. Builds the review page for those 30 too.
- `python3 tools/covers.py scan`: the full run (~1 to 1.5 hours at 1 request per second). Resumable. Prints progress every minute or so, not every request. Works through AUTO fetches too.
- `python3 tools/covers.py fetch-choices covers-choices.json`.
- Afterwards the owner runs `git add archive tools && git commit && git pull --rebase && git push`.
Stop with a clear message after 4 consecutive connection errors (do not retry for minutes).

## 11. Site build changes (`scripts/build.py`, a second segment)
- `find_covers()` should look only at `archive/images-hires/<review_id>.*` (no manifest keys, no old images).
- Grid tiles and sleeves use a small version (about 400 px); the review page uses a larger one (about 1000 px). Generate these resized files in the Mac script with `sips` and commit them, or in the build; see O4. Do not require Pillow in Actions.
- When no cover exists, keep today's placeholder art. When one exists, show it over the art as the build already does (`.sleeve` with an `<img>`).
- Keep the build passing: 0 broken internal links, 0 JS errors; rebuild and check a screenshot with real covers on a sample.

## 12. Acceptance
Trial run prints sensible numbers; the review page works offline in a browser except the live thumbnails; a wrong match can never be auto-accepted without exact text equality; re-running never repeats work; `covers-manual.csv` is correct; the site shows covers for reviews that have one and placeholders for the rest.

## 13. Open decisions to settle with the owner BEFORE building (propose a default, always offer "Let Claude guess")
- O1 User-Agent contact: the repo URL `https://github.com/guyhajaj/hasharat` vs an email. Default: repo URL.
- O2 File naming: by review id (decided above). Nothing to ask.
- O3 Repo size: 2,200 covers at 1200 px is large for git (hundreds of MB). Options: keep 1200 px / cap at 1000 px with about 80% JPEG quality / keep hi-res files out of git and upload them directly to the DreamHost subdomain. Default: cap at 1000 px, about 80% quality, in git.
- O4 Resized grid and page sizes: made by the Mac script with `sips` and committed (default) vs by the build.
- O5 Hebrew artist names: search them anyway (default) vs send straight to the manual list.
- O6 Maximum candidates per album on the review page (default 6).
- O7 Reviews with no artist go straight to the manual list (default).
Ask these together in ONE AskUserQuestion batch (max 4 questions per call; use two calls if needed), then wait for "build".

### Decided (2026-12-10)
- O1: User-Agent `hasharat-archive/1.0 (https://github.com/guyhajaj/hasharat)`.
- O3: cover images stay OUT of git (`archive/images-hires/` is in `.gitignore`); the owner uploads that folder to the subdomain himself. `archive/covers-hires.json` (small) IS committed, so the build knows which reviews have a cover without the files. Stored full size is capped at 1200 px.
- O4: the Mac script makes `<id>-1000.jpg` (page) and `<id>-400.jpg` (grid) with `sips`, in the same ignored folder.
- O5: Hebrew names are searched like any other. O6: 6 candidates. O7: no-artist reviews go straight to the manual list.
- Candidates without CAA art are shown greyed out (not selectable) on the review page; the page detects this from the live thumbnail. If every candidate of an album has no art, the page records "noart" and `fetch-choices` puts it on the manual list as no-cover-art.
- Hand-found covers: drop `<review id>.jpg/.jpeg/.png` into `archive/images-hires/` and run `python3 tools/covers.py add-manual` (scan and fetch-choices also pick them up). They always win.

### Changed after the trial (2026-12-10)
- Review page: each row shows an excerpt of its review(s) (editor's title when it differs from the album, plus the standfirst = `teaser`, else the first paragraph; plain text, ~450 chars) and a Google search link (artist + album). No review links (the site is not built/hosted locally).
- Errors: 4 failed connections in a row stop the run; 429/5xx answers are waited out, then the album is set aside and retried once at the end (not recorded, so a re-run retries it); 3 such albums in a row stop the run. Stop messages name the failing address and HTTP status. A cover size that keeps failing falls through to the next size.

### Speed (2026-12-10)
- The full run was ~5x slower than the 1 request/second floor. `scan` now downloads covers in 3 parallel workers (`--workers N`, 0 = one at a time) while MusicBrainz searches stay at 1 request/second in the main thread; workers never touch state/index, the main thread records results. Progress lines and the final summary show per-host timing (requests, average answer time, retries, minutes waiting after errors) so slowness can be diagnosed.

- Adaptive pacing: each host's pause between requests grows x1.6 after every error (429/5xx/connection, capped at 6 s) and shrinks 3% per success back to the base (1.1 s MusicBrainz, 1 s cover host). Observed on the owner's Mac: ~half of MusicBrainz searches were refused and ~90% of elapsed time was error waiting. The stats lines now count errors by code (`503 x12, 429 x3, connection x1`) and show the current pause.

- Correction after a test on the owner's Mac (10 identical searches 3 s apart: 4 returned 503): MusicBrainz search fails ~40% of the time at random, whatever the pace. So retries are quick (2, 4, 8, 16, 30 s) and 503s no longer lengthen the pause; only 429 ("too many requests", waits 4x longer) and lost connections do, capped at 2.5 s. Simulated: 4.2 s per search vs 15.3 s.

- Review page fixes (2026-12-12): rows were labelled from the album name with every non-ASCII character replaced, so Hebrew albums of equal length shared a label and "only unanswered" hid the wrong rows; rows are now tracked by reference. Thumbnails were all requested at once (~2000 requests to archive.org) and a failed one was treated as "no cover art", which could auto-record 'noart' choices. Now: at most 6 thumbnails load at once, only for rows near the screen; a failed thumbnail is retried (3, 6, 9 s) and then shows "no image loaded" with a retry link, stays selectable, and never decides anything. Stored 'noart' marks are cleared on load, and `fetch-choices` ignores 'noart' entries (left on the page to choose again).

- `fetch-choices` now prints how many covers it will fetch, a progress line every minute and the timing line, downloads in parallel (`--workers N`, default 3, 0 = one at a time), saves progress every 30 s and on Ctrl+C, and stops after 3 server-error albums in a row (those stay on the review page). Simulated 120 covers: 18 s -> 6 s.

### Segment 2 notes (build.py)
- Read `archive/covers-hires.json`; link covers as `covers/<id>-400.jpg` (grid/sleeves) and `covers/<id>-1000.jpg` (review page). The owner uploads the contents of `archive/images-hires/` to `<site>/covers/`. If the folder exists locally, the build may copy it into the output for local preview.
- Real covers cannot be fetched in Claude's sandbox: check the build with a few dummy images.

## 14. Build order
Segment 1: `tools/covers.py` (scan, trial mode, resume, manual list, review page generator, fetch-choices) with offline tests using mocked responses.
Segment 2: `scripts/build.py` changes and a sample rebuild check.
Suggest building segment 1, letting the owner run the trial, then doing segment 2.
