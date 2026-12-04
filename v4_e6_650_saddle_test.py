"""Gentlest-ascent saddle refinement test on one NEB climbing image.

Dynamics: x_dot = -grad V + 2 (grad V . v) v, where v = lowest
Hessian eigenvector (index-1 saddle seeker). v updated every K steps
via eigsh on Hessian matvecs.
"""
import json
import numpy as np
import torch
from scipy.sparse.linalg import LinearOperator, eigsh

import v4_e6_650_vacuum_search as vs
import v4_e6_650_boundedness as bnd


def V_batch(phi, E, d, params):
    M2, m1, m2, lams = params
    I2, I3a, I3b, Q = bnd.full_potential_ray(phi, E, d, params)
    return (M2 * I2 + m1 * I3a + m2 * I3b + Q).real


def main():
    torch.set_default_dtype(torch.float64)
    device = torch.device("cpu")
    E_np, d_np = vs.load_artifacts()
    E = torch.tensor(E_np, dtype=torch.complex128, device=device)
    d = torch.tensor(d_np, dtype=torch.complex128, device=device)
    params = (vs.PARAMS["M2"], vs.PARAMS["m1"], vs.PARAMS["m2"],
              (vs.PARAMS["lam1"], vs.PARAMS["lam2"], vs.PARAMS["lam3"],
               vs.PARAMS["lam4"], vs.PARAMS["lam5"]))

    # take pair (0,1) climbing image from saved path
    pp = np.load("stage20_shards/shard0_paths.npz")
    imgs = pp["pair_0_1"]
    # climbing image = highest V image; recompute energies
    pt = torch.tensor(imgs, dtype=torch.float64, device=device)
    with torch.no_grad():
        Vs = V_batch(pt, E, d, params).cpu().numpy()
    ci = int(np.argmax(Vs))
    x = torch.tensor(imgs[ci], dtype=torch.float64,
                     device=device, requires_grad=True)
    print(f"start: image {ci}, V={Vs[ci]:.6f}")

    def grad_V(x):
        V = V_batch(x.unsqueeze(0), E, d, params)[0]
        return V, torch.autograd.grad(V, x)[0]

    def hvp(x, v):
        # Hessian-vector product via double backward
        V = V_batch(x.unsqueeze(0), E, d, params)[0]
        g = torch.autograd.grad(V, x, create_graph=True)[0]
        return torch.autograd.grad((g * v).sum(), x)[0]

    def lowest_eigvec(x):
        n = 650
        xv = x.detach()

        def mv(vnp):
            vt = torch.tensor(vnp, dtype=torch.float64,
                              device=device)
            with torch.enable_grad():
                xv2 = xv.detach().clone().requires_grad_(True)
                out = hvp(xv2, vt)
            return out.detach().cpu().numpy()

        H = LinearOperator((n, n), matvec=mv)
        evals, evecs = eigsh(H, k=1, which="SA",
                             tol=1e-6, maxiter=300)
        v = evecs[:, 0]
        return float(evals[0]), v

    v = np.zeros(650); v[0] = 1.0
    dt = 0.02
    for it in range(400):
        V, g = grad_V(x)
        gn = float(g.norm())
        if it % 20 == 0:
            lam, vnp = lowest_eigvec(x)
            v = torch.tensor(vnp, dtype=torch.float64,
                             device=device)
            print(f"it {it}: V={float(V):.6f} |g|={gn:.2e} "
                  f"lowest eig={lam:.4f}", flush=True)
        gv = float((g * v).sum())
        dx = -g + 2.0 * gv * v
        dxn = float(dx.norm())
        if dxn > 0.5:
            dx = dx * (0.5 / dxn)
        with torch.no_grad():
            x = x + dt * dx
            x.requires_grad_(True)
        if gn < 1e-9:
            break

    V, g = grad_V(x)
    print(f"final: V={float(V):.6f} |g|={float(g.norm()):.2e}")
    np.save("stage20_test_saddle.npy", x.detach().cpu().numpy())


if __name__ == "__main__":
    main()
