#!/usr/bin/env bash
# One-time setup: Python env, vendored third-party assets, fonts. Safe to re-run.
#
#   ARKHAM_ROOT=~/ArkhamHorror ./setup.sh
#
# ARKHAM_ROOT is an ArkhamHorror checkout; its icon fonts, stat/slot images and cards_<lang>.json
# are copied from there. Nothing fetched here is committed (see .gitignore): the Strange Eons
# plugin and ArkhamCards declare no licence, and the title font is commercial.
set -euo pipefail
cd "$(dirname "$0")"
ARKHAM_ROOT="${ARKHAM_ROOT:-$HOME/ArkhamHorror}"
SE_COMMIT=e703ed4482d3b7d8cf1f6cad5c3f401bc2e2850f   # strange-eons-arkham-horror-lcg-plugin
AC_COMMIT=d7600a3d881b411a03b5630a9aff057569123bc7   # zzorba/ArkhamCards

echo '== python env'
command -v uv >/dev/null || { echo 'uv is required (https://docs.astral.sh/uv/)' >&2; exit 1; }
[ -d .venv ] || uv venv -q .venv
uv pip install -q --python .venv/bin/python -r requirements.txt
.venv/bin/python -m playwright install chromium-headless-shell

echo '== Strange Eons AHLCG plugin (sparse: resources only)'
if [ ! -d vendor/se/.git ]; then
  git clone -q --filter=blob:none --no-checkout https://github.com/strange-eons/strange-eons-arkham-horror-lcg-plugin.git vendor/se
  git -C vendor/se sparse-checkout set ArkhamHorrorLCG/ArkhamHorrorLCG/resources/ArkhamHorrorLCG
  git -C vendor/se checkout -q "$SE_COMMIT"
fi

echo '== ArkhamCards glyphs and icon maps'
mkdir -p vendor/arkhamcards
AC="https://raw.githubusercontent.com/zzorba/ArkhamCards/$AC_COMMIT"
for f in app.ttf app.json cost.ttf tokens.json ages.json alice.json blood.json carcosa.json circle.json \
         circusexmortis.json core_2026.json coreset.json cyclopean.json dark_matter.json dreameaters.json \
         drowned.json dunwich.json edge.json forgotten.json hemlock.json innsmouth.json oz.json scarlet.json standalone.json; do
  [ -s "vendor/arkhamcards/$f" ] || { curl -sfL "$AC/assets/$f" -o "vendor/arkhamcards/$f"; sleep 0.3; }
done
[ -s vendor/arkhamcards/EncounterIcon.tsx ] || curl -sfL "$AC/src/icons/EncounterIcon.tsx" -o vendor/arkhamcards/EncounterIcon.tsx

echo "== icon fonts, images and card data from $ARKHAM_ROOT"
[ -d "$ARKHAM_ROOT/frontend" ] || { echo "ARKHAM_ROOT=$ARKHAM_ROOT is not an ArkhamHorror checkout" >&2; exit 1; }
mkdir -p vendor/arkham/slots
cp "$ARKHAM_ROOT"/frontend/src/assets/fonts/{arkham,arkhamicons,arkhamslim,teutonic}.woff2 vendor/arkham/
cp "$ARKHAM_ROOT"/frontend/public/img/arkham/{health,horror}.png vendor/arkham/
cp "$ARKHAM_ROOT"/frontend/public/img/arkham/slots/*.png vendor/arkham/slots/
cp "$ARKHAM_ROOT"/frontend/public/cards_ko.json cards_ko.json

echo '== fonts'
mkdir -p fonts
if [ ! -s fonts/NotoSerifKR-Regular.ttf ]; then
  curl -sfL 'https://github.com/google/fonts/raw/main/ofl/notoserifkr/NotoSerifKR%5Bwght%5D.ttf' -o fonts/NotoSerifKR-VF.ttf
  .venv/bin/python - <<'PY'
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
for wght, name in [(500, 'Regular'), (700, 'Bold')]:
    instantiateVariableFont(TTFont('fonts/NotoSerifKR-VF.ttf'), {'wght': wght}).save(f'fonts/NotoSerifKR-{name}.ttf')
PY
  rm fonts/NotoSerifKR-VF.ttf
fi
[ -s fonts/SandollChunNyonM-Regular.ttf ] || [ -s fonts/GyeonggiBatang-Regular.otf ] \
  || echo 'note: no title font. put SandollChunNyonM-Regular.ttf (commercial) or GyeonggiBatang-Regular.otf (free) in fonts/ (README: 글꼴)'

echo 'setup done. next: tools/fetch_images.py, tools/plates.py, ./bake_all.sh (see README)'
