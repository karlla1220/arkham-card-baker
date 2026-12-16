#!/usr/bin/env python3
"""Fit each Strange Eons frame to the arkham.build scans: geometry and colour.

    .venv/bin/python tools/framefit.py [--images images] [--jobs 8] [face ...]   (needs a full build/index.html)

For every frame (template key, as the page's frameName gives it) a sample of scans that print on it
is registered against the blank template (ECC, affine, on the template's opaque pixels; text and
art differ per card, the frame's own edges carry the fit). Every face gets its own geometry (the
scans' crop drifts a few px card to card); a failed or outlying fit falls back to the frame median.
Colour is the frame median. Written to frames_fit.json:
  geo:   scan = A * template + t, in 375x525 card px  -> [sx, ox, sy, oy] (shear dropped, ~0)
  color: per channel scan = gain * template + bias on the frame's pixels -> 3x [gain, bias]
The page then maps the scan into template space (so every box/window coordinate stays valid) and
tints the template toward the scan's colour."""
import argparse, json, pathlib, sys, numpy as np, cv2
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parents[1]
RES = HERE / 'vendor/se/ArkhamHorrorLCG/ArkhamHorrorLCG/resources/ArkhamHorrorLCG/templates'
K = 1  # work at card size, 375x525: offsets are in these px anyway; 7x faster than 750x1050, same result within ~0.3px
W, H = 375 * K, 525 * K

def template(key, land):
    """The frame the page draws (build.frame_rgba: PNP layer or SE template), cut to the card."""
    sys.path.insert(0, str(HERE)); from build import frame_rgba
    (w, h), b = ((H, W) if land else (W, H)), 18 * K
    a = np.asarray(frame_rgba(key).resize((w + 2 * b, h + 2 * b), Image.LANCZOS)).astype(np.float32)
    return a[b:b + h, b:b + w]

def template_se(key, land):
    """The Strange Eons template alone (150 dpi), for comparing two frames like for like."""
    im = Image.open(RES / f'AHLCG-{key}.jp2').convert('RGBA')
    (w, h), b = ((H, W) if land else (W, H)), 18 * K
    a = np.asarray(im.resize((w + 2 * b, h + 2 * b), Image.LANCZOS)).astype(np.float32)
    return a[b:b + h, b:b + w]

def scan(path, land):
    im = Image.open(path).convert('RGB')
    return np.asarray(im.resize((H, W) if land else (W, H), Image.LANCZOS)).astype(np.float32)

