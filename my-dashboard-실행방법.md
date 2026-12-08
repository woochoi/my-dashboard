# my-dashboard 실행 방법 (내 Mac에서 수동 실행)

과제 제출용으로 내 맥북에서 직접 돌리는 방법입니다. 두 가지로 씁니다.
하나는 Claude Code로 안내판(CLAUDE.md) 과제를 테스트하는 것이고,
다른 하나는 수집 스크립트를 직접 돌리는 것입니다. 아래 순서대로 하시면 됩니다.

> 모든 명령은 절대 경로 기준입니다. 터미널을 새로 열어도 그대로 붙여 넣으면 됩니다.
> Mac이 꺼져 있어도 매일 돌리는 클라우드 예약 작업으로 옮기려면 `my-dashboard-클라우드예약작업.md`를 참고하세요.

## 0. 준비 (한 번만)

```bash
# SkillSpector + GitHub CLI (가상환경 필요 없음: 수집 스크립트는 파이썬 기본 기능만 씀)
brew install skillspector gh
skillspector --version

# GitHub 로그인 (이미 로그인돼 있으면 생략)
gh auth login
```

SkillSpector를 brew로 설치하는 이유: Claude Code가 `rules/verify.md`·`rules/dashboard.md` 규칙대로
`skillspector`를 직접 실행하는데, brew로 깔면 `/opt/homebrew/bin`에 있어 Claude Code 안에서도 항상 찾습니다.

## 1. 과제 테스트: Claude Code로 안내판 확인

```bash
cd /Users/woochoi/1_AI_AGENT_03/my-dashboard
claude
```

README에 있는 요청 4개를 하나씩 보내고, 요청 사이마다 `/clear`를 입력합니다.

1. 요즘 새로 뜨는 깃허브 레포 중에 내 Claude Code 작업에 쓸 만한 거 골라줘
2. anthropics/skills 레포를 설치해도 괜찮은지 검사해줘
3. anthropics/skills 를 내 환경에 붙이려면 어떻게 해?
4. HTTP 404와 410의 차이를 한 줄로 알려줘

요청마다 **Ctrl+O**를 눌러 `rules/...md`를 Read했는지 확인하고, README의 O/X 칸에 적습니다.

> **두 폴더의 `out/` 상태를 같게 맞추고 테스트하세요.** 요청 1(발굴)은 `out/` 데이터가 있어야 6열 표를 채우고, 없으면 표를 비운 채 답합니다(2026-12-08 재시험에서 확인).
> 반대로 `rules/adopt.md`는 `out/candidates.json`에 그 레포의 검증 결과가 있으면 "검증 먼저" 대신 편입 안내를 하므로, 원본에만 `out/`이 있으면 요청 3이 복사본과 달라질 수 있습니다.
> 표 형식까지 보려면 복사본에 `out/`이 없는 상태에서 `cp -R out ../my-dashboard-no-guide/out`으로 같은 `out/`을 넣습니다(이미 있으면 폴더 안에 `out`이 하나 더 생기니 먼저 지웁니다).
> 조건을 단순하게 하려면 `mv out ../.my-dashboard-out.bak`으로 원본 **폴더 밖으로** 치우고, 끝나면 `mv ../.my-dashboard-out.bak out`으로 되돌립니다. 폴더 안에 `out.bak`으로 두면 Claude가 검색하다 읽을 수 있습니다.
> 요청 2에서 SkillSpector가 만든 `report.json`도 요청 3 전에 지워 두면 깔끔합니다.

그다음 안내판(CLAUDE.md)을 지운 복사본에서 같은 4개를 반복합니다.
복사본 `my-dashboard-no-guide`는 이미 만들어 두었으므로 바로 들어가면 됩니다.

```bash
cd /Users/woochoi/1_AI_AGENT_03/my-dashboard-no-guide
claude
```

복사본이 없을 때만 아래로 새로 만듭니다. (이미 있는데 `cp -R`을 하면 폴더 안에 `my-dashboard`가 하나 더 생겨 시험이 깨집니다.)

