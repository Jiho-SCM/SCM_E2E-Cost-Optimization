"""월별 리포트. 공개 저장소에는 상대 지표(%, 지수)만 쓴다. 절대 금액·물량은 출력하지 않는다."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .evaluation import LEVERS


def _pct(x):
    return f"{x * 100:.1f}%"


def backtest_markdown(bt: pd.DataFrame, total: pd.Series, storage: dict, title: str) -> str:
    by_lever = bt.groupby("lever")[["actual", "saving"]].sum()
    grand = total.sum()
    lines = [f"# {title}", "",
             "> 합성 데이터 기준 예시입니다. 실제 성과는 비공개 데이터로 같은 코드를 돌려 상대 지표로만 공개합니다.", "",
             "## 레버별 잠재 절감 (총 물류비 대비)", "",
             "| 레버 | 내용 | 해당 구간 비용 대비 | 총 물류비 대비 |", "|---|---|---|---|"]
    for lv, r in by_lever.iterrows():
        lines.append(f"| {lv} | {LEVERS[lv]} | {_pct(r.saving / r.actual)} | {_pct(r.saving / grand)} |")
    lines.append(f"| 합계 | 레버 A·B·D·E | | **{_pct(by_lever.saving.sum() / grand)}** |")
    lines += ["", "## 월별 잠재 절감률 (총 물류비 대비)", "", "| 월 | 절감률 |", "|---|---|"]
    m = bt.groupby("month").saving.sum() / total
    for k, v in m.items():
        lines.append(f"| {k} | {_pct(v)} |")
    lines += ["", "## 보관 (레버 G)", "",
              f"- 소진 12개월 이상 재고가 월 보관비의 {_pct(storage['slow_share'])}를 차지 ({storage['slow_items']}개 품목·센터)",
              "- 보관비는 실제 사용 면적 기준이라, 이 재고를 정리한 만큼 매달 비례해서 줄어듭니다.", ""]
    return "\n".join(lines)


def monthly_markdown(ev: pd.DataFrame, month: str, total_baseline: float) -> str:
    """2027 월별 리포트 (evaluation.evaluate_live 결과 사용)."""
    m = ev[ev.month == month].set_index("lever")
    real, pot = m.realized.sum(), m.potential.sum()
    lines = [f"# {month} 성과 리포트", "",
             f"- 반사실 대비 실현 절감률: **{_pct(real / total_baseline)}**",
             f"- 추천을 모두 따랐다면: {_pct(pot / total_baseline)}",
             f"- 실현 ÷ 잠재: {_pct(real / pot) if pot else '-'}", "",
             "| 레버 | 내용 | 실현 절감률 | 잠재 절감률 |", "|---|---|---|---|"]
    for lv, r in m.iterrows():
        lines.append(f"| {lv} | {LEVERS[lv]} | {_pct(r.realized / total_baseline)} | {_pct(r.potential / total_baseline)} |")
    lines += ["", "## 이번 달 규칙 변경", "", "- (없음)", ""]
    return "\n".join(lines)


def write(text: str, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
