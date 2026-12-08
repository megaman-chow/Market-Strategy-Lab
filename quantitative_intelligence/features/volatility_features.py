"""Causal feature engineering family: volatility and volume context."""

import numpy as np
import pandas as pd


def _wilder_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Wilder-smoothed ATR, causal (uses current and past bars only)."""
    high, low, close = df["high"], df["low"], df["close"]
    prev_close = close.shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    tr.iloc[0] = high.iloc[0] - low.iloc[0]
    return tr.ewm(alpha=1.0 / period, adjust=False).mean()


def add_volatility_features(df: pd.DataFrame, atr_period: int = 14,
                            volume_windows=(20, 50), eps=1e-12) -> pd.DataFrame:
    out = df.copy()
    close = out["close"].astype(float)
    atr = _wilder_atr(out, atr_period)

    out["atr_14"] = atr
    out["atr_pct"] = atr / close.where(close > 0)

    log_ret = np.log(close.where(close > 0)).diff()
    out["realized_vol_20"] = log_ret.rolling(20, min_periods=20).std()

    candle_range = (out["high"] - out["low"]) / atr.where(atr > 0)
    out["range_expansion"] = candle_range

    # Distance to rolling extremes, expressed in ATR units.
    for w in (20, 50):
        roll_high = out["high"].rolling(w, min_periods=w).max()
        roll_low = out["low"].rolling(w, min_periods=w).min()
        out[f"high_distance_{w}"] = (close - roll_high) / atr.where(atr > 0)
        out[f"low_distance_{w}"] = (close - roll_low) / atr.where(atr > 0)

    # Relative volume context on log-volume z-scores.
    log_volume = np.log1p(out["volume"].astype(float).clip(lower=0))
    for w in volume_windows:
        mean = log_volume.rolling(w, min_periods=w).mean()
        std = log_volume.rolling(w, min_periods=w).std()
        out[f"volume_z_{w}"] = (log_volume - mean) / (std + eps)
        vol_mean = out["volume"].rolling(w, min_periods=w).mean()
        out[f"rel_volume_{w}"] = out["volume"] / vol_mean.where(vol_mean > 0)

    return out
