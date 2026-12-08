"""Performance metrics for decision-quality and trading-utility eval."""

import numpy as np


def returns_metrics(returns: np.ndarray, periods_per_year: float = None) -> dict:
    """Metrics over per-event net returns (R units or raw)."""
    r = np.asarray(returns, dtype=float)
    r = r[np.isfinite(r)]
    if len(r) == 0:
        return {"n": 0}

    mean = float(r.mean())
    std = float(r.std(ddof=1)) if len(r) > 1 else 0.0
    cum = np.cumsum(r)
    peak = np.maximum.accumulate(cum)
    dd = peak - cum
    gains = r[r > 0].sum()
    losses = -r[r < 0].sum()

    out = {
        "n": int(len(r)),
        "mean": mean,
        "std": std,
        "total": float(r.sum()),
        "win_rate": float((r > 0).mean()),
        "profit_factor": float(gains / losses) if losses > 0
        else (float("inf") if gains > 0 else 0.0),
        "expectancy": mean,
        "max_drawdown": float(dd.max()) if len(dd) else 0.0,
        "sharpe_per_trade": float(mean / std) if std > 0 else 0.0,
    }
    if periods_per_year:
        out["sharpe_annualized"] = out["sharpe_per_trade"] * np.sqrt(
            periods_per_year)
    return out


def decision_metrics(y_true: np.ndarray, probabilities: np.ndarray,
                     realized_returns: np.ndarray,
                     threshold: float = 0.60) -> dict:
    """Probability quality and trading utility at a fixed threshold.

    Threshold is a demonstration parameter — production thresholds are
    chosen on calibration data and frozen before final-holdout eval.
    """
    from sklearn.metrics import (
        average_precision_score,
        brier_score_loss,
        precision_score,
        recall_score,
    )

    y = np.asarray(y_true).astype(int)
    p = np.asarray(probabilities, dtype=float)
    r = np.asarray(realized_returns, dtype=float)

    mask = np.isfinite(p) & np.isfinite(y)
    y, p = y[mask], p[mask]

    out = {
        "n": int(len(y)),
        "average_precision": float(average_precision_score(y, p))
        if len(np.unique(y)) > 1 else float("nan"),
        "brier": float(brier_score_loss(y, p)),
    }

    accepted = p >= threshold
    if accepted.any():
        acc_r = r[mask][accepted]
        acc_r = acc_r[np.isfinite(acc_r)]
        out.update(
            accepted=int(accepted.sum()),
            acceptance_rate=float(accepted.mean()),
            accepted_mean_r=float(acc_r.mean()) if len(acc_r) else 0.0,
            accepted_total_r=float(acc_r.sum()) if len(acc_r) else 0.0,
            win_precision=float(precision_score(
                y, accepted.astype(int), zero_division=0)),
            recall=float(recall_score(
                y, accepted.astype(int), zero_division=0)),
        )
    else:
        out.update(accepted=0, acceptance_rate=0.0,
                   accepted_mean_r=0.0, accepted_total_r=0.0,
                   win_precision=0.0, recall=0.0)
    return out
