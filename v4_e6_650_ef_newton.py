"""Stage 20f — eigenvector-following Newton for index-1 saddles.

At each iteration: g, H, eigh. Flip ONLY the lowest eigenvalue
(lambda1 -> -lambda1) in the Newton metric, keep all others.
Step delta = -H'^{-1} g via eigenbasis, trust-region capped,
backtracking line search on |grad V|.

Near an index-1 saddle H' is positive definite -> clean convergence.
Far away, remaining negative modes repel the iterate from minima.
"""
import json
import numpy as np
import torch

import v4_e6_650_vacuum_search as vs
import v4_e6_650_boundedness as bnd


def V_batch(phi, E, d, params):
    M2, m1, m2, lams = params
    I2, I3a, I3b, Q = bnd.full_potential_ray(phi, E, d, params)
    return (M2 * I2 + m1 * I3a + m2 * I3b + Q).real


def grad_V(x, E, d, params, device):
    xt = torch.as_tensor(x, dtype=torch.float64,
                         device=device).requires_grad_(True)
    V = V_batch(xt.unsqueeze(0), E, d, params)[0]
    g = torch.autograd.grad(V, xt)[0]
    return float(V), g.detach().cpu().numpy()


def hessian_V(x, E, d, params, device):
    xt = torch.as_tensor(x, dtype=torch.float64,
                         device=device)

    def f(xx):
        return V_batch(xx.unsqueeze(0), E, d, params)[0]
    H = torch.autograd.functional.hessian(f, xt)
    return (0.5 * (H + H.T)).detach().cpu().numpy()


def ef_newton(x0, E, d, params, device, max_iter=12, tag=""):
    x = np.array(x0, dtype=np.float64)
    hist = []
    for it in range(max_iter):
        V, g = grad_V(x, E, d, params, device)
        gn = float(np.linalg.norm(g))
        hist.append({"it": it, "V": V, "g": gn})
        print(f"    [{tag}] it{it} V={V:.7f} |g|={gn:.2e}",
              flush=True)
        if gn < 1e-10:
            break
        H = hessian_V(x, E, d, params, device)
        ev, U = np.linalg.eigh(H)
        # flip lowest eigenvalue only
        lp = ev.copy()
        lp[0] = -lp[0] if lp[0] < 0 else lp[0]
        # if lowest is already positive, flip nothing (unlikely)
        gU = U.T @ g
        # regularize tiny pivots
        piv = np.where(np.abs(lp) < 1e-6, np.sign(lp) * 1e-6
                       + (lp == 0) * 1e-6, lp)
        piv = np.where(np.abs(piv) < 1e-8, 1e-8, piv)
        delta = -(U @ (gU / piv))
        dn = float(np.linalg.norm(delta))
        if dn > 0.2:
            delta *= 0.2 / dn
        # backtracking on |g|
        t = 1.0
        ok = False
        for _ in range(10):
            xn = x + t * delta
            try:
                _, gn2 = grad_V(xn, E, d, params, device)
                if np.linalg.norm(gn2) < gn:
                    x = xn
                    ok = True
                    break
            except Exception:
                pass
            t *= 0.5
        if not ok:
            print(f"    [{tag}] line search failed", flush=True)
            break
    V, g = grad_V(x, E, d, params, device)
    H = hessian_V(x, E, d, params, device)
    ev = np.linalg.eigvalsh(H)
    return {"phi": x, "V": V, "grad": float(np.linalg.norm(g)),
            "neg": int((ev < -1e-5).sum()),
            "zero": int((np.abs(ev) <= 1e-5).sum()),
            "min_eig": float(ev[0]), "history": hist}


if __name__ == "__main__":
    import sys, glob
    torch.set_default_dtype(torch.float64)
    device = torch.device("cpu")
    E_np, d_np = vs.load_artifacts()
    E = torch.tensor(E_np, dtype=torch.complex128, device=device)
    d = torch.tensor(d_np, dtype=torch.complex128, device=device)
    params = (vs.PARAMS["M2"], vs.PARAMS["m1"], vs.PARAMS["m2"],
              (vs.PARAMS["lam1"], vs.PARAMS["lam2"],
               vs.PARAMS["lam3"], vs.PARAMS["lam4"],
               vs.PARAMS["lam5"]))
    pair = tuple(int(v) for v in sys.argv[1].split(",")) \
        if len(sys.argv) > 1 else (2, 8)
    climb = {}
    for fn in glob.glob("stage20b_shards/shard*.json"):
        for r in json.load(open(fn))["results"]:
            climb[tuple(r["pair"])] = r["climb_idx"]
    for fn in glob.glob("stage20b_shards/shard*_paths.npz"):
        pp = np.load(fn)
        for k in pp.files:
            a, b = k.replace("pair_", "").split("_")
            if (int(a), int(b)) == pair:
                imgs = pp[k]
    ci = climb[pair]
    print(f"pair {pair} climb img {ci}")
    res = ef_newton(imgs[ci], E, d, params, device,
                    tag=f"{pair}")
    print("FINAL", res["V"], res["grad"], "neg",
          res["neg"], "zero", res["zero"])
    np.savez(f"/tmp/saddle_test.npz", phi=res["phi"])
