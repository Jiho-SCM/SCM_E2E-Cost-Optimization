# 기술 상세 (개발자·데이터 담당자용)

> E2E Logistics Cost Optimization — 수입항부터 고객까지, 물류 의사결정을 하나로 이어 비용을 줄이는 알고리즘
> 2024~2026년 데이터로 문제를 찾고, 2027년 실제 운영에 적용해 절감 효과를 매달 측정합니다.

![status](https://img.shields.io/badge/status-2027%20%EC%9A%B4%EC%98%81%20%EC%A0%81%EC%9A%A9%20%EC%A4%91%20%C2%B7%20%EB%A7%A4%EB%8B%AC%20%EC%84%B1%EA%B3%BC%20%EA%B0%B1%EC%8B%A0-blue) ![python](https://img.shields.io/badge/python-3.11%2B-blue) [![tests](https://github.com/Jiho-SCM/SCM_E2E-Cost-Optimization/actions/workflows/test.yml/badge.svg)](https://github.com/Jiho-SCM/SCM_E2E-Cost-Optimization/actions/workflows/test.yml)

## 한눈에 보기

| 항목 | 내용 |
|---|---|
| 문제 | 수입(해상·내륙)–보관–출고가 따로 결정되어 생기는 추가 물류비 |
| 만든 것 | 하역항 선택 · 출고센터 배정 · 배차(차량 크기·경유 합적) · 예외비용 · 수요예측 알고리즘, 월 마감 성과 측정 체계 |
| 데이터 | 2024~2026년 실제 출고 약 43만 건, 수입 컨테이너 약 3.8천 대 (비공개, 공개본은 합성 데이터) |
| 백테스트 (2026 실데이터) | 전체 운송비 대비 **잠재 절감 8.7~11.2%** ([결과](../reports/backtest_2026_actual.md)) |
| 수요예측 | 4주 권역 물량 오차(WAPE) 계절 나이브 47.3% → **딥러닝 28.4%** ([결과](../reports/forecast_2026_actual.md)) |
| 성과 측정 | 기준 방식(2026)을 고정하고 같은 물량·단가로 비교하는 반사실 측정. 2026 리허설로 잡음 범위(±1.2%) 산정 |
| 진행 | 2027년 1월부터 실제 운영에 적용, **매달 [성과 리포트](../README.md#2027년-성과) 갱신** |
| 기술 | Python, pandas, scikit-learn, PyTorch, pytest |

**이 저장소의 데이터는 모두 합성 데이터입니다.** 실제 회사명, 거래처, 계약단가, 주소는 들어 있지 않습니다. 실제 데이터는 비공개 저장소에서 같은 코드로 돌리고, 공개 저장소에는 익명화한 상대 지표(절감률, 지수)만 올립니다. 자세한 원칙은 [docs/anonymization.md](anonymization.md)에 있습니다.

---

## 1. 문제: 과거에 어디서 비용이 더 나갔나

에어컨 수입·유통 회사의 물류비는 네 구간에서 생깁니다.

```
해외 출발항 ──해상운송──▶ 국내 하역항 ──내륙운송──▶ 물류센터(보관) ──출고 배송──▶ 고객
```

2026년 실제 데이터를 분석해 보니 계약단가는 잘 지켜지고 있었습니다. 추가 비용은 단가가 아니라, **구간마다 따로 내려지는 결정 사이**에서 생기고 있었습니다.

| 레버 | 과거 문제 | 결정 지점 |
|---|---|---|
| A | 센터와 맞지 않는 하역항으로 입항 → 내륙운송비 증가 | 부킹 시 하역항 선택 |
| B | 수도권 고객에게 중부 센터에서 출고(역방향 흐름) | 입고센터 배정·출고 센터 |
| D | 프리타임 초과, 센터 직반입 불가로 인한 항구 작업비 | 이송 일정·입고 방식 |
| E | 1~2대만 실은 1톤 배차, 같은 날 같은 곳 추가 차량 | 출고 배차 |
| G | 장기 재고가 보관 면적(사용 면적 기준 과금)을 차지 | 재고 처분·판촉 |
| C | 출발항마다 포워더 한 곳에 배분 → 가격 비교 불가 | 해상운임 입찰 |
| F | 내륙운송 계약에 포워더 수수료가 얹힘 | 내륙운송 계약 |

A·B·E는 알고리즘 추천으로, C·F는 협상으로 줄이는 레버입니다. D·G는 금액 합계에 넣지 않고 지표로 추적합니다.

## 2. 개선: 새 프로세스와 알고리즘

| 모듈 | 하는 일 | 위치 |
|---|---|---|
| 통합 원가 테이블 | B/L → 컨테이너 → 모델 → 센터 → 배차를 잇고, 비용을 PLT 기준으로 배분 | `src/e2e_cost/pipeline.py` |
| 하역항 선택 | `argmin(해상운임 × 환율 + 부대비 + 내륙운임)` | `decisions/port_selection.py` |
| 센터 배정 | 권역별 최소 출고비 센터 → 입고 배정 비중 | `decisions/center_assignment.py` |
| 출고 배차 | 실을 수 있는 가장 싼 차량 선택, 같은 날·같은 지역 착지 경유 합적 | `decisions/dispatch.py` |
| 보관 재고 | PLT당 월 보관비 × 예상 소진 개월로 우선순위 | `decisions/storage.py` |
| 수요예측 | 권역 × 품목군 × 주, 1~8주 앞 (기준 모델 vs 딥러닝) | `src/e2e_cost/forecast.py` |
| 성과 측정 | 기준 방식 고정, 월 마감, 채택 자동 판정, 공개 리포트 생성 | `evaluation.py`, `scripts/publish_month.py` |

알고리즘은 사람 대신 결정하지 않고, **결정 지점마다 추천을 냅니다.** 담당자가 추천을 따랐는지와 그 결과를 매달 기록합니다.

## 3. 검증: 과거 데이터로 백테스트

같은 기간, 같은 계약단가에서 **기존 방식(baseline)** 과 **알고리즘 방식**의 비용을 비교합니다.

```bash
pip install -r requirements.txt
python scripts/generate_synthetic.py           # 합성 데이터 생성 (data/sample/)
python scripts/run_backtest.py                 # 백테스트 + 기준 정책 고정 → reports/backtest_2026_synthetic.md
python scripts/run_monthly.py --month 2027-06  # 월별 리포트 (데모) → reports/demo/2027-06.md
python scripts/run_forecast.py                 # 수요예측 백테스트 (합성) → reports/forecast_synthetic.md
pytest -q
```

- **실데이터 백테스트 (비율만 공개): [reports/backtest_2026_actual.md](../reports/backtest_2026_actual.md)** — 전체 운송비 대비 잠재 절감 8.7~11.2%
- **수요예측 백테스트: [reports/forecast_2026_actual.md](../reports/forecast_2026_actual.md)** — 4주 권역 물량 WAPE 계절 나이브 47.3% → 딥러닝 28.4%
- 합성 데이터 백테스트 (코드 재현용): [reports/backtest_2026_synthetic.md](../reports/backtest_2026_synthetic.md)

## 4. 실적: 2027년 반사실(counterfactual) 측정

전년 대비 증감은 물량, 운임 시장, 환율 변화가 섞여 알고리즘 효과를 보여주지 못합니다. 그래서 이렇게 측정합니다.

```
절감액 = [같은 물량 · 같은 2027년 요율로 기존 방식을 따랐을 때의 비용] − [실제 비용]
```

- 기준 방식과 기준선(2026)은 2027년 시작 전에 고정합니다: [docs/methodology.md](methodology.md)
- 추천을 따른 건과 따르지 않은 건을 나눠 효과를 확인합니다.
- 2026년 12개월을 2027년처럼 마감해 본 리허설에서 실현 절감률은 평균 -0.1%, 표준편차 0.6%였습니다. 그래서 월 실현 절감률이 ±1.2%를 넘을 때만 '성과'로 판정합니다.
- 매달 [reports/](../reports/)에 월별 리포트가 추가되고, 아래 표가 갱신됩니다.


## 저장소 구조

```
├── data/sample/          # 합성 데이터 (공개)
├── data/private/         # 실제 데이터 (gitignore, 비공개 저장소에서만 사용)
├── src/e2e_cost/
│   ├── config.py         # 상수·경로
│   ├── synthetic.py      # 합성 데이터 생성기
│   ├── pipeline.py       # 통합 원가 테이블
│   ├── decisions/        # 하역항 · 센터 · 배차 · 보관
│   ├── evaluation.py     # 기준 정책 vs 알고리즘, 반사실 비교
│   ├── forecast.py       # 수요예측 (기준 모델 vs 딥러닝)
│   └── report.py         # 월별 리포트 (상대 지표만)
├── scripts/              # 백테스트, 수요예측, 월별 리포트 공개(publish_month.py)
├── reports/              # 백테스트 결과, 월별 성과 리포트 (demo/는 가상 예시)
├── docs/                 # 방법론, 익명화 원칙
└── tests/
```

## 로드맵

- [x] 2026년 실데이터 진단 (비공개)
- [x] 공개 저장소 뼈대, 합성 데이터, 백테스트
- [x] 2026 실데이터 백테스트, 월 마감 리허설 (2026년 12월)
- [ ] 2026 기준선 v1 고정 (2027년 1월 둘째 주)
- [x] 수요예측 모델: 기준 모델 vs 딥러닝 비교 (2026년 12월)
- [ ] 수요예측을 입고 계획·보관 면적 계획에 연결 (2027년 1분기)
- [ ] 2027년 월별 성과 리포트 (매월)
- [ ] 2027년 연간 결과 정리
