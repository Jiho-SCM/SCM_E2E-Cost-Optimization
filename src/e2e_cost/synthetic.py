"""합성 데이터 생성기.

실제 데이터의 분포(권역 비중, 계절성, 톤급 구성, 하역항-센터 조합 비중)만 따르고
값은 모두 새로 뽑는다. 실제 운영에서 발견한 문제 패턴을 일부러 심어 두어,
알고리즘이 그 패턴을 찾고 고치는지 확인할 수 있게 했다.

심어 둔 패턴
- 중부 센터(DC_B)행 컨테이너의 다수가 인천항으로 입항 (내륙운임이 비싼 조합)
- 일부 화물이 내륙운임이 비싼 하역항으로 들어옴
- 중부 센터가 수도권 고객에게 출고 (역방향 흐름)
- 소량 주문을 1톤 차량으로 따로 보내고, 같은 날 같은 고객 주문을 나눠 보냄
- 소진이 느린 장기 재고
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C

CATEGORIES = {
    # 품목군: (PLT당 입수, 컨테이너당 수량 범위, 택배 단가 범위)
    "벽걸이": (14, (240, 320), (9_000, 13_000)),
    "SPAC": (6, (110, 160), (25_000, 40_000)),
    "MPAC": (4, (80, 100), (45_000, 60_000)),
    "시스템": (5, (90, 130), (30_000, 45_000)),
    "제습기": (24, (400, 520), (6_000, 9_000)),
    "창문형": (16, (300, 380), (8_000, 11_000)),
}
LEVEL_SCALE = {"ocean": 0.83, "krw": 0.81}
CATEGORY_SHARE = {"벽걸이": 0.62, "SPAC": 0.08, "MPAC": 0.12, "시스템": 0.06, "제습기": 0.07, "창문형": 0.05}


def make_rates(rng: np.random.Generator) -> dict[str, pd.DataFrame]:
    """합성 단가표. 구간 사이의 상대 관계만 실제와 비슷하게 둔다."""
    # 해상운임 (USD/FEU) 과 하역항 부대비 (KRW/FEU)
    base = {"SOUTH_CHINA_1": 820, "SOUTH_CHINA_2": 760, "INLAND_CHINA": 1350,
            "EAST_CHINA": 600, "SOUTHEAST_ASIA": 620}
    pod_adj = {
        "SOUTH_CHINA_1": {"INCHEON": 0, "PYEONGTAEK": 40, "BUSAN": 10, "GWANGYANG": 10},
        "SOUTH_CHINA_2": {"INCHEON": 0, "PYEONGTAEK": 0, "BUSAN": -150, "GWANGYANG": -150},
        "INLAND_CHINA": {"INCHEON": 0, "PYEONGTAEK": 60, "BUSAN": -320, "GWANGYANG": -320},
        "EAST_CHINA": {"INCHEON": 0, "PYEONGTAEK": 20, "BUSAN": -450, "GWANGYANG": -440},
        "SOUTHEAST_ASIA": {"INCHEON": 0, "PYEONGTAEK": 30, "BUSAN": -40, "GWANGYANG": -30},
    }
    others = {"INCHEON": 290_000, "PYEONGTAEK": 285_000, "BUSAN": 360_000, "GWANGYANG": 285_000}
    rows = []
    for fw, origins in C.FORWARDER_ORIGINS.items():
        for o in origins:
            for p in C.PODS:
                usd = base[o] + pod_adj[o][p] + rng.integers(-15, 16)
                rows.append(dict(forwarder=fw, origin=o, pod=p, usd_per_feu=float(usd), others_krw=others[p]))
    ocean = pd.DataFrame(rows)

    # 내륙운임 (KRW/FEU): 하역항 → 센터
    inland_tbl = {
        "DC_A": {"INCHEON": 470_000, "PYEONGTAEK": 430_000, "BUSAN": 780_000, "GWANGYANG": 930_000},
        "DC_B": {"INCHEON": 800_000, "PYEONGTAEK": 600_000, "BUSAN": 810_000, "GWANGYANG": 770_000},
        "DC_C": {"INCHEON": 330_000, "PYEONGTAEK": 310_000, "BUSAN": 780_000, "GWANGYANG": 980_000},
    }
    inland = pd.DataFrame([dict(pod=p, dc=d, krw_per_feu=v) for d, m in inland_tbl.items() for p, v in m.items()])

    # 출고 요율 (KRW/대): 센터 × 권역 × 톤급
    dist = {  # 1톤 기준 운임
        "DC_A": {"수도권": 100_000, "충청": 150_000, "경상": 230_000, "전라": 240_000, "강원": 190_000, "제주": 560_000},
        "DC_B": {"수도권": 190_000, "충청": 110_000, "경상": 235_000, "전라": 245_000, "강원": 200_000, "제주": 570_000},
        "DC_C": {"수도권": 102_000, "충청": 140_000, "경상": 240_000, "전라": 245_000, "강원": 200_000, "제주": 560_000},
    }
    ton_mult = {"1t": 1.0, "2.5t": 1.25, "3.5t": 1.45, "5t": 1.7, "8t": 2.1, "11t": 2.4}
    outbound = pd.DataFrame([
        dict(dc=d, region=r, truck=t, krw=round(v * m, -2))
        for d, regs in dist.items() for r, v in regs.items() for t, m in ton_mult.items()
    ])
    # 실제 계약단가와 수준이 겹치지 않도록 전체를 임의 배율로 바꾼다 (상대 관계만 유지)
    ocean["usd_per_feu"] = (ocean["usd_per_feu"] * LEVEL_SCALE["ocean"]).round()
    ocean["others_krw"] = (ocean["others_krw"] * LEVEL_SCALE["krw"]).round(-3)
    inland["krw_per_feu"] = (inland["krw_per_feu"] * LEVEL_SCALE["krw"]).round(-3)
    outbound["krw"] = (outbound["krw"] * LEVEL_SCALE["krw"]).round(-2)
    return {"ocean_rates": ocean, "inland_rates": inland, "outbound_rates": outbound}


def make_skus(rng: np.random.Generator, n: int = 120) -> pd.DataFrame:
    cats = rng.choice(list(CATEGORY_SHARE), size=n, p=list(CATEGORY_SHARE.values()))
    rows = []
    for i, cat in enumerate(cats, 1):
        upp, (lo, hi), (plo, phi) = CATEGORIES[cat]
        rows.append(dict(sku=f"SKU-{i:04d}", category=cat, units_per_plt=upp,
                         units_per_cntr=int(rng.integers(lo, hi)),
                         parcel_krw=int(round(rng.integers(plo, phi), -2)),
                         popularity=float(rng.pareto(1.6) + 0.05)))
    return pd.DataFrame(rows)


def _date_in_month(rng, year, month):
    start = pd.Timestamp(year=year, month=month, day=1)
    return start + pd.Timedelta(days=int(rng.integers(0, start.days_in_month)))


def make_containers(rng, skus: pd.DataFrame, year: int, n: int = 1200) -> pd.DataFrame:
    months = rng.choice(list(C.MONTH_WEIGHT), size=n, p=np.array(list(C.MONTH_WEIGHT.values())))
    dc_share = {"DC_A": 0.60, "DC_B": 0.27, "DC_C": 0.13}
    fw_share = {"FW1": 0.60, "FW2": 0.32, "FW3": 0.08}
    origin_share = {"FW1": [0.88, 0.12], "FW2": [0.6, 0.4], "FW3": [1.0]}
    p_sku = (skus["popularity"] / skus["popularity"].sum()).to_numpy()
    rows = []
    for i in range(n):
        fw = rng.choice(list(fw_share), p=list(fw_share.values()))
        origin = rng.choice(C.FORWARDER_ORIGINS[fw], p=origin_share[fw])
        dc = rng.choice(list(dc_share), p=list(dc_share.values()))
        # 기존 관행: 대부분 인천 입항 (중부 센터행도). 일부는 부산.
        pod = rng.choice(C.PODS, p=[0.82, 0.08, 0.07, 0.03])
        sku = skus.iloc[rng.choice(len(skus), p=p_sku)]
        eta = _date_in_month(rng, year, int(months[i]))
        # 성수기엔 이송이 늦어 프리타임 초과가 잦음
        peak = int(months[i]) in (2, 3, 5, 6)
        delay = int(rng.gamma(2.0, 3.2 if peak else 2.2))
        rows.append(dict(cntr_id=f"CNTR{year % 100:02d}{i:05d}", bl_id=f"BL{year % 100:02d}{i // 2:05d}",
                         forwarder=fw, origin=origin, pod=pod, dc=dc, sku=sku.sku, qty=int(sku.units_per_cntr),
                         eta=eta.date(), transfer_date=(eta + pd.Timedelta(days=delay)).date(),
                         free_time_days=C.FREE_TIME_DAYS, cfs_devanning=bool(sku.category == "MPAC" and dc == "DC_C")))
    return pd.DataFrame(rows)


def make_orders(rng, skus: pd.DataFrame, year: int, n_orders: int = 9000) -> pd.DataFrame:
    months = rng.choice(list(C.MONTH_WEIGHT), size=n_orders, p=np.array(list(C.MONTH_WEIGHT.values())))
    regions = rng.choice(C.REGIONS, size=n_orders, p=list(C.REGION_DEMAND_SHARE.values()))
    p_sku = (skus["popularity"] / skus["popularity"].sum()).to_numpy()
    n_cust = 600
    cust_region = {f"CUST-{i:04d}": rng.choice(C.REGIONS, p=list(C.REGION_DEMAND_SHARE.values()))
                   for i in range(1, n_cust + 1)}
    by_region = {r: [c for c, rr in cust_region.items() if rr == r] for r in C.REGIONS}
    rows = []
    oid = 0
    for i in range(n_orders):
        r = regions[i]
        cust = rng.choice(by_region[r])
        # 기존 관행: 수도권 주문 일부가 중부 센터에서 출고(역방향)
        if r == "수도권":
            dc = rng.choice(["DC_A", "DC_B", "DC_C"], p=[0.62, 0.22, 0.16])
        elif r == "충청":
            dc = rng.choice(["DC_A", "DC_B"], p=[0.45, 0.55])
        else:
            dc = rng.choice(["DC_A", "DC_B"], p=[0.6, 0.4])
        date = _date_in_month(rng, year, int(months[i]))
        # 주문 크기: 소량이 많고 가끔 대량
        n_lines = 1 + int(rng.poisson(0.6))
        # 같은 날 같은 고객에게 주문이 나뉘어 들어오는 경우
        n_split = 2 if rng.random() < 0.08 else 1
        for s in range(n_split):
            oid += 1
            for _ in range(n_lines):
                sku = skus.iloc[rng.choice(len(skus), p=p_sku)]
                big = rng.random() < 0.6
                qty = int(rng.integers(30, 220) if big else rng.integers(1, 12))
                rows.append(dict(order_id=f"ORD{year % 100:02d}{oid:06d}", date=date.date(), dc=dc,
                                 customer_id=cust, region=r, sku=sku.sku, qty=qty))
    return pd.DataFrame(rows)


def make_inventory(rng, skus: pd.DataFrame, snapshot: str) -> pd.DataFrame:
    rows = []
    for _, s in skus.iterrows():
        for dc in C.DCS:
            if rng.random() < 0.35:
                continue
            plt = int(rng.integers(5, 400))
            slow = rng.random() < 0.18
            months_cover = float(rng.uniform(12, 40) if slow else rng.uniform(0.3, 6))
            rows.append(dict(snapshot=snapshot, dc=dc, sku=s.sku, category=s.category,
                             plt=plt, months_cover=round(months_cover, 1)))
    return pd.DataFrame(rows)


def generate(year: int = 2026, seed: int = 7) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    out = make_rates(rng)
    skus = make_skus(rng)
    out["sku_master"] = skus.drop(columns="popularity")
    out["containers"] = make_containers(rng, skus, year)
    out["orders"] = make_orders(rng, skus, year)
    out["inventory"] = make_inventory(rng, skus, f"{year}-12-17")
    return out


def save(data: dict[str, pd.DataFrame], folder=C.SAMPLE_DIR) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, df in data.items():
        df.to_csv(folder / f"{name}.csv", index=False, encoding="utf-8-sig")
