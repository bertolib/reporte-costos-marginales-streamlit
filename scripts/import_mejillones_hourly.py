"""Validate annual Mejillones workbooks and prepare local hourly archives only."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def read_year(year: int):
    source = ROOT / "data" / f"cmg_{year}.xlsx"
    data = pd.read_excel(source, header=2, usecols="C:G")
    if list(data) != ["Fecha", "Hora", "mes", "año", "USD/MWh"]:
        raise ValueError(f"{source.name}: encabezados inesperados")
    data.columns = ["date", "hour", "month", "year", "cmg_mej_110_usd_mwh"]
    data["date"] = pd.to_datetime(data["date"])
    if (data.empty or data.isna().any().any() or not data.year.eq(year).all()
            or not data.month.eq(data.date.dt.month).all()
            or not np.isfinite(data.cmg_mej_110_usd_mwh).all()):
        raise ValueError(f"{source.name}: revisar fechas o precios")
    # Local settlement periods use 25 for the repeated hour and skip 1 in spring.
    times = pd.date_range(str(year), str(year + 1), freq="h", inclusive="left",
                          tz="America/Santiago").tz_localize(None)
    expected = pd.MultiIndex.from_arrays(
        [times.normalize(), times.hour + 1 + times.duplicated().astype(int)], names=["date", "hour"])
    actual = pd.MultiIndex.from_frame(data[["date", "hour"]])
    if not actual.is_unique or len(actual.difference(expected)):
        raise ValueError(f"{source.name}: horas duplicadas o fuera del calendario")
    missing = expected.difference(actual).to_frame(index=False)
    return data.drop(columns=["month", "year"]).sort_values(["date", "hour"]), missing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("years", nargs="+", type=int)
    parser.add_argument("--allow-partial", action="store_true")
    args = parser.parse_args()
    frames = {year: read_year(year) for year in args.years}
    output = ROOT / "output" / "processed"
    output.mkdir(parents=True, exist_ok=True)
    for year, (data, missing) in frames.items():
        print(f"{year}: {len(data)} registros, {len(missing)} faltantes, "
              f"{data.cmg_mej_110_usd_mwh.nunique()} precios distintos")
        missing.to_csv(output / f"mejillones_{year}_faltantes.csv", index=False)
    if not args.allow_partial and any(len(missing) for _, missing in frames.values()):
        parser.error("Hay horas faltantes. Revise output/processed antes de usar --allow-partial.")
    for year, (data, _) in frames.items():
        target = ROOT / "database" / "snapshots" / f"mejillones_{year}_hourly.csv"
        pending = target.with_suffix(".pending")
        data.to_csv(pending, index=False)
        check = pd.read_csv(pending, parse_dates=["date"], float_precision="round_trip")
        pd.testing.assert_frame_equal(data.reset_index(drop=True), check, check_exact=True, check_dtype=False)
        pending.replace(target)


if __name__ == "__main__":
    main()
