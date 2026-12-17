#!/usr/bin/env python3
"""Build the self-contained composite card page (`build/index.html`) from a translated card JSON.

    .venv/bin/python build.py --cards cards_ko.json

The page draws each card as: the printed English card (arkham.build scan) as the base, a blank
Strange Eons frame on top, then the translated text set in the frame's regions. `tools/bake.py`
screenshots it into images. Everything third-party comes from `vendor/` (see setup.sh) and is
embedded into the page, so `build/` is gitignored and must stay local.

Inputs
- `--cards`: ArkhamDB-style card list (`code`, `type_code`, `name`, `text`, `flavor`, `traits`,
  `back_*`, `subtype_code`, `faction*_code`, stats ...), already translated.
- `vendor/se`: sparse clone of the Strange Eons AHLCG plugin (frames, overlays, fonts).
- `vendor/arkhamcards`: ArkhamCards' `app.ttf/json`, `cost.ttf` (cost/level badge), IcoMoon maps
  (`coreset.json` ..., `tokens.json`) and `EncounterIcon.tsx` (encounter symbols, chaos tokens).
- `vendor/arkham`: icon fonts (`arkham.woff2`, `arkhamicons.woff2`, `arkhamslim.woff2`,
  `teutonic.woff2`) and stat/slot images, copied from an ArkhamHorror checkout.
- `fonts/`: the card-name face, `SandollChunNyonM-Regular.ttf` (default, bring your own) or
  `GyeonggiBatang-Regular.otf` (`--title-font GyeonggiBatang`, free public font), and `NotoSerifKR-Regular.ttf`
  and `-Bold.ttf` (wght 500/700 instances, made by setup.sh).
- `images/`: arkham.build `<code>.webp` scans (tools/fetch_images.py). `plates/`: clean plates for
  keys and enemy-locations (tools/plates.py).
"""
import base64
import io
import json
import os
import pathlib
import re

from fontTools import subset
from fontTools.ttLib import TTFont

HERE = pathlib.Path(__file__).resolve().parent
VENDOR = HERE / 'vendor'
OUT = pathlib.Path(os.environ.get('BUILD_DIR') or HERE / 'build')  # per-language test pages build side by side

FIELDS = [
    'code', 'name', 'real_name', 'subname', 'type_code', 'type_name', 'faction_code',
    'faction_name', 'faction2_code', 'cost', 'xp', 'text', 'real_text', 'flavor', 'traits',
    'real_traits', 'slot', 'real_slot', 'skill_willpower', 'skill_intellect', 'skill_combat',
    'skill_agility', 'skill_wild', 'health', 'sanity', 'health_per_investigator',
    'enemy_fight', 'enemy_evade', 'enemy_damage', 'enemy_horror', 'shroud', 'clues',
    'clues_fixed', 'victory', 'doom', 'illustrator', 'pack_name', 'position',
    'encounter_name', 'is_unique', 'back_text', 'back_flavor', 'back_name', 'subtype_code',
    'quantity', 'exceptional', 'permanent', 'stage', 'subtype_name', 'faction3_code', 'encounter_code', 'double_sided',
]
TEXT_FIELDS = ['name', 'subname', 'traits', 'text', 'flavor', 'back_name', 'back_text',
               'back_flavor', 'slot', 'type_name', 'faction_name', 'pack_name',
               'encounter_name', 'customization_text', 'customization_change']

# What the files say about themselves, plus what they do not (weights, hosting).
# `role` is where the page offers the font: 'title' (card names), 'body', or both.
# Only one title face goes into a page: --title-font.
KR_FONTS = {
    'SandollChunNyonM': {'label': '산돌천년 M', 'role': 'title',
                         'license': '산돌 상용 — 라이선스 구매 후 사용', 'weights': 'M', 'hosting': '로컬'},
    'GyeonggiBatang': {'label': '경기천년바탕', 'role': 'title',
                       'license': '경기도 공공 글꼴 — 무료, 상업 이용 가능', 'weights': 'Regular', 'hosting': '로컬'},
    'NotoSerifKR': {'label': '본명조 M', 'role': 'body',
                    'license': 'OFL 1.1 (Noto Serif KR = Source Han Serif K)', 'weights': '500 / 700', 'hosting': '로컬'},
}


