"""Causal feature engineering family: market-structure context.

The exporter must supply already-confirmed structure features (swings,
BOS/CHoCH flags, swing distances, FVG state) as passthrough columns —
each shifted to its true confirmation timestamp. This module only adds
generic causal proxies; it never reconstructs unconfirmed pivots.
"""

import numpy as np
import pandas as pd


def add_structure_features(df: pd.DataFrame,
                           atr_period: int = 14) -> pd.DataFrame:
    """Append causal structure-proxy features.

    These are deliberately simple: distance to recent swing proxies and
    trend alignment measured in ATR units. Confirmed structure from the
    strategy engine arrives via passthrough columns instead.
    """
    out = df.copy()
    close = out["close"].astype(float)

    high, low = out["high"], out["low"]
    prev_close = close.shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1.0 / atr_period, adjust=False).mean()

    # Signed distance of close from a short-window median price, in ATR.
    median_price = close.rolling(20, min_periods=20).median()
    out["median_distance_atr"] = (close - median_price) / atr.where(atr > 0)

    # Consecutive-bar direction persistence (causal run length of sign).
    ret_sign = np.sign(close.diff())
    run = pd.Series(0.0, index=out.index)
    for i in range(1, len(out)):
        if ret_sign.iloc[i] != 0 and ret_sign.iloc[i] == ret_sign.iloc[i - 1]:
            run.iloc[i] = run.iloc[i - 1] + ret_sign.iloc[i]
        else:
            run.iloc[i] = ret_sign.iloc[i]
    out["direction_run"] = run

    return out
