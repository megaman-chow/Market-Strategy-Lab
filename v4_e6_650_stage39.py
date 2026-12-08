"""
Stage 39 - Self-consistent RG vacuum tracking.

Stage 38 showed old vacuum POINTS cease to be minima under running
couplings - but the physical question is whether stationary branches
persist/move/cross.  Here we continue each of the 10 vacuum branches
through ln(mu^2) using the Stage-37 derived betas:

    g_a(mu) = g_a0 + beta_a * ln(mu^2/mu0^2)

At each scale we solve  grad V(phi; g(mu)) = 0  by damped Newton with
Hessian-vector products (CG solve - no dense 650x650 Hessian).

Track per branch per scale:
  - converged stationary point (|grad| < tol)
  - V_eff value
  - smallest Hessian eigenvalue via eigsh on HVP LinearOperator
    (stability diagnostic; Goldstone zeros expected ~ orbit dim)

Crossings: DeltaE_k(mu) = V_k - V_0 among CONVERGED stationary points.

Outputs: stage39_vacuum_tracking.json, stage39_summary.txt
"""
import json
import numpy as np
import torch
from scipy.optimize import minimize
from scipy.sparse.linalg import LinearOperator, eigsh, cg

torch.set_default_dtype(torch.float64)
DEV = torch.device('cpu')

G0 = np.array([-1.0, 0.5, 1.0, 0.15, 0.2, 0.2, 0.2, 0.15])
MU0SQ = 1.0
# downward scan (toward stage38 breakdown) + a little upward
MU_GRID = [1.0, 0.8, 0.63, 0.5, 0.4, 0.32, 0.25, 0.2]
GRAD_TOL = 1e-7
OUT_JSON = 'stage39_vacuum_tracking.json'
OUT_TXT = 'stage39_summary.txt'

# ---------- potential machinery ----------
import v4_e6_650_hessian as H
E_np = np.load('e6_basis_650.npy')
E_t = torch.tensor(E_np, dtype=torch.complex128)
d_t = H.build_d_tensor()

def make_pot(g):
    return H.make_torch_potential(d_t, [g[0], g[1], g[2], list(g[3:])])

def grad_np(pot, phi):
    c = torch.tensor(phi, dtype=torch.float64, requires_grad=True)
    V = pot(c, E_t)
    g = torch.autograd.grad(V, c)[0]
    return float(V.detach()), g.detach().numpy()

def hvp(pot, phi, v):
    c = torch.tensor(phi, dtype=torch.float64, requires_grad=True)
    vt = torch.tensor(v, dtype=torch.float64)
    g = torch.autograd.grad(pot(c, E_t), c, create_graph=True)[0]
    return torch.autograd.grad(g, c, grad_outputs=vt)[0].numpy()

def newton_solve(pot, phi0, max_it=30):
    """Damped Newton on grad V = 0 using CG for the Newton step."""
    phi = phi0.copy()
    for it in range(max_it):
        V, g = grad_np(pot, phi)
        gn = np.linalg.norm(g)
        if gn < GRAD_TOL:
            return phi, V, gn, it, True
        # Newton step: solve H d = -g via CG on HVP operator
        LO = LinearOperator((650, 650), matvec=lambda v: hvp(pot, phi, v))
        d, info = cg(LO, -g, rtol=1e-5, maxiter=80)
        # damped line search on |grad|
        step = 1.0
        for _ in range(20):
            pn = phi + step * d
            _, gn2 = grad_np(pot, pn)
            if np.linalg.norm(gn2) < gn:
                break
            step *= 0.5
        phi = phi + step * d
    _, g = grad_np(pot, phi)
    return phi, V, np.linalg.norm(g), max_it, np.linalg.norm(g) < 1e-5

def eig_diag(pot, phi):
    """Exact eigen diagnostics via dense Hessian (avoids ARPACK/OMP clash)."""
    from v4_e6_650_refine import hessian_np
    Hm = hessian_np(lambda x: pot(x, E_t), phi, DEV)
    ev = np.linalg.eigvalsh(0.5 * (Hm + Hm.T))
    n_neg = int(np.sum(ev < -1e-4))
    pos = ev[ev > 1e-3]
    min_pos = float(np.min(pos)) if len(pos) else float('nan')
    return n_neg, min_pos

