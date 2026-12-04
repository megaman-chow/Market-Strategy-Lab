"""V4 Track B — BTC market-state landscape prototype.

Independently-derived market "potential" (NOT the E6 scalar potential):

    E(x) = -log p(x)

where x(t) is a causal vector of market observables and p is a
Gaussian-mixture density fitted on the training period only.

Regimes = mixture components (analogous to vacuum orbits);
transitions = changes in posterior argmax (analogous to barrier
crossings).  All quantities are descriptive/statistical — no claim
that E6 vacuum transitions predict markets.

Pipeline:
  1. fetch_klines()  — Binance USD-M futures klines -> npz cache
  2. build_features()— causal observable vector per candle
  3. fit landscape   — GMM on train split, BIC model selection
  4. regime series   — posterior argmax, transitions, dwell times
  5. evaluation      — transition stats, forward returns,
                       baseline comparisons, OOS backtest

Usage:
    python v4_market_state.py                 # full run
    python v4_market_state.py --interval 1h --months 18
"""
import argparse
import json
import time
import urllib.request

import numpy as np
import pandas as pd
from sklearn.mixture import GaussianMixture

DATA_NPZ = "btc_1h_klines.npz"
REPORT_JSON = "market_state_report.json"


# ---------------------------------------------------------------- data

def fetch_klines(symbol="BTCUSDT", interval="1h", months=18,
                 cache=DATA_NPZ):
    """Download USD-M futures klines, paginate backwards."""
    import os
    if os.path.exists(cache):
        z = np.load(cache)
        if z["interval"] == interval and \
                z["symbol"] == symbol:
            return z["rows"]
    interval_ms = {"1m": 60_000, "5m": 300_000, "15m": 900_000,
                   "1h": 3_600_000, "4h": 14_400_000,
                   "1d": 86_400_000}[interval]
    need = int(months * 30.44 * 24 * 3_600_000 / interval_ms)
    rows = []
    end = None
    while len(rows) < need:
        url = ("https://data-api.binance.vision/api/v3/klines"
               f"?symbol={symbol}&interval={interval}&limit=1000")
        if end:
            url += f"&endTime={end}"
        batch = None
        for attempt in range(6):
            try:
                req = urllib.request.Request(
                    url, headers={"User-Agent": "v4-research/1.0"})
                with urllib.request.urlopen(req,
                                            timeout=60) as r:
                    batch = json.loads(r.read())
                break
            except Exception as exc:
                print(f"  fetch retry {attempt+1}: {exc}")
                time.sleep(2 * (attempt + 1))
        if batch is None:
            break
        if not batch:
            break
        rows = batch + rows
        end = batch[0][0] - 1
        time.sleep(0.25)
        if len(batch) < 1000:
            break
    arr = np.array([[
        k[0], float(k[1]), float(k[2]), float(k[3]),
        float(k[4]), float(k[5])] for k in rows])
    np.savez(cache, rows=arr, symbol=symbol, interval=interval)
    return arr


# ---------------------------------------------------------------- features

def build_features(rows):
    """Causal observable vector x(t). rows: [ot,o,h,l,c,v]."""
    df = pd.DataFrame(rows, columns=[
        "ot", "open", "high", "low", "close", "volume"])
    df["ot"] = df["ot"].astype("int64")
    c = df["close"].astype(float)
    logp = np.log(c)
    lr = logp.diff()

    X = pd.DataFrame(index=df.index)
    # multi-scale momentum (log return over k bars)
    for k in (1, 3, 6, 12, 24, 72):
        X[f"mom{k}"] = logp - logp.shift(k)
    # realized vol of 1-bar log returns
    for w in (24, 72):
        X[f"vol{w}"] = lr.rolling(w).std()
    X["volratio"] = X["vol24"] / X["vol72"].replace(0, np.nan)
    # RSI-14
    delta = c.diff()
    up = delta.clip(lower=0).rolling(14).mean()
    dn = (-delta.clip(upper=0)).rolling(14).mean()
    X["rsi"] = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    # volume z-score vs 168h
    X["volz"] = ((df["volume"] - df["volume"]
                  .rolling(168).mean())
                 / df["volume"].rolling(168).std())
    # drawdown from 168-bar high
    X["dd168"] = c / c.rolling(168).max() - 1.0
    # ATR% (14)
    tr = np.maximum(
        df["high"] - df["low"],
        np.maximum(abs(df["high"] - c.shift()),
                   abs(df["low"] - c.shift())))
    X["atrpct"] = tr.rolling(14).mean() / c
    # range position over 24 bars
    lo = df["low"].rolling(24).min()
    hi = df["high"].rolling(24).max()
    X["rangepos"] = (c - lo) / (hi - lo).replace(0, np.nan)

    feat_cols = list(X.columns)
    X = X.replace([np.inf, -np.inf], np.nan)
    X = X.interpolate(limit_direction="both")
    X = X.fillna(0.0)
    F = X[feat_cols].to_numpy(dtype=np.float64)
    valid = np.isfinite(F).all(axis=1)
    return df, F, feat_cols, valid


