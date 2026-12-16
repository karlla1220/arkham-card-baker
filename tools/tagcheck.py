#!/usr/bin/env python3
"""Render every composite face of a built page and report markup that does not render as formatting:
literal tags left in visible text (an escaped "<b>"), and elements the browser does not know (a typo
like <blocquote> swallows its text).

    .venv/bin/python tools/tagcheck.py --page build/index.html --lang ko"""
import argparse, collections, pathlib
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument('--page', type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[1] / 'build/index.html')
ap.add_argument('--lang', default='ko')
args = ap.parse_args()

JS = r'''() => {
  const out = [], t = document.createElement('template');
  for (const [code, face] of window.__bakeList()) {
    t.innerHTML = seFace(code, { face });
    const w = document.createTreeWalker(t.content, NodeFilter.SHOW_TEXT);
    for (let n; (n = w.nextNode());) {
      const m = n.nodeValue.match(/<\/?[A-Za-z][^<>]{0,20}>/);
      if (m) out.push([code, face, 'literal', m[0], n.nodeValue.trim().slice(0, 60)]);
    }
    for (const el of t.content.querySelectorAll('*'))
      if (el instanceof HTMLUnknownElement && !el.namespaceURI.includes('svg'))
        out.push([code, face, 'unknown', '<' + el.localName + '>', (el.textContent || '').trim().slice(0, 60)]);
  }
  return out;
}'''

with sync_playwright() as pw:
    page = pw.chromium.launch().new_page()
    page.goto(f'{args.page.resolve().as_uri()}?bake=*&lang={args.lang}')
    page.wait_for_function('window.__baked === true', timeout=120000)
    hits = page.evaluate(JS)

by = collections.defaultdict(list)
for code, face, kind, tag, ctx in hits:
    by[(kind, tag.lower())].append(f'{code}{"b" if face == "back" else ""}')
for (kind, tag), faces in sorted(by.items()):
    print(f'{kind:8} {tag:14} {len(faces):4}  {" ".join(faces[:12])}{" ..." if len(faces) > 12 else ""}')
for code, face, kind, tag, ctx in hits[:40]:
    print(f'  {code}{"b" if face == "back" else ""} {tag}: {ctx}')
print(f'{len(hits)} problems')
