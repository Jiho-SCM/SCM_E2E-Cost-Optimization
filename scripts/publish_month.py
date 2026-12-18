"""비공개 월 마감 결과(public.json, 비율만)를 공개 리포트로 옮긴다.

python scripts/publish_month.py path/to/public.json
  → reports/2027-MM.md 생성, README '2027년 누적 성과' 표에 한 줄 추가(같은 달이면 교체)

public.json은 비공개 저장소의 monthly/run_month.py가 만든다. 금액·물량은 들어 있지 않다.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOISE = {"total": 1.2, "E": 3.6, "B": 3.4, "A": 1.0}   # 2026 리허설 표준편차 × 2 (실현 절감률, %p)
NATURAL = {"E": 52.4, "B": 44.5, "A": 4.0}             # 2026 자연 일치율 (%)
NAMES = {"A": "하역항", "B": "출고센터", "C": "해상 입찰", "E": "출고 배차", "F": "포워더 수수료"}


def fmt(v, suffix="%"):
    return "-" if v is None else f"{v:+.1f}{suffix}" if suffix == "%p" else f"{v:.1f}{suffix}"


def verdict(v, band):
    if v is None:
        return "-"
    return "성과" if v > band else ("악화" if v < -band else "잡음 범위")


def render(p: dict) -> str:
    t = p["total"]
    lines = [f"# {p['month']} 성과 리포트", "",
             f"- 기준 방식 대비 실현 절감률: **{fmt(t['realized_pct'])}** ({verdict(t['realized_pct'], NOISE['total'])}, 잡음 범위 ±{NOISE['total']}%)",
             f"- 추천을 모두 따랐다면: {fmt(t['potential_pct'])}",
             f"- 실현 ÷ 잠재: {fmt(t['capture_pct'])}",
             f"- 기준선 {p['baseline']}, 알고리즘 {p['algo']}", "",
             "| 레버 | 실현 절감률 | 판정 | 잠재 절감률 | 채택률 | 2026 자연 일치율 |", "|---|---|---|---|---|---|"]
    for k, v in p["levers"].items():
        band = NOISE.get(k)
        lines.append(f"| {k} {NAMES.get(k, '')} | {fmt(v['realized_pct'])} | {verdict(v['realized_pct'], band) if band else '-'} | "
                     f"{fmt(v['potential_pct'])} | {fmt(v.get('adoption_pct'))} | {fmt(NATURAL.get(k))} |")
    d = p.get("D", {})
    lines += ["", "## 예외비용 지표 (D)", "",
              f"- CFS 작업: 기준 기대치의 {fmt(d.get('cfs_vs_expected'))}",
              f"- 프리타임 초과: 기준 기대치의 {fmt(d.get('ft_over_vs_expected'))}",
              "", "각 레버의 절감률은 그 레버의 기준 비용 대비, 합계는 전체 운송비 대비입니다.", "",
              "## 이번 달 규칙 변경", "", "- (없음)", ""]
    return "\n".join(lines)


def update_readme(p: dict) -> None:
    path = ROOT / "README.md"
    text = path.read_text(encoding="utf-8")
    t = p["total"]
    row = f"| [{p['month']}](reports/{p['month']}.md) | {fmt(t['realized_pct'])} | {fmt(t['potential_pct'])} | {verdict(t['realized_pct'], NOISE['total'])} |"
    head = "| 월 | 반사실 대비 실현 절감률 | 추천을 모두 따랐다면 | 판정 |\n|---|---|---|---|\n"
    start = text.index(head) + len(head)
    end = text.index("\n\n", start)
    rows = [r for r in text[start:end].splitlines() if r.strip() and "매달 갱신" not in r and f"[{p['month']}]" not in r]
    rows.append(row)
    rows.sort()
    path.write_text(text[:start] + "\n".join(rows) + text[end:], encoding="utf-8")


def main(src: str) -> None:
    p = json.loads(Path(src).read_text(encoding="utf-8"))
    if not re.fullmatch(r"20\d\d-\d\d", p["month"]):
        sys.exit(f"월 표기가 YYYY-MM이 아닙니다: {p['month']} (리허설 결과는 공개하지 않습니다)")
    md = render(p)
    big = [n for n in re.findall(r"(?<![\d-])\d[\d,]{3,}(?![\d-])", md) if not re.fullmatch(r"20\d\d", n)]
    if big:
        sys.exit(f"공개 리포트에 1,000 이상의 숫자가 있습니다: {big}")
    out = ROOT / "reports" / f"{p['month']}.md"
    out.write_text(md, encoding="utf-8")
    update_readme(p)
    print(f"wrote {out.relative_to(ROOT)} and README row")


if __name__ == "__main__":
    main(sys.argv[1])
