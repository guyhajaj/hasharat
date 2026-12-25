# Downloads the pictures used by the pages in pages/ (run from art-download/). Resumable.
import csv, gzip, re, os, sys, json, subprocess, time, glob, hashlib, urllib.parse, concurrent.futures as cf
from html.parser import HTMLParser
def key(url):
    p = urllib.parse.unquote(urllib.parse.urlsplit(url).path, errors='replace').lower()
    p = re.sub(r'/+', '/', p).removeprefix('/demo')
    head, _, name = p.rpartition('/')
    m = re.fullmatch(r'(?:\d*x\d*)?x(.+?)\.pagespeed\.\w+\.[\w-]+\.\w+', name)
    return f'{head}/{m[1]}' if m else p
FURN = re.compile(r'/(corner|rss|sharethis|email|facebook|twitter)\b|albumthumb|/banners|sharethis|album_comment|spacer', re.I)
refs = {}
for f in glob.glob('pages/*.html'):
    t = open(f, 'rb').read().decode('cp1255', 'replace')
    a = t.find('padding:15px; padding-left:0px') if '/a' in f else t.find('article_title')
    main = re.search(r'src="([^"]*article_mainimage[^"]*)"', t)
    srcs = re.findall(r'<img[^>]*?src\s*=\s*["\']([^"\']+)', t[a:], re.I) if a > 0 else []
    for s in srcs + ([main[1]] if main else []):
        u = urllib.parse.urljoin('http://hasharat.co.il/html/x.php', s.strip())
        if 'hasharat.co.il' in u and not FURN.search(u): refs.setdefault(key(u), f)
rows = {}
for x in csv.reader(gzip.open('../survey/captures.csv.gz', 'rt', errors='replace')):
    if len(x) > 4 and x[4] == '200' and x[3].startswith('image'):
        k = key(x[2])
        if k in refs: rows.setdefault(k, []).append((x[1], x[2]))
def name(k):
    e = os.path.splitext(k)[1]
    return hashlib.sha1(k.encode()).hexdigest()[:16] + (e if e in ('.jpg', '.jpeg', '.gif', '.png', '.bmp') else '.img')
os.makedirs('images', exist_ok=True)
tries = json.load(open('imgtries.json')) if os.path.exists('imgtries.json') else {}
def get(k):
    f = 'images/' + name(k)
    caps = sorted(rows[k], key=lambda c: (c[0] >= '2012', c[0]))
    ts, url = caps[tries.get(k, 0) % len(caps)]
    r = subprocess.run(['curl', '-sS', '-L', '--globoff', '--max-time', '40', '-o', f + '.part', '-w', '%{http_code} %{content_type}', f'https://web.archive.org/web/{ts}id_/{url.replace(" ", "%20")}'], capture_output=True, text=True)
    if r.stdout.startswith('200 image') and os.path.getsize(f + '.part') > 100: os.replace(f + '.part', f); return 1
    if r.stdout.startswith('429') or 'connect' in r.stderr: time.sleep(20)
    else: tries[k] = tries.get(k, 0) + 1
    return 0
t0 = time.time()
todo = [k for k in rows if not os.path.exists('images/' + name(k)) and tries.get(k, 0) < 4]
with cf.ThreadPoolExecutor(2) as ex:
    list(ex.map(lambda k: get(k) if time.time() - t0 < 125 else None, todo))
json.dump(tries, open('imgtries.json', 'w'))
have = {k: name(k) for k in rows if os.path.exists('images/' + name(k))}
json.dump(have, open('images.json', 'w'))
left = sum(1 for k in rows if k not in have and tries.get(k, 0) < 4)
print('referenced', len(refs), 'in archive', len(rows), 'saved', len(have), 'left to try', left)
