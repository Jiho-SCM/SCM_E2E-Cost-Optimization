"""과거 데이터 백테스트 + 기준 정책 고정.

python scripts/run_backtest.py                       # 합성 데이터
python scripts/run_backtest.py --data data/private   # 실제 데이터 (비공개 저장소에서만)
"""
import argparse
from pathlib import Path

import _path  # noqa: F401

from e2e_cost import config as C
from e2e_cost import evaluation, pipeline, report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=C.SAMPLE_DIR)
    ap.add_argument("--out", type=Path, default=C.REPORT_DIR / "backtest_2026_synthetic.md")
    args = ap.parse_args()

    data = pipeline.load(args.data)
    policy = evaluation.freeze_baseline_policy(data)
    evaluation.save_policy(policy, args.data / "baseline_policy.json")

    bt = evaluation.backtest(data)
    total = evaluation.total_cost_by_month(data)
    md = report.backtest_markdown(bt, total, evaluation.storage_view(data), "2026 백테스트 (합성 데이터)")
    report.write(md, args.out)
    print(md)


if __name__ == "__main__":
    main()
