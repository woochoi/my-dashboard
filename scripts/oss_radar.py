#!/usr/bin/env python3
"""오픈소스 흡수 레이더 v2 — ① 발굴 ② 검증 ③ 편입을 두 단계 명령으로 돌린다.

    python3 oss_radar.py collect  --out out --history prev_history.json
        ① 관련 분야 레포 풀의 별 수를 매일 기록 → 일간·주간·월간 '별 증가량' 순위 (= GitHub 트렌딩 기준)
        ② 상위 후보를 얕게 클론해 사용성 채점 + SkillSpector 정적 스캔(스킬·MCP)
           + 에이전트 드릴다운용 자료(README·코드·이슈)를 out/packets/ 에 만든다 → out/review_queue.json
    (이 사이에 에이전트가 packets 를 읽고 out/agent_review.json 을 쓴다 — rules/verify.md)
    python3 oss_radar.py finalize --out out [--my-stack my_stack.json]
        ③ 보안·사용성·에이전트 판정을 합쳐 편입 판정 + 내 기존 Skill·MCP 와 겹치면 '교체 후보' 표시
        → candidates.json · daily.json · weekly.json · history.json

원칙: 별 개수 ≠ 품질. 별 '증가량'은 발굴 순서에만 쓰고, 편입은 보안·사용성·에이전트 판정으로만 정한다.
내려받은 레포의 코드는 실행하지 않는다(읽기와 정적 스캔만).
"""
import argparse, datetime as dt, json, math, os, re, shutil, subprocess, sys, tempfile, time
import urllib.request, urllib.parse, urllib.error

API = "https://api.github.com"
KST = dt.timezone(dt.timedelta(hours=9))
TODAY = dt.datetime.now(KST).date()
T = TODAY.isoformat()

# ── ① 발굴 풀: 내 작업 영역의 레포(생성 시점 무관, 최근 활동 있는 것) + 최근 생성 레포 ──────────
POOL_TOPICS = ["claude-code", "agent-skills", "claude-skills", "mcp", "mcp-server", "model-context-protocol",
               "multi-agent", "ai-agents", "agentic-ai", "codex", "gemini-cli", "llm-agent", "context-engineering",
               "spring-ai", "langchain4j", "opentelemetry"]
NEW_TOPICS = ["claude-code", "agent-skills", "mcp-server", "multi-agent", "ai-agents"]

# 관련도: 강한 신호(내 작업과 실제로 겹침) / 약한 신호(단어만 겹침) / 무관 영역 감점
STRONG = {
    "Claude Code 확장": (r"claude[- ]?code|agent[- ]?skills?|skill\.md|claude[- ]skills?|claude[- ]plugin|subagent|\bhooks?\b.*claude|claude.*\bhooks?\b", 4),
    "MCP 서버": (r"\bmcp\b|model[- ]context[- ]protocol", 4),
    "멀티 에이전트": (r"orchestrat|multi[- ]?agent|agent team|swarm|parallel agents|agent workflow", 4),
    "컨텍스트·메모리": (r"context engineering|agent memory|long[- ]term memory|memory layer|context window|prompt cach", 3),
    "타 에이전트 CLI": (r"\bcodex\b|gemini[- ]?cli|opencode|\baider\b|agents\.md", 3),
    "백엔드 스택": (r"spring[- ]?(boot|ai)|langchain4j|\bjava\b|kafka|kubernetes|\bk8s\b|grafana|prometheus|datadog|opentelemetry|observab|redis|postgres|mongodb|mysql", 3),
    "개발 생산성": (r"code review|\btdd\b|refactor|worktree|tmux|terminal ui|developer workflow|ci/cd", 2),
}
WEAK = [(r"\bclaude\b", 1), (r"\bagents?\b|agentic", 1), (r"\bskills?\b", 1), (r"\bllm\b", 1)]
OFF_TOPIC = r"\bgames?\b|gaming|marketing|\bseo\b|video|film|cinematic|animation|sprite|icons?\b|music|robot|crypto|trading|\bnft\b|anime|wallpaper|resume|humaniz"
GOOD_LANG = {"Python", "TypeScript", "JavaScript", "Shell", "Go", "Rust", "Java", "Kotlin"}
PERMISSIVE = {"mit", "apache-2.0", "bsd-2-clause", "bsd-3-clause", "isc", "mpl-2.0", "unlicense"}
# SkillSpector 범주 중 '악성 신호' — 이것이 HIGH 이상이면 차단. 나머지(SSRF·코드 실행 등)는 기능상 필요할 수 있어 보류.
MALICIOUS = r"inject|exfil|refusal|snoop|credential|poison|rogue|leak|malware|obfusc|harmful|jailbreak|yara|backdoor|steal"


