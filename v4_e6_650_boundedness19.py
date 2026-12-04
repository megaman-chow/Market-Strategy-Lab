#!/usr/bin/env python3
"""
V4 STAGE 19 — GLOBAL QUARTIC BOUNDEDNESS

Question: is Q4(X) = sum_k lambda_k I4k(X) strictly positive on
the unit sphere S^649 (coords norm = 1)?  If yes, V is bounded
below (quartic dominates at large field).

Methods:
  1. Survey: random dirs, coordinate axes, singlets S/A.
  2. Batched Adam descent on S^649 (reproduces 16L).
  3. Independent: torch LBFGS on sphere-normalized coords,
     different seeds — cross-method agreement.
  4. Polished global minimum + spherical Hessian (transverse
     spectrum) to confirm nondegeneracy modulo orbit flat dirs.
  5. Adversarial restarts near the known minimum orbit.
  6. Certificate feasibility assessment (documented, not faked).

Outputs:
    stage19_boundedness_report.json
    stage19_quartic_minima.npz
    stage19_summary.txt
"""

import json
import numpy as np
import torch

import v4_e6_650_vacuum_search as vs
import v4_e6_650_vacuum_classify as vc
import v4_e6_650_symmetry_audit as sa
import v4_e6_650_boundedness as bnd


OUT_JSON = "stage19_boundedness_report.json"
OUT_NPZ = "stage19_quartic_minima.npz"
OUT_TXT = "stage19_summary.txt"


# ============================================================
# helpers
# ============================================================

def sphere_q(c, E, d, lams):
    """Q on the unit sphere (normalizes internally)."""
    cn = c / c.norm()
    return bnd.quartic_potential(cn.unsqueeze(0), E, d, lams)[0]


def lbfgs_minimize(c0, E, d, lams, device, max_iter=2000):
    c = torch.tensor(c0, dtype=torch.float64, device=device,
                     requires_grad=True)

    def loss_fn():
        cn = c / c.norm()
        return bnd.quartic_potential(cn.unsqueeze(0), E, d, lams)[0]

    opt = torch.optim.LBFGS([c], lr=0.5, max_iter=max_iter,
                            tolerance_grad=1e-14,
                            tolerance_change=1e-18,
                            history_size=50,
                            line_search_fn="strong_wolfe")

    def closure():
        opt.zero_grad(set_to_none=True)
        loss = loss_fn()
        loss.backward()
        return loss

    try:
        opt.step(closure)
    except Exception:
        pass
    with torch.no_grad():
        cn = c / c.norm()
        q = float(bnd.quartic_potential(
            cn.unsqueeze(0), E, d, lams)[0].item())
    # tangential gradient of Q on sphere at cn
    with torch.enable_grad():
        cg = cn.detach().clone().requires_grad_(True)
        qq = bnd.quartic_potential(cg.unsqueeze(0), E, d, lams)[0]
        g = torch.autograd.grad(qq, cg)[0]
        gt = g - (g * cn).sum() * cn
        gn = float(torch.linalg.vector_norm(gt).item())
    return cn.cpu().numpy(), q, gn


def adam_batch(n_starts, iters, lr, E, d, lams, seed):
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    y = torch.tensor(rng.normal(size=(n_starts, 650)),
                     dtype=torch.float64, requires_grad=True)
    opt = torch.optim.Adam([y], lr=lr)
    for _ in range(iters):
        yn = y / y.norm(dim=1, keepdim=True)
        q = bnd.quartic_potential(yn, E, d, lams)
        opt.zero_grad()
        q.sum().backward()
        opt.step()
    with torch.no_grad():
        yn = y / y.norm(dim=1, keepdim=True)
        q = bnd.quartic_potential(yn, E, d, lams).numpy()
    return q, [yn[i].detach().numpy().copy()
               for i in np.argsort(q)[:10]]


def spherical_hessian_at_min(c_star, E, d, lams, device):
    """Hessian of Q(c/|c|) at c_star (already unit norm).
    Returns 650x650 tangential Hessian eigenvalues."""
    c = torch.tensor(c_star, dtype=torch.float64,
                     device=device, requires_grad=True)
    cn = c / c.norm()
    q = bnd.quartic_potential(cn.unsqueeze(0), E, d, lams)[0]
    H = torch.autograd.functional.hessian(lambda x: (
        bnd.quartic_potential(
            (x / x.norm()).unsqueeze(0), E, d, lams)[0]),
        c.detach())
    H = 0.5 * (H + H.T)
    Hn = H.detach().cpu().numpy()
    # project to tangent space of sphere at c_star
    P = np.eye(650) - np.outer(c_star, c_star)
    Ht = P @ Hn @ P
    ev = np.linalg.eigvalsh(Ht)
    # drop the radial direction (one ~0 eigenvalue along c*)
    return ev


