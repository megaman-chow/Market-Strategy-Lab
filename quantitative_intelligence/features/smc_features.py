"""Causal feature engineering family: SMC / ICT-style delivery context.

Fair-value-gap sizes are computed with a strict 3-candle pattern so that
the feature at bar t only uses candles t-2..t — all closed by bar t's
close. Liquidity-sweep and displacement features supplied by the
strategy engine must arrive as confirmed passthrough columns.
"""

import numpy as np
import pandas as pd


def add_smc_features(df: pd.DataFrame, atr_period: int = 14) -> pd.DataFrame:
    out = df.copy()

    high, low, close = out["high"], out["low"], out["close"]
    prev_close = close.shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1.0 / atr_period, adjust=False).mean()
    atr_safe = atr.where(atr > 0)

    # 3-candle fair value gaps, known at the close of bar t.
    # Bullish FVG: low[t] > high[t-2]  ->  unfilled gap below price.
    # Bearish FVG: high[t] < low[t-2]  ->  unfilled gap above price.
    bull_gap = (low - high.shift(2)) / atr_safe
    bear_gap = (low.shift(2) - high) / atr_safe
    out["fvg_bull_atr"] = bull_gap.clip(lower=0)
    out["fvg_bear_atr"] = bear_gap.clip(lower=0)

    # Displacement proxy: body size relative to ATR.
    body = (close - out["open"]).abs()
    out["displacement_atr"] = body / atr_safe

    # Close location within the candle range: 1 = closed at high,
    # -1 = closed at low. Captures rejection/delivery asymmetry.
    rng = (high - low).replace(0, np.nan)
    out["close_location"] = ((close - low) / rng - 0.5) * 2.0

    return out
