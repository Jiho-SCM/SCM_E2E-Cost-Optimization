"""레버 G: 보관 재고 우선순위.

보관비는 실제 사용 면적(PLT × 평 환산 배율) × 평당 요율로 청구된다.
  PLT당 월 보관비      = PLT_TO_PYEONG × 평당 요율
  남은 보관비(품목 i)  = PLT_i × PLT당 월 보관비 × min(예상 소진 개월_i, horizon)
  판촉·처분 우선순위   = 남은 보관비가 큰 순서 (판촉 할인 손실은 영업이 따로 비교)
"""
from __future__ import annotations

import pandas as pd

from ..pipeline import plt_to_pyeong_cost


def prioritize(inventory: pd.DataFrame, slow_months: float = 12.0, horizon_months: float = 24.0) -> pd.DataFrame:
    df = inventory.copy()
    df["monthly_storage_krw"] = plt_to_pyeong_cost(df.plt)
    df["remaining_storage_krw"] = df.monthly_storage_krw * df.months_cover.clip(upper=horizon_months)
    df["slow"] = df.months_cover >= slow_months
    return df.sort_values("remaining_storage_krw", ascending=False).reset_index(drop=True)


def slow_stock_monthly_cost(inventory: pd.DataFrame, slow_months: float = 12.0) -> dict:
    p = prioritize(inventory, slow_months)
    total = p.monthly_storage_krw.sum()
    slow = p.loc[p.slow, "monthly_storage_krw"].sum()
    return {"total_monthly_krw": total, "slow_monthly_krw": slow,
            "slow_share": slow / total if total else 0.0, "slow_items": int(p.slow.sum())}