def gh(path, params=None):
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "oss-radar"})
    if os.environ.get("RADAR_GITHUB_TOKEN"):
        req.add_header("Authorization", "Bearer " + os.environ["RADAR_GITHUB_TOKEN"])
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code in (403, 429) and attempt < 2:
                time.sleep(25); continue
            print(f"  ! {e.code} {path}", file=sys.stderr)
            return None
        except Exception as e:
            print(f"  ! {e} {path}", file=sys.stderr)
            time.sleep(3)
    return None


def search(q, pages=1):
    out = []
    for p in range(1, pages + 1):
        res = gh("/search/repositories", {"q": q, "sort": "stars", "order": "desc", "per_page": 50, "page": p}) or {}
        out += res.get("items", [])
        time.sleep(2.2)  # 검색 API 30회/분
        if len(res.get("items", [])) < 50:
            break
    return out


def days_since(iso):
    return max((TODAY - dt.date.fromisoformat(iso[:10])).days, 0)


def relevance(name, desc, topics, lang):
    text = " ".join([name, desc or "", " ".join(topics or [])]).lower()
    overlap, s = [], 0
    for cat, (pat, w) in STRONG.items():
        if re.search(pat, text):
            overlap.append(cat); s += w
    s += sum(w for pat, w in WEAK if re.search(pat, text))
    if lang in GOOD_LANG:
        s += 1
    if re.search(OFF_TOPIC, text) and len(overlap) < 2:
        s -= 4  # 게임·마케팅·영상 등은 강한 신호가 둘 이상일 때만 살린다
    return max(0, min(100, round(s / 12 * 100))), overlap


def build_pool():
    since14 = (TODAY - dt.timedelta(days=14)).isoformat()
    pool = {}
    for t in POOL_TOPICS:
        for it in search(f"topic:{t} pushed:>={since14} stars:>=100", pages=2):
            pool.setdefault(it["full_name"], it)
    for t in NEW_TOPICS:
        for days in (7, 30):
            since = (TODAY - dt.timedelta(days=days)).isoformat()
            for it in search(f"topic:{t} created:>={since} stars:>=20"):
                pool.setdefault(it["full_name"], it)
    since7 = (TODAY - dt.timedelta(days=7)).isoformat()
    for it in search(f"created:>={since7} stars:>=100", pages=2):  # 분야 밖 신규 급상승도 훑되 관련도로 거른다
        pool.setdefault(it["full_name"], it)
    return {k: v for k, v in pool.items() if not v.get("archived") and not v.get("fork")}


def gain(hist, repo, stars, created, k):
    """k일 전 대비 별 증가량. 기록이 없으면: k일 안에 생긴 레포는 전체 별이 곧 증가량, 아니면 None(기준치 쌓는 중)."""
    snaps = hist.get("stars", {})
    for back in range(k, k + 3):  # 실행이 하루 빠져도 가장 가까운 과거 기록을 쓴다
        d = (TODAY - dt.timedelta(days=back)).isoformat()
        if d in snaps and repo in snaps[d]:
            return stars - snaps[d][repo]
    if days_since(created) <= k:
        return stars
    return None


# ── ② 검증 ─────────────────────────────────────────────────────────────
def clone(url, dest):
    subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:limit=300k", url + ".git", dest],
                   check=True, timeout=240, capture_output=True)


