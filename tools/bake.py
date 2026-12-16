#!/usr/bin/env python3
"""Screenshot composite faces from build/index.html into card images.

    .venv/bin/python tools/bake.py                      # every card the page can composite
    .venv/bin/python tools/bake.py 01016 01129:back     # just these faces
    .venv/bin/python tools/bake.py --format webp --png --force
    .venv/bin/python tools/bake.py --jobs 8             # tabs rendering at once (default: half the cores, max 8)

Faces render at 2x (750x1050; landscape 1050x750). Output: out/<lang>/cards/<code>[b].<format>.
Existing files are skipped unless --force, so an interrupted run resumes.

out/<lang>/manifest.json maps every written file to its card: code, face, type, name, frame variant,
base image, size and the fitted text sizes -- so later CLI steps (watermarking, export) can tell
which card a file is without parsing names. Entries are merged across runs."""
import argparse, asyncio, io, json, os, pathlib, sys, time
from concurrent.futures import ProcessPoolExecutor
from PIL import Image
from playwright.async_api import async_playwright

HERE = pathlib.Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument('faces', nargs='*', help='code or code:back (default: all)')
ap.add_argument('--page', type=pathlib.Path, default=HERE / 'build/index.html')
ap.add_argument('--out', type=pathlib.Path, default=HERE / 'out')
ap.add_argument('--lang', default='ko')
ap.add_argument('--format', choices=['avif', 'webp'], default='avif')
ap.add_argument('--quality', type=int, default=75)
ap.add_argument('--png', action='store_true', help='also write a PNG for review')
ap.add_argument('--force', action='store_true')
ap.add_argument('--jobs', type=int, default=min(8, max(1, (os.cpu_count() or 2) // 2)))
args = ap.parse_args()
dest = args.out / args.lang / 'cards'
dest.mkdir(parents=True, exist_ok=True)


def encode(png, target, quality, also_png):
    """Runs in a worker process so AVIF encoding overlaps the next render."""
    im = Image.open(io.BytesIO(png)).convert('RGB')
    im.save(target, quality=quality)
    if also_png:
        im.save(pathlib.Path(target).with_suffix('.png'))
    return list(im.size), pathlib.Path(target).stat().st_size


async def open_page(pw):
    # one browser per tab: tabs inside one browser share its compositor and stop scaling at ~4
    browser = await pw.chromium.launch()
    page = await browser.new_page(device_scale_factor=1)
    page.on('pageerror', lambda e: print('page error:', e, file=sys.stderr))
    await page.goto(f'{args.page.resolve().as_uri()}?bake=*&lang={args.lang}')
    await page.wait_for_function('window.__baked === true', timeout=120000)
    return page


async def main():
    loop = asyncio.get_running_loop()
    async with async_playwright() as pw:
        first = await open_page(pw)
        jobs = [(a.split(':')[0], 'back' if a.endswith(':back') else 'front') for a in args.faces] \
            or [tuple(j) for j in await first.evaluate('window.__bakeList()')]
        todo = [(code, face) for code, face in jobs
                if args.force or not (dest / f"{code}{'b' if face == 'back' else ''}.{args.format}").exists()]
        n = max(1, min(args.jobs, len(todo)))
        pages = [first] + list(await asyncio.gather(*(open_page(pw) for _ in range(n - 1))))
        mpath = dest.parent / 'manifest.json'
        manifest = json.loads(mpath.read_text()) if mpath.exists() else {}
        queue = iter(todo)  # shared by all tabs; next() is atomic between awaits
        t0, done, missing, seen = time.time(), [0], [], [0]

        async def worker(page, pool):
            for code, face in queue:
                seen[0] += 1
                if seen[0] % 100 == 0:
                    print(f'{seen[0]}/{len(todo)} ({done[0]} written, {time.time() - t0:.0f}s)', flush=True)
                name = code + ('b' if face == 'back' else '')
                target = dest / f'{name}.{args.format}'
                info = await page.evaluate('([c, f]) => window.__faceInfo(c, f)', [code, face])
                # base scan not downloaded (yet): skip rather than bake a black window. build/img -> --images folder
                base = HERE / 'build' / info['base'].replace('images/', 'img/', 1) if info['base'].startswith('images/') else HERE / info['base']
                if not base.exists():
                    missing.append(name); continue
                try:
                    fitted = await page.evaluate('([c, f]) => window.__bakeOne(c, f)', [code, face])
                    el = await page.query_selector('.bake-face .se')
                    if not el:
                        print(f'{name}: not composited, skipped'); continue
                    png = await el.screenshot(type='png')
                    size, nbytes = await loop.run_in_executor(pool, encode, png, str(target), args.quality, args.png)
                except Exception as e:  # one bad card must not stop a full run
                    print(f'{name}: failed: {e}', file=sys.stderr); continue
                manifest[target.name] = {'code': code, 'face': face, **info, 'size': size, 'fitted': fitted}
                done[0] += 1
                small = [f for f in fitted if f and float(f.split('px')[0]) < 10]
                if small or len(todo) <= 50:
                    print(f'{name} {size[0]}x{size[1]} {nbytes // 1024} KiB {fitted}')

        try:
            with ProcessPoolExecutor(n) as pool:
                await asyncio.gather(*(worker(p, pool) for p in pages))
        finally:  # keep what was written even on Ctrl-C
            mpath.write_text(json.dumps(dict(sorted(manifest.items())), ensure_ascii=False, indent=1))
        if missing:
            print(f'skipped {len(missing)} faces with no base image: {" ".join(missing[:20])}{" ..." if len(missing) > 20 else ""}')
        print(f'done: {done[0]} written of {len(todo)} faces ({len(jobs) - len(todo)} already there) in {time.time() - t0:.0f}s, {n} tabs')
        await asyncio.gather(*(p.context.browser.close() for p in pages))

if __name__ == "__main__":  # pool workers re-import this module
    asyncio.run(main())