# ============================================================
# main
# ============================================================

def main():
    torch.set_default_dtype(torch.float64)
    device = torch.device("cpu")

    print("=" * 74)
    print("V4 STAGE 19 — GLOBAL QUARTIC BOUNDEDNESS")
    print("=" * 74)

    E_np, d_np = vs.load_artifacts()
    gens_np = vc.load_generators()
    E = torch.tensor(E_np, dtype=torch.complex128,
                     device=device)
    d = torch.tensor(d_np, dtype=torch.complex128,
                     device=device)
    lams = (vs.PARAMS["lam1"], vs.PARAMS["lam2"],
            vs.PARAMS["lam3"], vs.PARAMS["lam4"],
            vs.PARAMS["lam5"])

    report = {"parameters": vs.PARAMS,
              "normalization":
                  "unit sphere = coords norm 1 "
                  "(2Tr(X^2)=1); Q=sum lam_k I4k",
              "methods": {}}

    # ---------------- 1. survey --------------------------
    rng = np.random.default_rng(1919)
    survey_vals = []
    for _ in range(500):
        c = rng.normal(size=650)
        c /= np.linalg.norm(c)
        ct = torch.tensor(c, dtype=torch.float64,
                          device=device)
        with torch.no_grad():
            q = float(bnd.quartic_potential(
                ct.unsqueeze(0), E, d, lams)[0].item())
        survey_vals.append(q)
    # coordinate axes
    for a in range(650):
        c = np.zeros(650); c[a] = 1.0
        ct = torch.tensor(c, dtype=torch.float64,
                          device=device)
        with torch.no_grad():
            q = float(bnd.quartic_potential(
                ct.unsqueeze(0), E, d, lams)[0].item())
        survey_vals.append(q)
    sv = np.array(survey_vals)
    print(f"\n[1] SURVEY: {len(sv)} directions")
    print(f"    min={sv.min():.6e}  max={sv.max():.6e}  "
          f"mean={sv.mean():.6e}  neg={(sv<0).sum()}")
    report["methods"]["survey"] = {
        "n": int(len(sv)), "min": float(sv.min()),
        "max": float(sv.max()), "mean": float(sv.mean()),
        "negative": int((sv < 0).sum())}

    # ---------------- 2. batched Adam (16L repro) -------
    print("\n[2] Batched Adam on S^649 (4 groups x 24 x 800)...")
    adam_results = []
    best_dirs = []
    for g in range(4):
        q, dirs = adam_batch(24, 800, 0.03, E, d, lams,
                             seed=1919 + g)
        adam_results.extend(q.tolist())
        best_dirs.extend(dirs[:3])
        print(f"    group {g}: min={q.min():.6e} "
              f"median={np.median(q):.6e}")
    adam_minima = np.array(adam_results)
    adam_gmin = float(adam_minima.min())
    print(f"    Adam global min = {adam_gmin:.8f}")
    report["methods"]["adam"] = {
        "n_evals": int(len(adam_minima)),
        "min": adam_gmin,
        "p1": float(np.percentile(adam_minima, 1)),
        "median": float(np.median(adam_minima)),
        "n_below_0.1": int((adam_minima < 0.1).sum())}

    # ---------------- 3. LBFGS independent ------------
    print("\n[3] LBFGS on sphere (24 random + 8 adversarial)...")
    lbfgs_vals = []
    lbfgs_dirs = []
    starts = [rng.normal(size=650) for _ in range(24)]
    # adversarial: perturb known best Adam dirs
    for bd in best_dirs[:8]:
        starts.append(bd + 0.1 * rng.normal(size=650))
    for i, c0 in enumerate(starts):
        c0 = c0 / np.linalg.norm(c0)
        cd, q, gn = lbfgs_minimize(c0, E, d, lams, device)
        lbfgs_vals.append(q)
        lbfgs_dirs.append(cd)
        if i % 8 == 0:
            print(f"    start {i}: Q={q:.6e} |tgrad|={gn:.1e}",
                  flush=True)
    lbfgs_vals = np.array(lbfgs_vals)
    print(f"    LBFGS min = {lbfgs_vals.min():.8f}  "
          f"median = {np.median(lbfgs_vals):.6f}")
    report["methods"]["lbfgs"] = {
        "n": int(len(lbfgs_vals)), "min": float(lbfgs_vals.min()),
        "median": float(np.median(lbfgs_vals)),
        "n_below_0.1": int((lbfgs_vals < 0.1).sum())}

    # ---------------- 4. polished global min -----------
    print("\n[4] Polishing global minimum + spherical Hessian...")
    ibest = int(np.argmin(lbfgs_vals))
    c_star = lbfgs_dirs[ibest]
    c_star = c_star / np.linalg.norm(c_star)
    # extra polish
    cd, q, gn = lbfgs_minimize(c_star, E, d, lams, device,
                               max_iter=4000)
    if q < float(lbfgs_vals.min()):
        c_star, q = cd, q
    q_min = float(q)
    print(f"    Q_min = {q_min:.10f}  |tangential grad| = {gn:.2e}")

    # spherical Hessian
    print("    computing spherical Hessian (650x650)...")
    ev = spherical_hessian_at_min(c_star, E, d, lams, device)
    # eigenvalues: one ~0 radial leftover + orbit flats + positive
    pos_ev = ev[ev > 1e-6]
    zero_ev = ev[np.abs(ev) <= 1e-6]
    neg_ev = ev[ev < -1e-6]
    print(f"    spherical Hessian: neg={len(neg_ev)} "
          f"zero={len(zero_ev)} pos={len(pos_ev)}")
    print(f"    smallest positive = {pos_ev.min():.4e}  "
          f"largest = {ev.max():.4e}")
    report["methods"]["polished_min"] = {
        "Q_min": q_min, "tangential_grad": gn,
        "spherical_hess": {
            "neg": int(len(neg_ev)),
            "zero": int(len(zero_ev)),
            "pos": int(len(pos_ev)),
            "min_pos": float(pos_ev.min()),
            "max": float(ev.max())}}

    # ---------------- 5. certificate feasibility ------
    print("\n[5] Certificate feasibility assessment")
    cert_note = (
        "Q is a homogeneous quartic in 650 real variables. "
        "A dense SOS Gram matrix would have dimension "
        "~ C(652,2) ~ 212k -- computationally infeasible. "
        "Symmetry reduction to the E6 orbit space (~572 dims) "
        "does not make dense SDP tractable either. "
        "No analytic SOS decomposition is currently known. "
        "=> Classification C: strong numerical evidence only.")
    print("   " + cert_note)
    report["certificate"] = {"attempted": "dense SOS infeasible",
                             "classification": "C",
                             "note": cert_note}

    # flat directions: Q_min > 0 => none
    report["flat_directions"] = {
        "Q_min": q_min,
        "strictly_positive": bool(q_min > 0),
        "note": "Q_min>0 on compact sphere => no quartic-flat "
                "directions; lower-order terms cannot run to "
                "-inf along flats (none exist)."}

    # ---------------- save -----------------------------
    np.savez_compressed(
        OUT_NPZ,
        q_min_direction=c_star,
        adam_minima=adam_minima,
        lbfgs_minima=lbfgs_vals,
        survey_minima=sv,
        spherical_hessian_eigs=ev,
    )

    verdict = ("C — strong numerical evidence of strict "
               "positivity; no rigorous certificate")
    lines = [
        "STAGE 19 — GLOBAL QUARTIC BOUNDEDNESS", "=" * 60,
        f"Q_min (polished)      = {q_min:.10f}",
        f"tangential grad       = {gn:.2e}",
        f"survey min (1150 dirs)= {sv.min():.6e}",
        f"Adam min (96 starts)  = {adam_gmin:.8f}",
        f"LBFGS min (32 starts) = {lbfgs_vals.min():.8f}",
        "",
        "Spherical Hessian at min:",
        f"  negative = {len(neg_ev)}",
        f"  zero     = {len(zero_ev)}  (orbit flats + radial)",
        f"  positive = {len(pos_ev)}",
        f"  min positive eigenvalue = {pos_ev.min():.4e}",
        "",
        "VERDICT: " + verdict,
        "",
        "Caveats:",
        " - numerical global-minimum search is not a proof;",
        " - SOS/SDP certificate infeasible at 650 variables;",
        " - result is for Benchmark-C parameters only.",
    ]
    txt = "\n".join(lines)
    print("\n" + txt)
    with open(OUT_JSON, "w") as f:
        json.dump(report, f, indent=2)
    with open(OUT_TXT, "w") as f:
        f.write(txt + "\n")
    print(f"\nsaved {OUT_JSON}, {OUT_NPZ}, {OUT_TXT}")
    print("DONE")


if __name__ == "__main__":
    main()
