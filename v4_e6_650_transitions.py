#!/usr/bin/env python3
"""
V4 STAGE 20 — VACUUM TRANSITION NETWORK (sharded NEB + saddles)

For each unordered pair of the nine refined vacua:
  1. Straight-line energy profile (diagnostic).
  2. NEB with climbing image (M images, Adam on NEB forces).
     Batched potential -> all image gradients in one backward.
  3. Saddle refinement: gentlest-ascent along lowest Hessian
     mode (scipy eigsh matvecs via autograd).
  4. Full Hessian index at the converged saddle.
  5. Directed barriers Vs - Vi, Vs - Vj.

E6 orbit directions are NOT projected out: they are exactly
flat directions of V, so NEB drift along them does not affect
energies.  This is a documented convention, not a gauge
quotient (E6's status as gauge vs global is undecided).

Usage:
    python v4_e6_650_transitions.py --shard 0 --nshards 4
    python v4_e6_650_transitions.py --merge
"""

import argparse
import json
import numpy as np
import torch
from scipy.sparse.linalg import LinearOperator, eigsh

import v4_e6_650_vacuum_search as vs
import v4_e6_650_vacuum_classify as vc
import v4_e6_650_boundedness as bnd


NPZ184 = "stage184_refined_vacua.npz"
JSON184 = "stage184_refined_vacua.json"
SHARD_DIR = "stage20_shards"

M_IMAGES = 16
NEB_ITERS = 500
SPRING_K = 1.0
NEB_LR = 0.02
SADDLE_ITERS = 250
SADDLE_TOL = 1e-7


def V_batch(phi, E, d, params):
    """phi: (B,650) -> V: (B,)  [uses bnd.full_potential_ray]"""
    M2, m1, m2, lams = params
    I2, I3a, I3b, Q = bnd.full_potential_ray(
        phi, E, d, params)
    return (M2 * I2 + m1 * I3a + m2 * I3b + Q).real


def V_grad_batch(R, E, d, params):
    """R: (B,650) requires_grad -> (V (B,), dV/dR (B,650))."""
    Rg = R.detach().clone().requires_grad_(True)
    V = V_batch(Rg, E, d, params)
    G = torch.autograd.grad(V.sum(), Rg)[0]
    return V.detach(), G.detach()


def neb_path(phi_i, phi_j, E, d, params, device,
             m=M_IMAGES, iters=NEB_ITERS):
    """Returns images (m,650) numpy, energies, climb index."""
    m = m
    ts = np.linspace(0, 1, m)
    R0 = phi_i[None, :] * (1 - ts[:, None]) \
        + phi_j[None, :] * ts[:, None]
    R = torch.tensor(R0, dtype=torch.float64,
                     device=device, requires_grad=True)
    opt = torch.optim.Adam([R], lr=NEB_LR)

    interior = slice(1, m - 1)
    for it in range(iters):
        V, G = V_grad_batch(R, E, d, params)
        Vn = V.cpu().numpy()
        climb = int(np.argmax(Vn))
        # tangent per image
        Rp = torch.cat([R[1:], R[-1:]], 0)   # R_{i+1}
        Rm = torch.cat([R[:1], R[:-1]], 0)   # R_{i-1}
        tang = Rp - Rm
        tang = tang / tang.norm(dim=1, keepdim=True)
        # perpendicular potential force = -gradV + (gradV.t)t t
        gdot = (G * tang).sum(1, keepdim=True)
        Fp = -G + gdot * tang
        # spring force
        seg_r = (Rp - R).norm(dim=1, keepdim=True)
        seg_l = (R - Rm).norm(dim=1, keepdim=True)
        Fs = SPRING_K * (seg_r - seg_l) * tang
        F = Fp + Fs
        # climbing image: full potential force BUT keep springs
        # (pins it to the ridge -> converges to the saddle)
        F[climb] = -G[climb] + Fs[climb]
        # zero endpoint forces
        F[0] = 0.0
        F[-1] = 0.0
        # optimizer descends along -grad; we want step ~ +F
        opt.zero_grad(set_to_none=True)
        R.grad = -F
        opt.step()
        # re-pin endpoints exactly
        with torch.no_grad():
            R[0] = torch.tensor(phi_i, dtype=torch.float64,
                                device=device)
            R[-1] = torch.tensor(phi_j, dtype=torch.float64,
                                 device=device)

    with torch.no_grad():
        Vn = V_batch(R, E, d, params).cpu().numpy()
    climb = int(np.argmax(Vn))
    return (R.detach().cpu().numpy(), Vn, climb)


def line_profile(phi_i, phi_j, E, d, params, device, n=33):
    ts = np.linspace(0, 1, n)
    pts = phi_i[None, :] * (1 - ts[:, None]) \
        + phi_j[None, :] * ts[:, None]
    pt = torch.tensor(pts, dtype=torch.float64, device=device)
    with torch.no_grad():
        V = V_batch(pt, E, d, params)
    return V.cpu().numpy()