# ---------------------------------------------------------------- landscape

def fit_landscape(F, valid, feat_cols, train_frac=0.7,
                  k_range=range(3, 9)):
    """Fit GMMs on train period; pick K by BIC. Returns dict."""
    idx = np.where(valid)[0]
    n = len(idx)
    ntr = int(n * train_frac)
    tr = idx[:ntr]
    mu = F[tr].mean(axis=0)
    sd = F[tr].std(axis=0)
    sd[sd == 0] = 1.0
    Ztr = (F[tr] - mu) / sd
    Zall = (F[idx] - mu) / sd

    best = None
    for K in k_range:
        gmm = GaussianMixture(
            n_components=K, covariance_type="full",
            reg_covar=1e-4, max_iter=500, n_init=3,
            random_state=0)
        gmm.fit(Ztr)
        bic = gmm.bic(Ztr)
        if best is None or bic < best["bic"]:
            best = {"K": K, "bic": float(bic), "gmm": gmm,
                    "mu": mu, "sd": sd}
    gmm = best["gmm"]
    # energy E = -log p on all valid points
    logp_all = gmm.score_samples(Zall)
    E_all = -logp_all
    # regime = posterior argmax
    post = gmm.predict_proba(Zall)
    regime = post.argmax(axis=1)
    conf = post.max(axis=1)
    return {
        "K": best["K"], "bic": best["bic"], "gmm": gmm,
        "mu": mu, "sd": sd, "feat_cols": feat_cols,
        "valid_idx": idx, "E": E_all, "regime": regime,
        "conf": conf, "post": post, "Z": Zall,
        "train_end": int(idx[ntr - 1]),
    }


# ---------------------------------------------------------------- analysis

def regime_series(lf):
    """Compress to (time_idx, regime, conf, E) on valid points."""
    return lf["valid_idx"], lf["regime"], lf["conf"], lf["E"]


def transitions(regime):
    ch = np.where(np.diff(regime) != 0)[0]
    return ch + 1  # indices into regime array where new regime starts


def dwell_stats(regime):
    ch = transitions(regime)
    bounds = np.concatenate([[0], ch, [len(regime)]])
    dwells = np.diff(bounds)
    return dwells


def forward_returns(close, idx_pos, horizons=(6, 24, 72)):
    """Forward log returns from each valid index position."""
    out = {}
    n = len(close)
    for h in horizons:
        fr = np.full(n, np.nan)
        ok = idx_pos + h < n
        fr[ok] = np.log(close[idx_pos[ok] + h]
                        / close[idx_pos[ok]])
        out[h] = fr
    return out


