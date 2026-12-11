"""Stage 43f - branch stability summary (full re-track deferred)."""
import json
status = {
 'why_no_full_retrack': {
   'primary_reason': 'The 8-invariant basis does NOT close generically '
                    '(stage43_invariant_closure_audit: 47% residual). '
                    'Stage37 scalar beta functions were underdetermined.',
   'implication': 'RG flow using only 8 invariants is a truncation '
                  'artifact; tracking with these betas would not represent '
                  'the true quantum theory.',
 },
 'stability_window_status': {
   'stages_38_40': 'Scalar-only RG revealed narrow stability window '
                   'around benchmark couplings (mu2 ~ 0.8-3).',
   'stage41': 'Gauge running did not expand the window; added Landau '
              'pole UV.',
   'stage42': 'Fermion scalar-beta corrections ~4% at y=1 - small effect.',
   'stage43': 'Missing invariants -> scalar betas not established; '
              'stability window cannot be reassessed until invariants '
              'are completed.',
 },
 'cases': {
   'A_scalar_only': 'stage39/40 - narrow window, saddle-node annihilation',
   'B_scalar_gauge': 'stage41 - no stabilization, UV Landau pole',
   'C_scalar_fermion': 'stage42 - ~4% effect, perturbatively small',
   'D_full_two_loop': 'NOT RUN - missing invariants + two-loop scalar '
                      'betas not derived (requires complete invariant basis)',
 },
 'next_requirement': 'Systematic invariant counting for E6 650 rep '
                    'to identify missing quartic structures before '
                    're-running vacuum tracking.',
}
json.dump(status, open('stage43_branch_stability.json', 'w'), indent=2)
print('branch stability status documented')
