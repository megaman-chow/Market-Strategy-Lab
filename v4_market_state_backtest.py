"""V4 Track B V2 — out-of-sample backtest of market-state strategies.

Strategies (all causal, execute next-bar open):
  A. HMM-regime: long when confirmed state in BULL set (states whose
     train-period mean fwd-24h return > 0); flat otherwise.
  B. RSI baseline: long when RSI14 < 35, flat when RSI14 > 65.
  C. Vol-breakout: long when vol24/vol72 > 1.5 and mom6 > 0.
  D. Buy & hold.

Costs: FEE per side + SLIP per side, applied on position changes.
Test period only (last 30% of valid bars). Model was fit on train.
"""
import json
import numpy as np
import pandas as pd

import v4_market_state as ms

FEE = 0.0005      # per side
SLIP = 0.0002     # per side
HOLD_BARS = 24    # regime drift horizon used to label states
CONFIRM = 3       # bars a new state must persist to confirm


def max_drawdown(eq):
    peak = np.maximum.accumulate(eq)
    return float((eq / peak - 1).min())


def metrics(returns, positions, prices, times=None):
    """returns: per-bar strategy log returns (already net).
    positions: position held during each bar."""
    r = np.asarray(returns)
    eq = np.exp(np.cumsum(r))
    n = len(r)
    if n < 2:
        return {}
    mu = r.mean()
    sd = r.std()
    sharpe = float(mu / sd * np.sqrt(8760)) if sd > 0 else 0.0
    neg = r[r < 0]
    sortino = float(mu / neg.std() * np.sqrt(8760)) \
        if len(neg) and neg.std() > 0 else 0.0
    # trade stats from position changes
    pos = np.asarray(positions)
    changes = np.where(np.diff(pos) != 0)[0]
    turnover = float(np.abs(np.diff(pos)).sum())
    exposure = float((pos != 0).mean())
    return {
        "net_return": float(eq[-1] - 1),
        "sharpe": sharpe, "sortino": sortino,
        "max_drawdown": max_drawdown(eq),
        "n_trades": int(len(changes)),
        "exposure": exposure,
        "turnover": turnover,
        "mean_bar_ret": float(mu),
    }


def run_strategy(pos, close, open_, fee=FEE, slip=SLIP):
    """pos[t] = target position decided at close of bar t-1,
    executed at open of bar t. Returns per-bar net log returns."""
    n = len(close)
    strat_ret = np.zeros(n)
    cur = 0.0
    cost_paid = 0.0
    for t in range(1, n):
        tgt = pos[t - 1]
        if tgt != cur:
            # pay cost on notional traded
            cost_paid += abs(tgt - cur) * (fee + slip)
            cur = tgt
        # position cur held over bar t: ret = log(close/open)-ish
        # use close-to-close for simplicity but account cost once
        bar_ret = np.log(close[t] / close[t - 1])
        strat_ret[t] = cur * bar_ret
    # subtract cumulative cost at each change point approximately:
    # simpler: subtract total cost evenly? No — track per-bar:
    # recompute properly below
    return strat_ret, cost_paid


def run_strategy2(pos, close, fee=FEE, slip=SLIP):
    """Cleaner: position decided at t-1 close, earns close[t-1]->
    close[t] return while held; cost charged on the change bar."""
    n = len(close)
    r = np.zeros(n)
    cur = 0.0
    for t in range(1, n):
        tgt = pos[t - 1]
        if tgt != cur:
            r[t] -= abs(tgt - cur) * (fee + slip)
            cur = tgt
        r[t] += cur * np.log(close[t] / close[t - 1])
    return r


def confirmed_states(states, m):
    """Return confirmed-state series: a new state counts only after
    m consecutive bars in it. First m-1 bars of each run keep prior
    confirmed state."""
    n = len(states)
    conf = np.empty(n, dtype=int)
    conf[0] = states[0]
    run_len = 1
    for t in range(1, n):
        if states[t] == states[t - 1]:
            run_len += 1
        else:
            run_len = 1
        # tentative: if current run length >= m, confirm states[t]
        # else keep last confirmed
        if run_len >= m:
            conf[t] = states[t]
        else:
            conf[t] = conf[t - 1]
    return conf


