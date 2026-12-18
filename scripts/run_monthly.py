"""월별 성과 리포트 (2027 운영).

python scripts/run_monthly.py --month 2027-03                                  # 데모 데이터
python scripts/run_monthly.py --month 2027-03 --data data/private/2027 \\
       --policy data/private/baseline_policy.json --out reports/2027-03.md      # 실제
"""
import argparse
from pathlib import Path

import _path  # noqa: F401

from e2e_cost import config as C
from e2e_cost import evaluation, pipeline, report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", required=True)
    ap.add_argument("--data", type=Path, default=C.SAMPLE_DIR / "demo_2027")
    ap.add_argument("--policy", type=Path, default=C.SAMPLE_DIR / "baseline_policy.json")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    data = pipeline.load(args.data)
    policy = evaluation.load_policy(args.policy)
    ev = evaluation.evaluate_live(data, policy)
    month_rows = ev[ev.month == args.month]
    if month_rows.empty:
        raise SystemExit(f"{args.month} 데이터가 없습니다.")
    # 분모 = 반사실 총비용 (수입 A·D + 출고 B). E의 baseline은 B의 actual과 겹치므로 제외
    total_baseline = month_rows[month_rows.lever.isin(["A", "D", "B"])].baseline.sum()
    md = report.monthly_markdown(ev, args.month, total_baseline)
    out = args.out or (C.REPORT_DIR / "demo" / f"{args.month}.md")
    report.write(md, out)
    print(md)


if __name__ == "__main__":
    main()
