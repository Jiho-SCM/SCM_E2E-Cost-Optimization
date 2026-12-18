# 월별 업데이트 절차

매달 포워더 마감 자료가 들어오면(익월 10일 전후) 아래 순서로 진행합니다.

## 1. 비공개 저장소에서 (실제 데이터)

1. 그 달 원본을 표준 형식으로 변환합니다: `python convert/run_convert.py`
2. 월 마감을 돌립니다.
   ```bash
   python monthly/run_month.py --data data/private/2027 --month 2027-03 --fee <그 달 수수료율>
   ```
   - `recommendations_*.csv`: 추천과 자동 채택 판정
   - `not_followed_sample.csv`: 미채택 상위 건 → 담당자가 사유 기록표에 사유를 적음
   - `report_private.md`: 금액 포함 (비공개)
   - `public.json`: 비율만
3. 사유 기록표의 '월별 채택률' 시트에 그 달 추천·채택 건수를 옮깁니다.

## 2. 공개 저장소로

```bash
python scripts/publish_month.py path/to/public.json   # reports/2027-03.md + README 표 한 줄
pytest -q
git commit -am "report: 2027-03 (실현 x.x%, 판정: 성과/잡음 범위)"
```

- `publish_month.py`는 1,000 이상의 숫자가 있으면 멈춥니다.
- 규칙을 바꿨다면 리포트의 '이번 달 규칙 변경'과 커밋 메시지에 이유를 적습니다.

## 분기마다

- 3개월 누적으로 레버별 효과를 해석하고, 채택률이 낮은 레버는 미채택 사유를 묶어 원인을 정리합니다.
- 기준 방식은 바꾸지 않습니다. 바꿔야 한다면 새 버전(v2)으로 만들고 `docs/methodology.md`에 이력을 남깁니다.