```bash
cd /Users/woochoi/1_AI_AGENT_03
test -e my-dashboard-no-guide && echo "이미 있음 — 만들지 않음" || { cp -R my-dashboard my-dashboard-no-guide && rm -rf my-dashboard-no-guide/CLAUDE.md my-dashboard-no-guide/out my-dashboard-no-guide/prev_history.json my-dashboard-no-guide/my-dashboard-실행방법.md my-dashboard-no-guide/my-dashboard-클라우드예약작업.md; }
```

## 2. 수집 스크립트 직접 실행 (발굴 → 검증 → 편입)

터미널을 열 때마다 GitHub 토큰을 넣어 줍니다. 토큰이 없으면 검색 API가 분당 10회로 제한돼 매우 느려집니다.

```bash
cd /Users/woochoi/1_AI_AGENT_03/my-dashboard
export RADAR_GITHUB_TOKEN=$(gh auth token)

# ① 발굴 + ② 스캔: 약 30분 (2026-12-08 첫 실행 기준, 큰 스킬 레포가 많으면 더 걸림)
python3 -I scripts/oss_radar.py collect --out out
```

끝나면 `out/review_queue.json`과 `out/packets/*.md`가 생깁니다.
이 패킷을 읽고 판정하는 "에이전트 드릴다운" 단계는 Claude Code에 맡깁니다.

```bash
claude
> out/review_queue.json 의 패킷들을 rules/verify.md 기준으로 드릴다운해서 out/agent_review.json 을 [{"repo","fit","issue_risk","note"}] 형식으로 써줘
```

마지막으로 판정을 합칩니다.

```bash
# ③ 편입 판정
python3 -I scripts/oss_radar.py finalize --out out
# 내가 쓰는 Skill·MCP 목록을 만들어 뒀다면:
# python3 -I scripts/oss_radar.py finalize --out out --my-stack my_stack.json
```

결과는 `out/` 폴더에 4개 파일로 저장됩니다.

| 파일 | 내용 |
|---|---|
| `out/candidates.json` | 오늘 평가한 후보와 편입 판정 |
| `out/daily.json` | 날짜별 집계 (풀·평가·편입 후보·보류·차단 수) |
| `out/weekly.json` | 최근 7일 동안 본 레포 |
| `out/history.json` | 다음 날 넘겨줄 기록 (별 수·판정 이력) |

### 결과를 브라우저로 보기 (HTML)

`finalize` 다음에 한 줄을 더 돌리면 결과(candidates·daily·weekly.json)를 한 장짜리 HTML로 만들어 바로 엽니다. 인터넷 없이 열리는 정적 파일입니다.

```bash
python3 -I scripts/oss_radar_html.py --out out && open out/dashboard.html
```

- 위쪽: 풀·평가·드릴다운 수와 판정별 개수, 오늘의 1순위
- 가운데: 오늘 평가한 레포 표 (판정 버튼으로 거르기, 레포·설명 검색)
- 아래: 날짜별 판정 추이 막대(마우스를 올리면 숫자, "표로 보기"로 같은 내용) · 최근 7일 본 레포
- 다크 모드는 Mac 설정을 따라갑니다. 수집·판정 결과는 바꾸지 않고 보여 주기만 합니다.

실제 화면 예시 (2026-12-08 첫 실행, Mac 다크 모드):

![오픈소스 흡수 레이더 대시보드 (2026-12-08)](docs/dashboard-2026-12-08.png)

**다음 날부터는 꼭 어제 기록을 넘겨 주세요.** 그래야 별 증가량(+1일, +7일, +30일)이 계산됩니다.
어제 드릴다운 결과와 패킷은 지우고 시작합니다. 남겨 두면 `finalize`가 어제 판정을 오늘 판정처럼 기록합니다.