# ---------------- saddle refinement ---------------------

def V_single(phi, E, d, params, device, create_graph=False):
    pt = torch.tensor(phi, dtype=torch.float64,
                      device=device, requires_grad=True)
    V = V_batch(pt.unsqueeze(0), E, d, params)[0]
    g = torch.autograd.grad(V, pt, create_graph=create_graph)[0]
    return V, g


def saddle_refine(phi0, E, d, params, device,
                  max_iter=250):
    """Minimize |grad V|^2 -> nearest stationary point.
    LBFGS needs loss + .grad; we return f and set phi.grad."""
    phi = torch.tensor(phi0, dtype=torch.float64,
                       device=device, requires_grad=True)
    opt = torch.optim.LBFGS([phi], lr=0.3, max_iter=max_iter,
                            tolerance_grad=1e-16,
                            tolerance_change=1e-20,
                            history_size=30,
                            line_search_fn="strong_wolfe")

    def closure():
        opt.zero_grad(set_to_none=True)
        V = V_batch(phi.unsqueeze(0), E, d, params)[0]
        g = torch.autograd.grad(V, phi, create_graph=True)[0]
        f = (g * g).sum()
        gf = torch.autograd.grad(f, phi)[0]
        phi.grad = gf
        return f

    try:
        opt.step(closure)
    except Exception as exc:
        print(f"    saddle LBFGS exception: {exc}")

    phi_np = phi.detach().cpu().numpy()
    V, g_t = V_single(phi_np, E, d, params, device)
    return phi_np, float(V.detach()), \
        float(torch.linalg.vector_norm(g_t).item())


def full_hessian_index(phi, E, d, params, device):
    pt = torch.tensor(phi, dtype=torch.float64,
                      device=device, requires_grad=True)

    def f(x):
        return V_batch(x.unsqueeze(0), E, d, params)[0]

    H = torch.autograd.functional.hessian(f, pt.detach())
    H = 0.5 * (H + H.T)
    Hn = H.detach().cpu().numpy()
    ev = np.linalg.eigvalsh(Hn)
    return {
        "neg": int((ev < -1e-5).sum()),
        "zero": int((np.abs(ev) <= 1e-5).sum()),
        "pos": int((ev > 1e-5).sum()),
        "min_eig": float(ev[0]),
        "neg_eigs": ev[ev < -1e-5].tolist(),
        "eigvals": ev,
    }


# ---------------- driver --------------------------------

def all_pairs(n=10):
    return [(i, j) for i in range(n) for j in range(i + 1, n)]


