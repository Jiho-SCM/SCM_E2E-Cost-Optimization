"""기준 정책 vs 실제 vs 알고리즘 비교.

세 가지 비용을 같은 물량·같은 단가로 계산한다.
- baseline : 고정한 기준 방식(예전에 하던 대로)을 그 달의 실제 물량에 적용한 반사실 비용
- actual   : 실제로 실행된 결정의 비용 (데이터에 기록된 하역항·출고센터·배차)
- algorithm: 추천을 모두 따랐을 때의 비용

실현 절감 = baseline − actual        (2027년 성과)
잠재 절감 = baseline − algorithm     (추천을 다 따랐다면)
채택 효과 = 실현 절감 ÷ 잠재 절감

백테스트(2026)에서는 실제 = 기준 방식이므로 actual 대비 algorithm 차이가 '과거에 놓친 금액'이다.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C
from .decisions import center_assignment, dispatch, port_selection, storage
from .pipeline import add_plt, container_costs

LEVERS = {"A": "하역항 선택", "B": "출고 센터 배정", "D": "항구 예외 비용", "E": "출고 배차", "G": "장기 재고 보관"}


# ---------- 기준 정책 고정 ----------

def freeze_baseline_policy(data: dict) -> dict:
    """기준 연도 데이터에서 '예전 방식'을 뽑아 고정한다."""
    ct = data["containers"]
    pod_mode = (ct.groupby(["forwarder", "origin", "dc"]).pod
                .agg(lambda s: s.value_counts().idxmax()).reset_index())
    od = data["orders"]
    share = (od.groupby(["region", "dc"]).qty.sum() / od.groupby("region").qty.sum())
    dc_share = {r: {d: float(v) for d, v in share[r].items()} for r in share.index.get_level_values(0).unique()}
    cc = container_costs(ct, data["ocean_rates"], data["inland_rates"])
    return {
        "pod_by_forwarder_origin_dc": {f"{r.forwarder}|{r.origin}|{r.dc}": r.pod for r in pod_mode.itertuples()},
        "dc_share_by_region": dc_share,
        "exception_krw_per_container": float((cc.storage_krw + cc.cfs_krw).mean()),
        "dispatch": "order_by_order",
    }


def save_policy(policy: dict, path: Path) -> None:
    path.write_text(json.dumps(policy, ensure_ascii=False, indent=2), encoding="utf-8")


def load_policy(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# ---------- 공통 계산 ----------

def _landed(ct, ocean, inland, pod_col):
    cc = container_costs(ct, ocean, inland, pod_col=pod_col)
    return cc.ocean_krw + cc.inland_krw


def _month(s):
    return pd.to_datetime(s).dt.to_period("M").astype(str)


def _outbound_cost(orders, outbound, dc_col, policy, use_followed=False):
    """주문 데이터의 출고비. use_followed=True 면 그룹별로 추천을 따른 경우만 알고리즘 배차."""
    if not use_followed:
        p = dispatch.plan(orders, outbound, policy=policy, dc_col=dc_col)
        return p.groupby("month").cost_krw.sum()
    algo = dispatch.plan(orders, outbound, policy="algorithm", dc_col=dc_col)
    base = dispatch.plan(orders, outbound, policy="baseline", dc_col=dc_col)
    keys = ["date", dc_col, "customer_id", "region"]
    base_g = base.groupby(keys).cost_krw.sum().rename("base_cost").reset_index()
    fol = orders.groupby(keys).dispatch_followed.max().reset_index()
    m = algo.merge(base_g, on=keys).merge(fol, on=keys)
    m["cost"] = np.where(m.dispatch_followed, m.cost_krw, m.base_cost)
    return m.groupby("month").cost.sum()


def _outbound_by_region(orders, outbound, dc_col, policy):
    p = dispatch.plan(orders, outbound, policy=policy, dc_col=dc_col)
    return p.groupby(["month", "region"]).cost_krw.sum()


def _baseline_outbound(orders, outbound, dc_share):
    """기준 방식의 출고비 기대값: 권역별 과거 센터 출고 비중으로 가중 (기준 배차)."""
    total = None
    for dc in C.DCS:
        cost = _outbound_by_region(orders.assign(alt_dc=dc), outbound, "alt_dc", "baseline")
        w = pd.Series([dc_share.get(r, {}).get(dc, 0.0) for r in cost.index.get_level_values("region")],
                      index=cost.index)
        part = cost * w
        total = part if total is None else total.add(part, fill_value=0)
    return total.groupby("month").sum()


# ---------- 백테스트 ----------

def backtest(data: dict) -> pd.DataFrame:
    """과거 데이터: 실제(=기준 방식) vs 알고리즘. 월 × 레버별 비용."""
    ct, od = data["containers"].copy(), add_plt(data["orders"], data["sku_master"])
    ocean, inland, outb = data["ocean_rates"], data["inland_rates"], data["outbound_rates"]
    ct["month"] = _month(ct.eta)
    rows = []

    # A. 하역항
    rec = port_selection.recommend(ct, ocean, inland)
    ct["rec_pod"] = rec.recommended_pod
    a = pd.DataFrame({"month": ct.month, "actual": rec.current_landed_krw, "algorithm": rec.recommended_landed_krw})
    rows.append(a.groupby("month").sum().assign(lever="A"))

    # D. 항구 예외: 이송 일정 경보로 프리타임 안에 이송, 직반입 불가 화물은 직반입 가능 센터로
    cc = container_costs(ct, ocean, inland)
    i_lut = {(r.pod, r.dc): r.krw_per_feu for r in inland.itertuples()}
    reroute = [i_lut[(p, "DC_A")] - i_lut[(p, d)] if f else 0.0
               for p, d, f in zip(ct.pod, ct.dc, ct.cfs_devanning)]
    d = pd.DataFrame({"month": ct.month, "actual": cc.storage_krw + cc.cfs_krw, "algorithm": reroute})
    rows.append(d.groupby("month").sum().assign(lever="D"))

    # B. 출고 센터: 같은 배차 방식(기준)에서 출고 센터만 권역별 최적으로
    best = center_assignment.best_dc_by_region(outb)
    od["best_dc"] = od.region.map(best)
    b_act = _outbound_cost(od, outb, "dc", "baseline")
    b_alg = _outbound_cost(od, outb, "best_dc", "baseline")
    rows.append(pd.DataFrame({"actual": b_act, "algorithm": b_alg}).assign(lever="B"))

    # E. 배차: 최적 센터 위에서 기준 배차 → 알고리즘 배차
    e_alg = _outbound_cost(od, outb, "best_dc", "algorithm")
    rows.append(pd.DataFrame({"actual": b_alg, "algorithm": e_alg}).assign(lever="E"))

    out = pd.concat(rows).reset_index().rename(columns={"index": "month"})
    out["saving"] = out.actual - out.algorithm
    return out[["month", "lever", "actual", "algorithm", "saving"]]


def total_cost_by_month(data: dict) -> pd.Series:
    """기준이 되는 실제 총비용(수입 + 출고) — 절감률의 분모."""
    ct = data["containers"]
    cc = container_costs(ct, data["ocean_rates"], data["inland_rates"])
    inbound = cc.groupby(_month(ct.eta)).inbound_total_krw.sum()
    od = add_plt(data["orders"], data["sku_master"])
    outbound = _outbound_cost(od, data["outbound_rates"], "dc", "baseline")
    return inbound.add(outbound, fill_value=0)


# ---------- 2027 운영 평가 ----------

def evaluate_live(data: dict, policy: dict) -> pd.DataFrame:
    """실제 운영 데이터: 기준 정책(반사실) vs 실제 vs 알고리즘. 월 × 레버.

    필요한 열: containers.pod(실제 하역항), orders.dc(실제 출고센터),
              orders.dispatch_followed(배차 추천을 따랐는지, bool)
    """
    ct, od = data["containers"].copy(), add_plt(data["orders"], data["sku_master"])
    ocean, inland, outb = data["ocean_rates"], data["inland_rates"], data["outbound_rates"]
    ct["month"] = _month(ct.eta)
    rows = []

    # A
    pmap = policy["pod_by_forwarder_origin_dc"]
    ct["base_pod"] = [pmap.get(f"{f}|{o}|{d}", p) for f, o, d, p in zip(ct.forwarder, ct.origin, ct.dc, ct.pod)]
    rec = port_selection.recommend(ct.assign(pod=ct.base_pod), ocean, inland)
    a = pd.DataFrame({"month": ct.month,
                      "baseline": _landed(ct, ocean, inland, "base_pod"),
                      "actual": _landed(ct, ocean, inland, "pod"),
                      "algorithm": rec.recommended_landed_krw})
    rows.append(a.groupby("month").sum().assign(lever="A"))

    # D
    cc = container_costs(ct, ocean, inland)
    d = pd.DataFrame({"month": ct.month, "baseline": policy["exception_krw_per_container"],
                      "actual": cc.storage_krw + cc.cfs_krw, "algorithm": 0.0})
    rows.append(d.groupby("month").sum().assign(lever="D"))

    # B, E
    best = center_assignment.best_dc_by_region(outb)
    od["best_dc"] = od.region.map(best)
    base_b = _baseline_outbound(od, outb, policy["dc_share_by_region"])
    act_b = _outbound_cost(od, outb, "dc", "baseline")
    alg_b = _outbound_cost(od, outb, "best_dc", "baseline")
    rows.append(pd.DataFrame({"baseline": base_b, "actual": act_b, "algorithm": alg_b}).assign(lever="B"))
    act_e = _outbound_cost(od, outb, "dc", "algorithm", use_followed=True)
    alg_e = _outbound_cost(od, outb, "dc", "algorithm")
    rows.append(pd.DataFrame({"baseline": act_b, "actual": act_e, "algorithm": alg_e}).assign(lever="E"))

    out = pd.concat(rows).reset_index().rename(columns={"index": "month"})
    out["realized"] = out.baseline - out.actual
    out["potential"] = out.baseline - out.algorithm
    return out[["month", "lever", "baseline", "actual", "algorithm", "realized", "potential"]]


def storage_view(data: dict) -> dict:
    return storage.slow_stock_monthly_cost(data["inventory"])