def ls_files(d):
    return [p for p in subprocess.run(["git", "-C", d, "ls-files"], capture_output=True, text=True).stdout.split("\n") if p]


def read(path, limit):
    try:
        return open(path, encoding="utf-8", errors="ignore").read()[:limit]
    except OSError:
        return ""


def inspect(row, d):
    paths = ls_files(d)
    low = [p.lower() for p in paths]
    skills = sorted({os.path.dirname(p) or "." for p in paths if os.path.basename(p) == "SKILL.md"})
    text = " ".join([row["repo"], row["description"], row["topics"]]).lower()
    mcp_manifest = any(re.search(r"(^|/)(server\.json|mcp\.json|\.mcp\.json|smithery\.yaml)$", p) for p in low)
    is_mcp = bool(re.search(r"\bmcp\b|model[- ]context[- ]protocol", text)) or mcp_manifest
    readme = next((p for p in paths if "/" not in p and p.lower().startswith("readme")), None)
    rtxt = read(os.path.join(d, readme), 200000).lower() if readme else ""
    checks = [
        ("README 충실", len(rtxt) > 1500, 15),
        ("설치 방법", bool(re.search(r"install|npx |pip install|uvx |claude (plugin|mcp)|/plugin", rtxt)), 15),
        ("허용형 라이선스", row["license"] in PERMISSIVE, 15),
        ("CLAUDE.md/AGENTS.md", any(os.path.basename(p) in ("claude.md", "agents.md") for p in low), 15),
        ("테스트", any(re.search(r"(^|/)(tests?|__tests__|spec)/|_test\.|\.test\.|test_", p) for p in low), 10),
        ("예제/문서", any(re.search(r"(^|/)(examples?|docs?)/", p) for p in low), 10),
        ("최근 14일 커밋", row["pushed_days"] <= 14, 10),
        ("이슈 과부하 아님", row["open_issues"] <= max(20, row["stars"] * 0.05), 10),
    ]
    row["usability"] = sum(w for _, ok, w in checks if ok)
    row["usability_missing"] = ", ".join(k for k, ok, _ in checks if not ok)
    row["skill_dirs"] = skills[:20]
    row["kind"] = "Skill" if skills else ("MCP" if is_mcp else "프로젝트")
    row["file_count"] = len(paths)
    return paths


def scan(row, d, ss_bin):
    """스킬은 스킬 폴더별로, MCP 는 레포 루트를 SkillSpector --no-llm 으로 스캔하고 가장 위험한 결과를 대표값으로."""
    row.update(scan_score=None, scan_severity="해당 없음", scan_rec="해당 없음", scan_top="", scan_malicious=False)
    if row["kind"] == "프로젝트":
        return
    targets = row["skill_dirs"][:6] if row["kind"] == "Skill" else ["."]
    worst, cats, mal = None, {}, False
    for t in targets:
        out = d + ".rep.json"
        try:
            subprocess.run([ss_bin, "scan", os.path.join(d, t), "--no-llm", "--format", "json", "-o", out],
                           timeout=300, capture_output=True)
        except (subprocess.TimeoutExpired, OSError):  # 시간 초과·SkillSpector 미설치 → 아래에서 '스캔 실패'(보류)로 남긴다
            continue
        if not os.path.exists(out):
            continue
        rep = json.load(open(out)); os.remove(out)
        ra = rep.get("risk_assessment", {})
        for i in rep.get("issues", []):
            c = i.get("category") or "?"
            cats[c] = cats.get(c, 0) + 1
            if re.search(MALICIOUS, c.lower()) and i.get("severity") in ("HIGH", "CRITICAL"):
                mal = True
        if worst is None or (ra.get("score") or 0) > (worst.get("score") or 0):
            worst = ra
    if worst is None:
        row["scan_rec"] = "스캔 실패"; return
    row["scan_score"], row["scan_severity"], row["scan_rec"] = worst.get("score"), worst.get("severity"), worst.get("recommendation")
    row["scan_top"] = ", ".join(f"{c}×{n}" for c, n in sorted(cats.items(), key=lambda x: -x[1])[:4])
    row["scan_malicious"] = mal


