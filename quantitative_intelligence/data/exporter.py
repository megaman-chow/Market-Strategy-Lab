"""Exporter: ingest JavaScript-side QI exports into validated DataFrames.

The JS bridge writes JSONL files (one JSON object per line):

  candles.jsonl   {timestamp, open, high, low, close, volume, ...passthrough}
  events.jsonl    normalized candidate events (see data/contracts.py)
  outcomes.jsonl  actual execution outcomes from the strategy simulator

Parquet and CSV inputs are also accepted. All outputs pass through
validator.py before use.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .contracts import normalize_timestamp
from .validator import (
    validate_candles,
    validate_events,
    validate_outcomes,
)


def _read_table(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".parquet":
        return pd.read_parquet(path)
    if suffix == ".csv":
        return pd.read_csv(path)
    if suffix in (".jsonl", ".ndjson", ".json"):
        records = []
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
        if not records:
            return pd.DataFrame()
        return pd.json_normalize(records)
    raise ValueError(f"Unsupported export format: {path.suffix}")


def _coerce_export(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize JS export quirks: epoch-ms timestamps, string numbers."""
    if df.empty:
        return df
    df = df.copy()
    for col in ("timestamp", "openTime", "entry_time", "exit_time"):
        if col in df.columns:
            df[col] = normalize_timestamp(df[col])
            if col != "timestamp" and "timestamp" not in df.columns:
                df["timestamp"] = df[col]
    # JS exports may carry 'timeframe'/'symbol' only on events; candles get
    # them stamped by the caller via load_export().
    return df


def load_candles(path) -> pd.DataFrame:
    df = _coerce_export(_read_table(Path(path)))
    if "timestamp" not in df.columns and "openTime" in df.columns:
        df["timestamp"] = df["openTime"]
    return validate_candles(df)


def load_events(path, symbol=None, timeframe=None) -> pd.DataFrame:
    df = _coerce_export(_read_table(Path(path)))
    if df.empty:
        return df
    if symbol is not None:
        df["symbol"] = symbol
    if timeframe is not None:
        df["timeframe"] = timeframe
    # event_bar_idx may arrive as float after JSON round-trip.
    if "event_bar_idx" in df.columns:
        df["event_bar_idx"] = pd.to_numeric(df["event_bar_idx"]).astype(np.int64)
    return validate_events(df)


def load_outcomes(path) -> pd.DataFrame:
    df = _coerce_export(_read_table(Path(path)))
    if df.empty:
        return df
    return validate_outcomes(df)


def load_export(export_dir, symbol=None, timeframe=None):
    """Load candles/events/outcomes from a directory or explicit paths.

    Accepts either a directory containing candles/events/outcomes files
    (any supported extension) or a dict of explicit paths.
    """
    export_dir = Path(export_dir)
    if export_dir.is_dir():
        paths = {}
        for kind in ("candles", "events", "outcomes"):
            matches = sorted(export_dir.glob(f"{kind}.*"))
            matches = [m for m in matches if m.suffix.lower() in
                       (".jsonl", ".ndjson", ".json", ".parquet", ".csv")]
            if not matches:
                raise FileNotFoundError(
                    f"No {kind} export found in {export_dir}"
                )
            paths[kind] = matches[0]
    else:
        paths = export_dir  # dict-like of explicit paths

    candles = load_candles(paths["candles"])
    events = load_events(paths["events"], symbol=symbol,
                         timeframe=timeframe)
    outcomes = (load_outcomes(paths["outcomes"])
                if paths.get("outcomes") else pd.DataFrame())
    return {"candles": candles, "events": events, "outcomes": outcomes}
