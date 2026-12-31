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
- Site name "השרת העיוור" with "הארכיון, רימאסטרד" (no English); record favicon (`site-src/static/favicon.*`); top menu: אמנים, כותבים, אודות, חיפוש (genres, labels, years pages still exist, linked from reviews); About page text written by the owner; writers page A–Z like the artists page; `robots.txt` (indexing allowed) and `sitemap.xml` written by the build.
- `data/overrides.json` holds hand corrections applied by `scripts/build.py` (reviews.json untouched): `exclude` (review 0, a broken duplicate of 6667) and `live` (19 live-show reviews: no artist/album/cover, heading is the show title, listed on `shows.html` linked from the home page, kept out of the album wall, artist indexes, genre/year/label lists and review of the day; still on writer pages and in search). To add a live review, add its id to `live`.
- Covers chosen by hand are recorded in `archive/covers-hires.json` with `"how": "manual"` (e.g. 13526, Secret Love).
- Stale pages `reviews/0.html` and `artists/0.html`: deleted from the server by the owner (2026-12-24).
- Archive download (Actions): reviews 2,290/2,290, letters 48/49, writers 374/498.

## Live site and deployment (READ THIS BEFORE CHANGING THE SITE)
- MOVING TO CLOUDFLARE PAGES (started 2026-12-31). Pushes to `main` now deploy to the Pages project `hasharat` through `.github/workflows/cloudflare.yml` (secrets `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`). The DreamHost deploy below only runs by hand, and hasharat.haoneg.com stays on DreamHost until its DNS is switched. Every Cloudflare upload replaces the whole site, so covers and writer photos come from `site-pictures.zip` in the GitHub release `pictures` (made by `tools/pack_pictures.py` on the owner's Mac; after replacing it, run the workflow by hand). `scripts/check_site.py` stops the deploy if a picture is missing. Caching rules: `deploy/_headers`.
- The site is LIVE and open to everyone at https://hasharat.haoneg.com (a DreamHost subdomain; https works). It is a static site: plain HTML + JSON, no server code.
- How a change goes live: edit `site-src/` (templates, CSS, JS), `scripts/build*.py` or `data/`, open a pull request, merge it (the owner has allowed Claude to merge PRs in this repo itself). A push to `main` that touches `data/**`, `scripts/build.py`, `site-src/**`, `deploy/**`, `archive/covers-hires.json` or the workflow starts `.github/workflows/deploy.yml`. It builds the site (`python3 scripts/build.py --out .out`, Python 3.12 + jinja2), copies `deploy/htaccess` to `.htaccess`, and uploads by SFTP with `lftp` into the server folder `hasharat.haoneg.com`. It takes a few minutes; the Actions tab shows a green tick when done. Changes to other files (for example this file, `tools/`) do NOT trigger a deploy. `workflow_dispatch` lets the owner run it by hand from the Actions tab.
- Deploy never deletes anything on the server (`mirror -R --only-newer`, `covers/` excluded), so a page removed from the build stays on the server until the owner deletes it by SFTP. Mention this when removing or renaming pages.
- Secrets (repo Settings > Secrets): `SFTP_HOST`, `SFTP_USER`, `SFTP_PASSWORD`, a limited SFTP login. Never ask for credentials in chat.
- Covers: all uploaded by the owner by hand with an SFTP app into `covers/` on the server (upload FINISHED). They are not in git and the deploy never touches that folder. 1,879 of 2,283 reviews have a cover; the rest show the placeholder art. New or replaced covers: the owner uploads the files again by hand.
- Every deploy uses GitHub Actions minutes. Batch changes into one pull request. `scripts/budget.py` counts ALL runs in the repo (including deploys) against its LIMIT of 800 for the archive download, which is already used up; deploys are not blocked by it.
- To preview locally: `python3 scripts/build.py --out .out --copy-covers` (needs jinja2, beautifulsoup4).
- Old-site paths are not redirected. `deploy/htaccess` sets UTF-8 and caching only.

## Open site questions (not decided)
- Search-engine indexing: DECIDED, allowed (robots.txt + sitemap). Sitemap submitted to Google Search Console (2026-12-24); no social-sharing tags yet.
- Ideas the owner has raised: a website description, SEO, an about page.

## Running / in progress
- Cover upgrade, segment 1 BUILT: `tools/covers.py` (scan, `--trial`, fetch-choices, add-manual) + `tools/test_covers.py` (offline, mocked; `python3 tools/test_covers.py`). Trial done on the Mac (63% auto, 93% with a candidate, 30 albums). Segment 1b: review page shows an excerpt (editor's title + standfirst/first paragraph) and a Google search link instead of dead review links; server errors (429/5xx) set an album aside and retry it at the end, and stops name the failing address. Full scan and review done on the Mac: 1879 of 2283 reviews have a cover (`archive/covers-hires.json`, tracked); 390 on the manual list (`tools/covers-manual.csv`), 14 albums never answered. Segment 2 BUILT: `scripts/build.py` reads `archive/covers-hires.json`; grids/rows link `covers/<id>-400.jpg`, review page and review-of-the-day link `covers/<id>-1000.jpg`; no cover (or a file missing on the server) keeps the placeholder art. The images are not in git: the owner uploads the contents of `archive/images-hires/` to the `covers/` folder on the server. `python3 scripts/build.py --out .out --copy-covers` copies them into the output for a local preview. 104 covers are under 400 px (small originals on CAA). Deployed: `.github/workflows/deploy.yml` builds and uploads to hasharat.haoneg.com by SFTP (secrets SFTP_HOST/USER/PASSWORD; never deletes, covers/ is uploaded by hand). Manual-cover page, segment 1 BUILT: `python3 tools/make_manual_page.py` writes `tools/manual-covers.html` (Chrome only; one row per review without a cover; edits to artist/title, live and Google links, drop box + URL field; writes `<id>.jpg`, `-1000`, `-400` into `covers-to-upload/` and progress to `covers-manual-work.json` in the project folder). Segment 2 DONE (see Manual covers and corrections below). Decisions are in `tools/COVERS-PLAN.md` section 13.
- Side-track, abandoned: `tools/fetch_covers.py` and `tools/covers*.csv/json` fetch the old site's 200 px images from archive.org. They are NOT part of the cover upgrade; ignore them and do not use `archive/images/`.

## Pending
Nothing is queued.
- Optional, on the owner's side: upload the hand-picked Secret Love cover (13526) by SFTP; 37 album reviews still have no cover; delete stale `reviews/0.html` and `artists/0.html` on the server.
- Out of scope (owner, 2026-12-24): the forum, Hebrew/English artist-name matching, redirects from old URLs.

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

## כתבות section (magazine, specials, עשרה שצריך): LIVE (PR #20, 2026-12-24)
- `tools/fetch_mag.py` (run on the Mac; resumable; downloads into `mag-download/`, not in git) -> `python3 scripts/extract_mag.py <folder>` -> `data/magazine.json` + `data/mag-files/` -> `scripts/build_mag.py` (called by build.py): `articles.html`, `mag/<id>.html`, `specials/<id>.html`.
- 20 issues (file mag_N is not issue N from #17 on), 156 articles, 15 specials (other special_N pages are empty or intruder junk). Audio left out. Some linked pictures/documents are not in the archive.
- Deploy workflow uploads `mag-files/` by size only (`--ignore-time`), so it is not re-sent on every deploy.
- Owner feedback round 1 done (2026-12-24): jump buttons, byline pictures/links, original colors and sizes, RTL blurbs, audio links to Wayback copies (`tools/check_audio.py` -> `data/mag-audio.json`; missing ones get a note). No explanations for specials found in the old pages or news archive (`tools/search_news.py`).
- עשרה שצריך guides: (46 guides, 460 albums, third button on the כתבות page, `guides/<id>.html`). Source pages `10uneed_M.php`, order and logos from `all10uneed.php` (its intro is not used). 67 album thumbnails and some logos are not in the archive.
Single articles still wait.

## Full-text search (built 2026-12-24)
- `scripts/build_search.py` (called by build.py) writes `search/manifest.json` (magazine/specials/guides records + first word of every piece) and `search/p000.json`... (about 143 pieces, ~95 KB each, 13 MB in all, made at build time, not in git). The browser loads only the one or two pieces that hold the searched words. Covers reviews, magazine, specials and guides; NOT reader comments.
- All words must match (in names or text). Name matches come first, then text by relevance. Hebrew prefixes (ו ה ב ל מ ש כ) are handled at build time; words of 3+ letters also match as beginnings of longer words. `norm()` in `build_search.py` and in `app.js` must stay identical.
- The passage under each result is cut from the result's own HTML page, fetched when the row scrolls into view (so there are no extra text files). If the index fails to load, search falls back to names only.
- `app.js`, `style.css` and the JSON files are requested with `?v=<stamp>` (computed in build.py) because the server lets browsers cache them for days. JSON is gzipped through `deploy/htaccess`.

## Writer bios (2026-12-24)
- `tools/fetch_bios.py` checked older Wayback captures (4 or more per writer, 2004 on) for all 64 writers with 5+ reviews and no bio. Only two ever had one: טל רודס (632, published) and diamond dog (564: there until 2010-04, blank by 2011-10; the owner decided to publish it). The other 62 had an empty bio in every capture checked. Do not search again.
- `data/bios.json` (made by `scripts/extract_bios.py`, then edited by hand) fills in only writers with no bio in `data/writers.json`.
- Writers without a bio show just the number of reviews and the year(s), as the owner chose; every writer page already had that line.
- The Claude desktop shell on the owner's Mac CAN reach web.archive.org (slowly; at most 2 downloads at a time, in runs under 3 minutes), so such downloads no longer need the owner to use Terminal.

## Header logo (2026-12-24)
- `site-src/static/janitor.png`: the janitor figure cut from the old site's `logo.gif` (2005 capture), as a white silhouette. It stands between the two words of the site name (the owner's choice out of 4 options). The owner wants the header to keep its height (89px on desktop, 156px on phones).

## Interviews, articles, concert reviews, sharing tags (LIVE, 2026-12-24)
- 20 ראיונות and 28 מאמרים under כתבות (6 of the latter are magazine issue 20 pages: `ALSO_IN_MAGAZINE` in `scripts/build_mag.py`). The launch notice (id 3) is left out on purpose.
- Not in the archive, do not recreate: interviews with רוקפור, גבע and Extra Life, "אפריל לאין קץ", the mixtape call, "פצצות למוח".
- 95 more concert reviews on the הופעות page (114 in all), from `data/live.json`.
- `tools/fetch_articles.py`, then `tools/fetch_article_images.py` (both run from `art-download/`, not in git) -> `python3 scripts/extract_articles.py art-download` -> `data/articles.json`, `data/live.json`, `data/art-files/` (uploaded by size only, like `mag-files/`).
- Social-sharing tags are added to every page by `add_share_tags` in `scripts/build.py`; default picture `site-src/static/share.png`, reviews use their cover.

## Home page list (2026-12-25)
- The list under ביקורת היום is random on every visit and refresh (button אקראי, on by default, no arrow; pressing it gives a new batch). Going Back from a review keeps the same batch, sort and place (`home-list` in sessionStorage, in `app.js`). Without JavaScript the newest 24 are shown.

## Slashes before quote marks (2026-12-25)
- The old site left `\` (up to 15 in a row) before quote marks. `scripts/build_clean.py` removes them whenever a build script reads the data; the files in `data/` keep the text as extracted. Read any new text data through `build_clean.load()`.
- Slashes people typed on purpose (4\4, פופ\מיינסטרים) stay. Names cut off after the slashes lose them; a name that was only slashes shows as אנונימי.

## Photo captions in reviews (2026-12-31)
- 1,771 pictures inside 1,132 album reviews were dropped at extraction (reviews were text only), which left their captions stuck to the paragraph above. The owner decided not to recover the pictures (comparable ones are about 450px wide; he wanted 700+).
- `data/captions.json` lists the 1,210 captions of 807 reviews by place. 81 of them (59 reviews, all over 800 words) have a `headline` and show as headlines, because they make sense without the picture; the rest are hidden. Applied by `load_reviews()` in `scripts/build_clean.py`. `data/reviews.json` is untouched.
- To bring a caption back as a headline, add `"headline": "text"` to its entry; to undo everything, delete the file.
- Real headlines were left as they are, at the owner's request. Concert reviews keep their pictures and captions.

## Search engines, speed, easter egg (2026-12-31)
- `add_share_tags()` in `scripts/build.py` writes each page's description (reviews: writer and opening of the text), canonical address and schema.org data (album reviews: Review of a MusicAlbum with writer and score). Titles say ביקורת אלבום / ביקורת הופעה.
- Rubik is served from `site-src/static/fonts` (variable font, OFL), not from Google. `deploy/htaccess` compresses text files and lets browsers keep styles, scripts and fonts for a year (their address changes through `?v=`; `version()` must cover every file they depend on). Pages stay at the server's 10 minutes.
- Links are prefetched on hover or press where the browser supports it (speculation rules in `base.html`).
- `site-src/templates/janitor.txt`: ASCII drawing of the logo, in the source of every page. Leave it in; it is an easter egg.
- NEXT, decided: move hosting from DreamHost to Cloudflare Pages (free plan, up to 20,000 files; CNAME for hasharat.haoneg.com, the haoneg.com domain itself does not move). Needs a 404.html, and covers/ and photos/ (only on the server and the owner's Mac) included in the upload.