def packet(row, d, paths):
    """에이전트 드릴다운 자료: README·구조·핵심 코드 앞부분·최근 이슈."""
    readme = next((p for p in paths if "/" not in p and p.lower().startswith("readme")), None)
    src = [p for p in paths if re.search(r"\.(py|ts|js|go|rs|java|kt|sh)$", p) and not re.search(r"test|example|dist/|vendor/|node_modules", p.lower())]
    src.sort(key=lambda p: (p.count("/"), -os.path.getsize(os.path.join(d, p)) if os.path.exists(os.path.join(d, p)) else 0))
    tops = sorted({p.split("/")[0] for p in paths})[:40]
    issues = gh("/search/issues", {"q": f"repo:{row['repo']} is:issue", "sort": "created", "order": "desc", "per_page": 8}) or {}
    time.sleep(2.2)
    bugs = gh("/search/issues", {"q": f"repo:{row['repo']} is:issue is:open label:bug", "per_page": 1}) or {}
    time.sleep(2.2)
    lines = [f"# {row['repo']}", row["url"], f"설명: {row['description']}",
             f"유형: {row['kind']} · 언어: {row['language']} · 별 {row['stars']} · 라이선스 {row['license']} · 파일 {row['file_count']}개",
             f"보안 스캔: {row['scan_rec']} {row['scan_score']} ({row['scan_top']})", f"사용성 부족 항목: {row['usability_missing']}",
             "", "## 최상위 구조", ", ".join(tops), "", "## README (앞 3500자)", read(os.path.join(d, readme), 3500) if readme else "(없음)"]
    for p in src[:2]:
        lines += ["", f"## 코드: {p} (앞 60줄)", "\n".join(read(os.path.join(d, p), 20000).split("\n")[:60])]
    if row["skill_dirs"]:
        lines += ["", f"## SKILL.md: {row['skill_dirs'][0]}", read(os.path.join(d, row["skill_dirs"][0], "SKILL.md"), 2500)]
    lines += ["", f"## 이슈 (전체 {issues.get('total_count', '?')}개, 열린 bug 라벨 {bugs.get('total_count', '?')}개, 최근 8개)"]
    for i in issues.get("items", []):
        lines.append(f"- [{i['state']}] {i['title'][:100]} (댓글 {i['comments']}, {i['created_at'][:10]})")
    return "\n".join(lines)


