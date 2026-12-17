#!/usr/bin/env bash
# Full bake: images/ -> build/index.html -> frames_fit.json -> out/. Asks before each step that would redo
# or overwrite work; Enter takes the default in [].
# Env: CODES=01016,10558 (build only these cards), IMG=<scan dir>, OUT=<dir>, TITLE_FONT=GyeonggiBatang,
#      YES=1 (answer yes to everything),
#      no terminal (cron, pipe): every question takes its default.
set -euo pipefail
cd "$(dirname "$0")"
PY=.venv/bin/python
JOBS=$(( $(sysctl -n hw.ncpu 2>/dev/null || nproc) - 1 ))
KEEP=$(command -v caffeinate >/dev/null && echo "caffeinate -i" || true)  # macOS: don't sleep mid-run
IMG=${IMG:-images}; OUT=${OUT:-out}

ask() {  # ask "question" y|n  -> 0 = yes
  local q=$1 def=$2 a
  if [ -n "${YES:-}" ]; then echo "$q -> yes (YES=1)"; return 0; fi
  if [ ! -t 0 ]; then echo "$q -> $def (no terminal)"; [ "$def" = y ]; return; fi
  read -r -p "$q [$( [ "$def" = y ] && echo Y/n || echo y/N )] " a
  a=${a:-$def}; [[ "$a" =~ ^[Yy] ]]
}

echo "== 1/4 build page from $IMG${CODES:+ (only $CODES)}"
if [ ! -f build/index.html ] || ask "   rebuild build/index.html?" y; then
  $KEEP $PY build.py --cards cards_ko.json --images "$IMG" ${CODES:+--codes "$CODES"} ${TITLE_FONT:+--title-font "$TITLE_FONT"}
else
  echo "   keeping build/index.html (it must have been built from $IMG)"
fi

echo "== 2/4 fit frames to the scans -> frames_fit.json"
if [ ! -f frames_fit.json ] || ask "   measure again (all faces on the page, ~20 min for the full set)?" n; then
  $KEEP $PY tools/framefit.py --images "$IMG" --jobs "$JOBS"
else
  echo "   keeping frames_fit.json"
fi

echo "== 3/4 put frames_fit.json into the page"
$PY - <<'PY'
import pathlib, re
p = pathlib.Path('build/index.html'); s = p.read_text(); fit = pathlib.Path('frames_fit.json').read_text()
s, n = re.subn(r'const FRAME_FIT = .*?; // tools/framefit.py', lambda m: f'const FRAME_FIT = {fit}; // tools/framefit.py', s, count=1)
assert n == 1, 'FRAME_FIT not found in build/index.html'; p.write_text(s)
PY

echo "== 4/4 bake -> $OUT"
if [ -d "$OUT/ko/cards" ] && ask "   overwrite the faces already in $OUT ($(ls "$OUT/ko/cards" | wc -l | tr -d ' ') files)? no = bake only the missing ones" n; then
  $KEEP $PY tools/bake.py --force --out "$OUT" --jobs "$JOBS"
else
  $KEEP $PY tools/bake.py --out "$OUT" --jobs "$JOBS"
fi
