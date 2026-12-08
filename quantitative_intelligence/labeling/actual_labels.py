"""Actual-outcome labels: reconstruct ground truth from the JS engine.

outcomes.jsonl rows are produced by StrategyLabModel.processCandle and
contain the REAL exit mechanics (next-open entry, breakeven ratchet,
chandelier trail, same-candle SL-first). This module converts them into
the same label schema as label_triple_barrier so they can be used as
authoritative training targets.

Events the engine vetoed (busy account, unfilled pending) have no
outcome row — callers decide whether to fall back to benchmark labels.
"""

import numpy as np
import pandas as pd


def labels_from_outcomes(events: pd.DataFrame,
                         outcomes: pd.DataFrame,
                         candles: pd.DataFrame,
                         cost_bps: float = 0.0) -> pd.DataFrame:
    """Build a labels frame aligned to `events` from actual outcomes.

    Returns one row per event that has a CLOSED outcome; OPEN/UNFILLED
    outcomes are marked with outcome='OPEN'/'UNFILLED' and NaN returns
    so downstream filtering can exclude them.
    """
    ev = events.copy()
    out = outcomes.copy()
    candles = candles.reset_index(drop=True)

    # Map exit timestamps to candle indices for label_end_idx (purging).
    ts = pd.to_datetime(candles["timestamp"]).astype("int64").to_numpy()

    def exit_idx(exit_time):
        if exit_time is None or (isinstance(exit_time, float)
                                 and np.isnan(exit_time)):
            return np.nan
        try:
            t = pd.Timestamp(exit_time).value
        except (TypeError, ValueError):
            try:
                t = int(exit_time) * 1_000_000  # assume ms epoch
            except (TypeError, ValueError):
                return np.nan
        pos = int(np.searchsorted(ts, t))
        return float(min(pos, len(ts) - 1))

    out["_exit_idx"] = out["exit_time"].map(exit_idx) \
        if "exit_time" in out.columns else np.nan

    rows = []
    ev_by_id = ev.set_index("event_id")
    for _, o in out.iterrows():
        eid = o.get("event_id")
        if eid not in ev_by_id.index:
            continue
        e = ev_by_id.loc[eid]
        if isinstance(e, pd.DataFrame):  # duplicate event_id guard
            e = e.iloc[0]

        reason = str(o.get("exit_reason") or "").upper()
        status = str(o.get("status") or "").upper()
        is_closed = reason in ("TP_FIRST", "SL_FIRST") or \
            o.get("hit") in ("TP", "SL")

        entry = pd.to_numeric(o.get("entry_price"), errors="coerce")
        exit_price = pd.to_numeric(o.get("exit_price"), errors="coerce")
        gross_r = pd.to_numeric(o.get("gross_return_r"), errors="coerce")
        bar_idx = int(e["event_bar_idx"])

        # Approximate risk for cost conversion: |actual entry - signal SL|.
        sl = float(e["stop_price"])
        risk = abs(float(entry) - sl) if np.isfinite(entry) else np.nan
        cost_r = 0.0
        if np.isfinite(risk) and risk > 0 and cost_bps > 0 \
                and np.isfinite(entry):
            cost_r = (cost_bps / 1e4) * float(entry) / risk

        if is_closed:
            outcome = "TP_FIRST" if (reason == "TP_FIRST" or
                                     o.get("hit") == "TP") else "SL_FIRST"
            y_tp = 1 if outcome == "TP_FIRST" else 0
            net_r = gross_r - cost_r if np.isfinite(gross_r) else np.nan
        elif status == "OPEN" or reason == "OPEN":
            outcome, y_tp, net_r = "OPEN", np.nan, np.nan
        else:
            outcome, y_tp, net_r = "UNFILLED", np.nan, np.nan

        rows.append({
            "event_id": eid,
            "event_bar_idx": bar_idx,
            "side": int(e["side"]),
            "outcome": outcome,
            "y_tp": y_tp,
            "gross_return_r": gross_r if np.isfinite(gross_r) else np.nan,
            "net_return_r": net_r,
            "mfe_r": pd.to_numeric(o.get("mfe_r"), errors="coerce"),
            "mae_r": pd.to_numeric(o.get("mae_r"), errors="coerce"),
            "holding_bars": pd.to_numeric(o.get("holding_bars"),
                                          errors="coerce"),
            "exit_reason": reason or None,
            "entry_price_actual": entry if np.isfinite(entry) else np.nan,
            "exit_price": exit_price if np.isfinite(exit_price) else np.nan,
            "label_start_idx": bar_idx + 1,
            "label_end_idx": o.get("_exit_idx", np.nan),
            "label_source": "actual",
        })

    labels = pd.DataFrame(rows)
    return labels


def merge_label_sources(actual_labels: pd.DataFrame,
                        benchmark_labels: pd.DataFrame,
                        mode: str = "hybrid") -> pd.DataFrame:
    """Combine actual and benchmark labels.

    mode='actual':  keep only rows labeled 'actual' with finite y_tp
    mode='hybrid':  actual where available & closed, benchmark otherwise
    mode='benchmark': benchmark only (handled by caller; returns benchmark)
    """
    if mode == "benchmark":
        return benchmark_labels.copy()

    act = actual_labels.copy()
    bench = benchmark_labels.copy()

    if mode == "actual":
        act = act[pd.to_numeric(act["y_tp"], errors="coerce").notna()]
        return act.reset_index(drop=True)

    if mode != "hybrid":
        raise ValueError(f"unknown label mode: {mode}")

    bench = bench.set_index("event_id")
    act_idx = act.set_index("event_id")
    event_ids = bench.index.union(act_idx.index)

    merged = bench.reindex(event_ids).reset_index()
    # Overlay actual labels where they carry a closed outcome.
    act_closed = act[pd.to_numeric(act["y_tp"], errors="coerce").notna()]
    act_map = act_closed.set_index("event_id")
    for col in act_map.columns:
        if col == "event_id":
            continue
        merged[col] = merged["event_id"].map(act_map[col]) \
            .fillna(merged[col] if col in merged else np.nan)
    merged["label_source"] = np.where(
        merged["event_id"].isin(act_map.index), "actual", "benchmark")
    return merged
