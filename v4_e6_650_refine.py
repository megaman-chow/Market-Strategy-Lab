#!/usr/bin/env python3
"""
V4 STAGE 18.4 — HIGH-PRECISION VACUUM REFINEMENT

LBFGS plateaus at |grad| ~ 2.6e-7 (line-search precision floor).
This script refines each of the nine orbit representatives with
Newton steps on the gradient:

    delta = -lstsq(H, g)        (min-norm; ker H = Goldstones)
    backtracking line search on V

then revalidates: energy, orbit equivalence (multi-start
shooting), complex conjugation, Hessian spectrum, stabilizer
algebra, and potential/gradient consistency checks.

Outputs:
    stage184_refined_vacua.npz / .json
    stage184_hessian_spectra.npz
    stage184_summary.txt
"""

import json
import numpy as np
import torch

import v4_e6_650_invariants as inv_mod
import v4_e6_650_vacuum_search as vs
import v4_e6_650_vacuum_classify as vc
import v4_e6_650_symmetry_audit as sa
import v4_e6_650_stabilizer_classify as sc
import v4_e6_650_orbit_census2 as oc2


NPZ17 = "stage17_vacuum_search.npz"
NPZ18 = "stage181_orbit_audit.npz"
CENSUS = "stage183c_orbit_census.json"

OUT_NPZ = "stage184_refined_vacua.npz"
OUT_JSON = "stage184_refined_vacua.json"
OUT_HESS = "stage184_hessian_spectra.npz"
OUT_TXT = "stage184_summary.txt"

TARGET_GRAD = 1e-10
MAX_NEWTON = 12


# ============================================================
# Newton refinement
# ============================================================

def grad_and_V(potential, phi_t):
    V = potential(phi_t)
    g = torch.autograd.grad(V, phi_t)[0]
    return float(V.detach()), g.detach()


def hessian_np(potential, phi, device):
    c = torch.tensor(phi, dtype=torch.float64,
                     device=device, requires_grad=True)
    H = torch.autograd.functional.hessian(
        lambda x: potential(x), c.detach())
    H = 0.5 * (H + H.T)
    return H.detach().cpu().numpy()


def newton_refine(phi0, potential, device,
                  target=TARGET_GRAD, max_iter=MAX_NEWTON):
    phi = phi0.copy()
    history = []
    for it in range(max_iter):
        phi_t = torch.tensor(phi, dtype=torch.float64,
                             device=device, requires_grad=True)
        V, g_t = grad_and_V(potential, phi_t)
        g = g_t.cpu().numpy()
        gn = float(np.linalg.norm(g))
        history.append({"iter": it, "V": V, "grad": gn})
        if gn < target:
            break
        H = hessian_np(potential, phi, device)
        # min-norm Newton step (handles zero modes)
        delta, *_ = np.linalg.lstsq(H, -g, rcond=None)
        # backtracking line search
        t = 1.0
        accepted = False
        for _ in range(30):
            phi_new = phi + t * delta
            V_new = float(potential(
                torch.tensor(phi_new, dtype=torch.float64,
                             device=device)).item())
            if np.isfinite(V_new) and V_new < V - 1e-14:
                accepted = True
                break
            t *= 0.5
        if not accepted:
            # try smaller trust step anyway if grad improves
            phi_new = phi + 0.01 * delta
            phi_t2 = torch.tensor(phi_new, dtype=torch.float64,
                                  device=device, requires_grad=True)
            V2, g2 = grad_and_V(potential, phi_t2)
            if np.linalg.norm(g2.cpu().numpy()) < gn:
                phi = phi_new
                history.append({"iter": it, "V": V2,
                                "grad": float(
                                    np.linalg.norm(
                                        g2.cpu().numpy())),
                                "note": "small-step"})
                continue
            history.append({"iter": it, "note": "stalled",
                            "grad": gn})
            break
        phi = phi_new
    # final eval
    phi_t = torch.tensor(phi, dtype=torch.float64,
                         device=device, requires_grad=True)
    V, g_t = grad_and_V(potential, phi_t)
    gn = float(torch.linalg.vector_norm(g_t).item())
    return phi, V, gn, history


