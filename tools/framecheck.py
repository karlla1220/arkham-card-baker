#!/usr/bin/env python3
"""Is each single-line text box (name, subtitle, type tab, weakness band) centred in its frame?

    .venv/bin/python tools/framecheck.py build/index.html /tmp/fc 01016 01129:back ...

Frame-based, no original scan involved: each face is rendered with and without text, the band
interior is the run of similar pixels around the text on the text-free render, and every box is
filled with the same reference string so frames compare like for like. Prints the gaps above and
below the ink and the centre offset (+ = text sits low). Compare a frame with its siblings; the
Hangul reference sits ~1-2px low everywhere, which matches the official cards.
Writes the rendered faces (with text) to the given folder."""
import sys, io, asyncio, pathlib, numpy as np
from PIL import Image
from playwright.async_api import async_playwright
page_path, out = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]); out.mkdir(exist_ok=True)
HIDE = '.se-stage > :is(.se-name,.se-sub,.se-label,.se-body,.se-vrail,.se-cost){visibility:hidden !important}'
def run(col, y, light):
    if not light(col[y]): return None
    a = y
    while a > 0 and light(col[a - 1]): a -= 1
    b = y
    while b < len(col) - 1 and light(col[b + 1]): b += 1
    return a, b
async def main():
    async with async_playwright() as pw:
        br = await pw.chromium.launch(); p = await br.new_page()
        for arg in sys.argv[3:]:
            code, face = (arg.split(':') + ['front'])[:2]
            await p.goto(f'{page_path.as_uri()}?bake={code}&face={face}&lang=ko'); await p.wait_for_function('window.__baked === true')
            el = await p.query_selector('.bake-face .se')
            boxes = await p.eval_on_selector_all('.se-stage > :is(.se-name,.se-sub,.se-label)',
                'els => els.map(e => [e.className, e.textContent.trim(), ["left","top","width","height"].map(k => parseFloat(e.style[k]))])')
            land = await p.eval_on_selector('.bake-face .se', 'e => e.classList.contains("land")')
            W, H = (1050, 750) if land else (750, 1050)
            A = Image.open(io.BytesIO(await el.screenshot())).convert('RGB').resize((W, H)); A.save(out / f'{code}{"b" if face=="back" else ""}.png')
            a = np.asarray(A.convert('L'), np.int16)
            await p.add_style_tag(content=HIDE)
            N = Image.open(io.BytesIO(await el.screenshot())).convert('RGB').resize((W, H))
            n = np.asarray(N.convert('L'), np.int16)
            ref = np.median(n, axis=None)
            for bi, (cls, txt, (x, y, w, h)) in enumerate(boxes):
                X0, Y0, X1, Y1 = int((x - 4) * 2), int((y - 8) * 2), int((x + w + 4) * 2), int((y + h + 8) * 2)
                X0, Y0 = max(0, X0), max(0, Y0)
                # only this box's text visible
                await p.evaluate('i => { const els = [...document.querySelectorAll(".se-stage > :is(.se-name,.se-sub,.se-label)")]; els.forEach((e, k) => e.style.setProperty("visibility", k === i ? "visible" : "hidden", "important")); const t = els[i].querySelector("span") || els[i]; if (!t.dataset.orig) { t.dataset.orig = t.textContent; } t.textContent = "한글표본"; }', bi)
                one = np.asarray(Image.open(io.BytesIO(await el.screenshot())).convert('L').resize((W, H)), np.int16)
                m = np.abs(one - n)[Y0:Y1, X0:X1] > 60
                ys, xs = np.where(m)
                if not len(ys): continue
                iy0, iy1 = ys.min() + Y0, ys.max() + Y0; ix = int(np.median(xs)) + X0; cy = (iy0 + iy1) // 2
                # light run on the text-free render along a few columns around the ink centre
                res = []
                for dx in (-20, -10, 0, 10, 20):
                    col = n[:, min(W - 1, max(0, ix + dx))]; bg = col[cy]
                    r = run(col, cy, lambda v: abs(int(v) - int(bg)) < 38)
                    if r: res.append(r)
                if not res: print(f'{code}{face[0]} {cls:20} {txt[:10]:10} no band'); continue
                ba = int(np.median([r[0] for r in res])); bb = int(np.median([r[1] for r in res]))
                print(f'{code}{"b" if face=="back" else " "} {cls:20} {txt[:10]:10} band y {ba/2:.1f}-{bb/2:.1f} (h {(bb-ba)/2:.1f})  ink y {iy0/2:.1f}-{iy1/2:.1f}  top gap {(iy0-ba)/2:+.1f}  bottom gap {(bb-iy1)/2:+.1f}  centre off {((iy0+iy1)-(ba+bb))/4:+.1f}')
        await br.close()
asyncio.run(main())
