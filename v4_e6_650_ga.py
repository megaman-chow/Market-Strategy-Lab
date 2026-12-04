"""Stage 20d — gentlest-ascent saddle verification.

For each pair's converged band, take the highest image and run
gentlest-ascent dynamics:

    dx = -grad V + 2 (grad V . v) v

where v = eigenvector of the lowest Hessian eigenvalue, refreshed
every REFRESH steps via dense autograd Hessian + eigh.

Converges to an index-1 saddle when started in its basin.
Final dense Hessian gives the index.

Usage:
    python v4_e6_650_ga.py --shard 0 --nshards 4
    python v4_e6_650_ga.py --merge
"""
import argparse
import glob
import json
import os
import numpy as np
import torch

import v4_e6_650_vacuum_search as vs
import v4_e6_650_boundedness as bnd

OUT_DIR = "stage20d_saddles"
MAX_STEPS = 120
REFRESH = 8
DT0 = 0.03
G_TOL = 1e-8


def V_batch(phi, E, d, params):
    M2, m1, m2, lams = params
    I2, I3a, I3b, Q = bnd.full_potential_ray(phi, E, d, params)
    return (M2 * I2 + m1 * I3a + m2 * I3b + Q).real


def grad_V(x, E, d, params, device):
    V = V_batch(x.unsqueeze(0), E, d, params)[0]
    g = torch.autograd.grad(V, x)[0]
    return V, g


def hessian_eig(x, E, d, params, device):
    def f(xx):
        return V_batch(xx.unsqueeze(0), E, d, params)[0]
    H = torch.autograd.functional.hessian(f, x.detach())
    Hn = (0.5 * (H + H.T)).detach().cpu().numpy()
    ev, U = np.linalg.eigh(Hn)
    return ev, U


def ga_saddle(x0, E, d, params, device, tag=""):
    x = torch.tensor(x0, dtype=torch.float64,
                     device=device, requires_grad=True)
    v = torch.zeros(650, dtype=torch.float64, device=device)
    v[0] = 1.0
    dt = DT0
    hist = []
    converged = False
    for it in range(MAX_STEPS):
        V, g = grad_V(x, E, d, params, device)
        gn = float(g.norm())
        Vn = float(V)
        if it % REFRESH == 0:
            ev, U = hessian_eig(x, E, d, params, device)
            vnp = U[:, 0]
            v = torch.tensor(vnp, dtype=torch.float64,
                             device=device)
            lam1 = float(ev[0])
            nneg = int((ev < -1e-5).sum())
        else:
            lam1, nneg = None, None
        gv = float((g * v).sum())
        dx = -g + 2.0 * gv * v
        dxn = float(dx.norm())
        if dxn > 0.2:
            dx = dx * (0.2 / dxn)
        with torch.no_grad():
            x = x + dt * dx
            x.requires_grad_(True)
        hist.append({"it": it, "V": Vn, "g": gn,
                     "lam1": lam1, "nneg": nneg})
        if it % 10 == 0 or gn < G_TOL:
            print(f"    [{tag}] it{it} V={Vn:.6f} |g|={gn:.1e} "
                  f"lam1={lam1 if lam1 is None else round(lam1,4)}",
                  flush=True)
        if gn < G_TOL:
            converged = True
            break
        # adapt dt: if |g| grew a lot, shrink
        if len(hist) >= 2:
            prev_g = hist[-2]["g"]
            if gn > prev_g * 1.5:
                dt *= 0.7
            elif gn < prev_g * 0.9:
                dt = min(dt * 1.2, 0.08)
    # final Hessian for index
    ev, U = hessian_eig(x, E, d, params, device)
    V, g = grad_V(x, E, d, params, device)
    return {
        "phi": x.detach().cpu().numpy(),
        "V": float(V), "grad": float(g.norm()),
        "converged": converged,
        "neg": int((ev < -1e-5).sum()),
        "zero": int((np.abs(ev) <= 1e-5).sum()),
        "pos": int((ev > 1e-5).sum()),
        "min_eig": float(ev[0]),
        "neg_eigs": ev[ev < -1e-5].tolist(),
        "history": hist,
    }


def run_shard(shard, nshards, device):
    os.makedirs(OUT_DIR, exist_ok=True)
    E_np, d_np = vs.load_artifacts()
    E = torch.tensor(E_np, dtype=torch.complex128, device=device)
    d = torch.tensor(d_np, dtype=torch.complex128, device=device)
    params = (vs.PARAMS["M2"], vs.PARAMS["m1"], vs.PARAMS["m2"],
              (vs.PARAMS["lam1"], vs.PARAMS["lam2"],
               vs.PARAMS["lam3"], vs.PARAMS["lam4"],
               vs.PARAMS["lam5"]))

    # all pairs from band paths
    jobs = []
    for fn in sorted(glob.glob("stage20b_shards/shard*_paths.npz")):
        pp = np.load(fn)
        for k in pp.files:
            a, b = k.replace("pair_", "").split("_")
            a, b = int(a), int(b)
            imgs = pp[k]
            # highest image = argmax V (recompute cheaply is costly;
            # band json has climb_idx)
            jobs.append(((a, b), imgs))
    # climb idx from band jsons
    climb = {}
    for fn in sorted(glob.glob("stage20b_shards/shard*.json")):
        for r in json.load(open(fn))["results"]:
            climb[tuple(r["pair"])] = r["climb_idx"]
    jobs = [j for j in jobs if j[0] in climb]
    jobs = jobs[shard::nshards]

    shard_fn = f"{OUT_DIR}/shard{shard}.json"
    results = []
    if os.path.exists(shard_fn):
        results = json.load(open(shard_fn))["results"]
    done = {tuple(r["pair"]) for r in results}
    jobs = [j for j in jobs if j[0] not in done]

    print(f"shard {shard}/{nshards}: {len(jobs)} pairs", flush=True)
    for (pair, imgs) in jobs:
        ci = climb[pair]
        x0 = imgs[ci]
        print(f"\n=== pair {pair} climb img {ci} ===", flush=True)
        res = ga_saddle(x0, E, d, params, device, tag=str(pair))
        res["pair"] = list(pair)
        res["Vs_band"] = None
        results.append(res)
        with open(shard_fn, "w") as f:
            json.dump({"results": results}, f)
        np.savez_compressed(
            f"{OUT_DIR}/pair_{pair[0]}_{pair[1]}.npz",
            phi=res["phi"], eigs=np.array(res["neg_eigs"]))
        print(f"  -> V={res['V']:.6f} |g|={res['grad']:.1e} "
              f"conv={res['converged']} neg={res['neg']} "
              f"zero={res['zero']}", flush=True)
    print(f"shard {shard} done", flush=True)


def merge():
    allres = []
    for fn in sorted(glob.glob(f"{OUT_DIR}/shard*.json")):
        allres += json.load(open(fn))["results"]
    allres.sort(key=lambda r: tuple(r["pair"]))
    with open("stage20d_saddles.json", "w") as f:
        json.dump({"results": allres}, f)
    nconv = sum(1 for r in allres if r["converged"])
    nidx1 = sum(1 for r in allres
                if r["converged"] and r["neg"] == 1)
    print(f"merged {len(allres)}: converged={nconv}, "
          f"index-1={nidx1}")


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
