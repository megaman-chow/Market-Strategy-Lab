"""Chronological walk-forward splitting with label-overlap purging.

metadata must contain per-event candle indices:
  event_bar_idx   — bar index of the candidate signal
  label_end_idx   — last candle index touched by the label/outcome

Rules:
  - training observations are always earlier than validation observations
  - a training label must COMPLETE (label_end_idx) before the validation
    period begins, plus embargo_bars of separation
  - no future observations enter the training set
"""

import numpy as np


def chronological_walk_forward(metadata,
                               n_splits=5,
                               embargo_bars=0,
                               minimum_train_events=100):
    """Expanding-window chronological validation.

    metadata: DataFrame/array-like with event_bar_idx and label_end_idx.
    Returns list of dicts: {split, train_idx, val_idx} positional index
    arrays into the metadata rows.
    """
    event_idx = np.asarray(metadata["event_bar_idx"], dtype=np.int64)
    label_end = np.asarray(metadata["label_end_idx"], dtype=np.float64)

    if len(event_idx) != len(label_end):
        raise ValueError("metadata length mismatch")

    order = np.argsort(event_idx, kind="stable")
    unique_bars = np.unique(event_idx[order])
    if len(unique_bars) < n_splits + 2:
        raise ValueError("Not enough distinct event bars.")

    blocks = np.array_split(unique_bars, n_splits + 1)
    splits = []

    for k in range(n_splits):
        val_bars = blocks[k + 1]
        val_mask = np.isin(event_idx, val_bars)
        val_idx = np.where(val_mask)[0]
        if len(val_idx) == 0:
            continue

        val_start = int(val_bars.min())
        # Purge: train labels must end before validation begins,
        # with embargo separation.
        train_mask = (
            (event_idx < val_start)
            & (label_end < val_start - embargo_bars)
        )
        train_idx = np.where(train_mask)[0]

        if len(train_idx) < minimum_train_events:
            continue

        splits.append({
            "split": k,
            "train_idx": train_idx,
            "val_idx": val_idx,
            "val_start_bar": val_start,
            "val_end_bar": int(val_bars.max()),
        })

    if not splits:
        raise ValueError(
            "Walk-forward produced no valid splits "
            f"(minimum_train_events={minimum_train_events})."
        )
    return splits
