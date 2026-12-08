"""QI data core: validation, causal features, Triple-Barrier labels,
event-sequence construction, and event-context flattening."""

import numpy as np
import pandas as pd

from quantitative_intelligence.data.contracts import (
    FEATURE_VERSION,
    side_to_index,
)
from quantitative_intelligence.data.validator import (
    validate_candles,
    validate_events,
)
from quantitative_intelligence.features.feature_pipeline import (
    build_market_features,
    feature_columns,
)

__all__ = [
    "validate_candles",
    "validate_events",
    "build_causal_features",
    "label_triple_barrier",
    "build_event_sequences",
    "extract_event_context",
]


def build_causal_features(candles: pd.DataFrame,
                          passthrough_cols=(),
                          atr_period: int = 14,
                          volume_windows=(20, 50),
                          momentum_windows=(3, 10),
                          kinematics_span: int = 5) -> pd.DataFrame:
    """Validated candles -> causal feature frame (one row per candle)."""
    df = validate_candles(candles)
    return build_market_features(
        df,
        passthrough_cols=passthrough_cols,
        atr_period=atr_period,
        volume_windows=volume_windows,
        momentum_windows=momentum_windows,
        kinematics_span=kinematics_span,
    )


def _event_cost_r(event, entry_price, risk, default_cost_bps):
    """Round-trip cost expressed in risk units."""
    cost_bps = event.get("total_cost_bps")
    if cost_bps is None or (isinstance(cost_bps, float) and np.isnan(cost_bps)):
        cost_bps = default_cost_bps
    cost_bps = float(cost_bps)
    if cost_bps <= 0 or risk <= 0:
        return 0.0
    return (cost_bps / 1e4) * entry_price / risk


def label_triple_barrier(events: pd.DataFrame,
                         candles: pd.DataFrame,
                         default_cost_bps: float = 0.0) -> pd.DataFrame:
    """Conservative candle-level Triple-Barrier labeling.

    Assumption: event entry occurs at/after its event candle close, so
    evaluation starts on the following candle and fills at that candle's
    open (matching the JS simulator's next-open entry).

    If TP and SL are touched on the same candle, SL is assumed first.
    Gap-throughs fill at the open when it is worse than the barrier.

    This is a fixed-barrier benchmark, not a replacement for the actual
    strategy execution replay (trailing stops etc.). Expired trades keep
    their real close-of-bar outcome.
    """
    candles = validate_candles(candles).reset_index(drop=True)
    events = validate_events(events)

    if not np.isfinite(default_cost_bps) or default_cost_bps < 0:
        raise ValueError("default_cost_bps must be non-negative.")

    n = len(candles)
    o = candles["open"].to_numpy(float)
    h = candles["high"].to_numpy(float)
    lo = candles["low"].to_numpy(float)
    c = candles["close"].to_numpy(float)

    rows = []
    for event in events.to_dict("records"):
        idx = int(event["event_bar_idx"])
        side = int(event["side"])
        tp = float(event["target_price"])
        sl = float(event["stop_price"])
        expiry = int(event["expiry_bars"])

        entry_idx = idx + 1
        rec = {
            "event_id": event["event_id"],
            "event_bar_idx": idx,
            "side": side,
            "tp_price": tp,
            "sl_price": sl,
            "expiry_bars": expiry,
        }

        if entry_idx >= n:
            rec.update(outcome="NO_DATA", y_tp=0,
                       gross_return_r=np.nan, net_return_r=np.nan,
                       mfe_r=np.nan, mae_r=np.nan, holding_bars=0,
                       exit_reason="NO_FOLLOWING_CANDLE",
                       entry_price_actual=np.nan, exit_price=np.nan,
                       label_start_idx=entry_idx, label_end_idx=idx)
            rows.append(rec)
            continue

        entry = float(o[entry_idx])
        if entry <= 0:
            rec.update(outcome="NO_DATA", y_tp=0,
                       gross_return_r=np.nan, net_return_r=np.nan,
                       mfe_r=np.nan, mae_r=np.nan, holding_bars=0,
                       exit_reason="INVALID_ENTRY", entry_price_actual=entry,
                       exit_price=np.nan,
                       label_start_idx=entry_idx, label_end_idx=idx)
            rows.append(rec)
            continue

        risk = abs(entry - sl)
        if risk <= 0:
            # Degenerate barrier: fall back to event-referenced risk.
            risk = abs(float(event["entry_price"]) - sl)
        risk = max(risk, 1e-12)

        last_idx = min(entry_idx + expiry - 1, n - 1)
        outcome = "EXPIRED"
        exit_idx = last_idx
        exit_price = float(c[last_idx])
        hit = None

        for j in range(entry_idx, last_idx + 1):
            if side == 1:
                sl_hit = lo[j] <= sl
                tp_hit = h[j] >= tp
            else:
                sl_hit = h[j] >= sl
                tp_hit = lo[j] <= tp

            # Same-candle ambiguity resolves conservatively: SL first.
            if sl_hit:
                outcome, exit_idx, hit = "SL_FIRST", j, "SL"
                # Gap-through fills at the open when worse than the stop.
                exit_price = min(float(o[j]), sl) if side == 1 \
                    else max(float(o[j]), sl)
                break
            if tp_hit:
                outcome, exit_idx, hit = "TP_FIRST", j, "TP"
                # Limit fills at target or better on a gap-through.
                exit_price = max(float(o[j]), tp) if side == 1 \
                    else min(float(o[j]), tp)
                break

        # Excursion over the actual holding window, in risk units.
        fav_vals, adv_vals = [], []
        for j in range(entry_idx, exit_idx + 1):
            if side == 1:
                fav_vals.append(h[j] - entry)
                adv_vals.append(entry - lo[j])
            else:
                fav_vals.append(entry - lo[j])
                adv_vals.append(h[j] - entry)
        mfe_r = max(fav_vals) / risk if fav_vals else 0.0
        mae_r = max(adv_vals) / risk if adv_vals else 0.0

        direction = side
        gross_r = (exit_price - entry) * direction / risk
        cost_r = _event_cost_r(event, entry, risk, default_cost_bps)
        net_r = gross_r - cost_r

        rec.update(
            outcome=outcome,
            y_tp=1 if outcome == "TP_FIRST" else 0,
            gross_return_r=gross_r,
            net_return_r=net_r,
            mfe_r=mfe_r,
            mae_r=mae_r,
            holding_bars=exit_idx - entry_idx + 1,
            exit_reason=hit or ("EXPIRY" if outcome == "EXPIRED" else None),
            entry_price_actual=entry,
            exit_price=exit_price,
            label_start_idx=entry_idx,
            label_end_idx=exit_idx,
        )
        rows.append(rec)

    labels = pd.DataFrame(rows)
    labels["feature_version"] = FEATURE_VERSION
    return labels


