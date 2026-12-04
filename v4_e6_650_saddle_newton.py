"""Stage 20b — eigenvector-following Newton saddle refinement.

For each pair's NEB climbing image, iterate:
  1. g = grad V, H = dense Hessian (autograd), eigh.
  2. If |g| < tol: converged.
  3. Modified Hessian H' = H - 2*sum_{lambda_i<0} lambda_i v_i v_i^T
     (flips negative curvature -> positive definite).
  4. delta = -H'^{-1} g  (trust-region capped), line search on |g|.

Converges to a stationary point; Hessian index recorded at the end.
Targets index-1 saddles but records whatever index it lands on.
"""
import json
import os
import numpy as np
import torch

import v4_e6_650_vacuum_search as vs
import v4_e6_650_boundedness as bnd

OUT_DIR = "stage20b_saddles"
G_TOL = 1e-9
MAX_IT = 10


def V_batch(phi, E, d, params):
    M2, m1, m2, lams = params
    I2, I3a, I3b, Q = bnd.full_potential_ray(phi, E, d, params)
    return (M2 * I2 + m1 * I3a + m2 * I3b + Q).real


def grad_V(x, E, d, params, device):
    V = V_batch(x.unsqueeze(0), E, d, params)[0]
    g = torch.autograd.grad(V, x)[0]
    return V, g


def hessian_V(x, E, d, params, device):
    def f(xx):
        return V_batch(xx.unsqueeze(0), E, d, params)[0]
    H = torch.autograd.functional.hessian(
        f, x.detach())
    return (0.5 * (H + H.T)).detach().cpu().numpy()


def saddle_newton(x0, E, d, params, device, tag=""):
    x = torch.tensor(x0, dtype=torch.float64,
                     device=device, requires_grad=True)
    hist = []
    for it in range(MAX_IT):
        V, g = grad_V(x, E, d, params, device)
        gn = float(g.norm())
        Vn = float(V)
        hist.append({"it": it, "V": Vn, "grad": gn})
        print(f"    [{tag}] it{it} V={Vn:.8f} |g|={gn:.2e}",
              flush=True)
        if gn < G_TOL:
            break
        H = hessian_V(x, E, d, params, device)
        ev, U = np.linalg.eigh(H)
        # flip negative eigenvalues
        flip = ev < -1e-8
        D = np.abs(ev)
        Hp = (U * D) @ U.T
        gnp = g.detach().cpu().numpy()
        try:
            delta = -np.linalg.solve(Hp, gnp)
        except np.linalg.LinAlgError:
            delta = -np.linalg.lstsq(Hp, gnp, rcond=None)[0]
        dn = float(np.linalg.norm(delta))
        if dn > 0.3:
            delta *= 0.3 / dn
        # backtracking line search on |grad|
        t = 1.0
        accepted = False
        for _ in range(12):
            xn = x.detach().cpu().numpy() + t * delta
            xt = torch.tensor(xn, dtype=torch.float64,
                              device=device, requires_grad=True)
            try:
                _, gnew = grad_V(xt, E, d, params, device)
                if float(gnew.norm()) < gn:
                    x = xt
                    accepted = True
                    break
            except Exception:
                pass
            t *= 0.5
        if not accepted:
            print(f"    [{tag}] line search failed", flush=True)
            break
    V, g = grad_V(x, E, d, params, device)
    H = hessian_V(x, E, d, params, device)
    ev = np.linalg.eigvalsh(H)
    return {
        "phi": x.detach().cpu().numpy(),
        "V": float(V), "grad": float(g.norm()),
        "hessian_eigs": ev,
        "neg": int((ev < -1e-5).sum()),
        "zero": int((np.abs(ev) <= 1e-5).sum()),
        "pos": int((ev > 1e-5).sum()),
        "history": hist,
    }


def main():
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

    # gather all climbing images from shard paths
    import glob
    jobs = []
    for fn in sorted(glob.glob("stage20_shards/shard*_paths.npz")):
        pp = np.load(fn)
        for k in pp.files:
            a, b = k.replace("pair_", "").split("_")
            imgs = pp[k]
            pt = torch.tensor(imgs, dtype=torch.float64,
                              device=device)
            with torch.no_grad():
                Vs = V_batch(pt, E, d, params).cpu().numpy()
            ci = int(np.argmax(Vs))
            jobs.append(((int(a), int(b)), imgs[ci],
                         float(Vs[ci])))

    done = set()
    out_fn = f"{OUT_DIR}/saddles.json"
    if os.path.exists(out_fn):
        prev = json.load(open(out_fn))["results"]
        done = {tuple(r["pair"]) for r in prev}
        results = prev
    else:
        results = []

    todo = [j for j in jobs if j[0] not in done]
    print(f"{len(jobs)} climbing images, {len(todo)} to refine")
    for (pair, x0, v0) in todo:
        print(f"\n=== pair {pair} climb V={v0:.6f} ===", flush=True)
        res = saddle_newton(x0, E, d, params, device,
                            tag=f"{pair}")
        res["pair"] = list(pair)
        res["Vs_approx"] = v0
        results.append(res)
        with open(out_fn, "w") as f:
            json.dump({"results": results}, f)
        np.savez_compressed(
            f"{OUT_DIR}/pair_{pair[0]}_{pair[1]}.npz",
            phi=res["phi"], eigs=res["hessian_eigs"])
    print("done")


if __name__ == "__main__":
    main()
