"""Probability calibration: isotonic regression with a Platt fallback."""

import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression


def fit_calibrator(probabilities: np.ndarray,
                   labels: np.ndarray,
                   method: str = "isotonic") -> dict:
    """Fit a calibrator on validation predictions. Never fit on test."""
    p = np.asarray(probabilities, dtype=float)
    y = np.asarray(labels, dtype=int)
    mask = np.isfinite(p) & np.isfinite(y)
    p, y = p[mask], y[mask]
    if len(np.unique(y)) < 2:
        raise ValueError("Calibration requires both classes.")

    if method == "isotonic":
        iso = IsotonicRegression(out_of_bounds="clip")
        iso.fit(p, y)
        return {"method": "isotonic", "model": iso}
    if method == "platt":
        lr = LogisticRegression(C=1.0)
        lr.fit(p.reshape(-1, 1), y)
        return {"method": "platt", "model": lr}
    raise ValueError(f"unknown calibration method: {method}")


def apply_calibrator(calibrator: dict, probabilities: np.ndarray) -> np.ndarray:
    p = np.asarray(probabilities, dtype=float)
    if calibrator["method"] == "isotonic":
        return calibrator["model"].predict(p)
    return calibrator["model"].predict_proba(p.reshape(-1, 1))[:, 1]
