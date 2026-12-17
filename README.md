# arkham-card-baker

번역된 카드 JSON으로 아컴호러 LCG 한국어 카드 이미지를 만드는 도구입니다.

영문 카드 스캔(arkham.build) 위에 Strange Eons 플러그인의 빈 카드 프레임을 얹고, 그 위에 번역문을 공식 한국어판 서식(제목 산돌천년 M, 본문 본명조 M)으로 조판한 다음 헤드리스 Chromium으로 찍어 AVIF/WebP로 저장합니다.

> **비공식 팬 도구입니다.** Arkham Horror: The Card Game은 Fantasy Flight Games의 상표·저작물이며, 이 프로젝트는 FFG·Asmodee와 관계가 없습니다.
>
> 이 저장소에는 우리 코드만 들어 있습니다(MIT). Strange Eons 플러그인·ArkhamCards 자산(라이선스 미표기), 상용 제목 글꼴, 카드 스캔과 그림(FFG 저작물), 그리고 그것들로 만든 결과물(`vendor/ fonts/ images/ plates/ build/ out/`)은 각자 받아 로컬에서만 쓰고, 이 저장소에 올리지 않습니다. 결과 이미지를 배포하지 마세요.

## 준비

필요한 것: [uv](https://docs.astral.sh/uv/), git, curl. 카드 데이터(`cards_ko.json`)와 아이콘 글꼴은 [ArkhamHorror 한국어 포크](https://github.com/karlla1220/ArkhamHorror)의 `main`에서 가져옵니다. 필요한 파일만 받으면 31MB입니다.

```sh
git clone https://github.com/karlla1220/arkham-card-baker.git && cd arkham-card-baker
git clone --depth 1 --filter=blob:none --sparse https://github.com/karlla1220/ArkhamHorror.git ../ArkhamHorror
git -C ../ArkhamHorror sparse-checkout set --no-cone /frontend/src/assets/fonts/ /frontend/public/img/arkham/health.png \
    /frontend/public/img/arkham/horror.png /frontend/public/img/arkham/slots/ /frontend/public/cards_ko.json
ARKHAM_ROOT=../ArkhamHorror ./setup.sh
```

`setup.sh`가 하는 일 (다시 돌려도 됩니다. 번역이 바뀌면 `ArkhamHorror`를 `git pull` 한 뒤 다시 실행):
- `.venv` 만들기 (fonttools, pillow, opencv, playwright) + Chromium headless shell 설치
- `vendor/se`: Strange Eons AHLCG 플러그인을 리소스 폴더만 sparse clone (커밋 고정)
- `vendor/arkhamcards`: ArkhamCards의 비용·레벨 글리프(`app.ttf/json`, `cost.ttf`), 조우 세트·혼돈 토큰 IcoMoon 맵, `EncounterIcon.tsx` (커밋 고정)
- `vendor/arkham`: `ARKHAM_ROOT`의 아이콘 글꼴·능력치/슬롯 그림, 그리고 `cards_ko.json`(저장소 루트로)
- `fonts/NotoSerifKR-Regular.ttf`(wght 500) · `-Bold.ttf`(700): Google Fonts 가변 글꼴에서 인스턴스
- 선택: `vendor/bgtrans/traits.json`(특성 용어집, `[{"source_text": "Item", "translations": {"ko": "물품"}}, …]`)이 있으면 특성 줄을 그 용어로 맞춥니다.

### 글꼴

| 자리 | 추천 | 파일 | 비고 |
|---|---|---|---|
| 카드 이름 | **산돌천년 M** | `fonts/SandollChunNyonM-Regular.ttf` | 공식 한국어판과 같은 글꼴. 상용이라 직접 구매해 넣습니다. 기본값 |
| 카드 이름 (무료) | **경기천년바탕 Regular** | `fonts/GyeonggiBatang-Regular.otf` | 경기도 공공 글꼴, 상업 이용 가능. `TITLE_FONT=GyeonggiBatang`(또는 `build.py --title-font GyeonggiBatang`) |
| 본문 | **본명조 M / B** (Noto Serif KR 500·700) | `fonts/NotoSerifKR-{Regular,Bold}.ttf` | `setup.sh`가 받습니다 (OFL). 공식판 본문은 윤명조(상용)인데 그 대신 씁니다 |
| 중국어 본문 (선택) | Noto Serif TC / SC | `fonts/NotoSerif{TC,SC}-VF.ttf` | `--lang zh` / `zh-cn`일 때만 (OFL) |

제목 글꼴 파일이 없으면 `build.py`가 경고만 하고 다른 글꼴로 대신 찍으니, 둘 중 하나는 꼭 넣으세요. 카드 아이콘·숫자 글꼴은 Strange Eons 플러그인과 ArkhamHorror에서 오므로 따로 준비할 것이 없습니다.

## 만들기

```sh
.venv/bin/python tools/fetch_images.py cards_ko.json   # arkham.build 스캔 → images/ (2초 간격·더 빠르게는 불가, 이어받기, 약 7,700장 5시간)
.venv/bin/python tools/plates.py cards_ko.json         # 열쇠·적-장소: 영문을 지운 바탕 → plates/
./bake_all.sh                                          # build → framefit → bake → out/ko/cards/<code>[b].avif
```

`bake_all.sh`는 단계마다 다시 할지 묻습니다(Enter = 기본값, `YES=1`이면 모두 예). 환경 변수:
- `CODES=01016,01104` 일부 카드만 (먼저 이걸로 몇 장 시험해 보세요)
- `TITLE_FONT=GyeonggiBatang` 무료 제목 글꼴로
- `IMG=<스캔 폴더>`, `OUT=<출력 폴더>` (기본 `images`, `out`)

단계를 따로 돌릴 때는 `build.py --cards cards_ko.json` → `tools/framefit.py`(프레임을 스캔에 맞춤, `frames_fit.json`) → `build.py` 다시 → `tools/bake.py` 순서입니다. framefit을 건너뛰면 프레임이 스캔과 몇 px씩 어긋납니다.

- 바탕 스캔이 아직 없는 면은 검은 창으로 굽지 않고 건너뛰고, 끝에 목록을 출력합니다.
- 일부만 굽기: `tools/bake.py 01016 01129:back`
- `out/<lang>/manifest.json`: 굽힌 파일마다 카드 코드·면·타입·이름·부제·사용한 SE 프레임(`Asset-NS +story`, `InvestigatorBack-KP` …)·바탕 이미지(스캔/지운 바탕)·글자 맞춤 크기. 다음 CLI 단계는 파일 이름 대신 이걸 읽으면 됩니다.
- 형식: `tools/bake.py --format webp`, 검토용 PNG는 `--png`, 다시 만들기는 `--force`
- 이미 받은 스캔이 있으면 `images`를 그 폴더로 심볼릭 링크하면 됩니다.

## 확인·조정

`build/index.html?edit&op=40`을 브라우저로 열면 위치 편집기가 나옵니다.
- 원본 스캔을 반투명하게 겹치고, 글자 상자를 중심 기준으로 끌어 옮깁니다.
- 옮긴 값은 프레임 종류별로 다른 카드에도 적용되고, 결과를 JSON으로 복사할 수 있습니다.

`build/index.html?bake=<code>&face=front|back&lang=ko`는 카드 한 면만 보여 줍니다.

위치는 템플릿의 띠·탭 테두리를 기준으로 프레임별로 정했습니다(데이터에 쓰이는 프레임 변형 60개 전부 측정, 형제 프레임과 다른 것은 `FRAME_NUDGE`로 보정). 원본 스캔과 겹쳐 보는 건 글자 크기·간격 확인에만 씁니다. 근거와 측정값은 [docs/NOTES.md](docs/NOTES.md)에 있습니다.

## 지원 범위

| 합성됨 | 아직 |
|---|---|
| 조사자(앞·뒤, 패럴렐 포함), 자산·이벤트·기술(클래스·부제·멀티·약점), 스토리 자산(조우 아이콘), 적(일반·부제·약점), 음모(일반·약점), 장소(앞·뒤, 부제), 주요목적·주요사건(앞·뒤), 시나리오 참조(앞·뒤), 이야기(앞), 열쇠·적-장소(지운 바탕) | 양면 이야기 뒷면, 멀티클래스 기술(템플릿 없음), 2026 신 프레임, 플러그인의 `Asset/Event/Skill-P`·`Story-<클래스>`·`AgendaPortrait`(전면 그림 의제)·`Concealed`·`Customizable`·`TreacheryLocation` 프레임(해당 카드를 데이터로 구별 못 함) |

플레이어·조우 공용 뒷면은 카드마다 만들지 않습니다.

## 구성

| 파일 | 내용 |
|---|---|
| `template.html` | 렌더러: 프레임별 배치(`SE_LAYOUT`, `*Face()`), 자동 맞춤(`fitAll`), 굽기·편집 모드 |
| `build.py` | 카드 JSON + vendor 자산 → 한 장짜리 `build/index.html` |
| `tools/bake.py` | 페이지를 한 번 열고 면마다 렌더·캡처 |
| `tools/fetch_images.py` | arkham.build 스캔을 천천히 내려받기 |
| `tools/linkcheck.py` | 링크된 카드 쌍(`back_link_id`)의 스캔이 서로 뒤바뀌었는지 OCR로 확인 → `image_swaps.json` (현재 10524, 54037) |
| `tools/framecheck.py` | 한 줄 칸이 프레임 띠 중앙에 오는지 측정(프레임별 비교) |
| `tools/plates.py` | 열쇠·적-장소의 영문 글자 인페인팅 |
| `docs/NOTES.md` | 조사·결정 기록(글꼴, 공식 서식 측정, 위치 근거) |
| `bake_all.sh` | 전체 굽기: build → framefit → bake (단계마다 물어봄) |

arkham.build 스캔 일부에는 FFG 다이아몬드 워터마크가 있습니다. 남이 넣은 표시라 지우지 않고 그대로 씁니다.

## 출처

- 카드 스캔: [arkham.build](https://arkham.build)의 CDN(`cdn.arkham.build/optimized/`)에서 받습니다. 그림과 카드 내용은 FFG 저작물이고, arkham.build는 이 프로젝트와 관계가 없습니다. `tools/fetch_images.py`는 일부러 느리게(2초 간격, 429/5xx면 물러남) 받으니 속도를 올리지 마세요.
- 빈 카드 프레임·아이콘·글꼴: [Strange Eons AHLCG 플러그인](https://github.com/strange-eons/strange-eons-arkham-horror-lcg-plugin) (setup.sh가 clone)
- 비용·레벨 글리프, 조우 세트·혼돈 토큰 벡터: [ArkhamCards](https://github.com/zzorba/ArkhamCards)
- 본문 글꼴: Noto Serif KR (SIL OFL, Google Fonts)

## 라이선스

코드: [MIT](LICENSE). 위에 적은 제3자 자산과 카드 내용에는 적용되지 않습니다.