def collect(a):
    if not shutil.which(a.skillspector):
        print(f"  ! SkillSpector 를 찾을 수 없음({a.skillspector}) — Skill·MCP 는 모두 '스캔 실패'(보류)로 남는다", file=sys.stderr)
    hist = load_hist(a.history)
    pool = build_pool()
    print(f"풀 {len(pool)}개", file=sys.stderr)
    hist.setdefault("stars", {})[T] = {k: v["stargazers_count"] for k, v in pool.items()}
    hist["stars"] = {d: s for d, s in hist["stars"].items() if days_since(d) <= 33}
    base = sorted(hist["stars"])[0]
    rows = []
    for name, r in pool.items():
        rel, overlap = relevance(name, r.get("description"), r.get("topics"), r.get("language"))
        if rel < 30 or not overlap:
            continue
        st, cr = r["stargazers_count"], r["created_at"]
        age = max(days_since(cr), 1)
        rows.append({
            "repo": name, "url": r["html_url"], "description": (r.get("description") or "")[:200],
            "language": r.get("language") or "-", "topics": ", ".join((r.get("topics") or [])[:6]),
            "stars": st, "open_issues": r["open_issues_count"], "age_days": age,
            "stars_per_day": round(st / age, 1), "gain_1d": gain(hist, name, st, cr, 1),
            "gain_7d": gain(hist, name, st, cr, 7), "gain_30d": gain(hist, name, st, cr, 30),
            "pushed_days": days_since(r["pushed_at"]), "pushed_at": r["pushed_at"],
            "license": ((r.get("license") or {}).get("spdx_id") or "NONE").lower(),
            "relevance": rel, "overlap": ", ".join(overlap),
        })
    # 일간·주간·월간 증가량 각각 상위 + (기준치 없는) 신규 레포의 하루 평균 별 상위 → 평가 대상
    def top(key, n):
        xs = [r for r in rows if r[key] is not None]
        return [r["repo"] for r in sorted(xs, key=lambda r: -r[key])[:n]]
    rank = {}
    for key, label in (("gain_1d", "일간"), ("gain_7d", "주간"), ("gain_30d", "월간")):
        for i, n in enumerate(top(key, 40), 1):
            rank.setdefault(n, {})[label] = i
    for r in rows:
        r["trend_rank"] = " · ".join(f"{k} {v}위" for k, v in rank.get(r["repo"], {}).items()) or "-"
        best = max([g for g in (r["gain_1d"], r["gain_7d"], r["gain_30d"]) if g is not None] or [0])
        r["_prio"] = r["relevance"] * math.log10(max(best, r["stars_per_day"]) + 10)
    picks = []
    for key in ("gain_7d", "gain_1d", "gain_30d", "stars_per_day"):
        for n in top(key, 12):
            if n not in picks:
                picks.append(n)
    byname = {r["repo"]: r for r in rows}
    chosen = sorted((byname[n] for n in picks), key=lambda r: -r["_prio"])[: a.max_eval]

    os.makedirs(os.path.join(a.out, "packets"), exist_ok=True)
    evals = hist.setdefault("evals", {})
    queue = []
    for i, r in enumerate(chosen, 1):
        prev = evals.get(r["repo"])
        fresh = prev and days_since(prev["evaluated_at"]) < 7 and prev.get("pushed_at") == r["pushed_at"]
        # finalize 는 드릴다운 안 한 레포를 agent_fit="미검토", reviewed_at=None 으로 저장한다 → 둘 다 '검토 안 됨'으로 본다
        reviewed = prev and prev.get("agent_fit") not in (None, "미검토") and prev.get("reviewed_at")
        need_review = not (reviewed and days_since(prev["reviewed_at"]) < 14)
        print(f"[{i}/{len(chosen)}] {r['repo']} {'(재사용)' if fresh else ''}", file=sys.stderr)
        if fresh and not need_review:
            for k in ("kind", "usability", "usability_missing", "skill_dirs", "file_count", "scan_score", "scan_severity",
                      "scan_rec", "scan_top", "scan_malicious", "evaluated_at"):
                r[k] = prev.get(k)
        else:
            tmp = tempfile.mkdtemp(prefix="radar-")
            try:
                clone(r["url"], tmp + "/r")
                paths = inspect(r, tmp + "/r")
                if fresh:
                    for k in ("scan_score", "scan_severity", "scan_rec", "scan_top", "scan_malicious"):
                        r[k] = prev.get(k)
                else:
                    scan(r, tmp + "/r", a.skillspector)
                r["evaluated_at"] = T
                blocked = r.get("scan_malicious") and r.get("scan_rec") == "DO_NOT_INSTALL"
                if need_review and not blocked and r["usability"] >= 40 and len(queue) < a.review_n:
                    fn = r["repo"].replace("/", "__") + ".md"
                    open(os.path.join(a.out, "packets", fn), "w").write(packet(r, tmp + "/r", paths))
                    queue.append({"repo": r["repo"], "packet": "packets/" + fn})
            except Exception as e:
                r.update(kind="프로젝트", usability=0, usability_missing="클론 실패: " + str(e)[:80], skill_dirs=[],
                         file_count=0, scan_score=None, scan_severity="해당 없음", scan_rec="해당 없음", scan_top="",
                         scan_malicious=False, evaluated_at=T)
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        for k in ("agent_fit", "agent_issue_risk", "agent_note", "reviewed_at"):
            if prev and prev.get(k) and not need_review:
                r[k] = prev[k]
    json.dump({"rows": chosen, "pool_size": len(pool), "pool_base_date": base}, open(os.path.join(a.out, "collected.json"), "w"), ensure_ascii=False)
    json.dump(queue, open(os.path.join(a.out, "review_queue.json"), "w"), ensure_ascii=False, indent=1)
    json.dump(hist, open(os.path.join(a.out, "history.partial.json"), "w"), ensure_ascii=False)
    print(json.dumps({"pool": len(pool), "evaluated": len(chosen), "review_queue": len(queue)}, ensure_ascii=False))


