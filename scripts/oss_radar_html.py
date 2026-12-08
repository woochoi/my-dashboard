#!/usr/bin/env python3
"""오픈소스 흡수 레이더 — finalize 결과(out/*.json)를 브라우저로 보는 HTML 한 장으로 만든다.

    python3 -I scripts/oss_radar_html.py --out out
        → out/dashboard.html (외부 파일·인터넷 없이 열리는 정적 페이지)

읽는 파일: candidates.json · daily.json · weekly.json (finalize 가 만든 것). 수집·판정 로직은 건드리지 않는다.
레포 설명 등은 GitHub 에서 온 남의 글이므로 모두 이스케이프해서 글자로만 넣는다.
"""
import argparse, html, json, os, sys

ORDER = ["편입 후보", "보류", "관찰", "차단", "제외"]
# 판정 = 상태 → 상태 색 + 아이콘 + 글자 (색만으로 뜻을 전하지 않는다)
BADGE = {"편입 후보": ("good", "✓"), "보류": ("warning", "!"), "관찰": ("watch", "○"),
         "차단": ("critical", "✕"), "제외": ("muted", "–")}


def esc(v):
    return html.escape("" if v is None else str(v), quote=True)


def link(url, text):
    url = url or ""
    if not url.startswith("https://github.com/"):
        return esc(text)
    return f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">{esc(text)}</a>'


def gain(v):
    return '<span class="dim">쌓는 중</span>' if v is None else f"{'+' if v > 0 else ''}{v:,}"


def num(v):
    return '<span class="dim">–</span>' if v is None else esc(v)


def badge(d):
    cls, icon = BADGE.get(d, ("muted", "·"))
    return f'<span class="badge {cls}"><span aria-hidden="true">{icon}</span> {esc(d)}</span>'


def load(out, name):
    p = os.path.join(out, name)
    if not os.path.exists(p):
        sys.exit(f"{p} 가 없습니다. 먼저 finalize 를 실행하세요.")
    return json.load(open(p, encoding="utf-8"))


def tiles(day):
    items = [("풀", day.get("pool"), ""), ("평가", day.get("evaluated"), ""),
             ("드릴다운", day.get("reviewed"), "")] + [(k, day.get(k, 0), k) for k in ORDER]
    out = []
    for label, v, d in items:
        head = badge(d) if d else f'<span class="tile-label">{esc(label)}</span>'
        out.append(f'<div class="tile">{head}<div class="tile-num">{num(v)}</div></div>')
    return "".join(out)


def scan_cell(r):
    rec = r.get("scan_rec")
    if rec in (None, "해당 없음"):
        return '<span class="dim">해당 없음</span>'
    score = r.get("scan_score")
    top = r.get("scan_top") or ""
    s = f"{esc(rec)}" + (f" · {esc(score)}" if score is not None else "")
    return s + (f'<div class="sub">{esc(top)}</div>' if top else "")


def cand_rows(rows):
    out = []
    for r in rows:
        fit = r.get("agent_fit") or "미검토"
        risk = r.get("agent_issue_risk")
        note = r.get("agent_note") or ""
        replace = r.get("replace") if r.get("replace") not in (None, "-") else ""
        out.append(
            f'<tr data-decision="{esc(r.get("decision"))}" data-text="{esc((r.get("repo","") + " " + (r.get("description") or "")).lower())}">'
            f'<td>{badge(r.get("decision"))}</td>'
            f'<td class="repo">{link(r.get("url"), r.get("repo"))}<span class="tag">{esc(r.get("is_new"))}</span>'
            f'<div class="sub">{esc(r.get("description"))}</div></td>'
            f'<td>{esc(r.get("kind"))}</td>'
            f'<td class="n">{gain(r.get("gain_1d"))}</td><td class="n">{gain(r.get("gain_7d"))}</td><td class="n">{gain(r.get("gain_30d"))}</td>'
            f'<td class="n">{num(r.get("relevance"))}</td>'
            f'<td class="mid">{esc(r.get("overlap"))}</td>'
            f'<td class="n">{num(r.get("usability"))}<div class="sub">{esc(r.get("usability_missing"))}</div></td>'
            f'<td class="mid">{scan_cell(r)}</td>'
            f'<td class="long">{esc(fit)}{" · 이슈 " + esc(risk) if risk else ""}<div class="sub">{esc(note)}</div></td>'
            f'<td class="long">{esc(r.get("reason"))}{"<div class=sub>" + esc(replace) + "</div>" if replace else ""}</td>'
            "</tr>")
    return "".join(out)