def extract_event_context(events: pd.DataFrame) -> pd.DataFrame:
    """Flatten candidate-specific dictionaries into a numeric context frame.

    Collects numeric leaf values from regime_probabilities, structure,
    smc, strategy_diagnostics and top-level numeric fields. Column names
    are dot-paths (e.g. ``strategy_diagnostics.v4Score``). The schema is
    the sorted union across events — exporters must keep it stable.
    """
    rows = []
    for event in events.to_dict("records"):
        flat = {}

        def walk(prefix, value):
            if isinstance(value, dict):
                for k, v in value.items():
                    walk(f"{prefix}.{k}" if prefix else str(k), v)
            elif isinstance(value, (int, float, np.integer, np.floating)) \
                    and not isinstance(value, bool):
                flat[prefix] = float(value)

        for key in ("regime_probabilities", "structure", "smc",
                    "strategy_diagnostics"):
            walk(key, event.get(key) or {})
        for key in ("confidence", "v4Score", "total_cost_bps"):
            if key in event and event[key] is not None:
                try:
                    flat[key] = float(event[key])
                except (TypeError, ValueError):
                    pass
        rows.append(flat)

    ctx = pd.DataFrame(rows)
    # Deterministic column order; missing leaves become NaN.
    return ctx.reindex(sorted(ctx.columns), axis=1)


def build_event_sequences(feature_df: pd.DataFrame,
                          events: pd.DataFrame,
                          labels: pd.DataFrame = None,
                          lookback: int = 64,
                          include_context: bool = True):
    """Build per-event sequences of causal features ending at event_bar_idx.

    Returns dict with:
      X            (n_events, lookback, n_features) float32, NaN-padded
                   on the left when history is short
      feature_names, ctx (n_events, n_ctx) or None, ctx_names
      event_ids, event_bar_idx, strategy_id, side, plus label columns
      (y_tp, net_return_r, outcome, label_end_idx, ...) when labels given
    """
    feature_df = feature_df.reset_index(drop=True)
    events = validate_events(events).reset_index(drop=True)
    feat_cols = feature_columns(feature_df)
    values = feature_df[feat_cols].to_numpy(dtype=np.float32)

    n_events = len(events)
    X = np.full((n_events, lookback, len(feat_cols)), np.nan,
                dtype=np.float32)

    keep = []
    for i, ev in enumerate(events.itertuples(index=False)):
        end = int(ev.event_bar_idx)
        start = end - lookback + 1
        if start < 0:
            continue  # insufficient causal history
        seg = values[start:end + 1]
        if seg.shape[0] < lookback:
            pad = np.full((lookback - seg.shape[0], seg.shape[1]), np.nan,
                          dtype=np.float32)
            seg = np.vstack([pad, seg])
        X[len(keep)] = seg
        keep.append(i)

    if not keep:
        raise ValueError("No events have enough causal history for lookback")

    ev_kept = events.iloc[keep].reset_index(drop=True)
    X = X[:len(keep)]

    out = {
        "X": X,
        "feature_names": feat_cols,
        "event_ids": ev_kept["event_id"].to_numpy(),
        "event_bar_idx": ev_kept["event_bar_idx"].to_numpy(np.int64),
        "strategy_id": ev_kept["strategy_id"].astype(str).to_numpy(),
        "side": ev_kept["side"].to_numpy(np.int64),
        "symbol": ev_kept["symbol"].astype(str).to_numpy(),
        "timeframe": ev_kept["timeframe"].astype(str).to_numpy(),
    }

    if include_context:
        ctx = extract_event_context(ev_kept)
        out["ctx"] = ctx.to_numpy(dtype=np.float32)
        out["ctx_names"] = list(ctx.columns)

    if labels is not None:
        lab = labels.set_index("event_id")
        label_df = lab.reindex(ev_kept["event_id"].to_numpy())
        label_cols = [c for c in lab.columns]
        label_df = label_df.reset_index(drop=True)
        for col in label_cols:
            key = col if col.startswith("label_") else f"label_{col}"
            out[key] = label_df[col].to_numpy()

    return out
