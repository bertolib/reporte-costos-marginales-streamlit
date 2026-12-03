"""Import the original semicolon-separated hourly generation download."""

import argparse
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.infrastructure.repositories.generation_repository import ENERGY_COLUMNS
from src.infrastructure.repositories.market_context_repository import CONTEXT_DIR, MarketContextRepository


def read_generation(path: Path, *, last_complete_day: date | None = None) -> tuple[pd.DataFrame, dict]:
    if last_complete_day is None:
        last_complete_day = datetime.now(ZoneInfo("America/Santiago")).date() - timedelta(days=1)
    hours = [f"Hora {hour}" for hour in range(1, 25)]
    raw = pd.read_csv(path, sep=";", encoding="utf-8-sig", dtype={hour: "string" for hour in hours})
    required = {"Fecha", "Llave", "Tipo", "Subtipo", *hours}
    if not required.issubset(raw.columns):
        raise ValueError(f"Faltan columnas de la descarga original: {sorted(required - set(raw.columns))}.")
    if raw.empty:
        raise ValueError("El archivo esta vacio.")
    extra_hours = [column for column in raw if column.startswith("Hora ") and column not in hours]
    if extra_hours:
        raise ValueError(f"Hay columnas horarias adicionales que deben revisarse: {extra_hours}.")
    raw["date"] = pd.to_datetime(raw["Fecha"], format="%Y-%m-%d", errors="raise")
    if not raw["date"].eq(raw["date"].dt.normalize()).all():
        raise ValueError("Las fechas deben representar dias completos y no pueden estar vacias.")
    eligible = raw["date"].le(pd.Timestamp(last_complete_day))
    excluded_days = raw.loc[~eligible, "date"].nunique()
    raw = raw.loc[eligible].copy()
    if raw.empty:
        raise ValueError(f"El archivo no contiene datos hasta el corte {last_complete_day:%d-%m-%Y}.")
    if raw[["Llave", "Tipo", "Subtipo"]].isna().any().any():
        raise ValueError("Existen centrales o tecnologias vacias.")
    if raw.duplicated(["date", "Llave"]).any():
        raise ValueError("Hay filas duplicadas para una misma fecha y Llave; no se sumaran dos veces.")
    if "Año" in raw and not pd.to_numeric(raw["Año"], errors="raise").eq(raw["date"].dt.year).all():
        raise ValueError("La columna Año no coincide con Fecha.")
    values = raw[hours].apply(lambda column: pd.to_numeric(column.str.replace(",", ".", regex=False))).astype(float)
    if not np.isfinite(values.to_numpy(dtype=float)).all():
        raise ValueError("Hay valores horarios vacios o no validos.")
    raw["energy_type"] = raw["Subtipo"].where(raw["Subtipo"].ne("-"), raw["Tipo"]).replace({
        "Eólicas": "Eólica", "Cogeneración": "Cogeneracion",
    })
    unknown = set(raw["energy_type"]) - set(ENERGY_COLUMNS)
    if unknown:
        raise ValueError(f"Tecnologias nuevas sin clasificar: {sorted(unknown)}.")
    raw["generation_mwh"] = values.sum(axis=1)
    aggregated = raw.groupby(["date", "energy_type"])["generation_mwh"].sum()
    # Replace the whole technology mix on each supplied day, including absent types.
    index = pd.MultiIndex.from_product([sorted(raw["date"].unique()), ENERGY_COLUMNS],
                                       names=["date", "energy_type"])
    daily = aggregated.reindex(index, fill_value=0.).rename("generation_mwh").reset_index()
    daily = daily.sort_values(["date", "energy_type"]).reset_index(drop=True)
    if not np.isclose(daily.generation_mwh.sum(), values.to_numpy().sum(), rtol=1e-12, atol=1e-6):
        raise ValueError("El total diario no coincide con la suma horaria original.")
    periods = raw.groupby(raw["date"].dt.to_period("M"))["date"].nunique()
    stats = {"source_rows": len(raw), "days": raw["date"].nunique(), "excluded_days": excluded_days,
             "periods": {str(month): int(days) for month, days in periods.items()},
             "net_mwh": float(values.to_numpy().sum())}
    return daily, stats


