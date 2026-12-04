"""V4 Track B V2 — causal temporal market-state model (HMM).

Upgrades v4_market_state.py's per-bar GMM to temporal models:

  1. GaussianHMM (hmmlearn) — diag & full covariance, K sweep.
  2. Sticky HMM — transition matrix diagonal boosted post-fit.
  3. Causal filtered probs P(S_t | x_1..x_t) via manual forward
     algorithm (NOT hmmlearn predict_proba, which is smoothed).
  4. Duration analysis incl. geometricity test.
  5. Walk-forward refits with state matching.
  6. Transition confirmation delays.

No lookahead anywhere in signal paths.
"""
import json
import numpy as np
import pandas as pd
from scipy.special import logsumexp
from scipy.stats import multivariate_normal, norm
from sklearn.mixture import GaussianMixture
from hmmlearn.hmm import GaussianHMM

import v4_market_state as ms

REPORT = "v4_market_state_hmm_report.json"
NPZ = "v4_market_state_hmm.npz"


# ---------------------------------------------------------- emissions

def emission_logpdf(X, means, covars, cov_type):
    """X:(T,D) standardized -> ll:(T,K) log N(x; mean_k, cov_k)."""
    T, D = X.shape
    K = means.shape[0]
    ll = np.empty((T, K))
    if cov_type == "diag":
        # covars: (K,D) variances
        for k in range(K):
            v = covars[k]
            ll[:, k] = norm.logpdf(X, loc=means[k],
                                   scale=np.sqrt(v)).sum(axis=1)
    else:
        for k in range(K):
            ll[:, k] = multivariate_normal.logpdf(
                X, mean=means[k], cov=covars[k],
                allow_singular=True)
    return ll


def forward_probs(model, X, cov_type):
    """Causal filtered probs via forward algorithm.

    Returns filt:(T,K) filtered state probs, gamma-argmax states.
    """
    T = X.shape[0]
    K = model.startprob_.shape[0]
    ll = emission_logpdf(X, model.means_, model.covars_, cov_type)
    la = np.log(np.clip(model.startprob_, 1e-300, 1)) + ll[0]
    filt = np.empty((T, K))
    filt[0] = np.exp(la - logsumexp(la))
    lt = np.log(np.clip(model.transmat_, 1e-300, 1))
    for t in range(1, T):
        # alpha_t(k) = sum_j alpha_{t-1}(j) A_jk * emit_t(k)
        la = logsumexp(la[:, None] + lt, axis=0) + ll[t]
        la -= logsumexp(la)
        filt[t] = np.exp(la)
    return filt


def make_sticky(model, stick):
    """Return a copy of model with boosted self-transition prob.

    A'_ij ∝ A_ij * stick^([i==j]); rows renormalized. Emissions and
    start probs unchanged. stick=1 -> identical.
    """
    m = GaussianHMM(n_components=model.n_components,
                    covariance_type=model.covariance_type,
                    random_state=0)
    m.n_features = model.n_features
    m.n_components = model.n_components
    m.covariance_type = model.covariance_type
    m.startprob_ = model.startprob_.copy()
    m.transmat_ = model.transmat_.copy()
    m.means_ = model.means_.copy()
    m.covars_ = model.covars_.copy()
    if hasattr(model, "precisions_cholesky_"):
        m.precisions_cholesky_ = model.precisions_cholesky_.copy()
    w = np.ones_like(m.transmat_)
    np.fill_diagonal(w, stick)
    A = m.transmat_ * w
    m.transmat_ = A / A.sum(axis=1, keepdims=True)
    return m


# ---------------------------------------------------------- durations

def runs_from_states(states):
    """Return list of (state, start, end_exclusive) runs."""
    runs = []
    i = 0
    n = len(states)
    while i < n:
        j = i
        while j + 1 < n and states[j + 1] == states[i]:
            j += 1
        runs.append((int(states[i]), i, j + 1))
        i = j + 1
    return runs


def duration_stats(states):
    runs = runs_from_states(states)
    dwells = np.array([e - s for _, s, e in runs])
    per_state = {}
    for k in range(states.max() + 1):
        d = np.array([e - s for s_, s, e in runs if s_ == k])
        per_state[int(k)] = {
            "n": int(len(d)),
            "mean": float(d.mean()) if len(d) else None,
            "median": float(np.median(d)) if len(d) else None,
            "p10": float(np.percentile(d, 10)) if len(d) else None,
            "p90": float(np.percentile(d, 90)) if len(d) else None,
        }
    # persistence: P(stay in same run >= h bars | entered state)
    persist = {}
    for h in (1, 3, 6, 12, 24):
        cnt = tot = 0
        for s_, s, e in runs:
            if e - s >= h:
                cnt += 1
            tot += 1
        persist[h] = float(cnt / tot) if tot else None
    return {
        "n_runs": int(len(runs)),
        "mean": float(dwells.mean()),
        "median": float(np.median(dwells)),
        "p10": float(np.percentile(dwells, 10)),
        "p90": float(np.percentile(dwells, 90)),
        "per_state": per_state,
        "persist_ge": persist,
    }


