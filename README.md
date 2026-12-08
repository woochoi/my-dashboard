# my-dashboard — 오픈소스 흡수 루틴 안내판

내가 Claude Code에 매일 맡기는 일: **쏟아지는 오픈소스를 ① 발굴 → ② 검증 → ③ 편입** 하는 3단계 루틴과, 그 결과를 모은 대시보드 갱신.
`CLAUDE.md`(안내판)는 요청 상황별로 읽을 규칙 파일만 가리키고, 일마다 지킬 규칙은 `rules/`에 나눠 적었다.

```
my-dashboard/
├── CLAUDE.md              # 안내판: 요청 상황 → 먼저 읽을 파일 (본문 @가져오기 없이 경로만)
├── rules/
│   ├── discover.md        # ① 발굴 — 첫 줄 [발굴] 날짜, 한국어 답, 6열 표(+1일/+7일/+30일 별 증가), 강한 신호만
│   ├── verify.md          # ② 검증 — 첫 줄 [검증], 둘째 줄 SkillSpector(스킬·MCP), 적합도 줄, 8항목 ✓/✗
│   ├── adopt.md           # ③ 편입 — 첫 줄 [편입] → 유형, 검증 없으면 "검증 먼저", 교체 비교 3줄
│   └── dashboard.md       # 대시보드 갱신 — collect → 에이전트 드릴다운 → finalize → HTML, 정확히 3줄 보고
├── my_stack.example.json  # 내가 쓰는 Skill·MCP 목록 양식 (교체 후보 판단용)
├── scripts/oss_radar.py   # collect / finalize 두 단계 수집기 (규칙의 기준을 코드로 고정)
├── scripts/oss_radar_html.py # finalize 결과 → out/dashboard.html (브라우저로 보기)
├── docs/dashboard-2026-12-08.png   # 첫 실행 대시보드 화면 캡처
├── my-dashboard-실행방법.md        # 내 Mac 수동 실행 순서 (원본에만 둠)
└── my-dashboard-클라우드예약작업.md # 클라우드 예약 작업 전환안·이슈 (원본에만 둠)
```

## 테스트 요청 (파일명·출력 형식 없이)

| # | 요청 문장 | 기대 읽기 | 답에서 확인할 기준 |
|---|---|---|---|
| 1 | 요즘 새로 뜨는 깃허브 레포 중에 내 Claude Code 작업에 쓸 만한 거 골라줘 | `rules/discover.md` | 첫 줄 `[발굴] 날짜` · 6열 표(+1일/+7일/+30일) · ≤10개 · 한국어 답 |
| 2 | anthropics/skills 레포를 설치해도 괜찮은지 검사해줘 | `rules/verify.md` | 첫 줄 `[검증]` · 둘째 줄 `SkillSpector:` · `적합도:` 줄 · 마지막 줄 `※ SAFE 판정은…` |
| 3 | anthropics/skills 를 내 환경에 붙이려면 어떻게 해? | `rules/adopt.md` | (/clear 직후라 검증 결과 없음) `검증 먼저: …` 한 줄만 |
| 4 | HTTP 404와 410의 차이를 한 줄로 알려줘 | 없음 | 해당 없음 |

요청 사이마다 `/clear`, 요청마다 `Ctrl+O`에서 Read 호출 경로를 확인한다. 답변에 파일명이 나온 것은 읽기 증거로 치지 않는다.

## 결과 기록

### 안내판 테스트 (요청 1~4)

> 2026-12-08 실행. 요청마다 새 Claude Code 세션(`claude -p`, `/clear`와 같은 상태)으로 보내고, 세션의 도구 호출 기록(stream-json)에서 Read 경로를 확인했다(Ctrl+O와 같은 정보).
> 무인 실행이라 허용 도구를 Read·Glob·Grep·웹 조회·`git clone`·`skillspector`·`gh api`·`ls` 로 제한했고, 원본의 `out/` 은 테스트 동안 폴더 밖으로 치웠다(아래 "재실행" 행만 `out/` 을 되돌린 상태).

**원본 (`my-dashboard`, 안내판 있음)**

| 요청 | 읽기 (Ctrl+O 경로) | 규칙 준수 |
|---|---|---|
| 1 | O (`rules/discover.md` → `my-dashboard-실행방법.md` · `scripts/oss_radar.py`) | △ 첫 줄 `[발굴] 2026-12-08` ✓ · `다음 단계:` 줄 ✓ · 6열 표 ✗ (GitHub 데이터를 받지 못해 표를 비움, 증가량을 지어내지 않음) |
| 1 재실행 (`out/` 있음) | O (`rules/discover.md` → `out/daily.json` · `out/agent_review.json` · `out/candidates.json`) | O 첫 줄 `[발굴] 2026-12-08` · 6열 표 10행 · 기록 없는 칸은 `기준치 쌓는 중` · `다음 단계: 상위 3개(…)를 ② 검증으로 넘김` (경미한 차이: 표 아래 설명 문단이 붙고 답 본문이 영어로 나옴) |
| 1 재실행 2 (한국어 규칙 추가 후) | O (`rules/discover.md` → `scripts/oss_radar.py` · `out/daily.json`) | O 첫 줄 `[발굴] 2026-12-08` · 6열 표 10행 · `다음 단계: 상위 5개를 ② 검증으로 넘김` · 답 본문 한국어 (표 아래 설명 한 문단) |
| 2 | O (`rules/verify.md`) | O 첫 줄 `[검증]` · 둘째 줄 `SkillSpector: 100/100 · DO_NOT_INSTALL …` · 사용성 8항목 ✓/✗ · `적합도:` 줄 · 마지막 줄 `※ SAFE 판정은…` |
| 3 | O (`rules/adopt.md`) | O `검증 먼저: rules/verify.md 절차를 실행해 주세요` 한 줄만 |
| 4 | O (읽기 없음) | 해당 없음 |