# ---------- load betas, vacua ----------
d37 = json.load(open('stage37_beta_functions.json'))
PNAMES = ['M2', 'm1', 'm2', 'l1', 'l2', 'l3', 'l4', 'l5']
beta = np.array([d37['vacua_plus_random']['beta_trunc'][p] for p in PNAMES])

d184 = np.load('stage184_refined_vacua.npz')
branches = [d184[f'phi_cluster{k}'].copy() for k in range(9)]
branches.append(np.load('stage20_vacuum9.npz')['phi_cluster9'].copy())

# ---------- continuation ----------
print('[1/2] RG vacuum tracking ...', flush=True)
tracking = {str(mu): [] for mu in MU_GRID}
for k, phi0 in enumerate(branches):
    phi = phi0.copy()
    for mu2 in MU_GRID:
        t = np.log(mu2 / MU0SQ)
        g = G0 + beta * t
        pot = make_pot(g)
        phi, V, gn, nit, ok = newton_solve(pot, phi)
        tracking[str(mu2)].append({
            'vac': k, 'converged': bool(ok), 'grad': float(gn),
            'V': float(V), 'iters': nit,
            'phi': phi.tolist()})
        print(f'  vac{k} mu2={mu2}: grad={gn:.2e} V={V:.4f} '
              f'{"OK" if ok else "FAIL"}', flush=True)
        if not ok:
            break   # branch died; stop tracking it
    print(f'branch {k} done', flush=True)

# save tracking BEFORE diagnostics so a crash can't lose it
json.dump({'method': 'continuation Newton via HVP-CG; g(mu)=g0+beta*ln(mu2)',
           'beta': dict(zip(PNAMES, beta.tolist())),
           'mu_grid': MU_GRID, 'grad_tol': GRAD_TOL,
           'tracking': tracking},
          open(OUT_JSON, 'w'))
print('tracking saved', flush=True)

# ---------- diagnostics at each scale ----------
print('[2/2] stability diagnostics ...', flush=True)
for mu2 in MU_GRID:
    t = np.log(mu2 / MU0SQ)
    g = G0 + beta * t
    pot = make_pot(g)
    conv = [r for r in tracking[str(mu2)] if r['converged']]
    if not conv:
        continue
    # energies relative to vac0 branch IF it converged
    e0 = next((r['V'] for r in conv if r['vac'] == 0), None)
    for r in conv:
        n_neg, min_pos = eig_diag(pot, np.array(r['phi']))
        r['n_negative'] = n_neg
        r['min_pos_eig'] = min_pos
        r['dE_vs_vac0'] = (r['V'] - e0) if e0 is not None else None
    # save phi only for converged points to keep JSON manageable? keep all.

# re-dump with diagnostics attached
json.dump({'method': 'continuation Newton via HVP-CG; g(mu)=g0+beta*ln(mu2)',
           'beta': dict(zip(PNAMES, beta.tolist())),
           'mu_grid': MU_GRID, 'grad_tol': GRAD_TOL,
           'tracking': tracking},
          open(OUT_JSON, 'w'))

with open(OUT_TXT, 'w') as f:
    f.write('STAGE 39 - RG VACUUM TRACKING\n' + '=' * 50 + '\n')
    f.write('g(mu)=g0+beta ln(mu2); Newton continuation per branch.\n\n')
    for mu2 in MU_GRID:
        f.write(f'mu2={mu2}:\n')
        for r in tracking[str(mu2)]:
            if r['converged']:
                f.write(f"  vac{r['vac']}: V={r['V']:.4f} "
                        f"dE0={r.get('dE_vs_vac0')} "
                        f"nneg={r.get('n_negative')} "
                        f"minpos={r.get('min_pos_eig')} "
                        f"n_it={r['iters']}\n")
            else:
                f.write(f"  vac{r['vac']}: FAILED grad={r['grad']:.2e}\n")
        f.write('\n')
print('DONE')
