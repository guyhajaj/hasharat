# Downloads the old single articles and concert reviews from the Wayback Machine. Resumable; run from art-download/.
import csv, gzip, re, os, subprocess, time, concurrent.futures as cf
ART = [1,3,8,9,10,21,22,23,27,28,29,30,31,32,36,38,51,53,55,56,57,58,61,62,66,68,73,78,94,95,96,103,104,110,111,115,116,119,120,121,127,132,152,156,158,171,174,176,193]
have = set()
import json
d = json.load(open('../data/reviews.json'))
have = {int(r['id']) for r in d}
best = {}
for x in csv.reader(gzip.open('../survey/captures.csv.gz', 'rt', errors='replace')):
    if len(x) < 5 or x[4] != '200': continue
    m = re.search(r'/html/+articlek\.php\?id=(\d+)$', x[2], re.I); k = 'a'
    if not m: m = re.search(r'/html/+live_(\d+)\.php$', x[2], re.I); k = 'l'
    if not m: continue
    i = int(m[1])
    if (k == 'a' and i not in ART) or (k == 'l' and i in have): continue
    key = f'{k}{i}'
    best.setdefault(key, []).append((x[1], x[2]))
for k in best: best[k].sort(reverse=True)
def get(key):
    f = f'pages/{key}.html'
    if os.path.exists(f): return 1
    caps = best[key]
    ts, url = caps[tries.get(key, 0) % len(caps)]
    tries[key] = tries.get(key, 0) + 1
    r = subprocess.run(['curl', '-sS', '-L', '--max-time', '45', '-o', f + '.part', '-w', '%{http_code}', f'https://web.archive.org/web/{ts}id_/{url}'], capture_output=True, text=True)
    size = os.path.getsize(f + '.part') if os.path.exists(f + '.part') else 0
    if r.stdout == '200' and size > 3000: os.replace(f + '.part', f); return 1
    open('errors.log', 'a').write(f'{key} {ts} {r.stdout} {size} {r.stderr.strip()[:80]}\n')
    if r.stdout == '429' or 'connect' in r.stderr: time.sleep(20)
    return 0
tries = json.load(open('tries.json')) if os.path.exists('tries.json') else {}
t0 = time.time()
todo = [k for k in best if not os.path.exists(f'pages/{k}.html')]
with cf.ThreadPoolExecutor(2) as ex:
    def job(k): return get(k) if time.time() - t0 < 125 else None
    res = list(ex.map(job, todo))
print('wanted', len(best), 'articles', sum(k[0]=='a' for k in best), 'live', sum(k[0]=='l' for k in best), 'got', sum(1 for k in best if os.path.exists(f'pages/{k}.html')), 'failed now', res.count(0))
json.dump(tries, open('tries.json', 'w'))
