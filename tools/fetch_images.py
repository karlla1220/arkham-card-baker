"""Slowly mirror arkham.build's optimized card images (local use only).
usage: python3 tools/fetch_images.py <cards.json> [out dir, default images/] [delay seconds, default and minimum 2]
Resumable: existing files are skipped; 404s are remembered in missing.txt.
On 429/5xx it backs off (honours Retry-After), and stops after 5 rate-limits in a row."""
import json, sys, time, pathlib, urllib.request, urllib.error

BASE = 'https://cdn.arkham.build/optimized/'
UA = 'arkham-card-baker/1.0 (low-rate; +https://github.com/karlla1220/arkham-card-baker)'
cards_path = pathlib.Path(sys.argv[1])
out = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else pathlib.Path(__file__).resolve().parents[1] / 'images'
delay = max(2.0, float(sys.argv[3]) if len(sys.argv) > 3 else 2.0)  # floor: one shared CDN, be slow on purpose
out.mkdir(parents=True, exist_ok=True)
d = json.loads(cards_path.read_text())
cards = d if isinstance(d, list) else list(d.values())
names = [c['code'] for c in cards]  # hidden = linked / flip faces (e.g. 10524b), still printed cards
# skip only when <code>b is itself a card (linked pair); variants like 03047a still have their own back 03047ab
names += [c['code'] + 'b' for c in cards
          if (c.get('double_sided') or c.get('backimagesrc')) and c['code'] + 'b' not in set(names)]
names = list(dict.fromkeys(names))
missing_f = out / 'missing.txt'
missing = set(missing_f.read_text().split()) if missing_f.exists() else set()
todo = [n for n in names if n not in missing and not (out / f'{n}.webp').exists()]
print(f'{len(names)} images, {len(todo)} to fetch, delay {delay}s', flush=True)
limited = 0
for i, n in enumerate(todo, 1):
    for attempt in range(6):
        try:
            req = urllib.request.Request(BASE + n + '.webp', headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read()
            if not body.startswith(b'RIFF'):
                raise ValueError('not a webp')
            tmp = out / f'{n}.webp.tmp'
            tmp.write_bytes(body); tmp.rename(out / f'{n}.webp')
            limited = 0
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                missing.add(n); missing_f.write_text('\n'.join(sorted(missing)))
                break
            if e.code == 429 or e.code >= 500:
                limited += e.code == 429
                if limited >= 5:
                    sys.exit(f'stopping: rate-limited 5 times in a row at {n}')
                wait = int(e.headers.get('Retry-After') or 0) or 60 * (attempt + 1)
                print(f'{n}: HTTP {e.code}, waiting {wait}s', flush=True); time.sleep(wait)
                continue
            print(f'{n}: HTTP {e.code}, skipped', flush=True); break
        except Exception as e:  # network hiccup: short pause, retry
            print(f'{n}: {e}, retry', flush=True); time.sleep(15 * (attempt + 1))
    if i % 100 == 0:
        print(f'{i}/{len(todo)}', flush=True)
    time.sleep(delay)
print('done', flush=True)
