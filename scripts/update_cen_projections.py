"""Validate and export only CEN projections from data_cme/proyeccion/proyecciones.xlsx."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd

from src.infrastructure.repositories.cen_projection_repository import PROJECTION_WORKBOOK, load_cen_projection_workbook
from src.infrastructure.repositories.market_context_repository import CONTEXT_DIR, MarketContextRepository


def export_projections(source: Path = PROJECTION_WORKBOOK, destination: Path = CONTEXT_DIR,
                       validate_only: bool = False) -> None:
    frame = load_cen_projection_workbook(source)
    print(f"Proyecciones: {len(frame)} emisiones; ultima: {frame.iloc[0]['projection_month']}; horizonte hasta {frame.columns[-1]}.", flush=True)
    # Verify the existing publication before making a replacement.
    previous = MarketContextRepository(mode="published", context_dir=destination).load()
    if validate_only:
        print("VALIDACION CORRECTA. No se modificaron archivos publicados.")
        return
    now = datetime.now(timezone.utc)
    backup = ROOT / "output" / "processed" / f"cen_backup_{now:%Y%m%d_%H%M%S_%f}"
    backup.mkdir(parents=True)
    for name in ("projections.csv.gz", "metadata.json"):
        shutil.copy2(destination / name, backup / name)
    with TemporaryDirectory(dir=destination.parent) as temporary:
        staging = Path(temporary) / "context"
        shutil.copytree(destination, staging)
        target = staging / "projections.csv.gz"
        frame.to_csv(target, index=False, compression={"method": "gzip", "mtime": 0})
        manifest = json.loads((staging / "metadata.json").read_text(encoding="utf-8"))
        manifest["exported_at"] = now.isoformat()
        manifest["sources"][source.name] = {
            "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "modified_at": datetime.fromtimestamp(source.stat().st_mtime, timezone.utc).isoformat(),
        }
        manifest["datasets"]["projections"] = {
            "rows": len(frame), "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            "bytes": target.stat().st_size,
        }
        (staging / "metadata.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        restored = MarketContextRepository(mode="published", context_dir=staging).load()
        pd.testing.assert_frame_equal(restored.projections, frame, check_dtype=False)
        pd.testing.assert_frame_equal(previous.generation, restored.generation)
        pd.testing.assert_frame_equal(previous.daily_context, restored.daily_context)
        for name in ("projections.csv.gz", "metadata.json"):
            (staging / name).replace(destination / name)
    print("PROYECCIONES EXPORTADAS Y VERIFICADAS.", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archivo", type=Path, default=PROJECTION_WORKBOOK)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--solo-validar", action="store_true")
    mode.add_argument("--publicar", action="store_true")
    args = parser.parse_args()
    if args.publicar:
        from scripts.actualizar_web import check_publication
        check_publication()
    export_projections(args.archivo, validate_only=args.solo_validar)
    if args.publicar:
        from scripts.actualizar_web import git
        git("add", "database/market_context/projections.csv.gz", "database/market_context/metadata.json")
        if git("diff", "--cached", "--name-only"):
            git("commit", "-m", "Refresh published CEN projections")
            git("push", "origin", "main")


if __name__ == "__main__":
    main()
