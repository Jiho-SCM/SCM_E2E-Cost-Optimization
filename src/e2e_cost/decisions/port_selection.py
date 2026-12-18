"""레버 A: 하역항 선택.

컨테이너 c (포워더 f, 출발항 o, 입고센터 d)에 대해
    추천 하역항 = argmin_p [ 해상운임(f, o, p) × 환율 + 부대비(p) + 내륙운임(p → d) ]
선박 스케줄·운송 일수 제약은 allowed_pods 로 넣는다 (예: 특정 출발항은 평택 기항 없음).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .. import config as C


def landed_cost_matrix(containers: pd.DataFrame, ocean: pd.DataFrame, inland: pd.DataFrame,
                       allowed_pods: dict | None = None) -> pd.DataFrame:
    o_lut = {(r.forwarder, r.origin, r.pod): r.usd_per_feu * C.FX_KRW_PER_USD + r.others_krw
             for r in ocean.itertuples()}
    i_lut = {(r.pod, r.dc): r.krw_per_feu for r in inland.itertuples()}
    out = {}
    for p in C.PODS:
        vals = []
        for f, o, d in zip(containers.forwarder, containers.origin, containers.dc):
            if allowed_pods and p not in allowed_pods.get(o, C.PODS):
                vals.append(np.nan)
                continue
            oc, ic = o_lut.get((f, o, p)), i_lut.get((p, d))
            vals.append(oc + ic if oc is not None and ic is not None else np.nan)
        out[p] = vals
    return pd.DataFrame(out, index=containers.index)


def recommend(containers: pd.DataFrame, ocean: pd.DataFrame, inland: pd.DataFrame,
              allowed_pods: dict | None = None, min_gain_krw: float = 50_000) -> pd.DataFrame:
    """컨테이너별 추천 하역항. 차이가 min_gain_krw 미만이면 기존 하역항을 유지한다
    (작은 차이로 운영을 흔들지 않기 위해)."""
    m = landed_cost_matrix(containers, ocean, inland, allowed_pods)
    best_pod = m.idxmin(axis=1)
    best_cost = m.min(axis=1)
    cur_cost = pd.Series([m.at[i, p] if p in m.columns else np.nan for i, p in zip(m.index, containers.pod)],
                         index=m.index)
    gain = cur_cost - best_cost
    rec = np.where(gain >= min_gain_krw, best_pod, containers.pod)
    return pd.DataFrame({"current_pod": containers.pod, "recommended_pod": rec,
                         "current_landed_krw": cur_cost,
                         "recommended_landed_krw": np.where(gain >= min_gain_krw, best_cost, cur_cost)},
                        index=containers.index)
