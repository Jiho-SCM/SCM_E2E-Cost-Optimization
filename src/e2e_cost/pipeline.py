"""데이터 로드와 통합 원가 계산.

입력 파일 (data/sample 또는 data/private, 같은 형식)
- containers.csv   : 컨테이너 1대 = 1행 (포워더, 출발항, 하역항, 입고센터, SKU, 수량, ETA, 이송일)
- orders.csv       : 출고 주문 라인 (날짜, 출고센터, 고객, 권역, SKU, 수량)
- inventory.csv    : 재고 스냅숏 (센터, SKU, PLT, 예상 소진 개월)
- sku_master.csv   : SKU별 품목군, PLT당 입수, 택배 단가
- ocean_rates.csv / inland_rates.csv / outbound_rates.csv : 계약 단가표
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

TABLES = ["containers", "orders", "inventory", "sku_master", "ocean_rates", "inland_rates", "outbound_rates"]


def load(folder: Path = C.SAMPLE_DIR) -> dict[str, pd.DataFrame]:
    data = {t: pd.read_csv(folder / f"{t}.csv", encoding="utf-8-sig") for t in TABLES}
    for col in ("eta", "transfer_date"):
        data["containers"][col] = pd.to_datetime(data["containers"][col])
    data["orders"]["date"] = pd.to_datetime(data["orders"]["date"])
    return data


# ---------- 수입: 컨테이너 1대의 비용 ----------

def ocean_cost(rates: pd.DataFrame, forwarder: str, origin: str, pod: str, fx: float = C.FX_KRW_PER_USD) -> float:
    r = rates[(rates.forwarder == forwarder) & (rates.origin == origin) & (rates.pod == pod)]
    if r.empty:
        return np.nan
    r = r.iloc[0]
    return float(r.usd_per_feu * fx + r.others_krw)


def inland_cost(rates: pd.DataFrame, pod: str, dc: str) -> float:
    r = rates[(rates.pod == pod) & (rates.dc == dc)]
    return float(r.krw_per_feu.iloc[0]) if not r.empty else np.nan


def container_costs(containers: pd.DataFrame, ocean: pd.DataFrame, inland: pd.DataFrame,
                    pod_col: str = "pod", dc_col: str = "dc") -> pd.DataFrame:
    """컨테이너별 해상·내륙·예외 비용."""
    o_lut = {(r.forwarder, r.origin, r.pod): r.usd_per_feu * C.FX_KRW_PER_USD + r.others_krw
             for r in ocean.itertuples()}
    i_lut = {(r.pod, r.dc): r.krw_per_feu for r in inland.itertuples()}
    df = containers.copy()
    df["ocean_krw"] = [o_lut.get((f, o, p), np.nan) for f, o, p in zip(df.forwarder, df.origin, df[pod_col])]
    df["inland_krw"] = [i_lut.get((p, d), np.nan) for p, d in zip(df[pod_col], df[dc_col])]
    over = ((df.transfer_date - df.eta).dt.days - df.free_time_days).clip(lower=0)
    df["days_over_free_time"] = over
    df["storage_krw"] = over * C.STORAGE_KRW_PER_CNTR_DAY
    # 센터 직반입이 안 되는 경우 항구에서 꺼내 트럭으로 나눠 싣는 비용
    df["cfs_krw"] = np.where(df.get("cfs_devanning", False), 4.5 * df["inland_krw"], 0.0)
    df["inbound_total_krw"] = df[["ocean_krw", "inland_krw", "storage_krw", "cfs_krw"]].sum(axis=1)
    return df


# ---------- 출고: PLT 환산과 차량 선택 ----------

def add_plt(orders: pd.DataFrame, sku_master: pd.DataFrame) -> pd.DataFrame:
    m = sku_master.set_index("sku")
    df = orders.copy()
    df["units_per_plt"] = df["sku"].map(m["units_per_plt"])
    df["parcel_krw_unit"] = df["sku"].map(m["parcel_krw"])
    df["plt"] = df["qty"] / df["units_per_plt"]
    return df


def smallest_truck(plt: float) -> list[str]:
    """PLT를 실을 수 있는 차량 조합 (11톤을 채우고 남은 양은 가장 작은 차)."""
    trucks = []
    big = C.TRUCKS["11t"]
    while plt > big:
        trucks.append("11t")
        plt -= big
    for t in C.TRUCK_ORDER:
        if plt <= C.TRUCKS[t]:
            trucks.append(t)
            break
    return trucks


def outbound_rate_lut(outbound: pd.DataFrame) -> dict:
    return {(r.dc, r.region, r.truck): r.krw for r in outbound.itertuples()}


def plt_to_pyeong_cost(plt: float) -> float:
    """PLT 보관 시 월 보관비 (실제 사용 면적 기준 과금)."""
    return plt * C.PLT_TO_PYEONG * C.STORAGE_KRW_PER_PYEONG_MONTH
