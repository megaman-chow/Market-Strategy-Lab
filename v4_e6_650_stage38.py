"""
Stage 38 - RG-improved effective potential and vacuum re-ranking.

Stage 37 derived one-loop betas beta_a = dg_a/d ln(mu^2) (CW scheme,
scalar sector).  Here we run the couplings:

    g_a(mu) = g_a0 + beta_a * ln(mu^2/mu0^2)

and recompute, at each mu:
  - tree-level vacuum energies  V_tree = sum_a g_a(mu) I_a(vev_k)
    (I_a from stage34 A-matrix rows - exact, no re-evaluation needed)
  - scalar CW shifts from Hessian eigenvalues of the RUNNING potential
    (vacuum positions held fixed at benchmark - their shift is a
    higher-order effect; documented)

Gauge/fermion loops omitted in this pass (their running not derived).

Goal: does vac0's preference become mu-independent under RG
improvement?  Compare ranking vs the frozen-coupling stage33/35
result.

Outputs: stage38_rg_improved.json, stage38_summary.txt
"""
import json
import numpy as np
import torch

import v4_e6_650_hessian as H
from v4_e6_650_refine import hessian_np

torch.set_default_dtype(torch.float64)

G0 = np.array([-1.0, 0.5, 1.0, 0.15, 0.2, 0.2, 0.2, 0.15])
MU0SQ = 1.0
MU_GRID = [0.3, 1.0, 3.0]
OUT_JSON = 'stage38_rg_improved.json'
OUT_TXT = 'stage38_summary.txt'

# ---------- inputs ----------
d37 = json.load(open('stage37_beta_functions.json'))
beta = np.array([d37['vacua_plus_random']['beta_trunc'][p]
                 for p in ['M2', 'm1', 'm2', 'l1', 'l2', 'l3', 'l4', 'l5']])
d34 = json.load(open('stage34_rg_consistency.json'))
A = np.array(d34['A_matrix'])                    # I_a(vev_k), (10,8)

d184 = np.load('stage184_refined_vacua.npz')
vacs = [d184[f'phi_cluster{k}'] for k in range(9)]
vacs.append(np.load('stage20_vacuum9.npz')['phi_cluster9'])

E_np = np.load('e6_basis_650.npy')
d_t = H.build_d_tensor()
E_t = torch.tensor(E_np, dtype=torch.complex128)

def make_pot(g):
    return H.make_torch_potential(d_t, [g[0], g[1], g[2], list(g[3:])])

def pos_eigs(pot, phi):
    Hm = hessian_np(lambda x: pot(x, E_t), phi, torch.device('cpu'))
    ev = np.linalg.eigvalsh(0.5 * (Hm + Hm.T))
    return ev[ev > 1e-8]

def cw_scalar(lam2, mu2):
    lam2 = np.asarray(lam2)
    return float(np.sum(lam2**2 * (np.log(lam2 / mu2) - 1.5))
                 / (64 * np.pi**2))

results = {}
for mu2 in MU_GRID:
    t = np.log(mu2 / MU0SQ)
    g = G0 + beta * t
    pot = make_pot(g)
    print(f'mu2={mu2}: g={np.round(g,4)}', flush=True)
    E = {}
    for k in range(10):
        vtree = float(A[k] @ g)
        pos = pos_eigs(pot, vacs[k])
        E[k] = vtree + cw_scalar(pos, mu2)
        print(f'  vac{k}: Vtree={vtree:.4f} npos={len(pos)}', flush=True)
    order = sorted(E, key=E.get)
    results[str(mu2)] = {
        'g_running': g.tolist(),
        'energies': E,
        'vac0_rank': order.index(0) + 1,
        'min_vac': order[0],
        'gap_runner_up': min(E[k] - E[0] for k in range(1, 10)),
    }
    print(f'  -> vac0 rank {results[str(mu2)]["vac0_rank"]}, '
          f'min vac {order[0]}', flush=True)

ranks = [results[str(m)]['vac0_rank'] for m in MU_GRID]
out = {
 'method': 'g(mu)=g0+beta ln(mu2/mu0^2); scalar CW recomputed at running '
           'couplings; vacuum positions fixed; gauge/fermion loops omitted',
 'beta_source': 'stage37 vacua_plus_random truncated solution (full rank)',
 'mu0_sq': MU0SQ, 'mu_grid': MU_GRID,
 'vac0_ranks': ranks,
 'results': results,
 'caveats': [
   'vacuum positions not re-minimized at running couplings (higher order)',
   'gauge/fermion sectors not RG-improved',
   'CW scheme betas; perturbative running assumed small over grid'],
}
json.dump(out, open(OUT_JSON, 'w'), indent=2)

with open(OUT_TXT, 'w') as f:
    f.write('STAGE 38 - RG-IMPROVED EFFECTIVE POTENTIAL\n' + '=' * 55 + '\n')
    f.write('beta (dg/dlnmu^2): ' +
            ' '.join(f'{p}={b:+.3f}' for p, b in
                     zip(['M2','m1','m2','l1','l2','l3','l4','l5'], beta)) + '\n\n')
    for m in MU_GRID:
        r = results[str(m)]
        f.write(f'mu2={m}: vac0 rank {r["vac0_rank"]}, '
                f'min vac {r["min_vac"]}, gap {r["gap_runner_up"]:+.4f}\n')
    f.write('\nSee stage38_rg_improved.json\n')
print(json.dumps({'vac0_ranks': ranks}, indent=2))
