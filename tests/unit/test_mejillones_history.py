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
    assert result.attrs == current.attrs
    assert len(result) == 4370
    assert result.loc[result.timestamp == "2024-01-01", "value"].item() == 1.0
    assert result.loc[result.timestamp == "2024-04-06 23:00", "hora_origen"].tolist() == [24, 25]
    assert result.loc[result.timestamp == "2024-06-30 23:00", "value"].item() == 57.6
