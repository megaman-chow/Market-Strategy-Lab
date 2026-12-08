"""Data contracts shared by the exporter, feature engine, labeler and models.

These mirror quantitative_intelligence_bridge.js on the JavaScript side.
Any drift between the two is a contract bug.
"""

import numpy as np
import pandas as pd

FEATURE_VERSION = "1.0"

CANDLE_REQUIRED = {
    "timestamp", "open", "high", "low", "close", "volume",
}

EVENT_REQUIRED = {
    "event_id", "timestamp", "event_bar_idx", "symbol", "timeframe",
    "strategy_id", "side",
    "entry_price", "stop_price", "target_price", "expiry_bars",
}

EVENT_OPTIONAL = {
    "total_cost_bps", "regime_probabilities", "structure", "smc",
    "strategy_diagnostics", "feature_version",
}

OUTCOME_REQUIRED = {
    "event_id", "entry_price", "exit_price", "exit_reason",
    "entry_time", "exit_time",
}

# Outcome statuses produced by the JavaScript execution replay.
OUTCOME_STATUS = {
    "TP_FIRST", "SL_FIRST", "EXPIRED", "OPEN", "UNFILLED", "NO_DATA",
}

HMM_PROBABILITY_COLUMNS = [f"hmm_p{i}" for i in range(10)]


def side_to_index(side):
    """Map contract side (-1 short / +1 long) to a non-negative index."""
    side = np.asarray(side)
    idx = np.where(side > 0, 1, 0)
    return idx.astype(np.int64)


def normalize_timestamp(series):
    """Accept datetime64 (naive or tz-aware), ISO strings, or epoch ms/ns
    and return naive datetime64[ns] (UTC)."""
    s = pd.Series(series)
    if pd.api.types.is_datetime64_any_dtype(s):
        dt = pd.to_datetime(s)
        if getattr(dt.dt, "tz", None) is not None:
            dt = dt.dt.tz_convert("UTC").dt.tz_localize(None)
        return dt
    numeric = pd.to_numeric(s, errors="coerce")
    if len(numeric) and numeric.notna().all() and (numeric > 1e12).all():
        return pd.to_datetime(numeric, unit="ms")
    dt = pd.to_datetime(s, errors="coerce", utc=True)
    return dt.dt.tz_localize(None)


def require_columns(df, required, name):
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"{name} missing required columns: {sorted(missing)}")