def font_file(key: str) -> pathlib.Path:
    """fonts/<key>-Regular.ttf, or .otf when that is what the font ships as"""
    ttf = HERE / 'fonts' / f'{key}-Regular.ttf'
    return ttf if ttf.exists() else ttf.with_suffix('.otf')


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def woff2_subset(path: pathlib.Path, chars: set) -> bytes:
    font = TTFont(path)
    opts = subset.Options()
    opts.flavor = 'woff2'
    opts.layout_features = ['*']
    sub = subset.Subsetter(opts)
    sub.populate(unicodes=[ord(c) for c in chars])
    sub.subset(font)
    buf = io.BytesIO()
    font.flavor = 'woff2'
    font.save(buf)
    return buf.getvalue()


def card_chars(cards) -> set:
    chars = set()
    for c in cards:
        for k in TEXT_FIELDS:
            if isinstance(c.get(k), str):
                chars.update(c[k])
    return chars


# Official print-and-play frame layers (vendor/pnp, local only): 300 dpi against Strange Eons' 150 dpi
# templates, same artwork and placement. Used for the SE keys whose layer is the same design.
# Not here: player/seeker/asset (Arkham Nights promo frame), backs, enemy-b, scenario-b, asset-sub-b.
PNP_FRAMES = {
    'Enemy': 'encounter/enemy', 'Treachery': 'encounter/treachery', 'WeaknessTreachery': 'encounter/treachery-weakness',
    'Location': 'encounter/location', 'LocationST': 'encounter/location-sub', 'LocationBack': 'encounter/location-back',
    'Act': 'encounter/act', 'ActBack': 'encounter/act-back', 'Agenda': 'encounter/agenda', 'AgendaBack': 'encounter/agenda-back',
    'StoryChaosFull': 'encounter/scenario',
    'Asset-G': 'player/guardian/asset', 'Asset-GS': 'player/guardian/asset-sub', 'Asset-N': 'player/neutral/asset',
    'Asset-NS': 'player/neutral/asset-sub', 'Asset-WS': 'player/weakness/asset-sub',
    'Event-N': 'player/neutral/event', 'Event-V': 'player/survivor/event', 'Event-W': 'player/weakness/event',
    **{f'Investigator-{k}': f'investigator/{v}' for k, v in
       {'G': 'guardian', 'K': 'seeker', 'R': 'rogue', 'M': 'mystic', 'V': 'survivor'}.items()},
}
SE_RES = 'ArkhamHorrorLCG/ArkhamHorrorLCG/resources/ArkhamHorrorLCG'