def main():
    npz = np.load("v4_market_state_hmm.npz", allow_pickle=True)
    states = npz["states"]
    filt = npz["filt"]
    valid_idx = npz["valid_idx"]

    rows = ms.fetch_klines(interval="1h", months=18)
    df, F, feat_cols, valid = ms.build_features(rows)
    close = df["close"].to_numpy(float)
    # feature columns for RSI etc are inside F; recompute names
    # RSI is feat 'rsi'; mom6, volratio too
    fi = {c: i for i, c in enumerate(feat_cols)}
    rsi = F[:, fi["rsi"]]
    volratio = F[:, fi["volratio"]]
    mom6 = F[:, fi["mom6"]]

    n = len(valid_idx)
    ntr = int(n * 0.7)
    te_valid_pos = np.arange(ntr, n)          # positions in valid array
    te_abs = valid_idx[te_valid_pos]          # absolute bar indices

    # --- label states by train drift ---
    # fwd-24h log return on TRAIN for each state
    tr_pos = np.arange(0, ntr)
    tr_abs = valid_idx[tr_pos]
    state_ret = {}
    for k in range(states.max() + 1):
        m = states[tr_pos] == k
        rets = []
        for p in tr_abs[m]:
            if p + HOLD_BARS < len(close):
                rets.append(np.log(close[p + HOLD_BARS]
                                   / close[p]))
        state_ret[k] = float(np.mean(rets)) if rets else 0.0
    bull_states = {k for k, v in state_ret.items() if v > 0}
    print("state train fwd24 means:",
          {k: round(v, 5) for k, v in state_ret.items()})
    print("bull states:", bull_states)

    # --- build position series on test bars ---
    # work in absolute bar index space
    T = len(close)
    pos_hmm = np.zeros(T)
    pos_rsi = np.zeros(T)
    pos_vol = np.zeros(T)
    pos_bh = np.ones(T)

    # confirmed HMM states over all valid bars
    st_conf = confirmed_states(states, CONFIRM)
    # map: for each valid position, confirmed state
    # position at absolute bar t uses state at latest valid bar <= t
    # build arrays indexed by absolute bar
    st_at_bar = np.full(T, -1)
    st_at_bar[valid_idx] = st_conf
    # forward-fill
    last = -1
    for t in range(T):
        if st_at_bar[t] >= 0:
            last = st_at_bar[t]
        else:
            st_at_bar[t] = last

    hmm_state_series = st_at_bar
    # hmm position: long if confirmed state in bull set
    for t in range(1, T):
        s = hmm_state_series[t - 1]
        pos_hmm[t] = 1.0 if s in bull_states else 0.0
    # baselines computed on full close series
    lc = np.log(close)
    lr = np.diff(lc, prepend=lc[0])
    # RSI14
    d = np.diff(close, prepend=close[0])
    up = pd.Series(np.maximum(d, 0)).rolling(14).mean().to_numpy()
    dn = pd.Series(np.maximum(-d, 0)).rolling(14).mean().to_numpy()
    rsi_full = 100 - 100 / (1 + up / np.where(dn == 0, np.nan, dn))
    rsi_full = np.nan_to_num(rsi_full, nan=50)
    # vol24/vol72 of lr
    s = pd.Series(lr)
    v24 = s.rolling(24).std().to_numpy()
    v72 = s.rolling(72).std().to_numpy()
    vr = np.nan_to_num(v24 / np.where(v72 == 0, np.nan, v72),
                       nan=1.0)
    # mom6
    m6 = np.zeros(T)
    m6[6:] = lc[6:] - lc[:-6]

    for t in range(1, T):
        pos_rsi[t] = 1.0 if rsi_full[t - 1] < 35 else \
            (0.0 if rsi_full[t - 1] > 65 else pos_rsi[t - 1])
        pos_vol[t] = 1.0 if (vr[t - 1] > 1.5 and m6[t - 1] > 0) \
            else 0.0

    # restrict evaluation to test absolute range
    t0, t1 = te_abs[0], te_abs[-1]
    sl = slice(t0, t1 + 1)

    results = {}
    for name, pos in [("hmm_regime", pos_hmm),
                      ("rsi_baseline", pos_rsi),
                      ("vol_breakout", pos_vol),
                      ("buy_hold", pos_bh)]:
        r = run_strategy2(pos[sl], close[sl])
        # positions for metrics aligned to slice
        results[name] = metrics(r, pos[sl], close[sl])
        results[name]["positions_series"] = None

    # also always-long vs always-flat reference on test
    flat = np.zeros(t1 - t0 + 1)
    results["flat"] = metrics(
        run_strategy2(flat, close[t0:t1 + 1]), flat,
        close[t0:t1 + 1])

    out = {
        "test_period": {"start_bar": int(t0), "end_bar": int(t1),
                        "n_bars": int(t1 - t0 + 1),
                        "start_time": int(df["ot"].iloc[t0]),
                        "end_time": int(df["ot"].iloc[t1])},
        "params": {"fee_per_side": FEE, "slip_per_side": SLIP,
                   "confirm_bars": CONFIRM,
                   "bull_states": sorted(bull_states),
                   "state_train_fwd24": state_ret},
        "results": results,
        "disclaimer": ("OOS test period only; model fit on train. "
                       "No live execution. Statistical experiment."),
    }
    with open("v4_market_state_backtest_report.json", "w") as f:
        json.dump(out, f, indent=2, default=float)

    print("\n=== OOS backtest (test period) ===")
    for name, m in results.items():
        print(f"{name:14s} net={m['net_return']:+.3f} "
              f"sharpe={m['sharpe']:+.2f} sortino={m['sortino']:+.2f} "
              f"maxDD={m['max_drawdown']:+.3f} trades={m['n_trades']} "
              f"expo={m['exposure']:.2f} tover={m['turnover']:.1f}")
    print("\nwrote v4_market_state_backtest_report.json")


if __name__ == "__main__":
    main()
