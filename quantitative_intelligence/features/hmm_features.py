"""HMM feature contract.

The causal HMM (v4_market_state_hmm.py, forward-filtered probabilities)
exports columns hmm_p0..hmm_p9 — filtered P(S_t | x_1..x_t), never
smoothed or Viterbi-decoded posteriors.

This module validates that contract: the ten probabilities must be
finite, non-negative and sum to ~1 at every bar. Anything else means
the exporter is leaking future information or mislabeling columns.
"""

import numpy as np
import pandas as pd

from quantitative_intelligence.data.contracts import HMM_PROBABILITY_COLUMNS


def validate_hmm_probabilities(df: pd.DataFrame,
                               columns=HMM_PROBABILITY_COLUMNS,
                               tol=1e-3) -> pd.DataFrame:
    """Return df unchanged if hmm columns satisfy the causal contract."""
    present = [c for c in columns if c in df.columns]
    if not present:
        return df
    if len(present) != len(columns):
        missing = sorted(set(columns) - set(present))
        raise ValueError(f"Incomplete HMM probability set, missing {missing}")

    block = df[list(columns)].apply(pd.to_numeric, errors="raise")
    if not np.isfinite(block.to_numpy()).all():
        raise ValueError("HMM probabilities contain non-finite values")
    if (block < -tol).any().any():
        raise ValueError("HMM probabilities contain negative values")
    sums = block.sum(axis=1)
    if not np.allclose(sums, 1.0, atol=tol):
        raise ValueError(
            f"HMM probabilities do not sum to 1 (max dev "
            f"{float((sums - 1).abs().max()):.4g})"
        )
    return df
