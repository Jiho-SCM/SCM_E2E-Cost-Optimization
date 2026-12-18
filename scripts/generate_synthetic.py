"""합성 데이터 생성.

- data/sample/            : 2026년 (백테스트용, 기존 방식으로 운영된 1년)
- data/sample/demo_2027/  : 2027년 데모 (추천을 일부만 따른 운영을 흉내 냄, 월별 리포트 예시용)
"""
import argparse

import _path  # noqa: F401
import numpy as np

from e2e_cost import config as C
from e2e_cost import synthetic
from e2e_cost.decisions import center_assignment, port_selection


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--adoption", type=float, default=0.6, help="2027 데모에서 추천을 따르는 비율")
    args = ap.parse_args()

    d26 = synthetic.generate(2026, seed=args.seed)
    synthetic.save(d26, C.SAMPLE_DIR)

    d27 = synthetic.generate(2027, seed=args.seed + 1)
    for k in ("ocean_rates", "inland_rates", "outbound_rates", "sku_master"):
        d27[k] = d26[k]  # 같은 계약단가·SKU (요율이 바뀌면 그 해 요율표를 넣는다)
    rng = np.random.default_rng(args.seed + 2)
    ct = d27["containers"]
    rec = port_selection.recommend(ct, d27["ocean_rates"], d27["inland_rates"])
    follow = rng.random(len(ct)) < args.adoption
    ct["pod"] = np.where(follow, rec.recommended_pod, ct.pod)
    ct.loc[follow, "cfs_devanning"] = False
    # 추천(이송 일정 경보)을 따른 컨테이너는 프리타임 안에 이송
    import pandas as pd
    due = pd.to_datetime(ct.eta) + pd.to_timedelta(ct.free_time_days, unit="D")
    ct.loc[follow, "transfer_date"] = np.minimum(pd.to_datetime(ct.transfer_date), due)[follow].dt.date
    od = d27["orders"]
    best = center_assignment.best_dc_by_region(d27["outbound_rates"])
    oids = od.order_id.unique()
    follow_order = dict(zip(oids, rng.random(len(oids)) < args.adoption))  # 주문 단위로 따름 여부
    follow_dc = od.order_id.map(follow_order).to_numpy()
    od["dc"] = np.where(follow_dc, od.region.map(best), od.dc)
    grp = od.groupby(["date", "dc", "customer_id", "region"]).ngroup()
    g_follow = rng.random(grp.max() + 1) < args.adoption
    od["dispatch_followed"] = g_follow[grp]
    synthetic.save(d27, C.SAMPLE_DIR / "demo_2027")
    print("saved:", C.SAMPLE_DIR, "and", C.SAMPLE_DIR / "demo_2027")


if __name__ == "__main__":
    main()