def frame_rgba(key: str, se_root: pathlib.Path = HERE / 'vendor/se'):
    """The frame for an SE template key at 300 dpi including the 18/375 bleed (822x1122, landscape 1122x822):
    the PNP layer centred on the card when there is one, else the SE template scaled up."""
    from PIL import Image
    pnp = HERE / 'vendor/pnp' / f'{PNP_FRAMES.get(key, "-")}.png'
    se = Image.open(se_root / SE_RES / f'templates/AHLCG-{key}.jp2').convert('RGBA')
    size = (1122, 822) if se.width > se.height else (822, 1122)
    if not pnp.exists():
        return se.resize(size, Image.LANCZOS)
    im = Image.open(pnp).convert('RGBA')  # print bleed differs per source PDF (811-813 x 1121-1123, 747 x 1057)
    out = Image.new('RGBA', size, (0, 0, 0, 0))
    out.paste(im, ((size[0] - im.width) // 2, (size[1] - im.height) // 2))
    return out


def text_edges():
    """Parchment edge per text-box row for the event / skill / enemy frames, card px rows [y, left, right]: the run of
    light pixels through the card centre. Class frames share a shape, so they are pooled (median per row; a textured
    frame's noise drops out); weakness frames get their own. Rows narrower than 60% of the widest (the 약점 band
    crossing the centre) are left out, the page interpolates over them."""
    import numpy as np
    from PIL import Image
    def rows(key, y0, y1, light=160):
        a = np.asarray(frame_rgba(key).resize((411, 561), Image.LANCZOS)).astype(int)[18:543, 18:393]
        paper = (a[..., 3] > 200) & (a[..., :3].mean(-1) > light)
        out = {}
        for y in range(y0, y1, 3):
            row = paper[y]
            if not row[187]: continue
            l = r = 187
            while l > 0 and row[l - 1]: l -= 1
            while r < 374 and row[r + 1]: r += 1
            out[y] = (l, r)
        return out
    # player text boxes sit low on the card, an enemy's in its top half; the enemy parchment darkens towards its rim,
    # so a lower brightness keeps that rim (at 160 the box lost 10-20px a side)
    low, high = (300, 506), (100, 300, 120)
    groups = {'Event': ([f'Event-{f}' for f in 'GKRMVND'], low), 'Event-W': (['Event-W'], low),
              'Skill': ([f'Skill-{f}' for f in 'GKRMVN'], low), 'Skill-W': (['Skill-W'], low),
              'Enemy': (['Enemy', 'EnemyST'], high), 'WeaknessEnemy': (['WeaknessEnemy'], high[:2])}  # white: 160 is right
    res = {}
    for name, (keys, span) in groups.items():
        per = [rows(k, *span) for k in keys]
        ys = sorted({y for r in per for y in r})
        pts = []
        for y in ys:
            v = [r[y] for r in per if y in r]
            if len(v) * 2 < len(per): continue
            pts.append([y, float(np.median([x[0] for x in v])), float(np.median([x[1] for x in v]))])
        wmax = max(r - l for _, l, r in pts)
        pts = [q for q in pts if q[2] - q[1] >= 0.6 * wmax]
        # over 5 rows: the running median, so a stray dark speck in the parchment does not dent the text; the enemy
        # bowl takes the narrowest instead, as its side stars reach in for only 2-3 rows (y 223-229) and a median drops them
        pick = (max, min) if name.endswith('Enemy') else (np.median, np.median)
        sm = []
        for i, (y, l, r) in enumerate(pts):
            w = pts[max(0, i - 2): i + 3]
            sm.append([y, round(float(pick[0]([q[1] for q in w]))), round(float(pick[1]([q[2] for q in w])))])
        res[name] = sm
    return res


def se_assets(se_root: pathlib.Path):
    """Blank frames, overlays and fonts from the Strange Eons plugin, as data URIs."""
    from PIL import Image

    res = se_root / 'ArkhamHorrorLCG/ArkhamHorrorLCG/resources/ArkhamHorrorLCG'

    # Encoding ~160 frames was most of a build (method 6: ~0.9 s each), so the URIs are cached on disk (build/.cache,
    # gitignored, shared by every BUILD_DIR) and re-encoded only when the source file or a setting changes.
    # quality 95 / method 2: ~45x faster to encode than 82 / 6 and sharper (PSNR 37.9 vs 35.2 dB), ~2x the bytes.
    quality, method = 95, 2
    cache_file = HERE / 'build/.cache/se_assets.json'
    try:
        cache = json.loads(cache_file.read_text())
    except (OSError, ValueError):
        cache = {}
    loaded, used = set(cache), {}

    def webp(path: pathlib.Path, size=None) -> str:
        st = path.stat()
        key = f'{path}|{st.st_mtime_ns}|{st.st_size}|{size}|{quality}|{method}'
        if key not in cache:
            im = Image.open(path).convert('RGBA')
            if size:
                im = im.resize(size, Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, 'WEBP', quality=quality, method=method)
            cache[key] = 'data:image/webp;base64,' + b64(buf.getvalue())
        used[key] = cache[key]
        return used[key]

    out = {}
    for f in 'GKRMVN':
        for kind in ['Asset', 'Event', 'Skill']:
            out[f'{kind}-{f}'] = webp(res / f'templates/AHLCG-{kind}-{f}.jp2')
        out[f'Asset-{f}S'] = webp(res / f'templates/AHLCG-Asset-{f}S.jp2')
        out[f'SkillBox-{f}'] = webp(res / f'overlays/AHLCG-SkillBox-{f}.png', (144, 88))
        for lv in range(6):
            out[f'LevelCircle-{f}-{lv}'] = webp(res / f'overlays/AHLCG-LevelCircle-{f}-{lv}.png', (120, 120))
    for lv in range(6):
        out[f'LevelCircle-Skill-{lv}'] = webp(res / f'overlays/AHLCG-LevelCircle-Skill-{lv}.png', (120, 120))
    for s in 'WICAD':
        out[f'SkillIcon-{s}'] = webp(res / f'overlays/AHLCG-SkillIcon-{s}.png', (52, 52))
    for s in ['1 Hand', '2 Hands', '1 Arcane', '2 Arcane', 'Accessory', 'Ally', 'Body', 'Tarot']:
        out[f'Slot-{s}'] = webp(res / f'overlays/AHLCG-Slot-{s}.png', (104, 104))
    for f in 'GKRMVN':
        out[f'Investigator-{f}'] = webp(res / f'templates/AHLCG-Investigator-{f}.jp2')
        out[f'InvestigatorBack-{f}'] = webp(res / f'templates/AHLCG-InvestigatorBack-{f}.jp2')
        out[f'Investigator-{f}P'] = webp(res / f'templates/AHLCG-Investigator-{f}P.jp2')  # parallel investigators (90xxx)
        out[f'InvestigatorBack-{f}P'] = webp(res / f'templates/AHLCG-InvestigatorBack-{f}P.jp2')
    # D = multiclass (gold), W = weakness (black and white)
    for k in ['Asset-D', 'Asset-DS', 'Event-D', 'Asset-W', 'Asset-WS', 'Event-W', 'Skill-W']:
        out[k] = webp(res / f'templates/AHLCG-{k}.jp2')
    for f in 'DW':
        out[f'SkillBox-{f}'] = webp(res / f'overlays/AHLCG-SkillBox-{f}.png', (144, 88))
    for lv in range(6):
        out[f'LevelCircle-D-{lv}'] = webp(res / f'overlays/AHLCG-LevelCircle-D-{lv}.png', (120, 120))
    out['LevelCircle-W-None'] = webp(res / 'overlays/AHLCG-LevelCircle-W-None.png', (120, 120))
    for k in PNP_FRAMES:  # 300 dpi official layers replace the 150 dpi SE templates
        if k in out and (HERE / 'vendor/pnp' / f'{PNP_FRAMES[k]}.png').exists():
            pnp = HERE / 'vendor/pnp' / f'{PNP_FRAMES[k]}.png'
            st = pnp.stat()
            key = f'{pnp}|{st.st_mtime_ns}|{st.st_size}|pnp:{k}|{quality}|{method}'
            if key not in cache:
                buf = io.BytesIO(); frame_rgba(k, se_root).save(buf, 'WEBP', quality=quality, method=method)
                cache[key] = 'data:image/webp;base64,' + b64(buf.getvalue())
            out[k] = used[key] = cache[key]
    out['EncounterFrame'] = webp(res / 'overlays/AHLCG-EncounterFrame.png')  # '( icon )' with speed lines, scenario cards
    for k in ['Enemy', 'EnemyST', 'Treachery', 'Location', 'LocationST', 'LocationBack', 'LocationBackST',
              'PlayerBack', 'EncounterBack', 'WeaknessEnemy', 'WeaknessTreachery',
              'Act', 'ActBack', 'Agenda', 'AgendaBack', 'Story', 'StoryChaosFull', 'AgendaFrontPortrait', 'AgendaPortrait']:
        out[k] = webp(res / f'templates/AHLCG-{k}.jp2')
    out['StaminaBase'] = webp(res / 'overlays/AHLCG-StaminaBase.png', (62, 78))
    out['SanityBase'] = webp(res / 'overlays/AHLCG-SanityBase.png', (86, 72))
    if used.keys() != loaded:  # anything new encoded, or stale entries to drop
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(used))

    ascii_chars = set(chr(c) for c in range(32, 127))
    fonts = {
        'Arkhamic': woff2_subset(res / 'fonts/Arkhamic.ttf', ascii_chars),
        'Bolton': woff2_subset(res / 'fonts/Bolton.ttf', ascii_chars),
        # the plugin's card-text icon font: the printed glyphs (elder sign, reaction, action ...) at their printed size
        'AHLCGSymbol': woff2_subset(res / 'fonts/AHLCGSymbol.ttf', set('nfrwica?GKRMVETSCALDUHp#12345')),
    }
    return out, {k: b64(v) for k, v in fonts.items()}


AC_LEVELS = ['none', '0', '1', '2', '3', '4', '5']


def ac_assets(ac_root: pathlib.Path):
    """ArkhamCards' cost/level badge: the level_N / inverted_level_N glyphs of its IcoMoon `app` font and
    its `cost` digit font. The repo has no LICENSE, so these only go into the local (gitignored) build."""
    icons = {i['properties']['name']: i['properties']['code']
             for i in json.loads((ac_root / 'app.json').read_text())['icons']}
    glyphs = {f'{p}level_{n}': icons[f'{p}level_{n}'] for p in ('', 'inverted_') for n in AC_LEVELS}
    app = woff2_subset(ac_root / 'app.ttf', {chr(c) for c in glyphs.values()})
    cost = woff2_subset(ac_root / 'cost.ttf', set('0123456789X-*'))
    return {k: f'{v:x}' for k, v in glyphs.items()}, {'App': b64(app), 'Cost': b64(cost)}


ENC_FONT = {  # EncounterIcon.tsx method -> IcoMoon map
    'agesIcon': 'ages', 'aliceIcon': 'alice', 'bloodIcon': 'blood', 'carcosaIcon': 'carcosa',
    'circleIcon': 'circle', 'circusExMortisIcon': 'circusexmortis', 'core2026Icon': 'core_2026',
    'coreIcon': 'coreset', 'cyclopeanIcon': 'cyclopean', 'darkMatterIcon': 'dark_matter',
    'dreamIcon': 'dreameaters', 'drownedIcon': 'drowned', 'dunwichIcon': 'dunwich', 'edgeIcon': 'edge',
    'forgottenIcon': 'forgotten', 'hemlockIcon': 'hemlock', 'innsmouthIcon': 'innsmouth', 'ozIcon': 'oz',
    'scarletIcon': 'scarlet', 'standaloneIcon': 'standalone',
}
# ArkhamCards' ChaosToken.tsx: radial gradient, then glyph layers in order
TOKEN_GRAD = {'default': [(60, '#FFFBF2'), (100, '#D6CFB9')], 'auto_fail': [(75, '#8D181E'), (100, '#6A0B10')],
              'elder_sign': [(0, '#33A1FB'), (50, '#3C8AC9'), (100, '#457398')], 'bless': [(25, '#9C702A'), (100, '#695823')],
              'curse': [(25, '#362330'), (100, '#3B224A')], 'frost': [(66, '#3D3A63'), (100, '#495483')]}
TOKEN_LAYERS = {
    **{k: [(f'token_{"symbol" if k == "skull" else k}_fill', c), (f'token_{k}_overlay', '#E6E1D3'), (f'token_{k}_highlight', '#FFFBF2')]
       for k, c in [('skull', '#552D2D'), ('cultist', '#314629'), ('tablet', '#294146'), ('elder_thing', '#442946')]},
    'auto_fail': [('token_auto_fail_overlay', '#E6E1D3'), ('token_auto_fail_highlight', '#8D181E')],
    'elder_sign': [('token_elder_sign_overlay', '#E6E1D3'), ('token_elder_sign_fill', '#427DAD'), ('token_elder_sign_highlight', '#E6E1D3')],
    'frost': [('token_number_fill', '#3D3A63'), ('token_frost_overlay', '#E6E1D3'), ('token_frost_highlight', '#FFFBF2')],
    'bless': [('token_bless_fill', '#9D702A'), ('token_bless_overlay', '#E6E1D3')],
    'curse': [('token_curse_fill', '#35232F'), ('token_curse_overlay', '#E6E1D3')],
}


def ac_icons(enc_root: pathlib.Path, encounter_codes: set[str]):
    """Transparent SVGs from ArkhamCards' IcoMoon maps: {encounter_code: svg}, {token: svg}."""
    maps = {}
    def glyph(font: str, name: str):
        if font not in maps:
            f = enc_root / f'{font}.json'
            maps[font] = {i['properties']['name']: i['icon'] for i in json.loads(f.read_text())['icons']} if f.exists() else {}
        return maps[font].get(name)
    # EncounterIcon.tsx: runs of `case 'x':` then `return this.fooIcon('name' | encounter_code, ...)`
    route, cases = {}, []
    for line in (enc_root / 'EncounterIcon.tsx').read_text().splitlines():
        if m := re.match(r"\s*case '([^']+)':", line):
            cases.append(m.group(1))
        elif m := re.match(r"\s*return this\.(\w+)\(('([^']+)'|encounter_code)", line):
            for c in cases:
                route.setdefault(c, (ENC_FONT.get(m.group(1)), m.group(3) or c))
            cases = []
        elif line.strip() and not line.strip().startswith('//'):
            cases = []
    enc = {}
    for code in sorted(encounter_codes):
        font, name = route.get(code, (None, None))
        g = font and glyph(font, name)
        if g:
            w = g.get('width', 1024)
            enc[code] = f'<svg viewBox="0 0 {w} 1024" fill="currentColor">' + ''.join(f'<path d="{d}"/>' for d in g['paths']) + '</svg>'
    # inline text icons ArkhamCards draws from its blood set: [codex] (Hemlock Vale), [day]/[night], [seal_a..e], [blood]
    # as Strange Eons sets them: [codex] and the seals are AHLCGSymbol glyphs, day / night / blood small PNGs on the
    # baseline (AHLCG-Game.settings: Codex '#', Seal1-5 '1'-'5', <image ...AHLCG-Day.png 0.08in 0.08in baseline>);
    # ArkhamCards' vectors only where the plugin has nothing
    se_sym = {'codex': '#', **{f'seal_{x}': str(i) for i, x in enumerate('abcde', 1)}}
    se_png = VENDOR / 'se' / SE_RES / 'icons'
    for name in ('codex', 'blood', 'day', 'night', *(f'seal_{x}' for x in 'abcde')):
        png = se_png / f'AHLCG-{name.capitalize()}.png'
        if name in se_sym:
            enc[f'icon:{name}'] = f'<i class="sesym">{se_sym[name]}</i>'
        elif png.exists():
            from PIL import Image
            buf = io.BytesIO(); Image.open(png).convert('RGBA').resize((64, 64), Image.LANCZOS).save(buf, 'PNG')
            enc[f'icon:{name}'] = f'<img alt="" src="data:image/png;base64,{b64(buf.getvalue())}">'
        elif g := glyph('blood', name):
            enc[f'icon:{name}'] = f'<svg viewBox="0 0 {g.get("width", 1024)} 1024" fill="currentColor">' + ''.join(f'<path d="{d}"/>' for d in g['paths']) + '</svg>'
    tok = {}
    for k, layers in TOKEN_LAYERS.items():
        stops = ''.join(f'<stop offset="{o}%" stop-color="{c}"/>' for o, c in TOKEN_GRAD.get(k, TOKEN_GRAD['default']))
        body = ''.join(''.join(f'<path fill="{c}" d="{d}"/>' for d in (glyph('tokens', n) or {}).get('paths', [])) for n, c in layers)
        tok[k] = (f'<svg viewBox="0 0 1024 1024"><defs><radialGradient id="tg-{k}">{stops}</radialGradient></defs>'
                  f'<circle cx="512" cy="512" r="512" fill="url(#tg-{k})"/>{body}</svg>')
    return enc, tok


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--cards', required=True, type=pathlib.Path, help='translated card JSON (list)')
    ap.add_argument('--lang', default='ko', help='language code the page renders as (ko: Korean typography)')
    ap.add_argument('--codes', help='comma-separated subset of codes (default: every card)')
    ap.add_argument('--title-font', default='SandollChunNyonM',
                    choices=[k for k, v in KR_FONTS.items() if v['role'] == 'title'],
                    help='face for card names, the only title face embedded (default: SandollChunNyonM)')
    ap.add_argument('--images', type=pathlib.Path, default=HERE / 'images', help='folder of <code>.{webp,png} scans (default: images/)')
    args = ap.parse_args()

    cards = json.loads(args.cards.read_text())
    cards = cards if isinstance(cards, list) else list(cards.values())
    if args.codes:
        want = set(args.codes.split(','))
        cards = [c for c in cards if c['code'] in want]
    picked = {c['code']: {k: c[k] for k in FIELDS if k in c} for c in cards}
    # English trait -> translated trait, learned from the JSON's own real_traits/traits pairs (most
    # common rendering wins); fixes [[Cultist]] left untranslated inside rules text
    import collections
    pairs = collections.defaultdict(collections.Counter)
    for c in cards:
        en = [t.strip() for t in (c.get('real_traits') or '').split('.') if t.strip()]
        tr = [t.strip() for t in (c.get('traits') or '').split('.') if t.strip()]
        if len(en) == len(tr):
            for a, b in zip(en, tr):
                if a != b and not re.search('[A-Za-z]', b):
                    pairs[a.lower()][b] += 1
    trait_map = {a: v.most_common(1)[0][0] for a, v in pairs.items()}
    # the curated BGTrans glossary wins: the JSON's own pairs carry its inconsistencies
    # (hazard -> 위기 / 두려움). List entries: first element is the settled term.
    glossary = VENDOR / 'bgtrans/traits.json'
    if glossary.exists():
        for e in json.loads(glossary.read_text()):
            ko = (e.get('translations') or {}).get(args.lang)
            ko = ko[0] if isinstance(ko, list) and ko else ko
            if isinstance(ko, str) and ko and ko != '__CURATED__':
                trait_map[e['source_text'].lower()] = ko
        # trait line: when every English trait has a glossary term, print the glossary's terms
        gl = {e['source_text'].lower(): e for e in json.loads(glossary.read_text())}
        fixed = 0
        for code, c in picked.items():
            en = [t.strip() for t in (c.get('real_traits') or '').split('.') if t.strip()]
            tr = [t.strip() for t in (c.get('traits') or '').split('.') if t.strip()]
            # same number of traits only: a longer translated line may hold one the English lacks (01139)
            if en and len(en) == len(tr) and all(t.lower() in gl and t.lower() in trait_map for t in en):
                norm = ''.join(f'{trait_map[t.lower()]}. ' for t in en).strip()
                if norm != (c.get('traits') or '').strip():
                    c['traits'] = norm; fixed += 1
        print(f'trait lines normalised to the BGTrans glossary: {fixed}')
    # the page keeps an "en" slot for fallbacks; the translated set doubles for it
    data = {args.lang: picked, 'en': picked}

    template = (HERE / 'template.html').read_text()
    page_chars = card_chars(cards) | set(re.sub(r'[\x00-\x7f]', '', template)) | set(chr(c) for c in range(32, 127))
    page_chars |= set(json.dumps(KR_FONTS, ensure_ascii=False))

    kr_fonts = {}
    for key in [k for k, v in KR_FONTS.items() if v['role'] != 'title' or k == args.title_font]:
        path = font_file(key)
        if path.exists():
            kr_fonts[key] = b64(woff2_subset(path, page_chars))
        else:
            print(f'warning: fonts/{key}-Regular.ttf/.otf missing')

    ark = VENDOR / 'arkham'
    images = {
        'health': b64((ark / 'health.png').read_bytes()),
        'sanity': b64((ark / 'horror.png').read_bytes()),
        **{f'slot_{n}': b64((ark / 'slots' / f'{n}.png').read_bytes())
           for n in ['hand', 'double-hand', 'arcane', 'accessory', 'body', 'ally', 'tarot']},
    }
    se, se_fonts = se_assets(VENDOR / 'se')
    ac, ac_fonts = ac_assets(VENDOR / 'arkhamcards')
    enc_svg, tok_svg = ac_icons(VENDOR / 'arkhamcards', {c.get('encounter_code') for c in cards if c.get('encounter_code')})
    plates = {f.stem: 'data:image/webp;base64,' + b64(f.read_bytes()) for f in sorted((HERE / 'plates').glob('*.webp'))}

    OUT.mkdir(parents=True, exist_ok=True)
    img_link = OUT / 'img'
    if img_link.is_symlink():
        img_link.unlink()
    img_link.symlink_to(os.path.relpath(args.images.resolve(), OUT))

    html = template
    html = html.replace('%%PLATES%%', json.dumps(plates))
    frames = json.loads((HERE / 'frames.json').read_text()) if (HERE / 'frames.json').exists() else {}
    # "skip_encounter_sets": ["11", ...] -> 'skip' for every encounter card (and its back) of those code prefixes
    enc_types = {'enemy', 'location', 'treachery', 'act', 'agenda', 'scenario', 'story', 'key', 'enemy_location'}
    for pre in frames.pop('skip_encounter_sets', []):
        for c in cards:
            if c['code'].startswith(pre) and (c.get('type_code') in enc_types or c.get('faction_code') == 'mythos'):
                frames[c['code']] = 'skip'  # over any other layout: the whole set stays uncomposited
    html = html.replace('%%FRAMES%%', json.dumps({k: v for k, v in frames.items() if not k.startswith('_')}))
    swaps = HERE / 'image_swaps.json'  # tools/linkcheck.py
    html = html.replace('%%IMG_SWAP%%', swaps.read_text() if swaps.exists() else '{}')
    img_ext = {f.stem: f.suffix for f in sorted(args.images.iterdir())
               if f.suffix.lower() in ('.png', '.jpg', '.jpeg', '.avif') and not f.name.startswith('.')}
    html = html.replace('%%IMG_EXT%%', json.dumps(img_ext))
    html = html.replace('%%IMG_LOCAL%%', json.dumps('img/'))
    fit = HERE / 'frames_fit.json'  # tools/framefit.py: scan-to-frame geometry per face, frame colour
    html = html.replace('%%FRAME_FIT%%', fit.read_text() if fit.exists() else '{}')
    html = html.replace('%%FRAME_EDGES%%', json.dumps(text_edges(), separators=(',', ':')))
    html = html.replace('%%ENC_SVG%%', json.dumps(enc_svg)).replace('%%TOKEN_SVG%%', json.dumps(tok_svg))
    for key, name in [('FONT_ARKHAM', 'arkham'), ('FONT_ARKHAMICONS', 'arkhamicons'),
                      ('FONT_ARKHAMSLIM', 'arkhamslim'), ('FONT_TEUTONIC', 'teutonic')]:
        html = html.replace(f'%%{key}%%', b64((ark / f'{name}.woff2').read_bytes()))
    kr_css = '\n'.join(
        f'@font-face {{ font-family: "KR {k}"; src: url(data:font/woff2;base64,{v}) format("woff2"); }}'
        for k, v in kr_fonts.items())
    for k in kr_fonts:  # a real Bold for keywords, when fonts/<Key>-Bold.ttf exists
        bold = HERE / 'fonts' / f'{k}-Bold.ttf'
        if bold.exists():
            kr_css += (f'\n@font-face {{ font-family: "KR {k}"; font-weight: 700; '
                       f'src: url(data:font/woff2;base64,{b64(woff2_subset(bold, page_chars))}) format("woff2"); }}')
    kr_css += ''.join(
        f'\n@font-face {{ font-family: "AC {k}"; src: url(data:font/woff2;base64,{v}) format("woff2"); }}'
        for k, v in ac_fonts.items())
    se_css = '\n'.join(
        f'@font-face {{ font-family: "SE {k}"; src: url(data:font/woff2;base64,{v}) format("woff2"); }}'
        for k, v in se_fonts.items())
    # other languages: the plugin's body face (NimbusRomNo9, the printed Times-style text) and a CJK serif, embedded --
    # a file:// page cannot load the Google Fonts stylesheet (blocked by ORB), so those families never arrive
    if args.lang != 'ko':
        sef = VENDOR / 'se/ArkhamHorrorLCG/ArkhamHorrorLCG/resources/ArkhamHorrorLCG/fonts'
        extra = [('SE Arkhamic', sef / 'Arkhamic.ttf', '400', 'normal')]  # again, with accents (é, ß, ñ)
        extra += [('SE Nimbus', sef / f'NimbusRomNo9L-{n}.otf', w, st)
                  for n, w, st in [('Reg', '400', 'normal'), ('Med', '700', 'normal'), ('RegIta', '400', 'italic'), ('MedIta', '700', 'italic')]]
        cjk = {'zh': 'TC', 'zh-cn': 'SC'}.get(args.lang)  # fonts/NotoSerif{TC,SC}-VF.ttf (OFL, google/fonts)
        if cjk and (HERE / f'fonts/NotoSerif{cjk}-VF.ttf').exists():
            extra.append((f'Noto Serif {cjk}', HERE / f'fonts/NotoSerif{cjk}-VF.ttf', '200 900', 'normal'))
        se_css += ''.join(
            f'\n@font-face {{ font-family: "{fam}"; font-weight: {w}; font-style: {st}; '
            f'src: url(data:font/woff2;base64,{b64(woff2_subset(path, page_chars))}) format("woff2"); }}'
            for fam, path, w, st in extra)
    html = html.replace('/*%%FONT_FACES%%*/', kr_css + '\n' + se_css)
    html = html.replace('%%TRAIT_MAP%%', json.dumps(trait_map, ensure_ascii=False))
    html = html.replace('%%CARD_DATA%%', json.dumps(data, ensure_ascii=False))
    html = html.replace('%%COVERAGE%%', '[]')
    html = html.replace('%%IMAGES%%', json.dumps(images))
    html = html.replace('%%SE%%', json.dumps(se))
    html = html.replace('%%AC%%', json.dumps(ac))
    # the page picks its title/body faces from this list; empty = no title face
    font_stats = [{'key': k, **KR_FONTS[k], 'full': font_file(k).stat().st_size,
                   'koSubset': len(v) * 3 // 4, 'chars': len(page_chars), 'missing': ''}
                  for k, v in kr_fonts.items() if k in KR_FONTS]
    html = html.replace('%%TITLE_FONT%%', args.title_font)
    html = html.replace('%%FONT_STATS%%', json.dumps(font_stats, ensure_ascii=False))
    html = html.replace('%%KR_CHAR_COUNT%%', str(len(page_chars)))
    (OUT / 'index.html').write_text(html)
    print(f'wrote {OUT / "index.html"} ({len(html) // 1024} KiB, {len(picked)} cards, '
          f'{len(plates)} plates, {len(enc_svg)} encounter icons; KR fonts: {", ".join(kr_fonts) or "none"})')


if __name__ == '__main__':
    main()