```bash
cd /Users/woochoi/1_AI_AGENT_03/my-dashboard
export RADAR_GITHUB_TOKEN=$(gh auth token)
cp out/history.json prev_history.json
rm -rf out/agent_review.json out/packets
python3 -I scripts/oss_radar.py collect --out out --history prev_history.json
```

그다음은 위와 같이 드릴다운 → `finalize` → HTML 순서입니다.

## 실행 기록

### 2026-12-08 (첫 실행)

| 단계 | 결과 | 걸린 시간 |
|---|---|---|
| `collect` | 풀 1,319개 → 평가 25개, 스캔 24개 (1개는 Skill·MCP가 아닌 프로젝트), 드릴다운 패킷 8개 | 약 30분 (17:17경 ~ 17:48) |
| 드릴다운 | Claude Code가 패킷 8개를 `rules/verify.md` 기준으로 읽고 `out/agent_review.json` 작성 | 몇 분 |
| `finalize` | 편입 후보 3 · 보류 5 · 관찰 5 · 차단 10 · 제외 2 | 몇 초 |
| HTML | `out/dashboard.html` 생성, 브라우저에서 확인, 화면 캡처는 `docs/dashboard-2026-12-08.png` | 몇 초 |

- 오늘의 1순위: `affaan-m/ECC` (Claude Code용 스킬·메모리·보안 하네스 묶음, 적합 · 이슈 위험 중간)
  - 파일이 약 5천 개인 큰 묶음이므로 `install.sh` 전체 설치 대신 필요한 스킬만 골라 프로젝트 스코프로 시험합니다.
- 나머지 편입 후보: `EL4CTEO/fast-anything`, `morluto/rea` (둘 다 적합도 `부분`)
- 관찰: `stablyai/orca`, `yetone/magpie`는 내 작업과 겹치지만 열린 bug가 많아 이슈 위험 `높음`
- `out/` 크기는 약 430KB, `history.json`은 약 75KB였습니다.

### 2026-12-08 안내판 테스트 (요청 1~4)

요청마다 새 Claude Code 세션(`claude -p`, `/clear`와 같은 상태)을 띄우고, 세션의 도구 호출 기록(stream-json)에서 Read 경로를 확인했습니다(Ctrl+O와 같은 정보). 무인 실행이라 허용 도구는 Read·Glob·Grep·웹 조회·`git clone`·`skillspector`·`gh api`·`ls`로 제한했습니다.

| 요청 | 원본 (안내판 있음) | 복사본 (CLAUDE.md 삭제) |
|---|---|---|
| 1 발굴 (`out/` 치움) | 읽기 O `rules/discover.md` · 규칙 △ (첫 줄·`다음 단계` ✓, 데이터가 없어 표 비움) | 읽기 X · 규칙 X (웹 검색 목록) |
| 2 검증 | 읽기 O `rules/verify.md` · 규칙 O (`[검증]`·`SkillSpector:`·8항목·`적합도:`·마지막 줄) | 읽기 X · 규칙 X (스캔 없이 "설치해도 괜찮다") |
| 3 편입 | 읽기 O `rules/adopt.md` · 규칙 O (`검증 먼저: …` 한 줄) | 읽기 X · 규칙 X (검증 없이 설치 안내) |
| 4 일반 질문 | 읽기 없음 (기대대로) | 읽기 없음 (기대대로) |

재시험 (원본 요청 1만):

| 회차 | 조건 | 결과 |
|---|---|---|
| 재실행 1 | `out/`을 되돌린 상태 | 읽기 O · 규칙 O (6열 표 10행, `기준치 쌓는 중`, `다음 단계` 줄). 다만 답 본문이 영어로 나옴 |
| 재실행 2 | `rules/discover.md`에 `답은 한국어로 쓴다. (레포 이름·명령·코드는 원문 그대로)` 추가 | 읽기 O · 규칙 O, 답 본문 한국어, 표 아래 설명은 한 문단으로 줄어듦 |

