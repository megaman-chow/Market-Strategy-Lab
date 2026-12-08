"""Parquet storage with manifests — every dataset is reproducible by
(event_id, source timestamp, strategy version, feature version)."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def save_dataset(candles: pd.DataFrame,
                 events: pd.DataFrame,
                 output_dir,
                 features: pd.DataFrame = None,
                 outcomes: pd.DataFrame = None,
                 labels: pd.DataFrame = None,
                 manifest: dict = None) -> Path:
    """Write parquet tables plus dataset_manifest.json."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    tables = {
        "candles.parquet": candles,
        "events.parquet": events,
    }
    if outcomes is not None and not outcomes.empty:
        tables["outcomes.parquet"] = outcomes
    if features is not None and not features.empty:
        tables["event_features.parquet"] = features
    if labels is not None and not labels.empty:
        tables["labels.parquet"] = labels

    written = {}
    for name, df in tables.items():
        path = out / name
        df.to_parquet(path, index=False)
        written[name] = {
            "rows": int(len(df)),
            "sha256": _sha256_file(path),
        }

    manifest = dict(manifest or {})
    manifest.update({
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "tables": written,
    })
    (out / "dataset_manifest.json").write_text(
        json.dumps(manifest, indent=2, default=str), encoding="utf-8")
    return out


def load_dataset(dataset_dir):
    """Load a saved dataset directory into a dict of DataFrames."""
    d = Path(dataset_dir)
    out = {}
    for path in sorted(d.glob("*.parquet")):
        out[path.stem] = pd.read_parquet(path)
    manifest_path = d / "dataset_manifest.json"
    if manifest_path.exists():
        out["_manifest"] = json.loads(
            manifest_path.read_text(encoding="utf-8"))
    return out
