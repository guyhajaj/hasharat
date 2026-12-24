# hasharat.co.il rebuild: status

Read-only static archive of the Hebrew music-review site "The Blind Janitor" (השרת), rebuilt from the Wayback Machine.
Goal: static HTML + JSON, hosted on a subdomain at the owner's DreamHost (hasharat.haoneg.com, live). Deploys run via GitHub Actions with a limited login in repo Secrets; never ask for credentials in chat.
Owner: reads Hebrew, wants minimal work on their side. Priorities: 1) reviews with by-artist and by-reviewer indexes, 2) magazine articles and lists, 3) forum.

## Working agreement with the owner
- Changes are batched: discuss and keep a running list; do not write scripts or files until the owner says "build". Ask if there are enough changes to build. Build in segments to save usage.
- If anything is ambiguous, ask first; always include a "Let Claude guess" option.
- Suggest a new chat with a handoff summary when a chat gets long (~20 messages).
- GitHub Actions budget: total cap is set in `scripts/budget.py` (LIMIT = 800) and is USED UP. Do not raise it or start Actions runs without the owner giving a new number.
- Heavy downloads happen outside Actions (the owner runs scripts on their Mac, or another agent with a terminal).

## Done
- Extraction (`scripts/extract.py`, `scripts/extract_writers.py`) to UTF-8 `data/reviews.json` (2,284 reviews, 18,637 comments, emails removed) and `data/writers.json` (372 profiles).
- Site generator `scripts/build.py` + `site-src/` (Jinja2). Design "Cover Wall" (dark, Rubik font, placeholder art per review). Run: `python3 scripts/build.py --out .out`.
- Review pages: heading is always "Artist – Album" (artist first, direction follows the artist's name); editor's title is a lower heading above the first paragraph; paragraphs right-aligned. English names in title case.
- Home: sort by rating / release year / review year with up/down arrows; "Review of the Day" changes at Israel midnight (`daily.json`).
- Linked genre, type, label, release year and review year on each review; label, type and release-year listing pages. Source data has only one genre per review and no free-form tags.
- Comments shown with commenter nicknames; a nickname matching a writer links to the writer page. Writer profiles shown on writer pages.
- Site name "השרת העיוור" with "גרסת הארכיון" (no English); record favicon (`site-src/static/favicon.*`); top menu: אמנים, כותבים, אודות, חיפוש (genres, labels, years pages still exist, linked from reviews); About page text written by the owner; writers page A–Z like the artists page; `robots.txt` (indexing allowed) and `sitemap.xml` written by the build.
- `data/overrides.json` holds hand corrections applied by `scripts/build.py` (reviews.json untouched): `exclude` (review 0, a broken duplicate of 6667) and `live` (19 live-show reviews: no artist/album/cover, heading is the show title, listed on `shows.html` linked from the home page, kept out of the album wall, artist indexes, genre/year/label lists and review of the day; still on writer pages and in search). To add a live review, add its id to `live`.
- Covers chosen by hand are recorded in `archive/covers-hires.json` with `"how": "manual"` (e.g. 13526, Secret Love).
- Stale pages left on the server (deploy never deletes): `reviews/0.html`, `artists/0.html`. The owner may delete them by SFTP.
- Archive download (Actions): reviews 2,290/2,290, letters 48/49, writers 374/498.

## Live site and deployment (READ THIS BEFORE CHANGING THE SITE)
- The site is LIVE and open to everyone at https://hasharat.haoneg.com (a DreamHost subdomain; https works). It is a static site: plain HTML + JSON, no server code.
- How a change goes live: edit `site-src/` (templates, CSS, JS), `scripts/build.py` or `data/`, open a pull request, merge it (the owner has allowed Claude to merge PRs in this repo itself). A push to `main` that touches `data/**`, `scripts/build.py`, `site-src/**`, `deploy/**`, `archive/covers-hires.json` or the workflow starts `.github/workflows/deploy.yml`. It builds the site (`python3 scripts/build.py --out .out`, Python 3.12 + jinja2), copies `deploy/htaccess` to `.htaccess`, and uploads by SFTP with `lftp` into the server folder `hasharat.haoneg.com`. It takes a few minutes; the Actions tab shows a green tick when done. Changes to other files (for example this file, `tools/`) do NOT trigger a deploy. `workflow_dispatch` lets the owner run it by hand from the Actions tab.
- Deploy never deletes anything on the server (`mirror -R --only-newer`, `covers/` excluded), so a page removed from the build stays on the server until the owner deletes it by SFTP. Mention this when removing or renaming pages.
- Secrets (repo Settings > Secrets): `SFTP_HOST`, `SFTP_USER`, `SFTP_PASSWORD`, a limited SFTP login. Never ask for credentials in chat.
- Covers: all uploaded by the owner by hand with an SFTP app into `covers/` on the server (upload FINISHED). They are not in git and the deploy never touches that folder. 1,879 of 2,283 reviews have a cover; the rest show the placeholder art. New or replaced covers: the owner uploads the files again by hand.
- Every deploy uses GitHub Actions minutes. Batch changes into one pull request. `scripts/budget.py` counts ALL runs in the repo (including deploys) against its LIMIT of 800 for the archive download, which is already used up; deploys are not blocked by it.
- To preview locally: `python3 scripts/build.py --out .out --copy-covers` (needs jinja2, beautifulsoup4).
- Old-site paths are not redirected. `deploy/htaccess` sets UTF-8 and caching only.

## Open site questions (not decided)
- Search-engine indexing: DECIDED, allowed (robots.txt + sitemap). Not yet submitted to Google Search Console; no social-sharing tags yet.
- Ideas the owner has raised: a website description, SEO, an about page.

## Running / in progress
- Cover upgrade, segment 1 BUILT: `tools/covers.py` (scan, `--trial`, fetch-choices, add-manual) + `tools/test_covers.py` (offline, mocked; `python3 tools/test_covers.py`). Trial done on the Mac (63% auto, 93% with a candidate, 30 albums). Segment 1b: review page shows an excerpt (editor's title + standfirst/first paragraph) and a Google search link instead of dead review links; server errors (429/5xx) set an album aside and retry it at the end, and stops name the failing address. Full scan and review done on the Mac: 1879 of 2283 reviews have a cover (`archive/covers-hires.json`, tracked); 390 on the manual list (`tools/covers-manual.csv`), 14 albums never answered. Segment 2 BUILT: `scripts/build.py` reads `archive/covers-hires.json`; grids/rows link `covers/<id>-400.jpg`, review page and review-of-the-day link `covers/<id>-1000.jpg`; no cover (or a file missing on the server) keeps the placeholder art. The images are not in git: the owner uploads the contents of `archive/images-hires/` to the `covers/` folder on the server. `python3 scripts/build.py --out .out --copy-covers` copies them into the output for a local preview. 104 covers are under 400 px (small originals on CAA). Deployed: `.github/workflows/deploy.yml` builds and uploads to hasharat.haoneg.com by SFTP (secrets SFTP_HOST/USER/PASSWORD; never deletes, covers/ is uploaded by hand). Manual-cover page, segment 1 BUILT: `python3 tools/make_manual_page.py` writes `tools/manual-covers.html` (Chrome only; one row per review without a cover; edits to artist/title, live and Google links, drop box + URL field; writes `<id>.jpg`, `-1000`, `-400` into `covers-to-upload/` and progress to `covers-manual-work.json` in the project folder). Segment 2 DONE (see Manual covers and corrections below). Decisions are in `tools/COVERS-PLAN.md` section 13.
- Side-track, abandoned: `tools/fetch_covers.py` and `tools/covers*.csv/json` fetch the old site's 200 px images from archive.org. They are NOT part of the cover upgrade; ignore them and do not use `archive/images/`.

## Pending
1. Covers: DONE and live (checked 2026-12-23: all 2,226 published reviews with a cover have all three sizes on the server, including the 354 manual ones). Optional: 37 album reviews still have no cover. Still to upload: the hand-picked Secret Love cover (13526); the server has the old files.
2. Writer pages and photos: DONE (see the end of this file).
3. Later downloads: articles, lists, live, magazine, forum.
4. Site polish: submit the sitemap to Google Search Console; optional social-sharing tags and redirects from old URLs; optional deletion of stale `reviews/0.html` and `artists/0.html` on the server.
5. Optional: full-text search; more writer bios.

## Data notes
11 artist names merged; 14 reviews without an artist; review 2077 excluded (no body); 948 reviews without a critic rating; 40 without a genre.

## Handy facts
- `search.json` record: [id, artist, album, editorial title, writer, genre slug, review year, rating, release year, cover file, date ISO, art string, genre label].
- `scripts/build.py` reads covers from `archive/covers-hires.json` (the old-image manifest is unused).
- The sandbox Claude works in cannot reach archive.org, musicbrainz.org or coverartarchive.org, so downloads cannot be tested there. Python urllib fails certificate checks on the owner's Mac; use system `curl`.

## Manual covers and corrections (segment 2 built)
- `tools/manual-covers.html` (made by `python3 tools/make_manual_page.py`; Chrome only) lists published, non-live reviews without a cover. Covers are cropped to the largest centered square and saved as `<id>.jpg` (max 1200), `-1000`, `-400` into `covers-to-upload/`; progress and artist/album edits go to `covers-manual-work.json` in the project folder. "Re-crop saved covers" fixes covers saved by the earlier, non-cropping version.
- `python3 tools/merge_manual.py covers-manual-work.json` merges the work file: covers into `archive/covers-hires.json` (`how: manual`), edits into `data/overrides.json` under `"fix"` (`{id: {artist, album}}`, applied by `scripts/build.py` exactly as typed, no title-casing). Review pages, artist pages and listings all follow the corrected text.
- Reviews with no cover show their placeholder art with an "אין תמונת עטיפה" band (`.nocover` in `style.css`).
- The owner uploads the contents of `covers-to-upload/` to the server's `covers/` folder by SFTP (not in git, not touched by the deploy).
- 2026-12-23: first work file merged: 354 manual covers (index now 2,233 of 2,282 published reviews) and 14 corrections in `data/overrides.json` `fix`. The 354 cover sets are in `covers-to-upload/` on the owner's Mac for SFTP upload to `covers/`.
- 2026-12-24: all remaining writer pages and the letter index fetched with `tools/fetch_writers.py` (run on the owner's Mac); `data/writers.json` re-extracted. Writer pages show bio, link and photo. The 300 photos are in `writer-photos/` in the owner's `~/hasharat` (not in git; index `archive/writer-photos.json`); the owner uploads them by SFTP to `photos/` on the server (deploy never touches it). A missing file is simply hidden.

## Next task: כתבות section, magazine + specials (planned with the owner 2026-12-24, NOT built yet)
Decided by the owner:
- A new top-level menu item "כתבות" (the menu becomes artists, writers, כתבות, about, search). It leads to an index page with separate lists. Magazine issues are collapsible.
- Do the magazine and the specials FIRST (each bundles several pieces). Single articles (old כתבות section) wait. The "עשרה שצריך" genre guides were chosen earlier but not named for this first step: treat as later unless the owner says otherwise.
- Eventual index layout: separate lists for magazine (collapsible issues), articles, lists. For now build only what is downloaded.

Captured in `survey/captures.csv.gz` (counts are captured URLs, completeness not yet checked):
- Magazine: issue pages `html/mag_N.php` (21), article pages `html/magNsecM.php` (156), issues up to #21 (e.g. #10 = April 2005, #16 = March 2007).
- Specials: `html/special_N.php` (25): "הגיבור הלא מושר" yearly, "האלבום הראשון שלי", "שורשים", "ביקורות שיכורות", "12''", "מחלקת פרומו", Nana forum competitions. Check whether they link to sub-pages or review pages.
- Later: genre guides `html/Nuneed_M.php` (46), single articles `html/articleK.php?id=N` (51; index `articleindex.php`), live `live_N.php` (~110), newsletter `mlist_N.php`, news archive.
- Pages include pictures that need downloading. Leave out audio (e.g. Polaroid compilations) unless the artists agree.

How to download (no Actions minutes, no Terminal for the owner):
- Run it yourself on the owner's Mac through the device bridge shell (`~/hasharat` is a connected folder; curl there reaches web.archive.org). Follow `tools/fetch_writers.py`: resumable, curl only, time budget argument, each call max 180 s, about 8 s per page.
- The Wayback Machine sometimes answers 503 "Internet Archive services are temporarily offline": retry later, never record those as unavailable.
- Use the capture timestamps from the survey (guessed timestamps often give 404).
- The Mac's `~/hasharat` clone is far behind GitHub and has untracked files; do not `git pull` there without handling that. Stage files back to the sandbox and commit from there.
- Images uploaded by hand go in their own server folder by SFTP (like `covers/` and `photos/`); the owner needs step-by-step instructions.
