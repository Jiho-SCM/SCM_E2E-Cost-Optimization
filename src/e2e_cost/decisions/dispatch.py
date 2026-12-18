"""레버 E: 출고 배차.

기준 방식: 주문 1건 = 차량 배정 1회, 소량도 1톤
알고리즘:
  1) 같은 날 · 같은 센터 · 같은 고객 주문은 합친다
  2) 합친 결과가 소량이면  Σ(수량 × SKU별 택배 단가)  <  최소 차량 운임  일 때 택배로 보낸다
  3) 나머지는 PLT를 실을 수 있는 가장 작은 차량 조합
"""
from __future__ import annotations

import pandas as pd

from ..pipeline import outbound_rate_lut, smallest_truck


def _truck_cost(lut, dc, region, plt):
    return sum(lut[(dc, region, t)] for t in smallest_truck(plt))


def plan(orders: pd.DataFrame, outbound: pd.DataFrame, policy: str = "algorithm",
         dc_col: str = "dc", parcel_max_plt: float = 1.0) -> pd.DataFrame:
    """orders 에는 plt, parcel_krw_unit 열이 있어야 한다 (pipeline.add_plt)."""
    lut = outbound_rate_lut(outbound)
    df = orders.copy()
    df["parcel_line_krw"] = df.qty * df.parcel_krw_unit
    if policy == "baseline":
        keys = ["order_id", "date", dc_col, "customer_id", "region"]
    else:
        keys = ["date", dc_col, "customer_id", "region"]
    g = df.groupby(keys, as_index=False).agg(plt=("plt", "sum"), qty=("qty", "sum"),
                                             parcel_krw=("parcel_line_krw", "sum"),
                                             n_orders=("order_id", "nunique"))
    modes, costs = [], []
    for r in g.itertuples():
        dc = getattr(r, dc_col)
        truck = _truck_cost(lut, dc, r.region, r.plt)
        if policy != "baseline" and r.plt <= parcel_max_plt and r.parcel_krw < truck:
            modes.append("parcel")
            costs.append(r.parcel_krw)
        else:
            modes.append("+".join(smallest_truck(r.plt)))
            costs.append(truck)
    g["mode"] = modes
    g["cost_krw"] = costs
    g["month"] = pd.to_datetime(g["date"]).dt.to_period("M").astype(str)
    return g