def merge_generation(history: pd.DataFrame, update: pd.DataFrame) -> pd.DataFrame:
    preserved = history[~history["date"].isin(update["date"])]
    merged = pd.concat([preserved, update], ignore_index=True).sort_values(["date", "energy_type"]).reset_index(drop=True)
    if merged.duplicated(["date", "energy_type"]).any():
        raise ValueError("Existen fechas/tecnologias duplicadas en el resultado.")
    return merged


def import_generation(source: Path, publish_data: bool = False) -> dict:
    now = datetime.now(timezone.utc)
    last_complete_day = now.astimezone(ZoneInfo("America/Santiago")).date() - timedelta(days=1)
    update, stats = read_generation(source, last_complete_day=last_complete_day)
    previous = MarketContextRepository(mode="published").load()
    history = previous.generation.loc[previous.generation["date"].le(pd.Timestamp(last_complete_day))]
    merged = merge_generation(history, update)
    print(f"Corte de generacion: {last_complete_day:%d-%m-%Y} (hora de Chile). "
          f"Dias excluidos de la descarga: {stats['excluded_days']}.", flush=True)
    print(f"Importacion: {stats['source_rows']:,} filas de centrales; {stats['days']} dias.", flush=True)
    print("Periodos incluidos: " + ", ".join(f"{month} ({days} dias)" for month, days in stats["periods"].items()), flush=True)
    print(f"Historico combinado: {merged.date.min():%d-%m-%Y} a {merged.date.max():%d-%m-%Y}; {len(merged):,} filas diarias por tecnologia.", flush=True)
    if not publish_data:
        print("VALIDACION CORRECTA. No se modificaron los datos publicados ni Supabase.")
        return stats
    backup = ROOT / "output" / "processed" / f"generation_backup_{now:%Y%m%d_%H%M%S_%f}"
    backup.mkdir(parents=True)
    for name in ("generation.csv.gz", "metadata.json"):
        shutil.copy2(CONTEXT_DIR / name, backup / name)
    with TemporaryDirectory(dir=CONTEXT_DIR.parent) as temporary:
        staging = Path(temporary) / "context"
        shutil.copytree(CONTEXT_DIR, staging)
        target = staging / "generation.csv.gz"
        merged.to_csv(target, index=False, compression={"method": "gzip", "mtime": 0})
        manifest = json.loads((staging / "metadata.json").read_text(encoding="utf-8"))
        manifest["exported_at"] = now.isoformat()
        manifest["sources"][source.name] = {
            "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "modified_at": datetime.fromtimestamp(source.stat().st_mtime, timezone.utc).isoformat(),
        }
        manifest["datasets"]["generation"] = {
            "rows": len(merged), "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            "bytes": target.stat().st_size, "date_min": merged.date.min().strftime("%Y-%m-%d"),
            "date_max": merged.date.max().strftime("%Y-%m-%d"),
        }
        (staging / "metadata.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        restored = MarketContextRepository(mode="published", context_dir=staging).load()
        pd.testing.assert_frame_equal(restored.generation, merged, check_dtype=False)
        pd.testing.assert_frame_equal(restored.daily_context, previous.daily_context)
        pd.testing.assert_frame_equal(restored.projections, previous.projections)
        for name in ("generation.csv.gz", "metadata.json"):
            (staging / name).replace(CONTEXT_DIR / name)
    print("GENERACION EXPORTADA Y VERIFICADA.", flush=True)
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archivo", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--solo-validar", action="store_true")
    mode.add_argument("--publicar", action="store_true")
    args = parser.parse_args()
    candidates = [args.archivo] if args.archivo else list((ROOT / "data_cme" / "generacion").glob("*.csv"))
    if len(candidates) != 1 or not candidates[0].is_file():
        raise ValueError("Deje un unico CSV en data_cme/generacion o seleccione uno con --archivo.")
    if args.publicar:
        from scripts.actualizar_web import check_publication
        check_publication()
    import_generation(candidates[0], publish_data=args.publicar)
    if args.publicar:
        from scripts.actualizar_web import git
        git("add", "database/market_context/generation.csv.gz", "database/market_context/metadata.json")
        if git("diff", "--cached", "--name-only"):
            git("commit", "-m", "Refresh published generation by energy type")
            git("push", "origin", "main")


if __name__ == "__main__":
    main()
