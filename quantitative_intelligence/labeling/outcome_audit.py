"""Outcome audit: compare fixed-barrier labels against actual outcomes.

The Triple-Barrier labeler is a benchmark. This module quantifies where
it diverges from the strategy's real execution (trailing stops, next-open
fills, no expiry) so we never silently substitute benchmark labels for
authoritative ones.
"""

import numpy as np
import pandas as pd


def audit_label_parity(labels: pd.DataFrame,
                       outcomes: pd.DataFrame,
                       r_tolerance: float = 0.25) -> dict:
    """Compare label_triple_barrier output with actual JS outcomes.

    labels: output of label_triple_barrier (has event_id, net_return_r,
            outcome, holding_bars).
    outcomes: actual execution outcomes (event_id, result/pnl fields,
            hit/exit_reason). Accepts either R-unit returns
            (gross_return_r/net_return_r) or raw pnl/result.

    Returns agreement statistics; high divergence means the benchmark
    labels must not be used as authoritative training targets for that
    strategy.
    """
    lab = labels.set_index("event_id")
    out = outcomes.set_index("event_id")
    common = lab.index.intersection(out.index)
    if len(common) == 0:
        return {"n_compared": 0, "note": "no overlapping event_ids"}

    l = lab.loc[common]
    o = out.loc[common]

    # Normalize outcome side to TP/SL/other.
    def norm_hit(series):
        s = series.astype(str).str.upper()
        return s.map(lambda v: "TP" if "TP" in v else
                     ("SL" if "SL" in v or "STOP" in v else "OTHER"))

    lab_hit = l["outcome"].map(
        {"TP_FIRST": "TP", "SL_FIRST": "SL", "EXPIRED": "OTHER"}).fillna("OTHER")
    out_hit = norm_hit(o.get("hit", o.get("exit_reason", pd.Series(index=common))))

    hit_agreement = float((lab_hit.to_numpy() == out_hit.to_numpy()).mean())

    # Return comparison in R when both sides provide it.
    ret_l = pd.to_numeric(l.get("net_return_r"), errors="coerce")
    ret_o = None
    for cand in ("net_return_r", "gross_return_r", "result", "return_r"):
        if cand in o.columns:
            ret_o = pd.to_numeric(o[cand], errors="coerce")
            break
    ret_corr = np.nan
    mae_r = np.nan
    if ret_o is not None:
        pair = pd.concat([ret_l, ret_o], axis=1).dropna()
        if len(pair) > 2:
            ret_corr = float(pair.iloc[:, 0].corr(pair.iloc[:, 1]))
            mae_r = float((pair.iloc[:, 0] - pair.iloc[:, 1]).abs().mean())

    return {
        "n_compared": int(len(common)),
        "hit_agreement": hit_agreement,
        "return_correlation": ret_corr,
        "mean_abs_return_diff_r": mae_r,
        "parity_ok": bool(hit_agreement >= 0.9
                          and (np.isnan(ret_corr) or ret_corr >= 0.8)),
        "note": ("Benchmark labels diverge from actual execution; "
                 "do not use as authoritative targets until parity "
                 "improves." if not (hit_agreement >= 0.9) else
                 "Benchmark labels track actual exits within tolerance."),
    }