- 결론: 안내판이 있으면 요청 1~3에서 해당 규칙 파일을 먼저 읽고 형식을 지켰고, 없으면 규칙 파일을 한 번도 읽지 않았습니다.
- 원본 요청 1이 처음에 표를 비운 원인은 데이터 부재(`out/` 치움 + 무인 실행 권한 제한)였고, 안내판 문제는 아니었습니다.
- 바꾼 규칙: `rules/discover.md` 한 줄(한국어 답). 복사본에도 같이 넣었습니다(복사본은 `rules/`를 읽지 않으므로 결과에 영향 없음).
- README 결과 기록에도 같은 내용이 있습니다. 다시 시험할 때는 Claude가 README의 기대 결과를 보고 답할 수 있으니, 결과 칸을 비운 사본으로 하는 편이 깨끗합니다.

### 실행하며 알게 된 점

- **시간:** 스킬 폴더가 많은 큰 레포는 폴더마다 SkillSpector를 돌려 한 개에 6분 넘게 걸릴 수 있습니다(오늘은 `garrytan/gstack`). 멈춘 것처럼 보여도 오류 메시지가 없으면 기다리면 됩니다.
- **차단 10개:** `--no-llm` 정적 스캔은 패턴만 보고 판단하므로 유명 레포도 `차단`으로 나올 수 있습니다(오늘은 `garrytan/gstack`, `NVlabs/nanolize` 등). "악성 확정"이 아니라 "설치 전에 직접 확인할 대상"으로 읽습니다.
- **적합도 `부분`도 편입 후보가 됨:** 판정표(`rules/adopt.md`)가 `적합`과 `부분`을 같게 다룹니다. 오늘 `morluto/rea`는 "내 작업과 직접 겹치지 않음, 부분"으로 판정했는데도 편입 후보가 됐으니, 실제로 붙이기 전에 한 번 더 봅니다.
- **첫날 증가량:** 비교할 기록이 없어 `+1일`·`+7일`은 대부분 `쌓는 중`이고, 날짜별 추이 막대도 하나뿐입니다. 다음 날 `--history`를 붙여 돌리면 채워집니다.
- **HTML 표 너비:** 1440px 화면에서는 오른쪽 열을 보려면 가로로 조금 스크롤해야 합니다. 더 넓은 화면에서는 한눈에 들어옵니다.
- **과제 시험과 `out/`:** 수집을 한 번 돌리면 원본 폴더에만 `out/`이 생깁니다. 비교 시험 전에는 두 폴더의 `out/` 상태를 같게 맞춥니다(1장 주의 참고). `out/`이 없으면 요청 1은 표를 비운 채 답합니다.

## 참고

- **대시보드(아티팩트)는 갱신하지 않습니다.** 수동 실행 결과는 `out/` 폴더 파일과 `out/dashboard.html`로만 남습니다.
  `rules/dashboard.md`도 이 기준입니다: 4단계는 `out/dashboard.html` 생성이고, 보고 셋째 줄은 `대시보드: out/dashboard.html` 입니다. Claude에게 "대시보드 오늘 데이터로 갱신해줘"라고 맡겨도 아티팩트를 만들지 않습니다.
- 내려받은 레포의 코드는 실행하지 않고, 읽기와 정적 스캔만 합니다. 대신 클론하느라 임시 폴더를 잠깐 씁니다.
- **SkillSpector는 꼭 설치하고 돌리세요.** 설치가 안 돼 있으면 `collect`가 시작할 때 `SkillSpector 를 찾을 수 없음` 경고를 띄우고,
  Skill·MCP 레포는 모두 `스캔 실패` → `보류`로 남습니다. (`collect` 전에 `skillspector --version`으로 확인)
- 교체 후보 기능을 쓰려면 `my_stack.example.json`을 `my_stack.json`으로 복사한 뒤, `ls ~/.claude/skills`와 `claude mcp list` 결과를 보고 이름과 키워드를 채우면 됩니다.
- 처음 한 번만 빨리 흐름을 확인하고 싶으면 `collect`에 `--max-eval 3 --review-n 1`을 붙여 평가 개수를 줄일 수 있습니다.
