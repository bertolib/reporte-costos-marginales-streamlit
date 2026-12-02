"""Read the standalone CEN issue-month / target-month projection workbook."""

import re
from pathlib import Path

import numpy as np
import pandas as pd

from config.settings import PROJECT_ROOT


PROJECTION_WORKBOOK = PROJECT_ROOT / "data_cme" / "proyeccion" / "proyecciones.xlsx"
MONTHS = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sept", "oct", "nov", "dic")


def month_label(value) -> str:
    if isinstance(value, str):
        value = value.strip().lower()
        # The supplied workbook has this typo between jun-27 and ago-27.
        value = {"jul-272": "jul-27"}.get(value, value)
        if not re.fullmatch(r"(?:" + "|".join(MONTHS) + r")-\d{2}", value):
            raise ValueError(f"Mes no valido en proyecciones: {value!r}.")
        return value
    date = pd.Timestamp(value)
    if pd.isna(date):
        raise ValueError("Mes vacio en proyecciones.")
    return f"{MONTHS[date.month - 1]}-{date:%y}"


def month_date(label: str) -> pd.Timestamp:
    month, year = label.split("-")
    return pd.Timestamp(2000 + int(year), MONTHS.index(month) + 1, 1)


def load_cen_projection_workbook(path: Path = PROJECTION_WORKBOOK) -> pd.DataFrame:
    raw = pd.read_excel(path, sheet_name="proyeccion", header=None)
    headers = [(r, c) for r in range(len(raw)) for c in range(len(raw.columns))
               if str(raw.iat[r, c]).strip().lower() == "mes/mes"]
    if len(headers) != 1:
        raise ValueError("Debe existir una unica cabecera mes/mes en la hoja proyeccion.")
    row, col = headers[0]
    table = raw.iloc[row:, col:].dropna(axis=1, how="all")
    labels = [month_label(value) for value in table.iloc[0, 1:]]
    dates = pd.DatetimeIndex([month_date(label) for label in labels])
    if dates.duplicated().any() or not dates.equals(pd.date_range(dates[0], periods=len(dates), freq="MS")):
        raise ValueError("Los meses objetivo deben ser consecutivos y sin duplicados.")
    data = table.iloc[1:].dropna(how="all").copy()
    data.columns = ["projection_month", *labels]
    data["projection_month"] = data["projection_month"].map(month_label)
    if data.empty or data["projection_month"].duplicated().any():
        raise ValueError("Faltan emisiones de proyeccion o existen meses duplicados.")
    data[labels] = data[labels].apply(pd.to_numeric, errors="raise")
    values = data[labels].to_numpy(dtype=float)
    if np.isinf(values).any() or not np.isfinite(values).any() or data[labels].isna().all(axis=1).any():
        raise ValueError("Las proyecciones contienen valores no validos o emisiones vacias.")
    return data.sort_values("projection_month", key=lambda s: s.map(month_date), ascending=False).reset_index(drop=True)