# ── ③ 편입 판정 (rules/adopt.md 판정표와 같은 순서) ────────────────────────
def decide(r):
    rec, u, rel, fit, risk = r["scan_rec"], r["usability"], r["relevance"], r.get("agent_fit"), r.get("agent_issue_risk")
    sec = r["kind"] in ("Skill", "MCP")
    if sec and r.get("scan_malicious") and rec == "DO_NOT_INSTALL":
        return "차단", f"악성 신호(HIGH↑): {r['scan_top']}"
    if fit == "부적합":
        return "제외", "에이전트: " + (r.get("agent_note") or "내 작업과 맞지 않음")
    if sec and rec in ("DO_NOT_INSTALL", "CAUTION", "스캔 실패"):
        return "보류", f"권한형 위험 {rec}({r['scan_score']}): {r['scan_top']} — 기능상 필요한지 직접 확인"
    if u >= 60 and rel >= 40:
        if fit in ("적합", "부분") and risk != "높음":
            return "편입 후보", f"사용성 {u}·관련도 {rel}·에이전트 {fit}: {r.get('agent_note', '')}"
        if fit is None:
            return "관찰", "에이전트 드릴다운 대기"
        return "관찰", f"이슈 위험 {risk}: {r.get('agent_note', '')}"
    if u >= 40:
        return "관찰", f"사용성 {u} — 1~2주 뒤 재평가"
    return "제외", "사용성 부족: " + r["usability_missing"][:60]


def replace_hint(r, stack):
    text = " ".join([r["repo"], r["description"], r["topics"]]).lower()
    hits = [s["name"] for s in stack if any(k.lower() in text for k in s.get("keywords", []))]
    return "교체 후보: " + ", ".join(hits) if hits else "-"


