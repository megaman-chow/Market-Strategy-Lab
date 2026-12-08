"""
Stage 33 - One-loop (Coleman-Weinberg) vacuum-energy corrections.

Question: do one-loop scalar corrections reorder the classical vacuum
energies, or does vacuum 0 remain the preferred minimum?

Method:
  V_1loop = (1/64pi^2) * sum_i m_i^4 [ln(m_i^2/mu^2) - 3/2]
  with m_i^2 = positive Hessian eigenvalues from stage23 spectra
  (raw units, kappa normalization pending - Stage 28 caveat).

  Zero modes (Goldstones) contribute m^4 -> 0: no contribution.
  Gauge-boson and fermion loops are NOT included in this pass
  (deferred: need g_X, Yukawa textures).

  mu-dependence: CW shifts are scheme/scale dependent.  We scan
  mu^2 over the spectral range and check whether the vac0-lead
  ordering is robust.

Outputs: stage33_one_loop.json, stage33_summary.txt
"""
import json
import numpy as np

spec = np.load('stage23/stage23_scalar_spectra.npz')
eigs = {k: spec[k] for k in spec.files}          # eig0..eig9, each (650,)

# classical energies
j184 = json.load(open('stage184_refined_vacua.json'))
E_cl = {e['cluster']: e['energy_refined'] for e in j184}
E_cl[9] = -4.9603127679

# positive eigenvalues only (mass^2).  tiny negatives ~ numerical noise
# excluded by the same threshold style used in stage23 (min_pos known).
POS = {}
for k in range(10):
    e = eigs[f'eig{k}']
    e = e[np.isfinite(e)]
    POS[k] = e[e > 1e-10]

def cw_shift(lam, mu2):
    """sum over modes of lambda^2 [ln(lambda/mu^2) - 3/2] / (64 pi^2).
    lambda = mass^2, so m^4 = lambda^2."""
    lam = np.asarray(lam)
    return float(np.sum(lam**2 * (np.log(lam / mu2) - 1.5)) / (64 * np.pi**2))

# choose mu^2 scan: geometric range spanning the spectra
allpos = np.concatenate([POS[k] for k in range(10)])
lo, hi = np.percentile(allpos, [1, 99])
mus = np.geomspace(lo * 0.5, hi * 2.0, 25)

results = {}
for k in range(10):
    shifts = [cw_shift(POS[k], m2) for m2 in mus]
    results[k] = {'E_cl': E_cl[k], 'n_pos': int(len(POS[k])),
                  'shifts': shifts}

# for each mu, corrected energies and vac0 rank
table = []
for i, m2 in enumerate(mus):
    Ecorr = {k: E_cl[k] + results[k]['shifts'][i] for k in range(10)}
    order = sorted(Ecorr, key=Ecorr.get)
    table.append({'mu2': float(m2), 'vac0_rank': order.index(0) + 1,
                  'min_vac': order[0], 'E0': Ecorr[0],
                  'gaps': {str(k): round(Ecorr[k] - Ecorr[0], 6)
                           for k in range(1, 10)}})

rank0 = [t['vac0_rank'] for t in table]
vac0_always_min = all(r == 1 for r in rank0)
# smallest margin by which vac0 leads the runner-up, across the mu scan
worst_gap = min(min(t['gaps'].values()) for t in table)

# shift magnitudes at mid-scale
mid = len(mus) // 2
shift_summary = {k: {'min': min(results[k]['shifts']),
                     'max': max(results[k]['shifts']),
                     'at_mid_mu2': results[k]['shifts'][mid]}
                 for k in range(10)}

out = {
    'method': 'Coleman-Weinberg scalar-sector only; gauge & fermion loops deferred',
    'units_caveat': 'raw Hessian units; kappa normalization pending (Stage 28)',
    'n_modes': {str(k): results[k]['n_pos'] for k in range(10)},
    'mu2_scan': [float(m) for m in mus],
    'vac0_rank_across_scan': rank0,
    'vac0_remains_minimum_for_all_mu': bool(vac0_always_min),
    'worst_gap_to_runner_up': float(worst_gap),
    'shift_summary': shift_summary,
    'per_mu_table': table,
}
json.dump(out, open('stage33_one_loop.json', 'w'), indent=2)

with open('stage33_summary.txt', 'w') as f:
    f.write('STAGE 33 - ONE-LOOP VACUUM ENERGY CORRECTIONS\n' + '=' * 55 + '\n')
    f.write('Scalar Coleman-Weinberg only (gauge/fermion loops deferred).\n')
    f.write(f'mu^2 scan: {mus[0]:.4g} .. {mus[-1]:.4g} ({len(mus)} pts)\n')
    f.write(f'vac0 rank across scan: min={min(rank0)} max={max(rank0)}\n')
    f.write(f'vac0 remains minimum for all mu: {vac0_always_min}\n')
    f.write(f'worst gap to runner-up: {worst_gap:.6g}\n\n')
    f.write('per-vacuum shift range (raw units):\n')
    for k in range(10):
        s = shift_summary[k]
        f.write(f'  vac{k}: [{s["min"]:.4g}, {s["max"]:.4g}]  n_pos={results[k]["n_pos"]}\n')
print(json.dumps({k: out[k] for k in
      ['vac0_rank_across_scan', 'vac0_remains_minimum_for_all_mu',
       'worst_gap_to_runner_up']}, indent=2))
