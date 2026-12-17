import pandas as pd

from src.infrastructure.repositories.snapshot_market_repository import with_hourly_history


def test_hourly_archive_preserves_settlement_hours_and_live_priority():
    current = pd.DataFrame({
        "timestamp": pd.to_datetime(["2024-07-01", "2024-01-01"]),
        "node_id": ["cmg_mej_110", "cmg_mej_110"],
        "value": [50.78709, 1.0],
    })
    current.attrs["data_loaded_at"] = pd.Timestamp("2026-12-17")
    result = with_hourly_history(current)
    assert result.attrs["data_loaded_at"] == current.attrs["data_loaded_at"]
    assert not {2021, 2022}.intersection(result.attrs["partial_years"])
    assert not {2021, 2022}.intersection(result.attrs["hourly_warnings"])
    assert len(result[result.timestamp.dt.year == 2024]) == 4370
    assert result.groupby(result.timestamp.dt.year).size().loc[2021:2023].to_dict() == {
        2021: 8760, 2022: 8760, 2023: 8760,
    }
    assert result.loc[result.timestamp == "2021-04-03 23:00", "hora_origen"].tolist() == [24, 25]
    assert result.loc[result.timestamp.dt.year == 2021, "value"].nunique() > 3
    assert result.timestamp.between("2022-04-01", "2022-06-01", inclusive="left").sum() == 1465
    assert result.loc[result.timestamp == "2024-01-01", "value"].item() == 1.0
    assert result.loc[result.timestamp == "2024-04-06 23:00", "hora_origen"].tolist() == [24, 25]
    assert result.loc[result.timestamp == "2024-06-30 23:00", "value"].item() == 57.6
