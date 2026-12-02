from datetime import date

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.application.services.kpi_service import KpiService
from src.presentation.pages.executive_dashboard import _period_variation_kpi


def sample_observations():
    return pd.DataFrame({
        "timestamp": pd.to_datetime(["2026-11-20", "2026-09-10", "2026-10-15", "2026-09-20", "2026-11-10"]),
        "value": [100., 10., 40., 30., 60.],
    })


def test_period_variation_compares_last_and_first_month_not_previous_month():
    observations = sample_observations()
    kpis = KpiService().build_executive_kpis(observations)
    # September mean 20, October 40, November 80: November/September = +300%.
    assert kpis.period_variation_pct == pytest.approx(300.)
    assert _period_variation_kpi(observations, kpis.period_variation_pct)[:2] == (
        "Var. del período (nov-26 vs sept-26)", "+300.0%")


def test_single_month_or_zero_initial_mean_is_not_reported_as_zero_change():
    observations = sample_observations()
    single = observations[observations.timestamp.dt.month.eq(11)]
    assert KpiService().build_executive_kpis(single).period_variation_pct is None
    assert "al menos dos meses" in _period_variation_kpi(single, None)[2]
    observations.loc[observations.timestamp.dt.month.eq(9), "value"] = 0.
    assert KpiService().build_executive_kpis(observations).period_variation_pct is None
    assert "inicial cero" in _period_variation_kpi(observations, None)[2]
    assert KpiService().build_executive_kpis(observations.iloc[:0]).period_variation_pct is None


def test_dashboard_custom_range_shows_first_and_last_month_comparison():
    script = '''
import pandas as pd
from src.presentation.pages.executive_dashboard import render_executive_dashboard
observations = pd.DataFrame({
    "timestamp": pd.to_datetime(["2026-09-10", "2026-09-20", "2026-10-15", "2026-11-10", "2026-11-20"]),
    "value": [10., 30., 40., 60., 100.],
    "node_name": ["Mejillones 110"] * 5,
    "zone": ["Norte"] * 5, "scenario": ["actual"] * 5,
})
render_executive_dashboard(observations)
'''
    at = AppTest.from_string(script, default_timeout=30).run()
    at.date_input(key="executive_start").set_value(date(2026, 9, 1))
    at.date_input(key="executive_end").set_value(date(2026, 11, 30)).run()
    assert not at.exception
    assert not at.error
    assert any("Var. del período (nov-26 vs sept-26)" in m.value and "+300.0%" in m.value for m in at.markdown)
