import shutil

import pandas as pd
import pytest

from scripts.update_cen_projections import export_projections
from src.infrastructure.repositories import cen_projection_repository as reader
from src.infrastructure.repositories.market_context_repository import CONTEXT_DIR, MarketContextRepository


def workbook_rows():
    return pd.DataFrame([
        [None, None, None, None, None],
        [None, "mes/mes", "jun-27", "jul-272", "ago-27"],
        [None, pd.Timestamp("2026-10-01"), 61.51104166666667, 60.08416666666667, None],
        [None, pd.Timestamp("2026-09-01"), 61.3328125, None, None],
    ])


def test_projection_reader_preserves_precision_blanks_and_corrects_known_header(monkeypatch):
    monkeypatch.setattr(pd, "read_excel", lambda *a, **k: workbook_rows())
    frame = reader.load_cen_projection_workbook()
    assert frame.columns.tolist() == ["projection_month", "jun-27", "jul-27", "ago-27"]
    assert frame.projection_month.tolist() == ["oct-26", "sept-26"]
    assert frame.iloc[0]["jul-27"] == pytest.approx(60.08416666666667)
    assert pd.isna(frame.iloc[1]["jul-27"])


def test_projection_reader_rejects_duplicate_months(monkeypatch):
    raw = workbook_rows()
    raw.iat[1, 3] = "jun-27"
    monkeypatch.setattr(pd, "read_excel", lambda *a, **k: raw)
    with pytest.raises(ValueError, match="consecutivos"):
        reader.load_cen_projection_workbook()


def test_projection_export_updates_only_projection_dataset_and_manifest(tmp_path, monkeypatch):
    destination = tmp_path / "context"
    shutil.copytree(CONTEXT_DIR, destination)
    before = {p.name: p.read_bytes() for p in destination.iterdir() if p.is_file()}
    source = tmp_path / "proyecciones.xlsx"
    source.write_bytes(b"workbook source")
    monkeypatch.setattr(pd, "read_excel", lambda *a, **k: workbook_rows())
    export_projections(source, destination, validate_only=True)
    assert before == {p.name: p.read_bytes() for p in destination.iterdir() if p.is_file()}
    export_projections(source, destination)
    restored = MarketContextRepository(mode="published", context_dir=destination).load()
    assert restored.projections.iloc[0]["projection_month"] == "oct-26"
    for name, data in before.items():
        if name not in {"projections.csv.gz", "metadata.json"}:
            assert (destination / name).read_bytes() == data
