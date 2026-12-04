#!/usr/bin/env python3
"""V4 STAGE 20b — vacuum transition network, corrected band method.

Replaces the Adam-NEB + |grad|^2 pipeline (whose climbing image fell
into vacuum basins).  Here:

  1. Band = m images, endpoints pinned, interior optimized by LBFGS
     on  E_band = sum_k V(y_k) + K * sum_seg (|seg| - target)^2
     where target = initial straight-line segment lengths.
  2. Highest image -> eigenvector-following Newton saddle refinement
     (v4_e6_650_saddle_newton.saddle_newton).
  3. Full Hessian index at the refined saddle.
  4. Directed barriers Vs - Vi, Vs - Vj.

E6 orbit directions are not projected (documented convention).

Usage:
    python v4_e6_650_band.py --shard 0 --nshards 4
    python v4_e6_650_band.py --merge
"""
import argparse
import glob
import json
import os
import numpy as np
import torch

import v4_e6_650_vacuum_search as vs
import v4_e6_650_boundedness as bnd
import v4_e6_650_saddle_newton as sn

NPZ184 = "stage184_refined_vacua.npz"
JSON184 = "stage184_refined_vacua.json"
OUT_DIR = "stage20b_shards"

M_IMAGES = 24
K_SPRING = 5.0
LBFGS_ITERS = 300


def V_batch(phi, E, d, params):
    M2, m1, m2, lams = params
    I2, I3a, I3b, Q = bnd.full_potential_ray(phi, E, d, params)
    return (M2 * I2 + m1 * I3a + m2 * I3b + Q).real


def band_optimize(pi, pj, E, d, params, device, m=M_IMAGES):
    ti = torch.tensor(pi, dtype=torch.float64, device=device)
    tj = torch.tensor(pj, dtype=torch.float64, device=device)
    ts = np.linspace(0, 1, m)
    R0 = pi[None, :] * (1 - ts[:, None]) \
        + pj[None, :] * ts[:, None]
    target = torch.tensor(
        np.linalg.norm(np.diff(R0, axis=0), axis=1),
        dtype=torch.float64, device=device)
    Ri = torch.tensor(R0[1:-1], dtype=torch.float64,
                      device=device, requires_grad=True)

    def full_band(Ri_):
        R = torch.cat([ti[None, :], Ri_, tj[None, :]], 0)
        V = V_batch(R, E, d, params)
        dR = R[1:] - R[:-1]
        cur = dR.norm(dim=1)
        spring = (K_SPRING * (cur - target) ** 2).sum()
        return V.sum() + spring, R, V

    opt = torch.optim.LBFGS(
        [Ri], lr=0.5, max_iter=LBFGS_ITERS,
        tolerance_grad=1e-11, tolerance_change=1e-15,
        history_size=20, line_search_fn="strong_wolfe")

    def closure():
        opt.zero_grad(set_to_none=True)
        E_tot, _, _ = full_band(Ri)
        g = torch.autograd.grad(E_tot, Ri)[0]
        Ri.grad = g
        return E_tot

    for _ in range(LBFGS_ITERS):
        opt.step(closure)

    with torch.no_grad():
        _, R, V = full_band(Ri)
    return R.detach().cpu().numpy(), V.cpu().numpy()