def finalize(a):
    col = json.load(open(os.path.join(a.out, "collected.json")))
    hist = json.load(open(os.path.join(a.out, "history.partial.json")))
    reviews = {}
    rp = os.path.join(a.out, "agent_review.json")
    if os.path.exists(rp):
        reviews = {x["repo"]: x for x in json.load(open(rp))}
    stack = json.load(open(a.my_stack)) if a.my_stack and os.path.exists(a.my_stack) else []
    rows = col["rows"]
    for r in rows:
        rv = reviews.get(r["repo"])
        if rv:
            r["agent_fit"], r["agent_issue_risk"], r["agent_note"], r["reviewed_at"] = rv.get("fit"), rv.get("issue_risk"), rv.get("note", "")[:160], T
        r.setdefault("agent_fit", None); r.setdefault("agent_issue_risk", None); r.setdefault("agent_note", "")
        r["decision"], r["reason"] = decide(r)
        r["adopt_target"] = {"Skill": "~/.claude/skills/", "MCP": "claude mcp add", "프로젝트": "프로젝트 의존성/참고"}[r["kind"]] if r["decision"] == "편입 후보" else "-"
        r["replace"] = replace_hint(r, stack)
        r["first_seen"] = hist.setdefault("seen", {}).setdefault(r["repo"], T)
        r["is_new"] = "신규" if r["first_seen"] == T else "재등장"
        r["date"] = T
        r["agent_fit"] = r["agent_fit"] or "미검토"
        r["skill_dirs"] = ", ".join(r["skill_dirs"]) if isinstance(r["skill_dirs"], list) else r["skill_dirs"]
        hist.setdefault("evals", {})[r["repo"]] = {k: r.get(k) for k in (
            "kind", "usability", "usability_missing", "skill_dirs", "file_count", "scan_score", "scan_severity", "scan_rec",
            "scan_top", "scan_malicious", "evaluated_at", "pushed_at", "agent_fit", "agent_issue_risk", "agent_note",
            "reviewed_at", "decision", "reason", "url", "description", "relevance", "overlap", "stars", "gain_7d", "replace")}
        hist["evals"][r["repo"]]["last_seen"] = T
        r.pop("_prio", None); r["skill_dirs"] = r["skill_dirs"][:200]
    hist["evals"] = {k: v for k, v in hist["evals"].items() if days_since(v.get("last_seen", T)) <= 45}
    order = {"편입 후보": 0, "보류": 1, "관찰": 2, "차단": 3, "제외": 4}
    fitrank = {"적합": 0, "부분": 1, "미검토": 2, "부적합": 3}
    rows.sort(key=lambda x: (order[x["decision"]], fitrank.get(x["agent_fit"], 2), -(x["gain_7d"] or 0), -x["relevance"]))
    day = {"date": T, "pool": col["pool_size"], "evaluated": len(rows),
           "scanned": sum(1 for r in rows if r["scan_score"] is not None),
           "reviewed": sum(1 for r in rows if r["agent_fit"] != "미검토")}
    for k in order:
        day[k] = sum(1 for r in rows if r["decision"] == k)
    hist["days"] = [d for d in hist.get("days", []) if d["date"] != T] + [day]
    hist["days"] = hist["days"][-120:]
    hist["version"] = 2
    week = [dict(repo=k, **{x: v.get(x) for x in ("decision", "reason", "url", "description", "relevance", "overlap", "stars",
                                                  "gain_7d", "agent_fit", "agent_note", "replace", "last_seen")})
            for k, v in hist["evals"].items() if days_since(v.get("last_seen", T)) < 7]
    week.sort(key=lambda x: (order.get(x["decision"], 9), -(x["gain_7d"] or 0)))
    code = open(os.path.abspath(__file__), encoding="utf-8").read()
    meta = [{"label": "oss_radar.py", "value": code, "type": "code", "lang": "python"},
            {"label": "입력", "value": f"GitHub 검색 API 풀 {col['pool_size']}개(별 수 일별 기록, {col['pool_base_date']}부터) · 얕은 클론 · SkillSpector --no-llm · 에이전트 드릴다운 {day['reviewed']}건"},
            {"label": "실행일(KST)", "value": T}]
    json.dump({"rows": rows, "meta": meta}, open(os.path.join(a.out, "candidates.json"), "w"), ensure_ascii=False, indent=1)
    json.dump({"rows": hist["days"], "meta": meta[1:]}, open(os.path.join(a.out, "daily.json"), "w"), ensure_ascii=False)
    json.dump({"rows": week, "meta": meta[1:]}, open(os.path.join(a.out, "weekly.json"), "w"), ensure_ascii=False)
    json.dump(hist, open(os.path.join(a.out, "history.json"), "w"), ensure_ascii=False)
    top = next((r for r in rows if r["decision"] == "편입 후보"), None)
    print(json.dumps(dict(day, top=top["repo"] if top else None, top_reason=top["reason"] if top else None), ensure_ascii=False))


def load_hist(p):
    h = json.load(open(p)) if p and os.path.exists(p) else {}
    h.setdefault("days", []); h.setdefault("seen", {}); h.setdefault("stars", {}); h.setdefault("evals", {})
    return h


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["collect", "finalize"])
    ap.add_argument("--out", default="out")
    ap.add_argument("--history")
    ap.add_argument("--max-eval", type=int, default=25)
    ap.add_argument("--review-n", type=int, default=8)
    ap.add_argument("--my-stack")
    ap.add_argument("--skillspector", default=shutil.which("skillspector") or "skillspector")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    collect(a) if a.cmd == "collect" else finalize(a)


if __name__ == "__main__":
    main()