def week_rows(rows):
    return "".join(
        f'<tr><td>{badge(r.get("decision"))}</td><td class="repo">{link(r.get("url"), r.get("repo"))}'
        f'<div class="sub">{esc(r.get("description"))}</div></td>'
        f'<td class="n">{gain(r.get("gain_7d"))}</td><td>{esc(r.get("agent_fit") or "미검토")}</td>'
        f'<td>{esc(r.get("reason"))}</td><td>{esc(r.get("last_seen"))}</td></tr>' for r in rows)


def trend_svg(days):
    """날짜별 판정 개수 누적 막대 (막대마다 hover 툴팁, 아래에 같은 내용의 표)."""
    days = days[-30:]
    if not days:
        return ""
    W, H, PL, PB, PT = 720, 220, 36, 28, 12
    mx = max(sum(d.get(k, 0) for k in ORDER) for d in days) or 1
    bw = min(28, (W - PL - 8) / len(days) - 6)
    step = (W - PL - 8) / len(days)
    ticks = sorted({0, mx, round(mx / 2)})
    g = []
    for t in ticks:
        y = PT + (H - PT - PB) * (1 - t / mx)
        g.append(f'<line class="grid" x1="{PL}" x2="{W-4}" y1="{y:.1f}" y2="{y:.1f}"/>'
                 f'<text class="axis" x="{PL-6}" y="{y+4:.1f}" text-anchor="end">{t}</text>')
    for i, d in enumerate(days):
        x = PL + step * i + (step - bw) / 2
        y0 = H - PB
        tip = esc(d.get("date")) + "&#10;" + "&#10;".join(f"{k} {d.get(k, 0)}" for k in ORDER)
        segs = []
        for k in ORDER:
            v = d.get(k, 0)
            if not v:
                continue
            h = (H - PT - PB) * v / mx
            segs.append(f'<rect class="seg {BADGE[k][0]}" x="{x:.1f}" y="{y0-h+1:.1f}" width="{bw:.1f}" height="{max(h-2,1):.1f}" rx="2"/>')
            y0 -= h
        g.append(f'<g class="bar" data-tip="{tip}">{"".join(segs)}'
                 f'<rect class="hit" x="{PL + step*i:.1f}" y="{PT}" width="{step:.1f}" height="{H-PT-PB}"/></g>')
        if len(days) <= 10 or i % max(1, len(days) // 8) == 0 or i == len(days) - 1:
            g.append(f'<text class="axis" x="{x + bw/2:.1f}" y="{H-8}" text-anchor="middle">{esc(d.get("date","")[5:])}</text>')
    legend = "".join(f'<span class="lg"><span class="sw {BADGE[k][0]}"></span>{esc(k)}</span>' for k in ORDER)
    table = "".join(f"<tr><td>{esc(d.get('date'))}</td><td class=n>{num(d.get('pool'))}</td><td class=n>{num(d.get('evaluated'))}</td>"
                    + "".join(f"<td class=n>{d.get(k, 0)}</td>" for k in ORDER) + "</tr>" for d in reversed(days))
    note = '<p class="dim">기록이 이틀 이상 쌓이면 날짜별 추이가 보입니다.</p>' if len(days) < 2 else ""
    return (f'<div class="legend">{legend}</div><svg viewBox="0 0 {W} {H}" role="img" aria-label="날짜별 판정 개수">{"".join(g)}</svg>{note}'
            f'<details><summary>표로 보기</summary><table><thead><tr><th>날짜</th><th>풀</th><th>평가</th>'
            + "".join(f"<th>{esc(k)}</th>" for k in ORDER) + f"</tr></thead><tbody>{table}</tbody></table></details>")


CSS = """
:root{color-scheme:light;--bg:#f7f7f5;--surface:#fff;--line:#e4e4e0;--text:#191919;--text2:#666;--grid:#ececec;
--good:#0aac23;--warning:#fbb315;--critical:#dc3c3d;--watch:#257de0;--muted:#b4b4b0;--link:#1b64be}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#111;--surface:#191919;--line:#2e2e2e;--text:#efefef;--text2:#9c9c9c;
--grid:#2a2a2a;--watch:#338ced;--muted:#5a5a5a;--link:#6aabf1}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.5 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Pretendard",sans-serif}
main{max-width:1600px;margin:0 auto;padding:28px 24px 64px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:32px 0 12px}
.meta,.dim,.sub{color:var(--text2)}.sub{font-size:12px;margin-top:2px}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(120px,1fr));gap:10px;margin-top:20px}
.tile{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.tile-label{color:var(--text2);font-size:13px}.tile-num{font-size:26px;font-weight:650;margin-top:4px;font-variant-numeric:tabular-nums}
.top{margin-top:16px;background:var(--surface);border:1px solid var(--line);border-left:4px solid var(--good);border-radius:8px;padding:12px 16px}
.card{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:16px;overflow-x:auto}
table{border-collapse:collapse;width:100%}th,td{text-align:left;vertical-align:top;padding:8px 10px;border-bottom:1px solid var(--line)}
th{font-size:12px;color:var(--text2);font-weight:600;white-space:nowrap;position:sticky;top:0;background:var(--surface)}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}td.repo{min-width:220px;max-width:280px}td.mid{min-width:130px}td.n .sub{white-space:normal;max-width:130px;margin-left:auto}td.long{min-width:200px;max-width:240px}
a{color:var(--link);text-decoration:none;font-weight:600}a:hover{text-decoration:underline}
.tag{margin-left:6px;font-size:11px;color:var(--text2);border:1px solid var(--line);border-radius:4px;padding:0 4px}
.badge{display:inline-flex;gap:4px;align-items:center;white-space:nowrap;font-size:12px;font-weight:600;border-radius:999px;padding:2px 8px;
border:1px solid currentColor;color:var(--text)}.badge span{font-weight:800}
.badge.good span{color:var(--good)}.badge.warning span{color:#c48700}.badge.critical span{color:var(--critical)}.badge.watch span{color:var(--watch)}.badge.muted span{color:var(--text2)}
.badge.good{border-color:var(--good)}.badge.warning{border-color:var(--warning)}.badge.critical{border-color:var(--critical)}.badge.watch{border-color:var(--watch)}.badge.muted{border-color:var(--muted)}
.filters{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:12px}
.filters button{font:inherit;font-size:13px;border:1px solid var(--line);background:var(--surface);color:var(--text);border-radius:999px;padding:4px 12px;cursor:pointer}
.filters button[aria-pressed=true]{background:var(--text);color:var(--surface);border-color:var(--text)}
.filters input{font:inherit;margin-left:auto;padding:5px 10px;border:1px solid var(--line);border-radius:8px;background:var(--surface);color:var(--text);min-width:220px}
svg{width:100%;height:auto;display:block}.grid{stroke:var(--grid);stroke-width:1}.axis{fill:var(--text2);font-size:11px}
.seg.good{fill:var(--good)}.seg.warning{fill:var(--warning)}.seg.critical{fill:var(--critical)}.seg.watch{fill:var(--watch)}.seg.muted{fill:var(--muted)}
.hit{fill:transparent}.bar:hover .seg{opacity:.85}
.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:var(--text2);margin-bottom:6px}
.lg{display:inline-flex;align-items:center;gap:6px}.sw{width:10px;height:10px;border-radius:3px;display:inline-block}
.sw.good{background:var(--good)}.sw.warning{background:var(--warning)}.sw.critical{background:var(--critical)}.sw.watch{background:var(--watch)}.sw.muted{background:var(--muted)}
#tip{position:fixed;pointer-events:none;background:var(--surface);color:var(--text);border:1px solid var(--line);border-radius:8px;padding:8px 10px;
font-size:12px;white-space:pre;box-shadow:0 4px 16px rgba(0,0,0,.12);display:none;z-index:9}
details{margin-top:10px}summary{cursor:pointer;color:var(--text2);font-size:13px}
.empty{padding:16px;color:var(--text2)}
"""

JS = """
const rows=[...document.querySelectorAll('#cand tbody tr')];let cur='전체';
const q=document.getElementById('q'),cnt=document.getElementById('cnt');
function apply(){const t=q.value.trim().toLowerCase();let n=0;
 rows.forEach(r=>{const ok=(cur==='전체'||r.dataset.decision===cur)&&(!t||r.dataset.text.includes(t));r.hidden=!ok;if(ok)n++});cnt.textContent=n+'개';}
document.querySelectorAll('.filters button').forEach(b=>b.addEventListener('click',()=>{
 document.querySelectorAll('.filters button').forEach(x=>x.setAttribute('aria-pressed','false'));b.setAttribute('aria-pressed','true');cur=b.dataset.f;apply();}));
q.addEventListener('input',apply);apply();
const tip=document.getElementById('tip');
document.querySelectorAll('.bar').forEach(g=>{g.addEventListener('mousemove',e=>{tip.textContent=g.dataset.tip;tip.style.display='block';
 tip.style.left=Math.min(e.clientX+14,innerWidth-180)+'px';tip.style.top=(e.clientY+14)+'px';});g.addEventListener('mouseleave',()=>tip.style.display='none');});
"""


def build(out):
    cand, daily, weekly = load(out, "candidates.json"), load(out, "daily.json"), load(out, "weekly.json")
    rows, days, week = cand.get("rows", []), daily.get("rows", []), weekly.get("rows", [])
    day = days[-1] if days else {}
    date = day.get("date") or (rows[0].get("date") if rows else "")
    meta = {m.get("label"): m.get("value") for m in daily.get("meta", [])}
    top = next((r for r in rows if r.get("decision") == "편입 후보"), None)
    top_html = (f'<div class="top"><b>오늘의 1순위:</b> {link(top.get("url"), top.get("repo"))} — {esc(top.get("reason"))}</div>'
                if top else '<div class="top" style="border-left-color:var(--muted)"><b>오늘의 1순위:</b> 없음 (편입 후보 없음)</div>')
    counts = {k: sum(1 for r in rows if r.get("decision") == k) for k in ORDER}
    btns = f'<button data-f="전체" aria-pressed="true">전체 {len(rows)}</button>' + "".join(
        f'<button data-f="{esc(k)}" aria-pressed="false">{esc(k)} {counts[k]}</button>' for k in ORDER)
    heads = ["판정", "레포", "유형", "+1일", "+7일", "+30일", "관련도", "겹치는 내 작업", "사용성", "보안 스캔", "에이전트 판정", "이유 · 교체"]
    thead = "".join(f'<th class="{"n" if h in ("+1일", "+7일", "+30일", "관련도", "사용성") else ""}">{h}</th>' for h in heads)
    cand_body = cand_rows(rows) if rows else f'<tr><td colspan="{len(heads)}" class="empty">오늘 평가한 레포가 없습니다.</td></tr>'
    week_body = week_rows(week) if week else '<tr><td colspan="6" class="empty">최근 7일 기록이 없습니다.</td></tr>'
    page = f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>오픈소스 흡수 레이더 · {esc(date)}</title><style>{CSS}</style></head>
<body><main>
<h1>오픈소스 흡수 레이더</h1>
<div class="meta">{esc(date)} (KST) · ① 발굴 → ② 검증 → ③ 편입 · {esc(meta.get("입력", ""))}</div>
<div class="tiles">{tiles(day)}</div>
{top_html}
<h2>오늘 평가한 레포</h2>
<div class="card">
<div class="filters">{btns}<span class="dim" id="cnt"></span><input id="q" type="search" placeholder="레포·설명 검색" aria-label="레포·설명 검색"></div>
<table id="cand"><thead><tr>{thead}</tr></thead><tbody>{cand_body}</tbody></table>
<p class="dim sub">+1일·+7일·+30일 = 기간별 별 증가량. "쌓는 중"은 비교할 과거 기록이 아직 없다는 뜻입니다. SAFE 판정은 안전 증명이 아닙니다.</p>
</div>
<h2>날짜별 판정 추이</h2>
<div class="card">{trend_svg(days)}</div>
<h2>최근 7일 본 레포</h2>
<div class="card"><table><thead><tr><th>판정</th><th>레포</th><th class="n">+7일</th><th>에이전트</th><th>이유</th><th>마지막으로 본 날</th></tr></thead>
<tbody>{week_body}</tbody></table></div>
</main><div id="tip" role="tooltip"></div><script>{JS}</script></body></html>"""
    path = os.path.join(out, "dashboard.html")
    open(path, "w", encoding="utf-8").write(page)
    print(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    build(ap.parse_args().out)


if __name__ == "__main__":
    main()
