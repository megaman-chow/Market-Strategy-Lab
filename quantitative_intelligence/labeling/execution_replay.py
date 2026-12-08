"""Execution replay: port of the JS StrategyLabModel exit mechanics.

Mirrors processCandle() in strategy_lab_manager.js so historical labels
can be checked for parity against the real simulator:

  - entry at next candle open after the signal bar
  - initial SL from the signal; once price moves 1R in favor the stop
    ratchets to breakeven
  - once price moves 2R in favor, a chandelier trail
    (close -/+ 1.4 * atr) replaces the stop
  - TP is a fixed limit; same-candle TP+SL resolves SL-first
  - no expiry: positions run until TP or (trailed) SL

This module is for parity auditing and outcome reconstruction — it does
not place orders.
"""

import numpy as np
import pandas as pd


def replay_strategy_exit(candles: pd.DataFrame, event: dict,
                         atr_col: str = "atr",
                         default_atr: float = 50.0) -> dict:
    """Replay the JS trailing-exit rules for one candidate event.

    candles must be the validated candle frame INCLUDING any indicator
    columns the simulator used (atr). event needs event_bar_idx, side
    (+1 long / -1 short), target_price (tp) and the INITIAL stop_price.
    Returns a dict compatible with outcomes.parquet rows.
    """
    df = candles.reset_index(drop=True)
    idx = int(event["event_bar_idx"])
    side = int(event["side"])
    tp = float(event["target_price"])
    entry_idx = idx + 1

    rec = {
        "event_id": event.get("event_id"),
        "entry_idx": entry_idx,
        "status": "UNFILLED",
    }
    if entry_idx >= len(df):
        return rec

    entry = float(df["open"].iloc[entry_idx])
    if not np.isfinite(entry) or entry <= 0:
        return rec

    sl = float(event["stop_price"])
    initial_sl = sl
    risk = max(abs(entry - initial_sl), 1e-9)

    atr = df[atr_col].iloc[entry_idx] if atr_col in df.columns else np.nan
    if not np.isfinite(atr) or atr <= 0:
        atr = default_atr

    mfe = 0.0   # max favorable excursion, price units
    mae = 0.0   # max adverse excursion, price units
    exit_idx = None
    exit_price = None
    hit = None

    for j in range(entry_idx, len(df)):
        c = df.iloc[j]
        o, h, l, cl = (float(c["open"]), float(c["high"]),
                       float(c["low"]), float(c["close"]))
        a = float(c[atr_col]) if atr_col in df.columns else np.nan
        if not np.isfinite(a) or a <= 0:
            a = atr

        if side == 1:
            # 1R profit -> breakeven stop
            if h >= entry + risk:
                sl = max(sl, entry)
            # 2R profit -> chandelier trail
            if h >= entry + 2 * risk:
                trail = cl - a * 1.4
                if trail > sl:
                    sl = trail
            hit_tp = h >= tp
            hit_sl = l <= sl
            fav = h - entry
            adv = entry - l
        else:
            if l <= entry - risk:
                sl = min(sl, entry)
            if l <= entry - 2 * risk:
                trail = cl + a * 1.4
                if trail < sl:
                    sl = trail
            hit_tp = l <= tp
            hit_sl = h >= sl
            fav = entry - l
            adv = h - entry

        mfe = max(mfe, fav)
        mae = max(mae, adv)

        # Same-candle TP+SL -> SL first (matches JS).
        if hit_tp and hit_sl:
            hit_tp = False
        if hit_tp:
            exit_idx, exit_price, hit = j, tp, "TP"
            break
        if hit_sl:
            exit_idx, exit_price, hit = j, sl, "SL"
            break

    rec.update(
        entry_price=entry,
        initial_sl=initial_sl,
        risk=risk,
        mfe_price=mfe,
        mae_price=mae,
        holding_bars=(exit_idx - entry_idx + 1) if exit_idx is not None else None,
    )
    if exit_idx is not None:
        gross_r = (exit_price - entry) * side / risk
        rec.update(
            status="CLOSED",
            exit_idx=exit_idx,
            exit_price=exit_price,
            exit_reason=hit,
            gross_return_r=gross_r,
            outcome="TP_FIRST" if hit == "TP" else "SL_FIRST",
        )
    else:
        last = df.iloc[-1]
        mark = float(last["close"])
        rec.update(
            status="OPEN",
            exit_idx=len(df) - 1,
            exit_price=mark,
            exit_reason="MARK_TO_MARKET",
            gross_return_r=(mark - entry) * side / risk,
            outcome="OPEN",
        )
    return rec
