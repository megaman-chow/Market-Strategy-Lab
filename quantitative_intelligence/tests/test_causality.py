"""Causality tests: future candle modifications cannot change past features."""

import numpy as np
import pandas as pd

from quantitative_intelligence.data.qi_data import build_causal_features


def make_candles(n=200, seed=1):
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


def test_future_candle_does_not_change_past_features():
    candles = make_candles()
    cut = 150  # modify everything after bar 150

    f1 = build_causal_features(candles)

    mutated = candles.copy()
    mutated.loc[cut:, ["open", "high", "low", "close", "volume"]] *= 3.0
    f2 = build_causal_features(mutated)

    cols = [c for c in f1.columns if c != "timestamp"]
    a = f1.iloc[:cut][cols].to_numpy()
    b = f2.iloc[:cut][cols].to_numpy()
    # Rolling windows have finite memory; allow tiny fp noise but the
    # pre-cut rows must be identical up to numerical precision.
    np.testing.assert_allclose(a, b, rtol=1e-9, atol=1e-9,
                               equal_nan=True)


def test_features_have_no_lookahead_at_event_bar():
    """Feature row t must equal the feature computed on candles[:t+1]."""
    candles = make_candles(n=120)
    full = build_causal_features(candles)
    t = 100
    prefix = build_causal_features(candles.iloc[:t + 1])
    row_full = full.iloc[t][[c for c in full.columns if c != "timestamp"]]
    row_prefix = prefix.iloc[t][[c for c in prefix.columns
                                 if c != "timestamp"]]
    pd.testing.assert_series_equal(
        row_full.astype(float), row_prefix.astype(float),
        check_names=False, atol=1e-9, rtol=1e-9)
