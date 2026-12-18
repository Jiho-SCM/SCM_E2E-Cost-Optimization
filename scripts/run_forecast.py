"""수요예측 롤링 백테스트.

python scripts/run_forecast.py                     # 합성 데이터 → reports/forecast_synthetic.md
python scripts/run_forecast.py --weekly <csv>      # 비공개 실데이터 (region, cat, week, qty)
딥러닝 모델은 PyTorch가 필요하다: pip install -r requirements-forecast.txt
"""
import argparse
import importlib.util

import _path  # noqa: F401
import pandas as pd

from e2e_cost import forecast as F
from e2e_cost.config import ROOT


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weekly")
    ap.add_argument("--out", default=str(ROOT / "reports" / "forecast_synthetic.md"))
    a = ap.parse_args()
    w = pd.read_csv(a.weekly, parse_dates=["week"]) if a.weekly else F.synthetic_weekly()
    d = F.Data(w)
    origins = list(range(104, d.T - F.H + 1, 4))
    models = ["naive", "ma4", "sn", "gbm"] + (["dl"] if importlib.util.find_spec("torch") else [])
    r = F.rolling_backtest(d, origins, models)
    tab = F.wape_table(r)
    lines = ["# 수요예측 백테스트" + (" (합성 데이터)" if not a.weekly else ""), "",
             f"마지막 해에 4주마다 예측 시점 {len(origins)}개, 1~8주 앞 예측. 값은 WAPE(%) — 낮을수록 좋다.", "",
             "| 모델 | " + " | ".join(tab.columns) + " |", "|---" * (len(tab.columns) + 1) + "|"]
    for m, row in tab.iterrows():
        lines.append(f"| {m} | " + " | ".join(f"{v:.1f}" for v in row) + " |")
    if "dl" not in models:
        lines += ["", "PyTorch가 없어 딥러닝 모델(dl)은 빠졌습니다."]
    with open(a.out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
