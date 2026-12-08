"""Drift monitoring: Population Stability Index over feature columns.

 PSI < 0.1   stable
 0.1-0.25   moderate drift — investigate
 > 0.25     significant drift — consider retraining gate
"""

import numpy as np
import pandas as pd


def psi(expected: np.ndarray, actual: np.ndarray,
        bins: int = 10, eps: float = 1e-4) -> float:
    """Population Stability Index between two samples of one feature."""
    e = np.asarray(expected, dtype=float)
    a = np.asarray(actual, dtype=float)
    e = e[np.isfinite(e)]
    a = a[np.isfinite(a)]
    if len(e) < 10 or len(a) < 10:
        return float("nan")

    breaks = np.unique(np.quantile(e, np.linspace(0, 1, bins + 1)))
    if len(breaks) < 2:
        return 0.0
    breaks[0], breaks[-1] = -np.inf, np.inf

    e_hist, _ = np.histogram(e, bins=breaks)
    a_hist, _ = np.histogram(a, bins=breaks)
    e_pct = e_hist / max(e_hist.sum(), 1)
    a_pct = a_hist / max(a_hist.sum(), 1)

    e_pct = np.clip(e_pct, eps, None)
    a_pct = np.clip(a_pct, eps, None)
    return float(((a_pct - e_pct) * np.log(a_pct / e_pct)).sum())


def drift_report(reference: pd.DataFrame, current: pd.DataFrame,
                 feature_cols=None, bins: int = 10,
                 warn_threshold: float = 0.25) -> dict:
    """Per-feature PSI of `current` vs `reference` feature frames."""
    cols = feature_cols or [
        c for c in reference.columns if c != "timestamp"]
    rows = []
    for col in cols:
        if col not in current.columns:
            rows.append({"feature": col, "psi": float("nan"),
                         "status": "MISSING"})
            continue
        value = psi(reference[col].to_numpy(),
                    current[col].to_numpy(), bins=bins)
        status = ("STABLE" if value < 0.1 else
                  "MODERATE" if value < warn_threshold else "DRIFT")
        rows.append({"feature": col, "psi": value, "status": status})

    drifting = [r["feature"] for r in rows if r["status"] == "DRIFT"]
    return {
        "n_features": len(rows),
        "drifting_features": drifting,
        "max_psi": max((r["psi"] for r in rows
                        if np.isfinite(r["psi"])), default=float("nan")),
        "features": rows,
    }
