"""Stage 20e — multi-start |grad V|^2 saddle hunt.

For the lowest-barrier pairs, generate perturbed starts around the
band climbing image (along lowest Hessian mode and path tangent),
minimize |grad V|^2 from each, keep stationary candidates, then
classify Hessian index and verify basin connectivity.

Usage: python v4_e6_650_saddle_hunt.py --shard 0 --nshards 4
"""
import argparse
import glob
import json
import os
import numpy as np
import torch

import v4_e6_650_vacuum_search as vs
import v4_e6_650_boundedness as bnd

OUT_DIR = "stage20e_saddles"
G_TOL = 1e-7


def V_batch(phi, E, d, params):
    M2, m1, m2, lams = params
    I2, I3a, I3b, Q = bnd.full_potential_ray(phi, E, d, params)
    return (M2 * I2 + m1 * I3a + m2 * I3b + Q).real


def grad_V(x, E, d, params, device):
    V = V_batch(x.unsqueeze(0), E, d, params)[0]
    g = torch.autograd.grad(V, x)[0]
    return V, g


def hessian_V(x, E, d, params, device):
    if not torch.is_tensor(x):
        x = torch.tensor(x, dtype=torch.float64, device=device)
    def f(xx):
        return V_batch(xx.unsqueeze(0), E, d, params)[0]
    H = torch.autograd.functional.hessian(f, x.detach())
    return (0.5 * (H + H.T)).detach().cpu().numpy()


def gn2_refine(x0, E, d, params, device, max_iter=200):
    """LBFGS on |grad V|^2 -> nearest stationary point."""
    phi = torch.tensor(x0, dtype=torch.float64,
                       device=device, requires_grad=True)
    opt = torch.optim.LBFGS(
        [phi], lr=0.3, max_iter=max_iter,
        tolerance_grad=1e-16, tolerance_change=1e-20,
        history_size=30, line_search_fn="strong_wolfe")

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
    except Exception:
        pass
    out = phi.detach().cpu().numpy()
    V, g = grad_V(torch.tensor(out, dtype=torch.float64,
                               device=device, requires_grad=True),
                  E, d, params, device)
    return out, float(V), float(g.norm())


