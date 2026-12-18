"""공통 상수와 경로.

모든 단가·비중은 합성 데이터용 임의 값이다. 실제 계약단가가 아니며,
구간 사이의 상대 관계(예: 하역항에 따라 내륙운임이 달라짐)만 실제와 비슷하게 두었다.
실제 데이터로 돌릴 때는 data/private/ 의 단가표 파일이 이 기본값을 대신한다.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_DIR = ROOT / "data" / "sample"
PRIVATE_DIR = ROOT / "data" / "private"
REPORT_DIR = ROOT / "reports"

FX_KRW_PER_USD = 1450.0

# 물류센터 (익명화). role 은 위치 성격만 나타낸다.
DCS = {
    "DC_A": "수도권 대형 센터",
    "DC_B": "중부 센터",
    "DC_C": "수도권 남부 센터",
}

REGIONS = ["수도권", "충청", "경상", "전라", "강원", "제주"]
REGION_DEMAND_SHARE = {"수도권": 0.55, "충청": 0.11, "경상": 0.17, "전라": 0.10, "강원": 0.04, "제주": 0.03}

PODS = ["INCHEON", "PYEONGTAEK", "BUSAN", "GWANGYANG"]

# 포워더별 출발항
FORWARDER_ORIGINS = {
    "FW1": ["SOUTH_CHINA_1", "INLAND_CHINA"],
    "FW2": ["SOUTH_CHINA_2", "EAST_CHINA"],
    "FW3": ["SOUTHEAST_ASIA"],
}

# 월별 계절성 (에어컨: 3~8월 성수기)
MONTH_WEIGHT = {1: 0.05, 2: 0.06, 3: 0.09, 4: 0.10, 5: 0.15, 6: 0.14,
                7: 0.12, 8: 0.09, 9: 0.05, 10: 0.05, 11: 0.05, 12: 0.05}

# 차량 톤급과 PLT 적재 한도
TRUCKS = {"1t": 2, "2.5t": 5, "3.5t": 7, "5t": 10, "8t": 16, "11t": 20}
TRUCK_ORDER = list(TRUCKS)

# 보관: 실제 사용 면적 기준 과금 (PLT → 평 환산 배율, 평당 월 요율)
PLT_TO_PYEONG = 0.73
STORAGE_KRW_PER_PYEONG_MONTH = 70_000  # 합성 값

# 컨테이너
FREE_TIME_DAYS = 7
STORAGE_KRW_PER_CNTR_DAY = 45_000  # 프리타임 초과 시 (합성 값)
