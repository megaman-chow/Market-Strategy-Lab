"""Breakout forensics: explain captured and missed opportunities.

Given events, labels and model probabilities/threshold, this produces a
report separating:
  - captured winners  (accepted & TP-first)
  - missed winners    (rejected but TP-first / high realized return)
  - captured losers   (accepted & SL-first)
  - correct rejects   (rejected & SL-first / negative return)

Plus per-strategy breakdowns and the top missed opportunities for
feature-attribution follow-up.
"""

import numpy as np
import pandas as pd


def breakout_forensics(events: pd.DataFrame,
                       labels: pd.DataFrame,
                       probabilities: np.ndarray,
                       threshold: float = 0.60,
                       top_missed: int = 20) -> dict:
    """events/labels aligned by event_id; probabilities per event."""
    ev = events.copy()
    lab = labels.set_index("event_id")
    ev["_label"] = ev["event_id"].map(lab.index)
    joined = ev.join(lab, on="_label", rsuffix="_lab")

    p = np.asarray(probabilities, dtype=float)
    if len(p) != len(joined):
        raise ValueError("probabilities length must match events")
    joined["prob"] = p
    joined["accepted"] = joined["prob"] >= threshold

    ret = pd.to_numeric(joined.get("net_return_r"), errors="coerce")
    joined["ret"] = ret

    is_tp = joined["outcome"] == "TP_FIRST"

    captured_winners = joined[joined["accepted"] & is_tp]
    missed_winners = joined[~joined["accepted"] & is_tp]
    captured_losers = joined[joined["accepted"] & ~is_tp]
    correct_rejects = joined[~joined["accepted"] & ~is_tp]

    def block(df):
        return {
            "n": int(len(df)),
            "mean_ret_r": float(df["ret"].mean()) if len(df) else 0.0,
            "total_ret_r": float(df["ret"].sum()) if len(df) else 0.0,
        }

    missed_sorted = missed_winners.sort_values(
        "ret", ascending=False).head(top_missed)
    missed_records = []
    for _, row in missed_sorted.iterrows():
        missed_records.append({
            "event_id": row["event_id"],
            "strategy_id": row.get("strategy_id"),
            "side": int(row.get("side", 0)),
            "prob": float(row["prob"]),
            "ret_r": float(row["ret"]) if np.isfinite(row["ret"]) else None,
            "outcome": row.get("outcome"),
            "event_bar_idx": int(row.get("event_bar_idx", -1)),
        })

    by_strategy = {}
    for sid, grp in joined.groupby("strategy_id"):
        by_strategy[str(sid)] = {
            "n": int(len(grp)),
            "accepted": int(grp["accepted"].sum()),
            "tp_first": int((grp["outcome"] == "TP_FIRST").sum()),
            "mean_ret_r": float(grp["ret"].mean())
            if grp["ret"].notna().any() else None,
        }

    return {
        "threshold": threshold,
        "captured_winners": block(captured_winners),
        "missed_winners": block(missed_winners),
        "captured_losers": block(captured_losers),
        "correct_rejects": block(correct_rejects),
        "by_strategy": by_strategy,
        "top_missed": missed_records,
    }
