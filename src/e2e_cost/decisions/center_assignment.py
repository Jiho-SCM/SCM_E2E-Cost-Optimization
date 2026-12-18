"""레버 B: 권역별 출고 센터와 입고 배정.

출고 운임(s, r, t) = 요율표[출고센터 s × 도착 권역 r × 톤급 t]
권역 r 의 기본 출고 센터 = PLT당 운임(대표 톤급 기준)이 가장 낮은 센터
입고 배정 비중(s) = s 가 기본 센터인 권역들의 수요 비중 합
"""
from __future__ import annotations

import pandas as pd

from .. import config as C


def per_plt_cost(outbound: pd.DataFrame, trucks=("1t", "5t", "11t")) -> pd.DataFrame:
    """센터 × 권역의 PLT당 운임 (대표 톤급 평균)."""
    df = outbound[outbound.truck.isin(trucks)].copy()
    df["krw_per_plt"] = df.krw / df.truck.map(C.TRUCKS)
    return df.groupby(["dc", "region"]).krw_per_plt.mean().unstack("region")


def best_dc_by_region(outbound: pd.DataFrame, available_dcs=None, tolerance: float = 0.03) -> dict:
    """권역별 기본 출고 센터. 차이가 tolerance(3%) 이내면 대형 센터(DC_A)를 우선한다
    (재고가 가장 많아 결품 위험이 낮음)."""
    m = per_plt_cost(outbound)
    if available_dcs:
        m = m.loc[[d for d in m.index if d in available_dcs]]
    best = {}
    for r in m.columns:
        col = m[r].sort_values()
        pick = col.index[0]
        if "DC_A" in col.index and col["DC_A"] <= col.iloc[0] * (1 + tolerance):
            pick = "DC_A"
        best[r] = pick
    return best


def inbound_allocation(best: dict, demand_share: dict = C.REGION_DEMAND_SHARE) -> dict:
    alloc = {d: 0.0 for d in C.DCS}
    for r, s in demand_share.items():
        alloc[best[r]] += s
    return alloc
