#!/usr/bin/env python3
"""Which scan shows which card, for back-linked pairs (X with back_link_id Xb)?

arkham.build names a linked pair's images by printed side, not by card code, so images/X.webp can
show card Xb (10524.webp is "Predation Test" = card 10524b). OCR every pair's two scans and match
the text against both cards' English names; write the swapped pairs to image_swaps.json, which
build.py reads.

    .venv/bin/python tools/linkcheck.py cards_ko.json [--pairs pairs.json]

Pairs come from arkham.build's card list (back_link_id), fetched once and cached in vendor/."""
import argparse, difflib, json, logging, pathlib, re, sys, urllib.request
logging.disable(logging.INFO)
HERE = pathlib.Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument('cards', type=pathlib.Path)
ap.add_argument('--images', type=pathlib.Path, default=HERE / 'images')
ap.add_argument('--out', type=pathlib.Path, default=HERE / 'image_swaps.json')
ap.add_argument('--only', help='comma-separated front codes to check (prints scores, does not write)')
args = ap.parse_args()

cache = HERE / 'vendor/arkham_build_cards.json'
if not cache.exists():
    req = urllib.request.Request('https://api.arkham.build/v1/cache/cards', headers={'User-Agent': 'card-image-mirror/1.0'})
    cache.write_bytes(urllib.request.urlopen(req, timeout=120).read())
ab = json.loads(cache.read_text())['data']['all_card']
pairs = [(c['code'], c['back_link_id']) for c in ab if c.get('back_link_id')]
cards = {c['code']: c for c in json.loads(args.cards.read_text())}

from rapidocr import RapidOCR
ocr = RapidOCR()

def names(code):
    c = cards.get(code, {})
    return [n.lower() for n in (c.get('real_name'), c.get('real_subname')) if n]

_ocr_cache = {}
def read(img):
    if img not in _ocr_cache:
        _ocr_cache[img] = ' '.join(t.lower() for t in (ocr(str(img)).txts or []))
    return _ocr_cache[img]

def clean(t):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>|\[[^\]]*\]', ' ', t or '')).strip().lower()

def best(needle, hay):
    if not needle: return 0
    n = len(needle)
    return max((difflib.SequenceMatcher(None, needle, hay[i:i + n]).ratio() for i in range(0, max(1, len(hay) - n + 1), 3)), default=0)

def score(img, code):
    """name match on the first lines, plus the opening of the rules text (sides often share a name)"""
    words = read(img)
    c = cards.get(code, {})
    name = max((best(n, words[:120]) for n in names(code)), default=0)
    t = clean(c.get('real_text'))
    head = best(t[:60], words) if t else 0
    # whole-text similarity: linked sides often open identically and differ further down (05166b, 88028b)
    full = difflib.SequenceMatcher(None, t, words[-len(t) - 40:] if t else '').ratio() if t else 0
    return name + head + 2 * full

swaps, unsure = {}, []
if args.only:
    pairs = [p for p in pairs if p[0] in args.only.split(',')]
for i, (x, y) in enumerate(pairs, 1):
    fx, fy = args.images / f'{x}.webp', args.images / f'{y}.webp'
    if not (fx.exists() and fy.exists() and x in cards and y in cards):
        continue
    straight = score(fx, x) + score(fy, y)
    crossed = score(fx, y) + score(fy, x)
    if args.only:
        print(x, y, 'straight', round(straight, 2), 'crossed', round(crossed, 2))
    if crossed > straight + 0.15:
        swaps[x] = y; swaps[y] = x
    elif abs(crossed - straight) <= 0.15:
        unsure.append((x, y, round(straight, 2), round(crossed, 2)))
    if i % 50 == 0:
        print(f'{i}/{len(pairs)}  swapped {len(swaps) // 2}', flush=True)
if not args.only: args.out.write_text(json.dumps(dict(sorted(swaps.items())), indent=1) + '\n')
print(f'{len(swaps) // 2} swapped pairs -> {args.out}; {len(unsure)} undecided: {unsure[:15]}')
