"""Triple-Barrier labeling tests: ambiguity, expiry, gap handling."""

import numpy as np
import pandas as pd

from quantitative_intelligence.data.qi_data import label_triple_barrier


def candles_from(rows):
    """rows: list of (o, h, l, c)."""
    n = len(rows)
    return pd.DataFrame({
        "timestamp": pd.date_range("2026-01-01", periods=n, freq="5min"),
        "open": [r[0] for r in rows],
        "high": [r[1] for r in rows],
        "low": [r[2] for r in rows],
        "close": [r[3] for r in rows],
        "volume": [10.0] * n,
    })


def event(idx, side=1, tp=102.0, sl=99.0, expiry=10):
    return {
        "event_id": f"ev{idx}_{side}",
        "timestamp": pd.Timestamp("2026-01-01") + pd.Timedelta(minutes=5 * idx),
        "event_bar_idx": idx,
        "symbol": "BTCUSDT", "timeframe": "5m",
        "strategy_id": "v1", "side": side,
        "entry_price": 100.0, "stop_price": sl,
        "target_price": tp, "expiry_bars": expiry,
    }


def test_tp_first_long():
    # entry at bar1 open=100; bar2 hits TP.
    candles = candles_from([
        (100, 100.5, 99.5, 100.2),   # signal bar 0
        (100.0, 100.2, 99.8, 100.1), # entry bar 1
        (100.1, 102.5, 100.0, 102.2),# TP hit
        (102.2, 102.4, 101.9, 102.1),
    ])
    labels = label_triple_barrier(
        pd.DataFrame([event(0, tp=102.0, sl=99.0)]), candles)
    row = labels.iloc[0]
    assert row["outcome"] == "TP_FIRST"
    assert row["y_tp"] == 1
    assert row["exit_reason"] == "TP"
    assert row["holding_bars"] == 2
    assert row["gross_return_r"] == pytest_approx(2.0, abs=0.01)


def test_same_candle_tp_sl_resolves_sl_first():
    candles = candles_from([
        (100, 100.5, 99.5, 100.2),
        (100.0, 103.0, 98.5, 100.5),  # both barriers touched
    ])
    labels = label_triple_barrier(
        pd.DataFrame([event(0, tp=102.0, sl=99.0)]), candles)
    row = labels.iloc[0]
    assert row["outcome"] == "SL_FIRST"
    assert row["exit_reason"] == "SL"


def test_expired_keeps_real_outcome():
    candles = candles_from([
        (100, 100.5, 99.5, 100.2),
        (100.0, 100.4, 99.7, 100.1),
        (100.1, 100.6, 99.9, 100.4),
        (100.4, 100.8, 100.2, 100.7),
    ])
    labels = label_triple_barrier(
        pd.DataFrame([event(0, tp=105.0, sl=95.0, expiry=3)]), candles)
    row = labels.iloc[0]
    assert row["outcome"] == "EXPIRED"
    assert row["exit_reason"] == "EXPIRY"
    assert row["exit_price"] == pytest_approx(100.7)
    assert row["y_tp"] == 0


def test_gap_through_stop_fills_at_open():
    candles = candles_from([
        (100, 100.5, 99.5, 100.2),
        (100.0, 100.1, 98.0, 98.5),  # gaps below SL=99 at open? open=100
    ])
    # Make open gap below stop:
    candles.loc[1, "open"] = 98.5
    candles.loc[1, "high"] = 98.6
    candles.loc[1, "low"] = 98.0
    candles.loc[1, "close"] = 98.2
    labels = label_triple_barrier(
        pd.DataFrame([event(0, tp=102.0, sl=99.0)]), candles)
    row = labels.iloc[0]
    assert row["outcome"] == "SL_FIRST"
    assert row["exit_price"] == pytest_approx(98.5)  # open, worse than SL


def test_short_side():
    candles = candles_from([
        (100, 100.5, 99.5, 100.2),
        (100.0, 100.2, 99.8, 100.1),
        (100.1, 100.3, 97.5, 97.8),  # TP at 98 for short
    ])
    labels = label_triple_barrier(
        pd.DataFrame([event(0, side=-1, tp=98.0, sl=101.0)]), candles)
    row = labels.iloc[0]
    assert row["outcome"] == "TP_FIRST"
    assert row["gross_return_r"] > 0


def test_no_following_candle():
    candles = candles_from([(100, 100.5, 99.5, 100.2)])
    labels = label_triple_barrier(
        pd.DataFrame([event(0)]), candles)
    assert labels.iloc[0]["outcome"] == "NO_DATA"


def pytest_approx(value, abs=1e-6):
    import pytest
    return pytest.approx(value, abs=abs)