def descend_to_min(x0, E, d, params, device, max_iter=300):
    """Plain LBFGS descent on V -> nearest minimum."""
    phi = torch.tensor(x0, dtype=torch.float64,
                       device=device, requires_grad=True)
    opt = torch.optim.LBFGS(
        [phi], lr=0.3, max_iter=max_iter,
        tolerance_grad=1e-16, tolerance_change=1e-20,
        history_size=30, line_search_fn="strong_wolfe")

    def closure():
        opt.zero_grad(set_to_none=True)
        V = V_batch(phi.unsqueeze(0), E, d, params)[0]
        g = torch.autograd.grad(V, phi)[0]
        phi.grad = g
        return V

    try:
        opt.step(closure)
    except Exception:
        pass
    out = phi.detach().cpu().numpy()
    V, g = grad_V(torch.tensor(out, dtype=torch.float64,
                               device=device, requires_grad=True),
                  E, d, params, device)
    return out, float(V), float(g.norm())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--nshards", type=int, default=1)
    args = ap.parse_args()
    torch.set_default_dtype(torch.float64)
    device = torch.device("cpu")
    os.makedirs(OUT_DIR, exist_ok=True)

    E_np, d_np = vs.load_artifacts()
    E = torch.tensor(E_np, dtype=torch.complex128, device=device)
    d = torch.tensor(d_np, dtype=torch.complex128, device=device)
    params = (vs.PARAMS["M2"], vs.PARAMS["m1"], vs.PARAMS["m2"],
              (vs.PARAMS["lam1"], vs.PARAMS["lam2"],
               vs.PARAMS["lam3"], vs.PARAMS["lam4"],
               vs.PARAMS["lam5"]))

    # vacuum energies for basin identification
    rep = json.load(open("stage184_refined_vacua.json"))
    vac_E = {e["cluster"]: e["energy_refined"] for e in rep}
    v9 = np.load("stage20_vacuum9.npz")
    vac_E[9] = float(v9["energy"])

    # lowest-barrier pairs by min directed barrier
    rows = []
    for fn in sorted(glob.glob("stage20b_shards/shard*.json")):
        rows += json.load(open(fn))["results"]
    for r in rows:
        r["min_bar"] = min(r["barrier_i_to_j"], r["barrier_j_to_i"])
    rows.sort(key=lambda r: r["min_bar"])
    TOP = 8
    sel = rows[:TOP]
    sel_pairs = [tuple(r["pair"]) for r in sel]
    sel = sel[args.shard::args.nshards]
    print(f"shard {args.shard}: pairs {[r['pair'] for r in sel]}",
          flush=True)

    # band paths + climb idx
    climb = {}
    paths = {}
    for fn in sorted(glob.glob("stage20b_shards/shard*.json")):
        for r in json.load(open(fn))["results"]:
            climb[tuple(r["pair"])] = r["climb_idx"]
    for fn in sorted(glob.glob("stage20b_shards/shard*_paths.npz")):
        pp = np.load(fn)
        for k in pp.files:
            a, b = k.replace("pair_", "").split("_")
            paths[(int(a), int(b))] = pp[k]

    results = []
    out_fn = f"{OUT_DIR}/shard{args.shard}.json"
    if os.path.exists(out_fn):
        results = json.load(open(out_fn))["results"]
    done = {tuple(r["pair"]) for r in results}

    for r in sel:
        pair = tuple(r["pair"])
        if pair in done:
            continue
        i, j = pair
        imgs = paths[pair]
        ci = climb[pair]
        x0 = imgs[ci]
        # path tangent at climb
        tang = imgs[min(ci + 1, len(imgs) - 1)] \
            - imgs[max(ci - 1, 0)]
        tang /= np.linalg.norm(tang) + 1e-12
        print(f"\n=== pair {pair} Vs_band={r['Vs_band']:.5f} ===",
              flush=True)

        # Hessian at climb image -> lowest eigenvector
        H0 = hessian_V(x0, E, d, params, device)
        ev0, U0 = np.linalg.eigh(H0)
        v1 = U0[:, 0]
        print(f"  climb |g| check, lowest eig={ev0[0]:.4f}",
              flush=True)

        # candidate starts
        starts = {"base": x0}
        for s in (-0.1, -0.05, 0.05, 0.1):
            starts[f"v1_{s}"] = x0 + s * v1
        for s in (-0.1, 0.1):
            starts[f"tan_{s}"] = x0 + s * tang
        starts["v1_big"] = x0 + 0.2 * v1

        cands = []
        for name, xs in starts.items():
            xc, Vc, gc = gn2_refine(xs, E, d, params, device)
            tag = f"{pair}:{name}"
            print(f"    {name}: V={Vc:.6f} |g|={gc:.1e}",
                  flush=True)
            if gc < 1e-5:
                cands.append((name, xc, Vc, gc))

        # dedupe candidates by energy
        cands.sort(key=lambda c: c[2])
        uniq = []
        for c in cands:
            if all(abs(c[2] - u[2]) > 1e-4 for u in uniq):
                uniq.append(c)

        # Hessian + basin check on unique stationary candidates
        best = None
        for name, xc, Vc, gc in uniq[:4]:
            H = hessian_V(xc, E, d, params, device)
            ev, U = np.linalg.eigh(H)
            nneg = int((ev < -1e-5).sum())
            nzero = int((np.abs(ev) <= 1e-5).sum())
            print(f"    cand {name}: V={Vc:.6f} neg={nneg} "
                  f"zero={nzero} min_eig={ev[0]:.4f}",
                  flush=True)
            # basin check: descend along +/- lowest mode
            basins = []
            if nneg >= 1:
                vneg = U[:, 0]
                for sgn in (-1, 1):
                    xs = xc + 0.05 * sgn * vneg
                    xm, Vm, gm = descend_to_min(
                        xs, E, d, params, device)
                    # nearest vacuum energy
                    kv = min(vac_E, key=lambda k: abs(Vm - vac_E[k]))
                    basins.append({"side": int(sgn),
                                   "V_min": Vm,
                                   "nearest_vac": int(kv),
                                   "dE": Vm - vac_E[kv]})
            rec = {"name": name, "V": Vc, "grad": gc,
                   "neg": nneg, "zero": nzero,
                   "min_eig": float(ev[0]),
                   "basins": basins}
            if best is None or (nneg == 1 and
                                (best["neg"] != 1 or Vc < best["V"])):
                best = rec
        res = {"pair": list(pair), "Vs_band": r["Vs_band"],
               "n_candidates": len(cands),
               "best": best,
               "all_candidates": [
                   {k: v for k, v in c.items() if k != "basins"}
                   for c in uniq[:4]]}
        results.append(res)
        with open(out_fn, "w") as f:
            json.dump({"results": results}, f, indent=2)
        # save best saddle phi if verified index-1
        if best and best["neg"] == 1:
            # find matching uniq entry
            for name, xc, Vc, gc in uniq[:4]:
                if name == best["name"]:
                    np.savez_compressed(
                        f"{OUT_DIR}/saddle_{pair[0]}_{pair[1]}.npz",
                        phi=xc, eigs=ev)
    print(f"shard {args.shard} done", flush=True)


if __name__ == "__main__":
    main()
