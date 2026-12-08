"""Causal feature engineering family: price dynamics and kinematics."""

import numpy as np
import pandas as pd


def add_price_features(df: pd.DataFrame, momentum_windows=(3, 10),
                       kinematics_span=5, eps=1e-12) -> pd.DataFrame:
    """Append causal price-dynamics features to a candle frame.

    Every column at bar t uses only information available at the close of
    bar t (or earlier). No forward shifts are applied anywhere.
    """
    out = df.copy()
    close = out["close"].astype(float)

    log_price = np.log(close.where(close > 0))
    log_ret = log_price.diff()

    out["log_ret"] = log_ret
    out["ret_lag_1"] = log_ret.shift(1)

    for w in momentum_windows:
        out[f"mom_{w}"] = log_ret.rolling(w, min_periods=w).sum()

    # Kinematics: smoothed velocity and its first difference.
    velocity = log_ret.ewm(span=kinematics_span, adjust=False).mean()
    out["velocity"] = velocity
    out["acceleration"] = velocity.diff()

    # Candle anatomy (delivery quality proxies).
    rng = (out["high"] - out["low"]).replace(0, np.nan)
    body = (out["close"] - out["open"]).abs()
    upper_wick = out["high"] - np.maximum(out["open"], out["close"])
    lower_wick = np.minimum(out["open"], out["close"]) - out["low"]

    out["body_ratio"] = body / rng
    out["upper_wick_ratio"] = upper_wick.clip(lower=0) / rng
    out["lower_wick_ratio"] = lower_wick.clip(lower=0) / rng

    return out