def geometricity_test(states):
    """Compare empirical run-length dist vs geometric (HMM implied).

    For a time-homogeneous HMM, run lengths ~ mixture of geometrics;
    a single dominant self-transition gives ~geometric. Report
    coefficient of variation: geometric => std/mean ~ 1.
    """
    runs = runs_from_states(states)
    dwells = np.array([e - s for _, s, e in runs], dtype=float)
    if len(dwells) < 10:
        return {"note": "too few runs"}
    cv = float(dwells.std() / dwells.mean())
    # geometric has cv ~ 1; cv >> 1 => heavy-tailed durations
    return {"cv": cv, "mean": float(dwells.mean()),
            "std": float(dwells.std()),
            "interpretation": ("cv~1 consistent with geometric; "
                               ">1 suggests non-geometric "
                               "(HSMM territory)")}


# ---------------------------------------------------------- walk-forward

def state_match(ref_means, new_means):
    """Hungarian match new states -> ref states by mean distance."""
    from scipy.optimize import linear_sum_assignment
    D = np.linalg.norm(
        ref_means[:, None, :] - new_means[None, :, :], axis=2)
    ri, ci = linear_sum_assignment(D)
    # mapping new_state -> ref_state
    mp = {}
    for r, c in zip(ri, ci):
        mp[int(c)] = int(r)
    return mp, float(D[ri, ci].mean())


# ---------------------------------------------------------- main fit

def fit_hmm_models(Ztr, K_range=range(4, 11), covs=("diag", "full")):
    """Fit HMMs on standardized train data, BIC select."""
    results = {}
    for cov in covs:
        for K in K_range:
            try:
                m = GaussianHMM(n_components=K,
                                covariance_type=cov,
                                n_iter=200, tol=1e-4,
                                random_state=0,
                                params="stmc")
                m.fit(Ztr)
                # BIC approx: -2 loglik + p log n
                ll = m.score(Ztr)
                n, d = Ztr.shape
                if cov == "diag":
                    npar = K * d + K * d + K * (K - 1) + (K - 1)
                else:
                    npar = K * d + K * d * (d + 1) // 2 \
                        + K * (K - 1) + (K - 1)
                bic = -2 * ll * n + npar * np.log(n)
                results[f"{cov}_K{K}"] = {
                    "model": m, "loglik": float(ll),
                    "bic": float(bic), "cov": cov, "K": K}
                print(f"  {cov} K={K}: ll={ll:.1f} bic={bic:.0f}",
                      flush=True)
            except Exception as exc:
                print(f"  {cov} K={K} FAILED: {exc}", flush=True)
    best = min(results.values(), key=lambda r: r["bic"])
    return best, results


