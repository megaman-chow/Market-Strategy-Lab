"""Feature pipeline: orchestrates the causal feature families.

Built-in features are computed here. External features (confirmed
structure, SMC diagnostics, HMM probabilities, engine indicators) must
arrive as passthrough columns on the candle frame, already shifted to
their true confirmation/availability timestamp.
"""

import numpy as np
import pandas as pd

from .price_features import add_price_features
from .volatility_features import add_volatility_features
from .structure_features import add_structure_features
from .smc_features import add_smc_features
from .hmm_features import validate_hmm_probabilities

# Canonical built-in feature order (mirrors config/feature_schema.yaml).
BUILT_IN_FEATURES = [
    # price dynamics
    "log_ret", "ret_lag_1", "mom_3", "mom_10",
    # kinematics
    "velocity", "acceleration",
    # volatility
    "atr_14", "atr_pct", "realized_vol_20", "range_expansion",
    # structure proxies
    "median_distance_atr", "direction_run",
    # rolling extremes (ATR units)
    "high_distance_20", "low_distance_20",
    "high_distance_50", "low_distance_50",
    # candle anatomy / SMC
    "body_ratio", "upper_wick_ratio", "lower_wick_ratio",
    "displacement_atr", "close_location",
    "fvg_bull_atr", "fvg_bear_atr",
    # volume
    "volume_z_20", "volume_z_50", "rel_volume_20", "rel_volume_50",
]


def build_market_features(candles: pd.DataFrame,
                          passthrough_cols=(),
                          atr_period: int = 14,
                          volume_windows=(20, 50),
                          momentum_windows=(3, 10),
                          kinematics_span: int = 5,
                          eps: float = 1e-12) -> pd.DataFrame:
    """Compute the full causal feature frame aligned to `candles`.

    Returns a DataFrame with one row per candle and columns:
      timestamp + BUILT_IN_FEATURES + sorted(passthrough_cols present).

    Passthrough columns must be causal and numeric; missing ones raise.
    """
    df = candles.copy()

    df = add_price_features(
        df, momentum_windows=momentum_windows,
        kinematics_span=kinematics_span, eps=eps,
    )
    df = add_volatility_features(
        df, atr_period=atr_period, volume_windows=volume_windows, eps=eps,
    )
    df = add_structure_features(df, atr_period=atr_period)
    df = add_smc_features(df, atr_period=atr_period)

    # HMM contract check runs before passthrough validation so a broken
    # probability export fails loudly rather than silently feeding the model.
    validate_hmm_probabilities(df)

    passthrough = []
    for col in passthrough_cols:
        if col not in df.columns:
            raise ValueError(f"Missing external feature: {col}")
        values = pd.to_numeric(df[col], errors="raise")
        finite = values.dropna()
        if not np.isfinite(finite.to_numpy()).all():
            raise ValueError(f"Invalid external feature: {col}")
        df[col] = values
        passthrough.append(col)

    keep = ["timestamp"] + BUILT_IN_FEATURES + sorted(passthrough)
    missing = [c for c in keep if c not in df.columns]
    if missing:
        raise RuntimeError(f"Internal feature pipeline gap: {missing}")

    return df[keep].reset_index(drop=True)


def feature_columns(feature_df: pd.DataFrame) -> list:
    """Ordered model input columns (everything except timestamp)."""
    return [c for c in feature_df.columns if c != "timestamp"]
