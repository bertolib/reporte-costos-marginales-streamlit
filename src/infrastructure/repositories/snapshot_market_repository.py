"""Verified report snapshot for temporary database outages."""

import pandas as pd
import json

from config.settings import PROJECT_ROOT
from src.domain.enums import Granularity
from src.infrastructure.repositories.supabase_market_repository import SupabaseMarketRepository


SNAPSHOT_PATH = PROJECT_ROOT / "database" / "snapshots" / "cmg_verified.csv.gz"
HOURLY_HISTORY = SNAPSHOT_PATH.with_name("mejillones_2024_hourly.csv")


def with_hourly_history(hourly: pd.DataFrame) -> pd.DataFrame:
    """Include the verified hourly archive only in hourly reports."""
    history = pd.read_csv(HOURLY_HISTORY, parse_dates=["date"])
    # The repeated 23:00 on April 6 has two settlement hours (24 and 25).
    timestamps = history["date"] + pd.to_timedelta(history["hour"].clip(upper=24) - 1, unit="h")
    existing = hourly.loc[hourly["node_id"] == "cmg_mej_110", "timestamp"]
    archive = pd.DataFrame({
        "timestamp": timestamps, "node_id": "cmg_mej_110", "node_name": "Mejillones 110",
        "zone": "Norte", "value": history["cmg_mej_110_usd_mwh"], "unit": "USD/MWh",
        "granularity": Granularity.HOURLY.value, "scenario": "actual", "source": "cm_2024.xlsx",
        "hora_origen": history["hour"].astype("Int64"),
    })
    result = pd.concat([archive[~timestamps.isin(existing)], hourly], ignore_index=True)
    result.attrs.update(hourly.attrs)
    return result


class SnapshotMarketRepository(SupabaseMarketRepository):
    """Reuse the canonical transformations without creating a network client."""

    def __init__(self) -> None:
        self.source_path = SNAPSHOT_PATH

    def _fetch_all_records(self) -> list[dict]:
        return pd.read_csv(self.source_path).to_dict(orient="records")

    def load_observations(self, granularity: Granularity) -> pd.DataFrame:
        data = super().load_observations(granularity)
        metadata = json.loads(self.source_path.with_name("metadata.json").read_text(encoding="utf-8"))
        data.attrs["data_loaded_at"] = pd.Timestamp(metadata["data_loaded_date_local"])
        return data

    def get_last_update(self) -> pd.Timestamp | None:
        timestamps = pd.read_csv(self.source_path, usecols=["timestamp"])["timestamp"]
        return pd.to_datetime(timestamps).max() if not timestamps.empty else None