def main():
    rows = ms.fetch_klines(interval="1h", months=18)
    df, F, feat_cols, valid = ms.build_features(rows)
    idx = np.where(valid)[0]
    n = len(idx)
    ntr = int(n * 0.7)
    tr_idx, te_idx = idx[:ntr], idx[ntr:]
    mu, sd = F[tr_idx].mean(0), F[tr_idx].std(0)
    sd[sd == 0] = 1
    Z = (F[idx] - mu) / sd
    Ztr, Zte = Z[:ntr], Z[ntr:]
    print(f"data: {n} valid, train {ntr}, test {n - ntr}", flush=True)

    best, allm = fit_hmm_models(Ztr)
    print(f"best: {best['cov']} K={best['K']} bic={best['bic']:.0f}",
          flush=True)

    cov = best["cov"]
    model = best["model"]
    K = best["K"]

    # filtered probs on ALL data (train+test) — causal
    filt_all = forward_probs(model, Z, cov)
    states_all = filt_all.argmax(1)
    conf_all = filt_all.max(1)
    entropy_all = -(filt_all * np.log(
        np.clip(filt_all, 1e-300, 1))).sum(1)

    # sticky variants
    sticky_results = {}
    for stick in (1.0, 2.0, 4.0, 8.0):
        sm = make_sticky(model, stick) if stick != 1.0 else model
        filt_s = forward_probs(sm, Z, cov)
        st_s = filt_s.argmax(1)
        sticky_results[str(stick)] = {
            "states": st_s,
            "duration": duration_stats(st_s),
            "geo": geometricity_test(st_s),
        }
        print(f"  sticky x{stick}: mean dwell "
              f"{sticky_results[str(stick)]['duration']['mean']:.1f}",
              flush=True)

    # duration on baseline HMM
    dur = duration_stats(states_all)
    geo = geometricity_test(states_all)
    print(f"HMM durations: mean={dur['mean']:.1f} "
          f"median={dur['median']:.0f} p90={dur['p90']:.0f} "
          f"cv={geo.get('cv')}", flush=True)

    # GMM baseline durations for comparison
    gmm = GaussianMixture(n_components=K, covariance_type="full",
                          reg_covar=1e-4, random_state=0, n_init=3)
    gmm.fit(Ztr)
    gmm_states = gmm.predict(Z)
    gmm_dur = duration_stats(gmm_states)
    print(f"GMM durations: mean={gmm_dur['mean']:.1f} "
          f"median={gmm_dur['median']:.0f}", flush=True)

    # transition confirmation delay analysis
    def confirm_delay(states, m):
        """For each run onset, delay until m consecutive bars in
        new state. Returns onset_idx, confirm_idx."""
        runs = runs_from_states(states)
        out = []
        for s_, s, e in runs[1:]:
            onset = s
            conf_i = min(s + m - 1, e - 1)
            out.append((onset, conf_i, e - s))
        return out

    conf_m = {}
    for m in (1, 3, 6):
        cd = confirm_delay(states_all, m)
        delays = [c - o for o, c, _ in cd]
        conf_m[m] = {
            "mean_delay": float(np.mean(delays)),
            "median_delay": float(np.median(delays)),
            "n_transitions": len(cd)}

    # walk-forward: 3 expanding folds on test period
    wf = []
    fold_bounds = np.linspace(ntr, n, 4).astype(int)
    for f in range(3):
        tr_end = fold_bounds[f + 1]
        te_lo, te_hi = fold_bounds[f + 1], fold_bounds[min(f + 2, 3)]
        # actually: train on [0, fold_bounds[f+1]), test next segment
        pass
    # simpler: expanding window, refit each fold
    wf_results = []
    edges = [ntr, int(ntr + (n - ntr) * 0.4),
             int(ntr + (n - ntr) * 0.7), n]
    for f in range(3):
        tr_i = np.arange(0, edges[f])
        te_i = np.arange(edges[f], edges[f + 1])
        Zf_tr = Z[tr_i]
        try:
            mm = GaussianHMM(n_components=K,
                             covariance_type=cov, n_iter=200,
                             tol=1e-4, random_state=f,
                             params="stmc")
            mm.fit(Zf_tr)
            mp, md = state_match(model.means_, mm.means_)
            wf_results.append({
                "fold": f, "train_n": len(tr_i),
                "test_n": len(te_i),
                "match_dist": md,
                "state_map": mp})
            print(f"  wf fold {f}: match dist {md:.3f}", flush=True)
        except Exception as exc:
            wf_results.append({"fold": f, "error": str(exc)})

    report = {
        "data": {"n_valid": int(n), "n_train": int(ntr),
                 "n_test": int(n - ntr), "n_features":
                 len(feat_cols), "feat_cols": feat_cols},
        "best_model": {"cov": cov, "K": K, "bic": best["bic"]},
        "all_models_bic": {k: v["bic"] for k, v in allm.items()},
        "filtered": {
            "states": states_all.tolist(),
            "conf": conf_all.tolist(),
            "entropy": entropy_all.tolist(),
        },
        "durations_hmm": dur,
        "durations_gmm_baseline": gmm_dur,
        "geometricity_hmm": geo,
        "sticky": {k: {"duration": v["duration"],
                       "geo": v["geo"]}
                   for k, v in sticky_results.items()},
        "transition_confirmation": conf_m,
        "walk_forward": wf_results,
        "disclaimer": ("Filtered probs are causal. Regime labels "
                       "are statistical states, not proven market "
                       "regimes. No trading edge claimed."),
    }
    with open(REPORT, "w") as f:
        json.dump(report, f, indent=2, default=float)
    np.savez(NPZ, states=states_all, filt=filt_all,
             conf=conf_all, entropy=entropy_all,
             valid_idx=idx, Z=Z)
    print(f"wrote {REPORT}, {NPZ}")


if __name__ == "__main__":
    main()
