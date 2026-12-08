"""
Stage 35 - Gauge-sector one-loop contributions to vacuum energies.

Stage 33 used scalar CW only; Stage 34 showed the mu-dependence is
absorbable by coupling running.  This stage adds the gauge-boson CW
term using Stage-22 masses:

    V_gauge = 3 * (1/64 pi^2) * sum m_g^4 [ln(m_g^2/mu^2) - 5/6]

(3 polarizations per massive vector; ghost/eaten-scalar subtleties
noted - differences between vacua are what matter here.)

Vacuum 0 has all 24 bosons massless -> zero gauge contribution.
Vacua 1-9 have 24 massive bosons each -> nonzero contribution.

Mass units: stage22 stores m^2 in raw units with kappa*g^2 absorbed.
We benchmark g_X = 1 and scan g in {0.5, 1, 2} for sensitivity.
Fermion loops remain deferred (Yukawa textures unknown).

Outputs: stage35_gauge_loops.json, stage35_summary.txt
"""
import json
import numpy as np

OUT_JSON = 'stage35_gauge_loops.json'
OUT_TXT = 'stage35_summary.txt'

gaug = json.load(open('stage22_gauge_boson_masses.json'))
spec = np.load('stage23/stage23_scalar_spectra.npz')
j184 = json.load(open('stage184_refined_vacua.json'))
E_cl = {e['cluster']: e['energy_refined'] for e in j184}
E_cl[9] = -4.9603127679

# scalar positive eigenvalues per vacuum
POS = {}
for k in range(10):
    e = spec[f'eig{k}']
    POS[k] = e[np.isfinite(e) & (e > 1e-10)]

# gauge mass^2 eigenvalues per vacuum (raw units)
GM2 = {k: np.array([x for x in gaug[str(k)]['mass_eigs_raw']
                    if x > 1e-10]) for k in range(10)}

def cw_scalar(lam2, mu2):
    lam2 = np.asarray(lam2)
    return float(np.sum(lam2**2 * (np.log(lam2 / mu2) - 1.5))
                 / (64 * np.pi**2))

def cw_gauge(m2, mu2):
    m2 = np.asarray(m2)
    return float(3 * np.sum(m2**2 * (np.log(m2 / mu2) - 5.0/6.0))
                 / (64 * np.pi**2))

allm = np.concatenate([POS[k] for k in range(10)] +
                      [GM2[k] for k in range(10) if len(GM2[k])])
lo, hi = np.percentile(allm, [1, 99])
mus = np.geomspace(lo * 0.5, hi * 2.0, 25)

results = {}
for g in [0.5, 1.0, 2.0]:
    # scale gauge masses by g^2 relative to scalar units (kappa*g^2 absorbed)
    tab = []
    for m2 in mus:
        E = {}
        for k in range(10):
            ds = cw_scalar(POS[k], m2)
            dg = cw_gauge(GM2[k] * g * g, m2)
            E[k] = E_cl[k] + ds + dg
        order = sorted(E, key=E.get)
        tab.append({'mu2': float(m2), 'vac0_rank': order.index(0) + 1,
                    'min_vac': order[0],
                    'gap_to_runner_up': min(E[k] - E[0] for k in range(1, 10))})
    ranks = [t['vac0_rank'] for t in tab]
    results[str(g)] = {'vac0_ranks': ranks,
                       'vac0_min_count': ranks.count(1),
                       'worst_gap': min(t['gap_to_runner_up'] for t in tab),
                       'table': tab}

# also scalar-only reference already in stage33; report combined
out = {
 'method': 'scalar CW (stage33) + gauge CW (3 polarizations, -5/6)',
 'caveats': [
   'ghost/eaten-scalar contributions not separately included',
   'fermion loops omitted (Yukawa textures unknown)',
   'gauge masses in kappa*g^2-absorbed units; g scanned {0.5,1,2}',
   'vac0 has zero gauge contribution (all bosons massless)'],
 'results_by_g': results,
}
json.dump(out, open(OUT_JSON, 'w'), indent=2)

with open(OUT_TXT, 'w') as f:
    f.write('STAGE 35 - GAUGE-SECTOR ONE-LOOP CONTRIBUTIONS\n' + '=' * 55 + '\n')
    for g, r in results.items():
        f.write(f'g={g}: vac0 rank-1 count {r["vac0_min_count"]}/25, '
                f'worst gap {r["worst_gap"]:.4g}\n')
    f.write('\nSee stage35_gauge_loops.json\n')
print(json.dumps({g: {'rank1': r['vac0_min_count'],
                      'worst_gap': r['worst_gap']}
                  for g, r in results.items()}, indent=2))
