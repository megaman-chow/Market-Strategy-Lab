"""Dataset validation: timestamp integrity, schema and causality guards."""

import numpy as np
import pandas as pd

from .contracts import (
    CANDLE_REQUIRED,
    EVENT_REQUIRED,
    normalize_timestamp,
    require_columns,
)

PRICE_COLS = ["open", "high", "low", "close"]


def validate_candles(candles: pd.DataFrame) -> pd.DataFrame:
    """Return a validated, timestamp-sorted candle frame.

    candles must contain at least timestamp/open/high/low/close/volume.
    Additional numeric columns (indicators, passthrough features) are kept.
    """
    require_columns(candles, CANDLE_REQUIRED, "candles")
    df = candles.copy()
    df["timestamp"] = normalize_timestamp(df["timestamp"])

    if df["timestamp"].isna().any():
        raise ValueError("candles contain unparseable timestamps")
    if df["timestamp"].duplicated().any():
        dupes = int(df["timestamp"].duplicated().sum())
        raise ValueError(f"candles contain {dupes} duplicate timestamps")

    df = df.sort_values("timestamp").reset_index(drop=True)

    for col in PRICE_COLS + ["volume"]:
        df[col] = pd.to_numeric(df[col], errors="raise")
    if not np.isfinite(df[PRICE_COLS + ["volume"]].to_numpy()).all():
        raise ValueError("candles contain non-finite OHLCV values")
    if (df["volume"] < 0).any():
        raise ValueError("candles contain negative volume")

    bad_ohlc = (
        (df["high"] < df["low"])
        | (df["high"] < df[["open", "close"]].max(axis=1))
        | (df["low"] > df[["open", "close"]].min(axis=1))
        | (df["open"] <= 0) | (df["close"] <= 0)
    )
    if bad_ohlc.any():
        raise ValueError("candles contain inconsistent OHLC values")

    # Every non-candle numeric column must be numeric and finite-or-NaN.
    extra = [c for c in df.columns if c not in CANDLE_REQUIRED]
    for col in extra:
        if df[col].dtype == object:
            continue  # nested dicts (e.g. raw exports) are ignored downstream
        values = pd.to_numeric(df[col], errors="coerce")
        if values.isna().sum() < len(values):
            bad = ~np.isfinite(values.dropna().to_numpy())
            if bad.any():
                raise ValueError(f"candle column '{col}' has non-finite values")

    return df


def validate_events(events: pd.DataFrame) -> pd.DataFrame:
    """Validate the candidate-event contract.

    total_cost_bps stays optional: when absent, the labeler's
    default_cost_bps applies.
    """
    require_columns(events, EVENT_REQUIRED, "events")
    df = events.copy()
    df["timestamp"] = normalize_timestamp(df["timestamp"])
    if df["timestamp"].isna().any():
        raise ValueError("events contain unparseable timestamps")

    if df["event_id"].isna().any() or df["event_id"].duplicated().any():
        raise ValueError("events contain missing or duplicate event_id")

    for col in ["event_bar_idx", "expiry_bars"]:
        df[col] = pd.to_numeric(df[col], errors="raise").astype(np.int64)
    for col in ["side", "entry_price", "stop_price", "target_price"]:
        df[col] = pd.to_numeric(df[col], errors="raise")

    if not df["side"].isin([-1, 1]).all():
        raise ValueError("event side must be -1 (short) or 1 (long)")
    if (df["expiry_bars"] <= 0).any():
        raise ValueError("expiry_bars must be positive")
    for col in ["entry_price", "stop_price", "target_price"]:
        if (df[col] <= 0).any():
            raise ValueError(f"event {col} must be positive")

    if "total_cost_bps" in df.columns:
        cost = pd.to_numeric(df["total_cost_bps"], errors="raise")
        if (cost < 0).any() or not np.isfinite(cost).all():
            raise ValueError("total_cost_bps must be non-negative and finite")
        df["total_cost_bps"] = cost

    return df


def validate_outcomes(outcomes: pd.DataFrame) -> pd.DataFrame:
    """Validate actual execution outcomes exported by the JS engine."""
    require_columns(
        outcomes, {"event_id", "entry_price", "exit_price", "exit_reason"},
        "outcomes",
    )
    df = outcomes.copy()
    if df["event_id"].isna().any():
        raise ValueError("outcomes contain missing event_id")
    return df
