# hasharat.co.il rebuild: status

Read-only static archive of the Hebrew music-review site "The Blind Janitor" (השרת), rebuilt from the Wayback Machine.
Goal: static HTML + JSON, later hosted on a subdomain at the owner's DreamHost (deploy via GitHub Actions with limited login in repo Secrets; never ask for credentials in chat).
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
- Archive download (Actions): reviews 2,290/2,290, letters 48/49, writers 374/498.

## Running / in progress
- Cover upgrade, segment 1 BUILT: `tools/covers.py` (scan, `--trial`, fetch-choices, add-manual) + `tools/test_covers.py` (offline, mocked; `python3 tools/test_covers.py`). Trial done on the Mac (63% auto, 93% with a candidate, 30 albums). Segment 1b: review page shows an excerpt (editor's title + standfirst/first paragraph) and a Google search link instead of dead review links; server errors (429/5xx) set an album aside and retry it at the end, and stops name the failing address. Full scan and review done on the Mac: 1879 of 2283 reviews have a cover (`archive/covers-hires.json`, tracked); 390 on the manual list (`tools/covers-manual.csv`), 14 albums never answered. Segment 2 BUILT: `scripts/build.py` reads `archive/covers-hires.json`; grids/rows link `covers/<id>-400.jpg`, review page and review-of-the-day link `covers/<id>-1000.jpg`; no cover (or a file missing on the server) keeps the placeholder art. The images are not in git: the owner uploads the contents of `archive/images-hires/` to the `covers/` folder on the server. `python3 scripts/build.py --out .out --copy-covers` copies them into the output for a local preview. 104 covers are under 400 px (small originals on CAA). Deployed: `.github/workflows/deploy.yml` builds and uploads to hasharat.haoneg.com by SFTP (secrets SFTP_HOST/USER/PASSWORD; never deletes, covers/ is uploaded by hand). Manual-cover page, segment 1 BUILT: `python3 tools/make_manual_page.py` writes `tools/manual-covers.html` (Chrome only; one row per review without a cover; edits to artist/title, live and Google links, drop box + URL field; writes `<id>.jpg`, `-1000`, `-400` into `covers-to-upload/` and progress to `covers-manual-work.json` in the project folder). Segment 2 TODO: the owner attaches `covers-manual-work.json`; merge its covers into `archive/covers-hires.json` and add a corrections override file applied by `scripts/build.py` (original data untouched). Decisions are in `tools/COVERS-PLAN.md` section 13.
- Side-track, abandoned: `tools/fetch_covers.py` and `tools/covers*.csv/json` fetch the old site's 200 px images from archive.org. They are NOT part of the cover upgrade; ignore them and do not use `archive/images/`.

## Pending
1. Cover upgrade: MusicBrainz + Cover Art Archive at 1200 px, completely independent of the old archive images. Full spec: `tools/COVERS-PLAN.md` (read it all).
2. Download the remaining 124 writer pages + 1 letter page, and writer photos (not via Actions unless the owner raises the cap).
3. Later downloads: articles, lists, live, magazine, forum.
4. Deployment to DreamHost (add UTF-8 `.htaccess`; optional redirects from old URLs); a takedown-contact note for writers and commenters.
5. Optional: full-text search; more writer bios.

## Data notes
11 artist names merged; 14 reviews without an artist; review 2077 excluded (no body); 948 reviews without a critic rating; 40 without a genre.

## Handy facts
- `search.json` record: [id, artist, album, editorial title, writer, genre slug, review year, rating, release year, cover file, date ISO, art string, genre label].
- Today `scripts/build.py` `find_covers()` reads the OLD-image manifest (`archive/manifest.json`); the cover upgrade replaces this with `archive/images-hires/<review_id>.*` (see `tools/COVERS-PLAN.md` section 11).
- The sandbox Claude works in cannot reach archive.org, musicbrainz.org or coverartarchive.org, so downloads cannot be tested there. Python urllib fails certificate checks on the owner's Mac; use system `curl`.
