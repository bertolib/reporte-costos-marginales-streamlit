"""Verified report snapshot for temporary database outages."""

from calendar import isleap

import pandas as pd
import json

from config.settings import PROJECT_ROOT
from src.domain.enums import Granularity
from src.infrastructure.repositories.supabase_market_repository import SupabaseMarketRepository


SNAPSHOT_PATH = PROJECT_ROOT / "database" / "snapshots" / "cmg_verified.csv.gz"


def hourly_archives():
    return sorted(SNAPSHOT_PATH.parent.glob("mejillones_????_hourly.csv"))


def hourly_history_token() -> str:
    return "|".join(f"{path.name}:{path.stat().st_mtime_ns}" for path in hourly_archives())


def with_hourly_history(hourly: pd.DataFrame) -> pd.DataFrame:
    """Include the verified hourly archive only in hourly reports."""
    frames = []
    warnings = {}
    partial_years = []
    for path in hourly_archives():
        year = int(path.stem.split("_")[1])
        frame = pd.read_csv(path, parse_dates=["date"], float_precision="round_trip")
        frame["source"] = "cm_2024.xlsx" if year == 2024 else f"cmg_{year}.xlsx"
        if year != 2024:  # July 2024 onward is covered by the quarter-hour table.
            expected = (365 + isleap(year)) * 24
            if len(frame) < expected:
                partial_years.append(year)
                counts = f"{len(frame):,} de {expected:,}".replace(",", ".")
                warnings[year] = (f"Mejillones {year} tiene {counts} horas. "
                                  "Los cálculos usan solo las horas disponibles.")
            elif frame["cmg_mej_110_usd_mwh"].nunique() <= 3:
                warnings[year] = f"Mejillones {year} contiene tres precios distintos o menos en todo el año."
        frames.append(frame)
    history = pd.concat(frames, ignore_index=True)
    # Local time repeats 23:00 at the end of daylight saving (hours 24 and 25).
    timestamps = history["date"] + pd.to_timedelta(history["hour"].clip(upper=24) - 1, unit="h")
    existing = hourly.loc[hourly["node_id"] == "cmg_mej_110", "timestamp"]
    archive = pd.DataFrame({
        "timestamp": timestamps, "node_id": "cmg_mej_110", "node_name": "Mejillones 110",
        "zone": "Norte", "value": history["cmg_mej_110_usd_mwh"], "unit": "USD/MWh",
        "granularity": Granularity.HOURLY.value, "scenario": "actual", "source": history["source"],
        "hora_origen": history["hour"].astype("Int64"),
    })
    result = pd.concat([archive[~timestamps.isin(existing)], hourly], ignore_index=True)
    result.attrs.update(hourly.attrs)
    result.attrs["hourly_warnings"] = warnings
    result.attrs["partial_years"] = partial_years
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