def fit_one(tpl, sc):
    alpha = tpl[..., 3] > 250
    mask = cv2.erode(alpha.astype(np.uint8), np.ones((3, 3), np.uint8))
    g = lambda a: cv2.GaussianBlur(cv2.cvtColor(a[..., :3].astype(np.float32), cv2.COLOR_RGB2GRAY), (0, 0), 0.75)
    warp = np.eye(2, 3, dtype=np.float32)
    crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-6)
    cc, warp = cv2.findTransformECC(g(tpl), g(sc), warp, cv2.MOTION_AFFINE, crit, mask, 3)
    # colour: scan warped into template space, robust per-channel line on frame pixels
    sw = cv2.warpAffine(sc, warp, (tpl.shape[1], tpl.shape[0]), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
    m = mask.astype(bool)
    col = []
    for ch in range(3):
        x, y = tpl[..., ch][m], sw[..., ch][m]
        keep = np.ones_like(x, bool)
        for _ in range(3):  # drop printed text / ink that the blank frame lacks
            A = np.vstack([x[keep], np.ones(keep.sum())]).T
            gb = np.linalg.lstsq(A, y[keep], rcond=None)[0]
            r = np.abs(y - (gb[0] * x + gb[1]))
            keep = r < max(8, np.percentile(r, 70))
        col.append([float(gb[0]), float(gb[1]) / 255])
    sx, ox, sy, oy = warp[0, 0], warp[0, 2] / K, warp[1, 1], warp[1, 2] / K
    return cc, [float(sx), float(ox), float(sy), float(oy)], col, float(abs(warp[0, 1]) + abs(warp[1, 0]))

def faces_from_page(page):
    """[{key, code, face, frame, land}] for every baked face, from the built page."""
    import asyncio
    from playwright.async_api import async_playwright
    async def go():
        async with async_playwright() as pw:
            br = await pw.chromium.launch(); pg = await br.new_page()
            await pg.goto(f'{page.resolve().as_uri()}?bake=*&lang=ko'); await pg.wait_for_function('window.__baked === true', timeout=120000)
            return await pg.evaluate("""window.__bakeList().map(([code, face]) => { const i = window.__faceInfo(code, face);
              return { key: code + (face === 'back' ? 'b' : ''), code, face, frame: (i.frame || '').split(' ')[0], base: i.base,
                       land: ['investigator', 'act', 'agenda'].includes(i.type) }; })""")
    return asyncio.run(go())

ALT = {'LocationBackST': 'LocationBack'}
_tpl = {}
def work(job):
    f, images = job
    cv2.setNumThreads(1)
    p = images / pathlib.Path(f['base']).name
    if not p.exists():  # the page may point at a stamped .png while --images holds the original .webp
        p = next(iter(sorted(images.glob(pathlib.Path(f['base']).stem + '.*'))), p)
    if not p.exists() or f['base'].startswith('plates/'): return f['key'], None
    if f['frame'] not in _tpl: _tpl[f['frame']] = template(f['frame'], f['land'])
    sc = scan(p, f['land'])
    try:
        cc, geo, col, shear = fit_one(_tpl[f['frame']], sc)
    except cv2.error:
        return f['key'], None
    # an unrevealed side may drop the subtitle ribbon and print the keyhole instead (02136b, 10636b):
    # whichever template the scan matches better is the frame it was printed on
    alt = ALT.get(f['frame'])
    if alt:  # decide on the SE pair: both drawn at the same resolution, so neither wins on sharpness alone
        try:
            se = {k: _tpl.setdefault(('se', k), template_se(k, f['land'])) for k in (f['frame'], alt)}
            if fit_one(se[alt], sc)[0] > fit_one(se[f['frame']], sc)[0]:
                if alt not in _tpl: _tpl[alt] = template(alt, f['land'])
                return f['key'], (*fit_one(_tpl[alt], sc), alt)
        except cv2.error:
            pass
    return f['key'], (cc, geo, col, shear)

def main():
    from multiprocessing import Pool
    ap = argparse.ArgumentParser()
    ap.add_argument('--page', type=pathlib.Path, default=HERE / 'build/index.html')
    ap.add_argument('--images', type=pathlib.Path, default=HERE / 'images', help='unstamped scans')
    ap.add_argument('--out', type=pathlib.Path, default=HERE / 'frames_fit.json')
    ap.add_argument('--jobs', type=int, default=8)
    ap.add_argument('codes', nargs='*', help='limit to these face keys (e.g. 10558 01016b)')
    a = ap.parse_args()
    faces = [f for f in faces_from_page(a.page) if (RES / f"AHLCG-{f['frame']}.jp2").exists()
             and (not a.codes or f['key'] in a.codes or f['code'] in a.codes)]
    print(f'{len(faces)} faces to fit', flush=True)
    with Pool(a.jobs) as pool:
        res = {}
        for i, (k, r) in enumerate(pool.imap_unordered(work, [(f, a.images) for f in faces], chunksize=8), 1):
            res[k] = r
            if i % 500 == 0: print(f'{i}/{len(faces)}', flush=True)
    old = json.loads(a.out.read_text()) if a.out.exists() else {}
    frames, faces_out, colors = old.get('frames', {}), old.get('faces', {}), old.get('color', {})
    by, swap = {}, old.get('frame', {})
    for f in faces:
        r = res.get(f['key'])
        swap.pop(f['key'], None)
        if r and len(r) == 5: swap[f['key']] = f['frame'] = r[4]
        if r and r[0] > 0.6 and r[3] < 0.03: by.setdefault(f['frame'], []).append((f['key'], r))
    for key, rows in sorted(by.items()):
        if not rows: continue
        if (len(rows) >= 3 and not a.codes) or key not in frames:  # a frame seen once or twice gets a provisional median; a --codes run never moves an existing one
            frames[key] = np.median([r[1] for _, r in rows], axis=0).round(4).tolist()
            colors[key] = np.median([r[2] for _, r in rows], axis=0).round(4).tolist()
        med = np.array(frames[key]); tol = np.array([0.02, 6, 0.015, 6])
        ok = [(k, r) for k, r in rows if (np.abs(np.array(r[1]) - med) <= tol).all()]
        for k, r in ok: faces_out[k] = [round(v, 3) for v in r[1]]
        print(f'{key}: {len(rows)} fitted, {len(ok)} kept; median {frames[key]} colour {colors[key]}')
    for f in faces:  # own fit failed or strayed: the frame's median
        if f['key'] not in faces_out and f['frame'] in frames: faces_out[f['key']] = frames[f['frame']]
    a.out.write_text(json.dumps({'frames': dict(sorted(frames.items())), 'color': dict(sorted(colors.items())),
                                 'faces': dict(sorted(faces_out.items())), 'frame': dict(sorted(swap.items()))}, separators=(',', ':')))
    print(f'wrote {a.out}: {len(frames)} frames, {len(faces_out)} faces, {len(swap)} printed on another frame: {" ".join(sorted(swap))}')

if __name__ == '__main__':
    main()
