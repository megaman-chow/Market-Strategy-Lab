"""Ablation runner: compare feature groups under identical splits.

Each feature group maps to a column predicate over feature_names.
The same train/val indices and trainer callable are used for every
variant, so differences isolate the feature contribution.
"""

import numpy as np


def _select_columns(feature_names, groups):
    keep = []
    for name in feature_names:
        for group in groups:
            if group(name):
                keep.append(name)
                break
    return keep


def run_ablation(data, splits, feature_groups: dict,
                 trainer, metric_key="val_auc") -> dict:
    """data: sequence dict; splits: list of {train_idx, val_idx};
    feature_groups: {group_name: predicate(name)->bool};
    trainer(X_train_idx_data...) -> metrics dict per split.

    trainer signature: trainer(sub_data, train_idx, val_idx) -> dict.
    Returns {group_name: {metric: [per-split values], mean, std}}.
    """
    feature_names = list(data["feature_names"])
    results = {}

    for group_name, predicate in feature_groups.items():
        cols = _select_columns(feature_names, [predicate])
        col_idx = [feature_names.index(c) for c in cols]
        sub = dict(data)
        sub["X"] = data["X"][:, :, col_idx]
        sub["feature_names"] = cols

        per_split = []
        for split in splits:
            metrics = trainer(sub, split["train_idx"], split["val_idx"])
            per_split.append(metrics)

        aggregated = {}
        for key in per_split[0] if per_split else {}:
            vals = [m.get(key, np.nan) for m in per_split]
            vals = np.asarray(vals, dtype=float)
            finite = vals[np.isfinite(vals)]
            aggregated[key] = {
                "values": vals.tolist(),
                "mean": float(finite.mean()) if len(finite) else float("nan"),
                "std": float(finite.std()) if len(finite) > 1
                else 0.0,
            }
        results[group_name] = {
            "n_columns": len(cols),
            "columns": cols,
            "metrics": aggregated,
        }

    return results
