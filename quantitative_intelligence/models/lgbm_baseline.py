"""LightGBM baseline: same events, labels and splits as the Transformer.

Two variants are supported:
  - "last":   latest event-state feature vector only
  - "agg":    last vector + sequence aggregates (mean/std/min/max over
              the lookback window) — prevents the Transformer from winning
              merely by seeing more information.
"""

import numpy as np
from lightgbm import LGBMClassifier, LGBMRegressor


def _sequence_stats(X: np.ndarray) -> np.ndarray:
    """X: [n, lookback, features] -> [n, 4*features] aggregates."""
    with np.errstate(all="ignore"):
        mean = np.nanmean(X, axis=1)
        std = np.nanstd(X, axis=1)
        mn = np.nanmin(X, axis=1)
        mx = np.nanmax(X, axis=1)
    return np.concatenate([mean, std, mn, mx], axis=1).astype(np.float32)


def make_design_matrix(data: dict, indices, mode: str = "last",
                       ctx_weight: bool = True):
    X = data["X"][indices]
    if mode == "last":
        base = X[:, -1, :]
    elif mode == "agg":
        base = np.concatenate([X[:, -1, :], _sequence_stats(X)], axis=1)
    else:
        raise ValueError(f"unknown lgbm mode: {mode}")

    parts = [np.nan_to_num(base, nan=0.0, posinf=0.0, neginf=0.0)]

    if ctx_weight and data.get("ctx") is not None:
        ctx = np.nan_to_num(data["ctx"][indices], nan=0.0,
                            posinf=0.0, neginf=0.0)
        parts.append(ctx.astype(np.float32))

    # Categorical-ish strategy/side as numeric codes.
    strat = data.get("strategy", data.get("strategy_id"))
    if isinstance(strat[0], str):
        vocab = data.get("strategy_vocab", sorted(set(strat.tolist())))
        lut = {s: i for i, s in enumerate(vocab)}
        strat_codes = np.array([lut.get(s, 0) for s in strat[indices]])
    else:
        strat_codes = np.asarray(strat)[indices]
    side = np.asarray(data["side"])[indices]
    parts.append(np.stack([strat_codes, side], axis=1).astype(np.float32))

    return np.concatenate(parts, axis=1).astype(np.float32)


def train_lgbm_baseline(data, train_idx, validation_idx,
                        mode: str = "last",
                        params: dict = None):
    """Train the LightGBM baseline on identical event populations.

    data: dict produced by build_event_sequences + labels:
      X, ctx/ctx_names, strategy, side, label_y_tp, label_net_return_r
    Returns dict with fitted classifier/regressor and feature metadata.
    """
    p = {
        "objective": "binary",
        "n_estimators": 400,
        "learning_rate": 0.03,
        "num_leaves": 15,
        "max_depth": -1,
        "min_child_samples": 30,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "reg_lambda": 2.0,
        "random_state": 42,
        "verbosity": -1,
    }
    if params:
        p.update(params)

    y = np.asarray(data["label_y_tp"], dtype=int)
    returns = np.asarray(data["label_net_return_r"], dtype=float)

    X_train = make_design_matrix(data, train_idx, mode=mode)
    X_val = make_design_matrix(data, validation_idx, mode=mode)
    y_train = y[train_idx]
    r_train = returns[train_idx]

    if len(np.unique(y_train)) < 2:
        raise ValueError(
            "Baseline training requires both TP-first and "
            "non-TP-first examples."
        )

    cls_params = {k: v for k, v in p.items() if k != "objective"}
    classifier = LGBMClassifier(objective="binary", **cls_params)
    classifier.fit(X_train, y_train)

    finite_r = np.isfinite(r_train)
    regressor = LGBMRegressor(
        objective="regression",
        n_estimators=p["n_estimators"],
        learning_rate=p["learning_rate"],
        num_leaves=p["num_leaves"],
        min_child_samples=p["min_child_samples"],
        subsample=p["subsample"],
        colsample_bytree=p["colsample_bytree"],
        reg_lambda=p["reg_lambda"],
        random_state=p["random_state"],
        verbosity=-1,
    )
    if finite_r.sum() > 10:
        regressor.fit(X_train[finite_r], r_train[finite_r])
    else:
        regressor = None

    val_prob = classifier.predict_proba(X_val)[:, 1]
    val_mu = (regressor.predict(X_val) if regressor is not None
              else np.zeros(len(validation_idx)))

    return {
        "classifier": classifier,
        "regressor": regressor,
        "mode": mode,
        "val_prob": val_prob,
        "val_mu": val_mu,
        "n_features": X_train.shape[1],
    }
