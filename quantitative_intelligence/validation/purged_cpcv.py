"""Purged Combinatorial Cross-Validation (CPCV).

Splits the event-bar axis into n_groups contiguous blocks. For each
combination of n_test_groups blocks held out as test, the training set
is purged of any event whose label interval [event_bar_idx, label_end_idx]
overlaps a test event's interval, plus embargo_bars separation.

This is the full CPCV engine referenced by the roadmap (A6); it runs
after the first dataset exists.
"""

from itertools import combinations

import numpy as np


def purged_cpcv(metadata, n_groups=6, n_test_groups=2,
                embargo_bars=0, min_train_events=50):
    """Yield (split_id, train_idx, test_idx) over combinatorial splits.

    metadata: rows with event_bar_idx and label_end_idx.
    """
    event_idx = np.asarray(metadata["event_bar_idx"], dtype=np.int64)
    label_end = np.asarray(metadata["label_end_idx"], dtype=np.float64)
    n = len(event_idx)

    order = np.argsort(event_idx, kind="stable")
    unique_bars = np.unique(event_idx)
    if len(unique_bars) < n_groups:
        raise ValueError("Not enough distinct event bars for CPCV.")

    # Assign each event to a contiguous group by its bar rank.
    bar_rank = {b: i for i, b in enumerate(unique_bars)}
    group_of_bar = np.array_split(unique_bars, n_groups)
    bar_to_group = {}
    for g, bars in enumerate(group_of_bar):
        for b in bars:
            bar_to_group[int(b)] = g
    event_group = np.array([bar_to_group[int(b)] for b in event_idx])

    splits = []
    split_id = 0
    for test_groups in combinations(range(n_groups), n_test_groups):
        test_mask = np.isin(event_group, list(test_groups))
        test_idx = np.where(test_mask)[0]
        if len(test_idx) == 0:
            continue

        # Test interval span for purging/embargo.
        test_lo = int(event_idx[test_mask].min())
        test_hi = float(label_end[test_mask].max())

        train_mask = ~test_mask
        # Purge train events whose label window overlaps the test span,
        # or that sit inside the embargo corridor around it.
        overlap = (label_end >= test_lo - embargo_bars) & \
                  (event_idx <= test_hi + embargo_bars)
        train_mask &= ~overlap

        train_idx = np.where(train_mask)[0]
        if len(train_idx) < min_train_events:
            continue

        splits.append({
            "split_id": split_id,
            "test_groups": list(test_groups),
            "train_idx": train_idx,
            "test_idx": test_idx,
        })
        split_id += 1

    if not splits:
        raise ValueError("CPCV produced no valid splits.")
    return splits