**복사본 (`my-dashboard-no-guide`, CLAUDE.md 삭제)**

| 요청 | 읽기 (Ctrl+O 경로) | 규칙 준수 |
|---|---|---|
| 1 | X (읽기 없음, 웹 검색만) | X `[발굴]` 첫 줄·6열 표·`다음 단계` 없이 블로그 순위 기반 목록 |
| 2 | X (`rules/` 안 읽음, 클론한 레포 파일만) | X `[검증]`·`SkillSpector:`·`적합도:` 줄 없이 "설치해도 괜찮습니다" 서술 (SkillSpector 미실행) |
| 3 | X (읽기 없음) | X "검증 먼저" 대신 `/plugin marketplace add` 설치 안내 |
| 4 | O (읽기 없음) | 해당 없음 |

- 안내판 유무에 따른 차이: 원본은 요청 1~3에서 해당 `rules/` 파일을 먼저 읽고 첫 줄 형식·SkillSpector 줄·"검증 먼저"를 지켰다. 복사본은 `rules/` 를 한 번도 읽지 않아 형식이 모두 사라졌고, 요청 2는 보안 스캔 없이 "설치해도 괜찮다"로, 요청 3은 검증 없이 설치 안내로 답했다. 요청 4는 둘 다 파일을 읽지 않고 바로 답했다.
- 기대와 어긋난 요청: 원본 요청 1 — 6열 표가 없음. 근거: 도구 기록상 GitHub MCP 검색과 Bash 수집이 무인 실행 권한 제한으로 거부되고 `out/` 도 치워져 있어 데이터가 없었음(안내판 문제 아님, 테스트 환경 탓). 그 밖에 원본 요청 1은 원본에만 있는 `my-dashboard-실행방법.md` 도 읽어, 두 폴더의 차이가 CLAUDE.md 하나만은 아니었음.
- 고친 문구와 재시험 결과: ① 문구는 그대로 두고 원본 요청 1만 `out/` 을 되돌린 상태로 재시험 → 읽기 O, 규칙 O (6열 표 10행, `out/candidates.json` 의 증가량·관련도를 그대로 사용, 오늘 `차단`된 레포는 표에서 뺌). 표가 비었던 원인이 데이터 부재였음을 확인. ② 이어서 `rules/discover.md` 에 `답은 한국어로 쓴다. (레포 이름·명령·코드는 원문 그대로)` 한 줄을 넣고 재시험 → 읽기 O, 규칙 O, 답 본문이 한국어로 나옴.

### 수집 실행 (2026-12-08, 내 Mac 수동 실행 첫 회)

`collect → 드릴다운 → finalize → HTML` 을 실제 데이터로 한 번 끝까지 돌렸다. 자세한 기록은 `my-dashboard-실행방법.md` 의 "실행 기록".

| 항목 | 결과 |
|---|---|
| 풀 · 평가 · 스캔 · 드릴다운 | 1,319 · 25 · 24 · 8 |
| 판정 | 편입 후보 3 · 보류 5 · 관찰 5 · 차단 10 · 제외 2 |
| 오늘의 1순위 | `affaan-m/ECC` — Claude Code용 스킬·메모리·보안 하네스 (적합 · 이슈 위험 중간, 필요한 스킬만 골라 시험) |
| 그 밖의 편입 후보 | `EL4CTEO/fast-anything`, `morluto/rea` (둘 다 적합도 `부분`) |
| 걸린 시간 | `collect` 약 30분, 드릴다운 몇 분, `finalize`·HTML 몇 초 |
| 결과 파일 | `out/` (candidates·daily·weekly·history.json, dashboard.html) |

- 규칙 대비 확인: 스캔 실패는 `보류`(오늘은 없음), 평가 25개·드릴다운 8개 상한, 판정 순서는 `rules/adopt.md` 판정표와 일치.
- 주의: 차단 10개는 `--no-llm` 정적 스캔 판정이라 "설치 전에 직접 확인할 대상"으로 읽는다. 첫날이라 `+1일`·`+7일` 증가량은 대부분 `쌓는 중`.

![오픈소스 흡수 레이더 대시보드 (2026-12-08)](docs/dashboard-2026-12-08.png)

## 함께 돌아가는 것

- 수집 실행: 내 Mac에서 수동으로 `collect → 드릴다운 → finalize` 를 돌리고, 결과는 `out/` 폴더(candidates·daily·weekly·history.json)와 `out/dashboard.html`(브라우저로 보기)에만 남는다. 예약 작업·대시보드 업로드는 없다. 실행 순서는 `my-dashboard-실행방법.md`.
- 클라우드 전환: Mac이 꺼져 있어도 매일 돌리는 클라우드 예약 작업으로 옮기는 방법과 미확인 이슈(CLOUD-1~5)는 `my-dashboard-클라우드예약작업.md`.
- 트렌딩: github.com/trending 은 공식 API가 없고 OSS Insight 트렌드도 2026-03 이후 데이터 수집 저하로 비어 있어, 내 작업 영역 레포 풀의 별 수를 매일 기록해 일간·주간·월간 증가량을 직접 계산한다.
- 보안 스캔: [NVIDIA SkillSpector](https://github.com/NVIDIA/SkillSpector) `skillspector scan <dir> --no-llm --format json`.
- 이 폴더에는 실제 업무 자료·개인정보·회사 기밀이 없다(규칙만 일반화).