def run_shard(shard, nshards, device):
    import os
    os.makedirs(SHARD_DIR, exist_ok=True)

    E_np, d_np = vs.load_artifacts()
    E = torch.tensor(E_np, dtype=torch.complex128,
                     device=device)
    d = torch.tensor(d_np, dtype=torch.complex128,
                     device=device)
    params = (vs.PARAMS["M2"], vs.PARAMS["m1"], vs.PARAMS["m2"],
              (vs.PARAMS["lam1"], vs.PARAMS["lam2"],
               vs.PARAMS["lam3"], vs.PARAMS["lam4"],
               vs.PARAMS["lam5"]))

    vac = np.load(NPZ184)
    phis = [vac[f"phi_cluster{i}"] for i in range(9)]
    rep = json.load(open(JSON184))
    energies = {e["cluster"]: e["energy_refined"]
                for e in rep}
    grads = {e["cluster"]: e["grad_refined"]
             for e in rep}
    # optional 10th vacuum discovered by NEB (stage20_vacuum9)
    import os
    if os.path.exists("stage20_vacuum9.npz"):
        v9 = np.load("stage20_vacuum9.npz")
        phis.append(v9["phi_cluster9"])
        energies[9] = float(v9["energy"])
        grads[9] = float(v9["grad"])
        print("  including discovered vacuum 9 "
              f"(E={energies[9]:.6f})", flush=True)
    N_NODES = len(phis)

    pairs = all_pairs(N_NODES)[shard::nshards]
    path_images = {}

    # resume: load existing shard results
    results = []
    shard_fn = f"{SHARD_DIR}/shard{shard}.json"
    if os.path.exists(shard_fn):
        try:
            results = json.load(open(shard_fn))["results"]
        except Exception:
            results = []
    done_pairs = {tuple(r["pair"]) for r in results}
    pairs = [p for p in pairs if p not in done_pairs]
    # reload saved path images
    paths_fn = f"{SHARD_DIR}/shard{shard}_paths.npz"
    if os.path.exists(paths_fn):
        try:
            pp = np.load(paths_fn)
            for k in pp.files:
                a, b = k.replace("pair_", "").split("_")
                path_images[(int(a), int(b))] = pp[k]
        except Exception:
            pass

    print(f"shard {shard}/{nshards}: {len(pairs)} pairs "
          f"remaining: {pairs}", flush=True)
    for pi, (i, j) in enumerate(pairs):
        Vi = energies[i]
        Vj = energies[j]
        print(f"\n=== pair ({i},{j})  Vi={Vi:.6f} "
              f"Vj={Vj:.6f} ===", flush=True)

        # straight-line diagnostic
        prof = line_profile(phis[i], phis[j], E, d, params,
                            device)
        smax = float(prof.max())
        print(f"  line max = {smax:.6f} "
              f"(barrier vs i: {smax - Vi:.4f}, "
              f"vs j: {smax - Vj:.4f})", flush=True)

        # NEB
        images, Vn, climb = neb_path(
            phis[i], phis[j], E, d, params, device)
        V_s_approx = float(Vn[climb])
        # path quality: max perp force proxy = grad at climb
        print(f"  NEB: {M_IMAGES} images, climb idx {climb}, "
              f"Vs~{V_s_approx:.6f}", flush=True)

        # does path pass near another vacuum?
        near = []
        for k in range(N_NODES):
            if k in (i, j):
                continue
            dmin = min(float(np.linalg.norm(im - phis[k]))
                       for im in images)
            if dmin < 0.5:
                near.append((k, dmin))

        # saddle refinement from climbing image
        phi_s, V_s, gn_s = saddle_refine(
            images[climb], E, d, params, device)
        print(f"  saddle refine: Vs={V_s:.6f} "
              f"|grad|={gn_s:.2e}", flush=True)

        idx_info = full_hessian_index(phi_s, E, d, params,
                                      device)
        print(f"  Hessian index: neg={idx_info['neg']} "
              f"zero={idx_info['zero']} pos={idx_info['pos']}",
              flush=True)

        results.append({
            "pair": [i, j],
            "Vi": Vi, "Vj": Vj,
            "grads": [grads[i], grads[j]],
            "line_max": smax,
            "neb_climb_idx": climb,
            "Vs_approx": V_s_approx,
            "Vs_refined": V_s,
            "saddle_grad": gn_s,
            "saddle_phi": phi_s.tolist(),
            "hessian": {k: v for k, v in idx_info.items()
                        if k != "eigvals"},
            "near_other_vacua": near,
            "barrier_i_to_j": V_s - Vi,
            "barrier_j_to_i": V_s - Vj,
        })
        path_images[(i, j)] = images

        # save incrementally
        out = {"shard": shard,
               "results": results}
        with open(f"{SHARD_DIR}/shard{shard}.json", "w") as f:
            json.dump(out, f, indent=2)
        np.savez_compressed(
            f"{SHARD_DIR}/shard{shard}_paths.npz",
            **{f"pair_{a}_{b}": path_images[(a, b)]
               for (a, b) in path_images})

    print(f"\nshard {shard} done: {len(results)} pairs")


def merge():
    import glob
    allres = []
    for fn in sorted(glob.glob(f"{SHARD_DIR}/shard*.json")):
        allres += json.load(open(fn))["results"]
    allres.sort(key=lambda r: tuple(r["pair"]))
    with open("stage20_transition_network.json", "w") as f:
        json.dump({"pairs": allres}, f, indent=2)

    # saddle catalog
    saddles = []
    for r in allres:
        saddles.append({
            "pair": r["pair"], "Vs": r["Vs_refined"],
            "index": r["hessian"]["neg"],
            "grad": r["saddle_grad"],
            "barrier_i": r["barrier_i_to_j"],
            "barrier_j": r["barrier_j_to_i"]})
    with open("stage20_saddle_catalog.json", "w") as f:
        json.dump({"saddles": saddles}, f, indent=2)

    # barrier matrix (directed): rows = from, cols = to
    n_nodes = max(max(r["pair"]) for r in allres) + 1
    B = np.full((n_nodes, n_nodes), np.nan)
    for r in allres:
        i, j = r["pair"]
        B[i, j] = r["barrier_i_to_j"]
        B[j, i] = r["barrier_j_to_i"]
    np.save("stage20_barrier_matrix.npy", B)
    print(f"merged {len(allres)} pairs -> "
          f"stage20_transition_network.json, "
          f"stage20_saddle_catalog.json, "
          f"stage20_barrier_matrix.npy")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--nshards", type=int, default=1)
    ap.add_argument("--merge", action="store_true")
    args = ap.parse_args()

    torch.set_default_dtype(torch.float64)
    if args.merge:
        merge()
        return

    device = torch.device("cpu")
    run_shard(args.shard, args.nshards, device)


if __name__ == "__main__":
    main()