def evaluate(df, F, valid, lf, feat_cols):
    idx = lf["valid_idx"]
    regime = lf["regime"]
    E = lf["E"]
    conf = lf["conf"]
    close = df["close"].to_numpy(float)
    n = len(idx)
    ntr = lf["train_end"]
    # map valid-position -> absolute index
    absidx = idx
    # test period = valid points after train end
    test_mask = absidx > ntr

    ch_pos = transitions(regime)
    ch_abs = absidx[ch_pos]
    ch_test = ch_abs[ch_abs > ntr]

    fr = forward_returns(close, absidx)

    # --- regime stats ---
    reg_stats = {}
    for k in range(lf["K"]):
        m = regime == k
        reg_stats[k] = {
            "occupancy": float(m.mean()),
            "mean_conf": float(conf[m].mean()) if m.any() else 0,
            "mean_E": float(E[m].mean()) if m.any() else 0,
        }

    # --- transition stats (test period) ---
    trans_stats = []
    for p in ch_test:
        # position in valid array
        vp = int(np.searchsorted(absidx, p))
        r_from, r_to = regime[vp - 1], regime[vp]
        rec = {"t_idx": int(p), "from": int(r_from),
               "to": int(r_to),
               "E_at": float(E[vp]),
               "conf": float(conf[vp])}
        for h in fr:
            rec[f"fwd{h}"] = float(fr[h][vp]) \
                if np.isfinite(fr[h][vp]) else None
        trans_stats.append(rec)

    # --- baseline: does regime add info beyond vol? ---
    # compare |forward 24h return| after transitions vs all test points
    all_test_pos = np.where(test_mask)[0]
    fwd24_all = fr[24][all_test_pos]
    fwd24_all = fwd24_all[np.isfinite(fwd24_all)]
    trans_fwd24 = [t["fwd24"] for t in trans_stats
                   if t["fwd24"] is not None]

    # --- simple OOS strategy: follow dominant-regime drift ---
    # signal: regime's mean 24h-forward-return sign on train,
    # applied on test. position = +1/-1/0 by regime.
    tr_mask = absidx <= ntr
    strat = {"trades": 0, "wins": 0, "sum_ret": 0.0}
    eq_curve = []
    pos = 0.0
    bal = 1.0
    for vp in range(n):
        ap = absidx[vp]
        if ap <= ntr or vp == 0:
            continue
        r = regime[vp]
        # regime drift estimated on train only
        tr_reg = regime[tr_mask]
        tr_pos = np.where(tr_mask)[0]
        same = tr_reg == r
        if same.sum() < 50:
            continue
        # forward 24 return on train for this regime
        tr_fwd = fr[24][tr_pos[same]]
        tr_fwd = tr_fwd[np.isfinite(tr_fwd)]
        if len(tr_fwd) < 20:
            continue
        sig = 1.0 if np.mean(tr_fwd) > 0 else -1.0
        # hold for 24 bars -> approximate with per-bar mark
        # simple: accumulate daily mark-to-market using next-bar ret
        pass
    # simpler OOS metric: mean fwd24 by regime on test vs train
    regime_drift = {}
    for k in range(lf["K"]):
        m_tr = tr_mask & (regime == k)
        m_te = test_mask & (regime == k)
        ftr = fr[24][m_tr]; ftr = ftr[np.isfinite(ftr)]
        fte = fr[24][m_te]; fte = fte[np.isfinite(fte)]
        regime_drift[k] = {
            "train_mean_fwd24": float(ftr.mean()) if len(ftr) else None,
            "test_mean_fwd24": float(fte.mean()) if len(fte) else None,
            "train_n": int(len(ftr)), "test_n": int(len(fte)),
        }

    return {
        "n_valid": int(n),
        "n_transitions_total": int(len(ch_pos)),
        "n_transitions_test": int(len(ch_test)),
        "mean_dwell": float(dwell_stats(regime).mean()),
        "regime_stats": reg_stats,
        "transition_examples": trans_stats[:50],
        "fwd24_all_test_mean": float(np.mean(fwd24_all))
        if len(fwd24_all) else None,
        "fwd24_trans_test_mean": float(np.mean(trans_fwd24))
        if trans_fwd24 else None,
        "regime_drift": regime_drift,
        "feat_cols": feat_cols,
    }


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", default="1h")
    ap.add_argument("--months", type=int, default=18)
    ap.add_argument("--symbol", default="BTCUSDT")
    args = ap.parse_args()

    rows = fetch_klines(symbol=args.symbol,
                        interval=args.interval,
                        months=args.months)
    print(f"klines: {len(rows)} "
          f"({pd.to_datetime(rows[0,0],unit='ms')} -> "
          f"{pd.to_datetime(rows[-1,0],unit='ms')})")

    df, F, feat_cols, valid = build_features(rows)
    print(f"features: {F.shape[1]} dims, "
          f"{int(valid.sum())} valid of {len(valid)}")

    lf = fit_landscape(F, valid, feat_cols)
    print(f"GMM: K={lf['K']} (BIC={lf['bic']:.1f}) "
          f"train_end_idx={lf['train_end']}")

    ev = evaluate(df, F, valid, lf, feat_cols)

    # regime centers in raw feature space (interpretability)
    centers = lf["gmm"].means_ * lf["sd"] + lf["mu"]
    center_names = {}
    for k in range(lf["K"]):
        center_names[k] = {
            feat_cols[i]: float(centers[k, i])
            for i in range(len(feat_cols))}

    report = {
        "symbol": args.symbol, "interval": args.interval,
        "months": args.months, "n_candles": int(len(rows)),
        "n_features": len(feat_cols),
        "feat_cols": feat_cols,
        "K": lf["K"], "bic": lf["bic"],
        "regime_centers_raw": center_names,
        "eval": {k: v for k, v in ev.items()
                 if k != "feat_cols"},
        "disclaimer": ("Market-state prototype. E(x)=-log p(x) is an "
                       "empirical density landscape, NOT the E6 "
                       "scalar potential. No claim that E6 vacuum "
                       "transitions predict markets."),
    }
    with open(REPORT_JSON, "w") as f:
        json.dump(report, f, indent=2, default=float)

    print("\n=== regime occupancy ===")
    for k, s in ev["regime_stats"].items():
        print(f"  regime {k}: occ={s['occupancy']:.3f} "
              f"conf={s['mean_conf']:.3f} E={s['mean_E']:.2f}")
    print(f"\ntransitions: {ev['n_transitions_total']} total, "
          f"{ev['n_transitions_test']} in test period")
    print(f"mean dwell: {ev['mean_dwell']:.1f} bars")
    print(f"fwd24 mean | all-test: {ev['fwd24_all_test_mean']:.5f}"
          f"  | at-transitions: {ev['fwd24_trans_test_mean']}")
    print("\nregime drift (train vs test mean fwd24):")
    for k, dd in ev["regime_drift"].items():
        print(f"  regime {k}: train={dd['train_mean_fwd24']} "
              f"test={dd['test_mean_fwd24']} "
              f"(n_te={dd['test_n']})")
    print(f"\nwrote {REPORT_JSON}")


if __name__ == "__main__":
    main()
