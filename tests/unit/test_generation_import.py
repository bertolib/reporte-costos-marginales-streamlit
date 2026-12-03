from datetime import date

import pandas as pd
import pytest

from scripts.update_generation import merge_generation, read_generation
from src.infrastructure.repositories.generation_repository import ENERGY_COLUMNS, GENERATION_TYPES
from src.presentation.pages.temporal_comparison import _generation_chart
from src.presentation.pages.marginal_costs import _build_generation_period_options


def test_generation_hierarchy_covers_every_subtype_once():
    subtypes = [subtype for items in GENERATION_TYPES.values() for subtype in items]
    assert set(subtypes) == set(ENERGY_COLUMNS)
    assert len(subtypes) == len(set(subtypes))


def test_type_chart_sums_subtypes_and_preserves_bess_charge_sign():
    data = pd.DataFrame({"date": pd.to_datetime(["2026-01-01"] * 4),
                         "energy_type": ["Embalse", "Pasada", "Inyección", "Retiro"],
                         "generation_mwh": [100., 200., 80., -100.]})
    figure = _generation_chart(data, group_by="Tipo")
    values = {trace.name: list(trace.y) for trace in figure.data}
    assert values == {"BESS": [-20.], "Hidroeléctricas": [300.]}
    assert data.energy_type.tolist() == ["Embalse", "Pasada", "Inyección", "Retiro"]


def test_generation_periods_follow_latest_data_across_year_boundary():
    data = pd.DataFrame({"date": pd.to_datetime(["2024-05-01", "2025-11-01", "2026-01-22"])})
    options = _build_generation_period_options(data)
    assert options["Enero"] == (pd.Timestamp("2026-01-01"), pd.Timestamp("2026-01-22"))
    assert options["Diciembre"] == (pd.Timestamp("2025-12-01"), pd.Timestamp("2025-12-31"))
    assert options["Noviembre"] == (pd.Timestamp("2025-11-01"), pd.Timestamp("2025-11-30"))
    for label, count in [("Últimos 30 días", 30), ("Últimos 7 días", 7)]:
        start, end = options[label]
        assert (end - start).days + 1 == count


def test_dash_is_excluded_from_type_and_subtype_charts_without_changing_source():
    data = pd.DataFrame({"date": pd.to_datetime(["2026-01-01"] * 2),
                         "energy_type": ["Solar", "-"], "generation_mwh": [10., 0.]})
    for grouping in ["Tipo", "Subtipo"]:
        figure = _generation_chart(data, group_by=grouping)
        assert [trace.name for trace in figure.data] == ["Solar"]
    assert data.energy_type.tolist() == ["Solar", "-"]


def source_csv(path, duplicate=False):
    header = "Año;Llave;Tipo;Subtipo;Fecha;" + ";".join(f"Hora {h}" for h in range(1, 25))
    rows = [
        "2026;SOL1;Solar;-;2026-01-01;" + ";".join(["1,25"] * 24),
        "2026;SOL2;Solar;-;2026-01-01;" + ";".join(["2,50"] * 24),
        "2026;BAT1;BESS;Retiro;2026-01-01;" + ";".join(["-0,50"] * 24),
        "2026;EOL1;Eólicas;-;2026-01-01;" + ";".join(["3,00"] * 24),
    ]
    if duplicate:
        rows.append(rows[0])
    path.write_text("\n".join([header, *rows]), encoding="utf-8-sig")


def test_original_decimal_comma_hourly_download_aggregates_without_losing_withdrawals(tmp_path):
    path = tmp_path / "source.csv"
    source_csv(path)
    daily, stats = read_generation(path)
    mix = daily.set_index("energy_type").generation_mwh
    assert mix["Solar"] == 90.
    assert mix["Eólica"] == 72.
    assert mix["Retiro"] == -12.
    assert mix["Carbón"] == 0.
    assert daily.generation_mwh.sum() == pytest.approx(150.)
    assert stats["periods"] == {"2026-01": 1}


def test_duplicate_central_day_is_rejected(tmp_path):
    path = tmp_path / "source.csv"
    source_csv(path, duplicate=True)
    with pytest.raises(ValueError, match="duplicadas"):
        read_generation(path)


def test_generation_ignores_incomplete_rows_after_the_cutoff(tmp_path):
    path = tmp_path / "source.csv"
    source_csv(path)
    original = path.read_text(encoding="utf-8-sig")
    incomplete = "2026;SOL1;Solar;-;2026-01-02;pendiente" + ";" * 23
    future = incomplete.replace("2026-01-02", "2026-01-03")
    path.write_text("\n".join([original, incomplete, future]), encoding="utf-8-sig")

    daily, stats = read_generation(path, last_complete_day=date(2026, 1, 1))

    assert daily.date.unique().tolist() == [pd.Timestamp("2026-01-01")]
    assert daily.generation_mwh.sum() == pytest.approx(150.)
    assert stats["excluded_days"] == 2
    with pytest.raises(ValueError, match="no contiene datos hasta el corte"):
        read_generation(path, last_complete_day=date(2025, 12, 31))


def test_partial_january_download_replaces_supplied_days_and_preserves_other_months(tmp_path):
    path = tmp_path / "source.csv"
    source_csv(path)
    daily, _ = read_generation(path)
    history = pd.DataFrame({"date": pd.to_datetime(["2025-06-01", "2026-01-01", "2026-02-01"]),
                            "energy_type": ["Solar"] * 3, "generation_mwh": [10., 9999., 20.]})
    merged = merge_generation(history, daily)
    assert merged[merged.date.eq("2026-01-01") & merged.energy_type.eq("Solar")].generation_mwh.item() == 90.
    assert merged[merged.date.eq("2026-02-01")].generation_mwh.item() == 20.
    assert merged[merged.date.eq("2025-06-01")].generation_mwh.item() == 10.
    pd.testing.assert_frame_equal(merge_generation(merged, daily), merged)
