import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from e2e_cost import config as C  # noqa: E402
from e2e_cost import evaluation, pipeline, report, synthetic  # noqa: E402
from e2e_cost.decisions import center_assignment, dispatch, port_selection, storage  # noqa: E402


@pytest.fixture(scope="module")
def data():
    d = synthetic.generate(2026, seed=11)
    for k in ("containers",):
        d[k]["eta"] = pipeline.pd.to_datetime(d[k]["eta"])
        d[k]["transfer_date"] = pipeline.pd.to_datetime(d[k]["transfer_date"])
    d["orders"]["date"] = pipeline.pd.to_datetime(d["orders"]["date"])
    return d


def test_smallest_truck_fits():
    assert pipeline.smallest_truck(0.5) == ["1t"]
    assert pipeline.smallest_truck(9) == ["5t"]
    assert pipeline.smallest_truck(25) == ["11t", "2.5t"]
    for plt in (0.1, 3, 19.9, 41):
        assert sum(C.TRUCKS[t] for t in pipeline.smallest_truck(plt)) >= plt


def test_port_recommendation_never_worse(data):
    rec = port_selection.recommend(data["containers"], data["ocean_rates"], data["inland_rates"])
    assert (rec.recommended_landed_krw <= rec.current_landed_krw + 1e-6).all()


def test_dispatch_algorithm_not_more_expensive(data):
    od = pipeline.add_plt(data["orders"], data["sku_master"])
    base = dispatch.plan(od, data["outbound_rates"], policy="baseline").cost_krw.sum()
    algo = dispatch.plan(od, data["outbound_rates"], policy="algorithm").cost_krw.sum()
    assert algo <= base


def test_center_assignment_covers_all_regions(data):
    best = center_assignment.best_dc_by_region(data["outbound_rates"])
    assert set(best) == set(C.REGIONS)
    assert abs(sum(center_assignment.inbound_allocation(best).values()) - 1) < 1e-9


def test_storage_priority_sorted(data):
    p = storage.prioritize(data["inventory"])
    assert p.remaining_storage_krw.is_monotonic_decreasing


def test_backtest_savings_non_negative(data):
    bt = evaluation.backtest(data)
    by = bt.groupby("lever").saving.sum()
    assert (by[["A", "B", "E"]] >= 0).all()


def test_report_has_no_absolute_amounts(data):
    bt = evaluation.backtest(data)
    md = report.backtest_markdown(bt, evaluation.total_cost_by_month(data),
                                  evaluation.storage_view(data), "test")
    # 공개 리포트에는 1,000 이상의 숫자(금액·물량)가 없어야 한다 (연도-월 표기 제외)
    numbers = re.findall(r"(?<![\d-])\d[\d,]{3,}(?![\d-])", md)
    assert not [n for n in numbers if not re.fullmatch(r"20\d\d", n)], numbers


def test_publish_month_has_no_absolute_numbers():
    import importlib.util
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("pm", root / "scripts" / "publish_month.py")
    pm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pm)
    p = json.loads((root / "tests" / "fixtures" / "public_sample.json").read_text(encoding="utf-8"))
    md = pm.render(p)
    numbers = re.findall(r"(?<![\d-])\d[\d,]{3,}(?![\d-])", md)
    assert not [n for n in numbers if not re.fullmatch(r"20\d\d", n)], numbers
    assert "성과" in md  # 실현 2.4% > 잡음 범위 1.2%


def test_forecast_baselines_run_and_are_leak_free():
    from e2e_cost import forecast as F
    w = F.synthetic_weekly()
    d = F.Data(w)
    r = F.rolling_backtest(d, [104, 120], models=("naive", "sn"))
    tab = F.wape_table(r)
    assert set(tab.index) == {"naive", "sn"} and (tab > 0).all().all()
    # 예측 시점 이후 값을 바꿔도 예측은 그대로여야 한다 (미래 정보 누수 없음)
    p1 = d.sn(110)
    d.Y[110:] *= 5
    assert (d.sn(110) == p1).all()