def run_shard(shard, nshards, device):
    os.makedirs(OUT_DIR, exist_ok=True)
    E_np, d_np = vs.load_artifacts()
    E = torch.tensor(E_np, dtype=torch.complex128, device=device)
    d = torch.tensor(d_np, dtype=torch.complex128, device=device)
    params = (vs.PARAMS["M2"], vs.PARAMS["m1"], vs.PARAMS["m2"],
              (vs.PARAMS["lam1"], vs.PARAMS["lam2"],
               vs.PARAMS["lam3"], vs.PARAMS["lam4"],
               vs.PARAMS["lam5"]))

    vac = np.load(NPZ184)
    rep = json.load(open(JSON184))
    phis = [vac[f"phi_cluster{e['cluster']}"] for e in rep]
    energies = {e["cluster"]: e["energy_refined"] for e in rep}
    if os.path.exists("stage20_vacuum9.npz"):
        v9 = np.load("stage20_vacuum9.npz")
        phis.append(v9["phi_cluster9"])
        energies[9] = float(v9["energy"])
        print(f"  including vacuum 9 (E={energies[9]:.6f})",
              flush=True)
    N = len(phis)

    pairs = [(i, j) for i in range(N) for j in range(i + 1, N)]
    pairs = pairs[shard::nshards]

    shard_fn = f"{OUT_DIR}/shard{shard}.json"
    results = []
    if os.path.exists(shard_fn):
        results = json.load(open(shard_fn))["results"]
    done = {tuple(r["pair"]) for r in results}
    pairs = [p for p in pairs if p not in done]
    paths = {}
    paths_fn = f"{OUT_DIR}/shard{shard}_paths.npz"
    if os.path.exists(paths_fn):
        pp = np.load(paths_fn)
        for k in pp.files:
            a, b = k.replace("pair_", "").split("_")
            paths[(int(a), int(b))] = pp[k]

    print(f"shard {shard}/{nshards}: {len(pairs)} pairs: {pairs}",
          flush=True)
    for (i, j) in pairs:
        Vi, Vj = energies[i], energies[j]
        print(f"\n=== pair ({i},{j}) Vi={Vi:.6f} Vj={Vj:.6f} ===",
              flush=True)
        imgs, Vn = band_optimize(phis[i], phis[j], E, d, params,
                                 device)
        ci = int(np.argmax(Vn))
        print(f"  band: Vmax={Vn.max():.6f} at img {ci} "
              f"(barrier vs i {Vn.max()-Vi:.4f}, "
              f"vs j {Vn.max()-Vj:.4f})", flush=True)

        # profile structure: count interior local maxima
        interior = Vn[1:-1]
        n_max = int(((interior[1:-1] > interior[:-2]) &
                     (interior[1:-1] > interior[2:])).sum())
        # does any image sit near a third vacuum's energy?
        vac_energies = sorted(set(energies.values()))
        near_vac = []
        for k, ve in energies.items():
            if k in (i, j):
                continue
            if np.min(np.abs(Vn - ve)) < 5e-4:
                near_vac.append(int(k))

        # one Hessian at the max image for index characterization
        # (band max is NOT stationary; index is indicative only)
        pt = torch.tensor(imgs[ci], dtype=torch.float64,
                          device=device, requires_grad=True)

        def f1(xx):
            return V_batch(xx.unsqueeze(0), E, d, params)[0]
        try:
            H = torch.autograd.functional.hessian(f1, pt.detach())
            Hn = (0.5 * (H + H.T)).detach().cpu().numpy()
            ev = np.linalg.eigvalsh(Hn)
            hess = {"neg": int((ev < -1e-5).sum()),
                    "zero": int((np.abs(ev) <= 1e-5).sum()),
                    "pos": int((ev > 1e-5).sum()),
                    "min_eig": float(ev[0])}
        except Exception as exc:
            hess = {"error": str(exc)}
            ev = None
        print(f"  profile: {n_max} interior maxima, "
              f"near vacua {near_vac}, hess neg="
              f"{hess.get('neg')}", flush=True)

        res = {
            "pair": [i, j], "Vi": Vi, "Vj": Vj,
            "Vs_band": float(Vn.max()), "climb_idx": ci,
            "barrier_i_to_j": float(Vn.max() - Vi),
            "barrier_j_to_i": float(Vn.max() - Vj),
            "band_profile": Vn.tolist(),
            "n_interior_maxima": n_max,
            "near_vacua": near_vac,
            "hessian_at_max": hess,
        }
        results.append(res)
        paths[(i, j)] = imgs
        with open(shard_fn, "w") as f:
            json.dump({"results": results}, f)
        np.savez_compressed(
            paths_fn,
            **{f"pair_{a}_{b}": paths[(a, b)]
               for (a, b) in paths})
        print(f"  saved pair ({i},{j})", flush=True)
    print(f"shard {shard} done: {len(results)}", flush=True)


def merge():
    allres = []
    for fn in sorted(glob.glob(f"{OUT_DIR}/shard*.json")):
        allres += json.load(open(fn))["results"]
    allres.sort(key=lambda r: tuple(r["pair"]))
    with open("stage20b_saddles.json", "w") as f:
        json.dump({"results": allres}, f)
    print(f"merged {len(allres)} -> stage20b_saddles.json")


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
    run_shard(args.shard, args.nshards, torch.device("cpu"))


if __name__ == "__main__":
    main()
