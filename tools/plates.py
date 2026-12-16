"""Clean plates for cards without a Strange Eons frame (keys, enemy-locations): the original with
its English text inpainted away, for the page to set the translated text on.
usage: tools/plates.py <cards.json> [images dir, default images/] [out dir, default plates/]
Picks every key / enemy_location card whose arkham.build scan (<code>.webp) is present."""
import sys, pathlib, json
import numpy as np, cv2
from PIL import Image

# text areas in 375x525 card space
REGIONS = {
    'key': [(324, 47, 42, 13), (16, 304, 343, 136), (104, 458, 172, 22), (122, 488, 132, 14)],
    'enemy_location': [(86, 0, 204, 28), (131, 336, 113, 12), (116, 355, 148, 16), (8, 370, 364, 136)],  # body avoids the shroud / clue circles
}
HERE = pathlib.Path(__file__).resolve().parents[1]
cards = json.loads(pathlib.Path(sys.argv[1]).read_text())
cards = cards if isinstance(cards, list) else list(cards.values())
src = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / 'images'
out = pathlib.Path(sys.argv[3]) if len(sys.argv) > 3 else HERE / 'plates'
out.mkdir(parents=True, exist_ok=True)
sw = HERE / 'image_swaps.json'  # tools/linkcheck.py: linked pairs named the other way round
swap = json.loads(sw.read_text()) if sw.exists() else {}
for c in cards:
    code, kind = c['code'], c['type_code']
    scan = src / f'{swap.get(code, code)}.webp'
    if kind not in REGIONS or not scan.exists():
        continue
    im = cv2.cvtColor(np.array(Image.open(scan).convert('RGB').resize((750, 1050), Image.LANCZOS)), cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    bg = cv2.medianBlur(gray, 31)                      # local paper tone, text filtered out
    mask = np.zeros_like(gray)
    for x, y, w, h in REGIONS[kind]:
        X, Y, W, H = x * 2, y * 2, w * 2, h * 2
        sub = (gray[Y:Y + H, X:X + W].astype(int) < bg[Y:Y + H, X:X + W].astype(int) - 28).astype(np.uint8) * 255
        mask[Y:Y + H, X:X + W] = sub
    mask = cv2.dilate(mask, np.ones((5, 5), np.uint8))
    clean = cv2.inpaint(im, mask, 6, cv2.INPAINT_TELEA)
    Image.fromarray(cv2.cvtColor(clean, cv2.COLOR_BGR2RGB)).save(out / f'{code}.webp', quality=88)
    print(code, kind, int(mask.mean() / 2.55), '% masked')