# ============================================================
# Per-vacuum validation
# ============================================================

def spectrum_info(H):
    ev = np.linalg.eigvalsh(H)
    def cnt(tol):
        return int((np.abs(ev) < tol).sum())
    pos = ev[ev > 1e-6]
    return {
        "neg": int((ev < -1e-6).sum()),
        "zero_1e-8": cnt(1e-8), "zero_1e-6": cnt(1e-6),
        "zero_1e-4": cnt(1e-4),
        "min_eig": float(ev[0]), "max_eig": float(ev[-1]),
        "min_pos": float(pos.min()) if pos.size else None,
        "cond_pos": float(pos.max() / pos.min())
        if pos.size else None,
        "eigvals": ev,
    }


def main():
    torch.set_default_dtype(torch.float64)
    device = torch.device("cpu")

    print("=" * 78)
    print("V4 STAGE 18.4 — HIGH-PRECISION VACUUM REFINEMENT")
    print("=" * 78)

    E_np, d_np = vs.load_artifacts()
    gens_np = vc.load_generators()
    E, d, potential = vs.make_potential(E_np, d_np, device)

    # nine reps: polished phis from stage181 audit
    aud = np.load(NPZ18)
    d17 = np.load(NPZ17)
    coords17 = d17["coordinates"]
    cids17 = d17["cluster_ids"]

    census = json.load(open(CENSUS))
    rep_cands = {o["cluster"]: o["rep_cand"]
                 for o in census["orbits"]}

    refined_phis = {}
    spectra = {}
    report = []
    gens_t = torch.tensor(gens_np, dtype=torch.complex128,
                          device=device)

    for cid in range(9):
        key = f"phi_cluster{cid}"
        phi0 = aud[key] if key in aud.files else None
        if phi0 is None:
            idx = np.where(cids17 == cid)[0]
            phi0 = coords17[idx[np.argmin(
                d17["gradient_norms"][idx])]]
        print(f"\n=== cluster {cid} ===", flush=True)
        print(f"  start |grad| ~ 2e-7, refining ...", flush=True)

        phi_r, V_r, gn_r, hist = newton_refine(
            phi0, potential, device)
        print(f"  refined: V={V_r:.12f}  |grad|={gn_r:.3e}  "
              f"iters={len(hist)}", flush=True)

        # Hessian spectrum
        H = hessian_np(potential, phi_r, device)
        spec = spectrum_info(H)
        spectra[cid] = spec.pop("eigvals")

        # orbit re-validation vs ORIGINAL representative
        # (shoot refined -> original stage17 rep candidate)
        idx = np.where(cids17 == cid)[0]
        rep_i = rep_cands[cid]
        X_orig = np.einsum("a,aij->ij", coords17[rep_i], E_np)
        X_new = np.einsum("a,aij->ij", phi_r, E_np)
        d_orb = oc2.shoot_heavy(X_orig, X_new, gens_t, device,
                                n_starts=8, seed=900 + cid)

        # conjugation check
        d_conj = oc2.shoot_heavy(X_new, X_new.conj(), gens_t,
                                 device, n_starts=8,
                                 seed=1900 + cid)

        # stabilizer
        B, rank = sc.stabilizer_algebra(phi_r, E_np, gens_np)
        sinfo = sc.classify_algebra(B)

        # invariant spot-check vs original
        inv_new = inv_mod.invariants(X_new, d_np)
        inv_orig = inv_mod.invariants(X_orig, d_np)
        dinv = max(abs(float(np.real(
            inv_new[k] - inv_orig[k])))
            for k in ["I2", "I3a", "I3b"])

        entry = {
            "cluster": cid,
            "energy_refined": V_r,
            "grad_refined": gn_r,
            "newton_history": hist,
            "orbit_dist_vs_orig": float(d_orb),
            "conj_dist": float(d_conj),
            "stab_dim": 78 - rank,
            "stab_info": sinfo,
            "hessian": {k: v for k, v in spec.items()},
            "invariant_drift": float(dinv),
        }
        report.append(entry)
        refined_phis[cid] = phi_r

        print(f"  orbit dist={d_orb:.2e}  conj={d_conj:.2e}  "
              f"stab={78-rank}  neg={spec['neg']}  "
              f"zero={spec['zero_1e-6']}  dInv={dinv:.1e}",
              flush=True)

    # ---- normalization cross-checks ----
    print("\n=== normalization checks ===", flush=True)
    rng = np.random.default_rng(184)
    max_pot_err = 0.0
    max_grad_err = 0.0
    for _ in range(3):
        c = rng.normal(size=650)
        c *= 1.0 / np.linalg.norm(c)
        X = np.einsum("a,aij->ij", c, E_np)
        vals = inv_mod.invariants(X, d_np)
        p = vs.PARAMS
        V_np = (p["M2"] * vals["I2"] + p["m1"] * vals["I3a"]
                + p["m2"] * vals["I3b"] + p["lam1"] * vals["I4a"]
                + p["lam2"] * vals["I4b"] + p["lam3"] * vals["I4c"]
                + p["lam4"] * vals["I4d"] + p["lam5"] * vals["I4e"])
        ct = torch.tensor(c, dtype=torch.float64, device=device,
                          requires_grad=True)
        V_t = potential(ct)
        V_t.backward()
        max_pot_err = max(max_pot_err,
                          abs(float(V_t.detach())
                              - float(np.real(V_np))))
        # finite-difference gradient spot check (10 coords)
        g_auto = ct.grad.cpu().numpy()
        eps = 1e-6
        for a in rng.choice(650, 10, replace=False):
            cp = c.copy(); cp[a] += eps
            cm = c.copy(); cm[a] -= eps
            fd = (float(potential(torch.tensor(
                cp, dtype=torch.float64, device=device)))
                - float(potential(torch.tensor(
                    cm, dtype=torch.float64, device=device)))) \
                / (2 * eps)
            max_grad_err = max(max_grad_err,
                               abs(fd - g_auto[a]))
    print(f"  max |V_torch - V_numpy| = {max_pot_err:.2e}")
    print(f"  max |grad_fd - grad_autograd| = {max_grad_err:.2e}")

    # ---- save ----
    np.savez_compressed(
        OUT_NPZ,
        **{f"phi_cluster{cid}": refined_phis[cid]
           for cid in range(9)})
    np.savez_compressed(
        OUT_HESS,
        **{f"eig_cluster{cid}": spectra[cid] for cid in range(9)})
    with open(OUT_JSON, "w") as f:
        json.dump(report, f, indent=2)

    # summary
    lines = ["STAGE 18.4 — REFINED VACUA SUMMARY", "=" * 60]
    lines.append(f"{'cl':>3} {'V_refined':>15} {'|grad|':>10} "
                 f"{'neg':>4} {'zero':>5} {'min+':>10} "
                 f"{'max':>8} {'stab':>5} {'orb_d':>9} {'conj':>9}")
    for e in report:
        h = e["hessian"]
        lines.append(
            f"{e['cluster']:>3} {e['energy_refined']:>15.10f} "
            f"{e['grad_refined']:>10.1e} {h['neg']:>4} "
            f"{h['zero_1e-6']:>5} "
            f"{h['min_pos'] if h['min_pos'] else 0:>10.4f} "
            f"{h['max_eig']:>8.3f} {e['stab_dim']:>5} "
            f"{e['orbit_dist_vs_orig']:>9.1e} "
            f"{e['conj_dist']:>9.1e}")
    lines.append("")
    lines.append(f"potential cross-check err: {max_pot_err:.2e}")
    lines.append(f"gradient FD check err:    {max_grad_err:.2e}")
    lines.append("Kinetic normalization: eigenvalues reported in "
                 "the existing basis normalization (2Tr(EE)=delta); "
                 "physical mass interpretation pending Stage 22.")
    txt = "\n".join(lines)
    print("\n" + txt)
    with open(OUT_TXT, "w") as f:
        f.write(txt + "\n")
    print(f"\nsaved {OUT_NPZ}, {OUT_JSON}, {OUT_HESS}, {OUT_TXT}")
    print("DONE")


if __name__ == "__main__":
    main()
