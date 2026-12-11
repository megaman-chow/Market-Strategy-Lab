"""Stage 43b - extended one-loop invariant closure test.

Stage37 found Tr[H(phi)^2] in span of 8 invariants with max relres
3.4e-4 at 8 random points. This stage enlarges the sample:
24 random configs x 3 amplitudes, plus vacua rows.

Outputs appended to stage43_invariant_closure_audit.json
"""
import json
import numpy as np
import torch

import v4_e6_650_hessian as H
import v4_e6_650_vacuum_search as vs
from v4_e6_650_refine import hessian_np

torch.set_default_dtype(torch.float64)
SEED = 123
N_PTS = 24
AMP = [0.5, 1.0, 2.0]

E_np, _ = vs.load_artifacts()
E_t = torch.tensor(E_np, dtype=torch.complex128)
d = H.build_d_tensor()

def pot(p):
    return H.make_torch_potential(d, p)

def up(a):
    p = [0.0, 0.0, 0.0, [0.0] * 5]
    if a < 3:
        p[a] = 1.0
    else:
        p[3][a - 3] = 1.0
    return p

UP = [pot(up(a)) for a in range(8)]
BENCH = pot([-1.0, 0.5, 1.0, [0.15, 0.2, 0.2, 0.2, 0.15]])

def invariants_at(phi):
    c = torch.tensor(phi, dtype=torch.float64)
    return np.array([float(p(c, E_t).item()) for p in UP])

rng = np.random.default_rng(SEED)
d184 = np.load('stage184_refined_vacua.npz')
nrm = np.mean([np.linalg.norm(d184[f'phi_cluster{k}'])
               for k in range(9)])
sig = nrm / np.sqrt(650.0)

# vacuum rows
d34 = json.load(open('stage34_rg_consistency.json'))
A_vac = np.array(d34['A_matrix'])
rhs_vac = np.array(d34['rhs'])

rows, rhs = [], []
for i in range(N_PTS):
    for amp in AMP:
        phi = rng.standard_normal(650) * sig * amp
        A = invariants_at(phi)
        Hm = hessian_np(lambda x: BENCH(x, E_t), phi,
                        torch.device('cpu'))
        trH2 = float(np.sum(Hm**2))
        rows.append(A)
        rhs.append(trH2 / (64 * np.pi**2))
        print(f'pt{i} amp{amp}: TrH2={trH2:.4e}', flush=True)

A_r = np.array(rows)
rhs_r = np.array(rhs)
A_all = np.vstack([A_vac, A_r])
rhs_all = np.concatenate([rhs_vac, rhs_r])

# solve
b, res, rank, sv = np.linalg.lstsq(A_all, rhs_all, rcond=None)
pred = A_all @ b
rel = np.abs(rhs_all - pred) / np.maximum(np.abs(rhs_all), 1e-30)
# random-only residuals
rel_r = rel[A_vac.shape[0]:]

out = {
 'n_vacua': 10, 'n_random': N_PTS * len(AMP),
 'amplitudes': AMP,
 'beta': dict(zip(['M2', 'm1', 'm2', 'l1', 'l2', 'l3', 'l4', 'l5'],
                  b.tolist())),
 'max_rel_resid_all': float(np.max(rel)),
 'max_rel_resid_random': float(np.max(rel_r)),
 'mean_rel_resid_random': float(np.mean(rel_r)),
 'median_rel_resid_random': float(np.median(rel_r)),
 'rank': int(rank), 'singular_values': sv.tolist(),
 'stage37_comparison': '8 pts, max relres 3.4e-4',
}
json.dump(out, open('stage43_invariant_closure_audit.json', 'w'),
          indent=2)
print(json.dumps({k: out[k] for k in
                  ['max_rel_resid_all', 'max_rel_resid_random',
                   'mean_rel_resid_random', 'rank']}, indent=1))
print('DONE')
