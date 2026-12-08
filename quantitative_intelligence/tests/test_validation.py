"""Walk-forward purge/embargo and HMM contract tests."""

import numpy as np
import pandas as pd
import pytest

from quantitative_intelligence.features.hmm_features import (
    validate_hmm_probabilities,
)
from quantitative_intelligence.validation.walk_forward import (
    chronological_walk_forward,
)


def test_walk_forward_purges_overlapping_labels():
    # 60 events on distinct bars; labels extend 10 bars past event.
    n = 60
    meta = pd.DataFrame({
        "event_bar_idx": np.arange(10, 10 + n * 3, 3),
        "label_end_idx": np.arange(10, 10 + n * 3, 3) + 10,
    })
    splits = chronological_walk_forward(
        meta, n_splits=3, embargo_bars=0, minimum_train_events=5)
    assert len(splits) >= 1
    for sp in splits:
        train_bars = meta["event_bar_idx"].to_numpy()[sp["train_idx"]]
        train_ends = meta["label_end_idx"].to_numpy()[sp["train_idx"]]
        val_start = sp["val_start_bar"]
        assert train_bars.max() < val_start
        # Every retained train label completed before validation began.
        assert train_ends.max() < val_start


def test_walk_forward_embargo():
    n = 60
    meta = pd.DataFrame({
        "event_bar_idx": np.arange(10, 10 + n * 3, 3),
        "label_end_idx": np.arange(10, 10 + n * 3, 3) + 2,
    })
    splits = chronological_walk_forward(
        meta, n_splits=2, embargo_bars=5, minimum_train_events=5)
    for sp in splits:
        train_ends = meta["label_end_idx"].to_numpy()[sp["train_idx"]]
        assert train_ends.max() < sp["val_start_bar"] - 5


def test_walk_forward_rejects_thin_data():
    meta = pd.DataFrame({
        "event_bar_idx": np.arange(10),
        "label_end_idx": np.arange(10) + 2,
    })
    with pytest.raises(ValueError):
        chronological_walk_forward(meta, n_splits=5,
                                   minimum_train_events=100)


def _candle_df(n=30):
    rng = np.random.default_rng(0)
    return pd.DataFrame({
        "timestamp": pd.date_range("2026-01-01", periods=n, freq="5min"),
        "open": 100 + rng.normal(0, 1, n),
        "high": 101 + rng.normal(0, 1, n),
        "low": 99 + rng.normal(0, 1, n),
        "close": 100 + rng.normal(0, 1, n),
        "volume": rng.uniform(1, 10, n),
    })


def test_hmm_probabilities_contract():
    df = _candle_df()
    probs = rng_dirichlet = np.random.default_rng(0).dirichlet(
        np.ones(10), size=len(df))
    for i in range(10):
        df[f"hmm_p{i}"] = probs[:, i]
    out = validate_hmm_probabilities(df)
    assert len(out) == len(df)


def test_hmm_probabilities_reject_bad_sum():
    df = _candle_df()
    for i in range(10):
        df[f"hmm_p{i}"] = 0.05  # sums to 0.5
    with pytest.raises(ValueError, match="sum to 1"):
        validate_hmm_probabilities(df)
