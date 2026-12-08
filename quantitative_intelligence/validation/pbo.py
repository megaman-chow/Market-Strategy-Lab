"""Probability of Backtest Overfitting via Combinatorially Symmetric
Cross-Validation (CSCV).

Input: performance matrix of shape (n_strategies/configs, n_periods)
where each column is a contiguous time block of returns. The procedure
enumerates even/odd block splits, ranks configs by in-sample Sharpe,
and measures how often the IS-best config lands below the OS median —
the PBO.
"""

from itertools import combinations

import numpy as np


def _sharpe(returns: np.ndarray) -> float:
    r = returns[np.isfinite(returns)]
    if len(r) < 2:
        return 0.0
    std = r.std(ddof=1)
    return float(r.mean() / std) if std > 0 else 0.0


def probability_of_backtest_overfitting(perf_matrix: np.ndarray,
                                        n_blocks: int = 8) -> dict:
    """perf_matrix: (n_configs, n_periods). Returns PBO diagnostics."""
    M = np.asarray(perf_matrix, dtype=float)
    if M.ndim != 2:
        raise ValueError("perf_matrix must be 2-D (configs x periods)")
    n_configs, n_periods = M.shape
    if n_periods < n_blocks * 2:
        raise ValueError("Not enough periods for requested n_blocks")

    # Contiguous blocks along the period axis.
    edges = np.array_split(np.arange(n_periods), n_blocks)
    block_returns = np.stack(
        [M[:, idx].sum(axis=1) for idx in edges], axis=1)  # [C, B]

    logits = []
    half = n_blocks // 2
    for is_groups in combinations(range(n_blocks), half):
        is_mask = np.zeros(n_blocks, dtype=bool)
        is_mask[list(is_groups)] = True
        os_mask = ~is_mask
        if os_mask.sum() == 0:
            continue

        is_perf = block_returns[:, is_mask].sum(axis=1)
        os_perf = block_returns[:, os_mask].sum(axis=1)
        is_std = block_returns[:, is_mask].std(axis=1)
        os_std = block_returns[:, os_mask].std(axis=1)
        is_sharpe = np.divide(is_perf, is_std + 1e-12)
        os_sharpe = np.divide(os_perf, os_std + 1e-12)

        best = int(np.argmax(is_sharpe))
        # Relative rank of the IS-best config in OS performance.
        order = np.argsort(os_sharpe)
        rank = int(np.where(order == best)[0][0])
        # logit of normalized rank in (0,1)
        omega = (rank + 0.5) / n_configs
        omega = min(max(omega, 1e-6), 1 - 1e-6)
        logits.append(np.log(omega / (1 - omega)))

    if not logits:
        return {"pbo": float("nan"), "n_combinations": 0}

    logits = np.asarray(logits)
    pbo = float((logits < 0).mean())  # P(IS-best below OS median) approx
    return {
        "pbo": pbo,
        "mean_logit": float(logits.mean()),
        "n_combinations": int(len(logits)),
        "note": "PBO near 0.5 indicates selection noise dominates.",
    }
