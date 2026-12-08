"""Contract and timestamp-integrity tests."""

import numpy as np
import pandas as pd
import pytest

from quantitative_intelligence.data.contracts import EVENT_REQUIRED
from quantitative_intelligence.data.validator import (
    validate_candles,
    validate_events,
)


def make_candles(n=120, seed=0):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    op = close * (1 + rng.normal(0, 0.002, n))
    hi = np.maximum(op, close) * (1 + np.abs(rng.normal(0, 0.004, n)))
    lo = np.minimum(op, close) * (1 - np.abs(rng.normal(0, 0.004, n)))
    return pd.DataFrame({
        "timestamp": pd.date_range("2026-01-01", periods=n, freq="5min"),
        "open": op, "high": hi, "low": lo, "close": close,
        "volume": rng.uniform(1, 100, n),
    })


def make_events(n=10, n_bars=120):
    return pd.DataFrame({
        "event_id": [f"e{i}" for i in range(n)],
        "timestamp": pd.date_range("2026-01-01", periods=n, freq="5min"),
        "event_bar_idx": np.linspace(60, n_bars - 2, n).astype(int),
        "symbol": "BTCUSDT",
        "timeframe": "5m",
        "strategy_id": "v1",
        "side": np.where(np.arange(n) % 2, 1, -1),
        "entry_price": 100.0,
        "stop_price": 99.0,
        "target_price": 102.0,
        "expiry_bars": 24,
    })


def test_candles_valid():
    df = validate_candles(make_candles())
    assert len(df) == 120
    assert df["timestamp"].is_monotonic_increasing


def test_candles_duplicate_timestamps_rejected():
    df = make_candles()
    df.loc[5, "timestamp"] = df.loc[4, "timestamp"]
    with pytest.raises(ValueError, match="duplicate"):
        validate_candles(df)


def test_candles_bad_ohlc_rejected():
    df = make_candles()
    df.loc[10, "high"] = df.loc[10, "low"] - 1
    with pytest.raises(ValueError, match="inconsistent OHLC"):
        validate_candles(df)


def test_events_require_symbol_timeframe():
    ev = make_events().drop(columns=["symbol"])
    with pytest.raises(ValueError, match="symbol"):
        validate_events(ev)


def test_events_duplicate_id_rejected():
    ev = make_events()
    ev.loc[1, "event_id"] = ev.loc[0, "event_id"]
    with pytest.raises(ValueError, match="duplicate event_id"):
        validate_events(ev)


def test_events_bad_side_rejected():
    ev = make_events()
    ev.loc[0, "side"] = 0
    with pytest.raises(ValueError, match="side"):
        validate_events(ev)


def test_event_required_contract_fields():
    assert {"symbol", "timeframe"} <= EVENT_REQUIRED
