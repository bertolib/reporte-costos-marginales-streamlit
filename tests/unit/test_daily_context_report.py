import pandas as pd
import pytest

from src.presentation.pages.marginal_costs import (
    _build_current_daily_cmg_context,
    _latest_projection_cards,
    _projection_context_caption,
)


def test_daily_monthly_report_values_and_latest_projection_window():
    history = pd.DataFrame({
        "date": pd.to_datetime(["2024-12-31", "2025-01-01", "2026-11-01"]),
        "daily_cmg": [11., 999., 999.], "monthly_average_cmg": [12., 888., 888.],
        "cen_monthly_projection": [777.] * 3,
    })
    observations = pd.DataFrame({
        "timestamp": pd.to_datetime(["2025-01-01", "2025-01-01 01:00", "2025-01-02", "2026-11-22",
                                     "2025-01-01", "2025-01-01"], format="mixed"),
        "node_name": ["Mejillones 110"] * 4 + ["Chaca 110", "Mejillones 110"],
        "node_id": ["cmg_mej_110"] * 4 + ["cmg_chaca_110_clp", "cmg_mej_110"],
        "value": [10., 30., 50., 70., 9000., 8000.],
        "unit": ["USD/MWh"] * 4 + ["CLP/kWh", "USD/MWh"],
        "scenario": ["actual"] * 5 + ["projected"],
    })
    projections = pd.DataFrame({"projection_month": ["sept-26", "oct-26"],
        "oct-26": [900., 40.], "nov-26": [900., 43.], "dic-26": [900., 30.],
        "ene-27": [900., 32.], "feb-27": [900., None], "mar-27": [900., 44.],
        "abr-27": [900., 48.], "may-27": [900., 59.], "jun-27": [900., 62.]})
    result = _build_current_daily_cmg_context(history, observations, projections)
    data = result.set_index("date")
    assert data.loc["2024-12-31", "daily_cmg"] == 11.
    assert data.loc["2025-01-01", "daily_cmg"] == 20.
    assert data.loc["2025-01-02", "daily_cmg"] == 50.
    assert data.loc["2025-01-01", "monthly_average_cmg"] == pytest.approx(30.)
    assert pd.isna(data.loc["2025-02-01", "monthly_average_cmg"])
    assert data.daily_cmg.dropna().index.max() == pd.Timestamp("2026-11-22")
    assert data.cen_monthly_projection.dropna().index.min() == pd.Timestamp("2026-11-01")
    assert data.cen_monthly_projection.dropna().index.max() == pd.Timestamp("2027-05-31")
    assert data.loc["2026-11-01", "cen_monthly_projection"] == 43.
    assert pd.isna(data.loc["2027-02-01", "cen_monthly_projection"])
    assert result.attrs["projection_issue"] == pd.Timestamp("2026-10-01")
    assert result.attrs["projection_start"] == pd.Timestamp("2026-11-01")
    assert observations.iloc[0]["value"] == 10.
    # A later report month advances the window; no clock/calendar is involved.
    observations.loc[3, "timestamp"] = pd.Timestamp("2026-12-01")
    advanced = _build_current_daily_cmg_context(history, observations, projections)
    assert advanced.attrs["projection_start"] == pd.Timestamp("2026-12-01")
    assert advanced.attrs["projection_end"] == pd.Timestamp("2027-06-30")


def test_cen_cards_follow_report_month_even_when_latest_issue_is_newer():
    projections = pd.DataFrame({
        "projection_month": ["oct-26", "dic-26"],
        "nov-26": [42.95, None],
        "dic-26": [29.70, 31.25],
    })
    start = pd.Timestamp("2026-11-01")

    cards = _latest_projection_cards(projections, start)

    assert len(cards) == 6
    assert cards[0][0] == "Nov 2026"
    assert cards[-1][0] == "Abr 2027"
    assert "Ventana mostrada: nov-26 a abr-27." in _projection_context_caption(projections, start)
    assert _latest_projection_cards(projections, pd.Timestamp("2026-12-01"))[0] == (
        "Dic 2026", "31,25", "USD/MWh",
    )
    assert _latest_projection_cards(projections, None) == []
