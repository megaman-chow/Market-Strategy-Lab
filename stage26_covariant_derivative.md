# Stage 26 — Covariant Derivative & Field-Strength Structure

**Status:** derivation document + numerical verification.
**Gauge group (candidate, per Stage 24):** SU(3) × SU(3) × SU(3),
identified with the three adjoint pieces (8,1,1), (1,8,1),
(1,1,8) of E6's adjoint under vacuum-0 breaking.
**E6 status:** global/flavor symmetry (not gauged) — required by
the three-term structure of the written action.

## 1. Verified gauge structure (stage26_gauge_structure.json)

- The three su(3) ideals of the vacuum-0 stabilizer commute
  pairwise: max |[I_i, I_j]| = 1.1e-14 → genuine direct product.
- Each ideal: dim 8, closed to ~1e-15, positive Killing form → su(3).
- Factor Cartan planes mutually orthogonal to ~6e-16.

## 2. Field content and representations

| Field | E6 rep | SU(3)³ content | Charge pattern |
|---|---|---|---|
| ψ_i | 27 | (3,3,1)+(3̄,1,3)+(1,3̄,3̄) | each Weyn multiplet charged under exactly two factors |
| H | 650 ⊂ 27⊗27̄ | decomposes under SU(3)³ (see §5) | adjoint-like |
| A_F, A_G, A_W | — | adjoints 8 of factors 1,2,3 | gauge fields |

The 27-plet branching and anomaly cancellation were verified in
Stage 25 (cubic sums ~1e-16).

## 3. Covariant derivatives

Convention: D_μ = ∇^spin_μ + i Σ_X g_X A^a_{Xμ} T^a_X, with
T^a_X Hermitian generators, Tr(T^a T^b) = normalization.

**Fermions** (ψ in 27, decomposed into its three SU(3)³
components ψ_{331}, ψ_{13̄3̄?}... precisely
ψ = ψ_(3,3,1) + ψ_(3̄,1,3) + ψ_(1,3̄,3̄)):

    D_μ ψ_(3,3,1)  = (∇_spin + i g1 A1·T1 + i g2 A2·T2) ψ_(3,3,1)
    D_μ ψ_(3̄,1,3) = (∇_spin + i g1 A1·T̄1 + i g3 A3·T3) ψ_(3̄,1,3)
    D_μ ψ_(1,3̄,3̄)= (∇_spin + i g2 A2·T̄2 + i g3 A3·T̄3) ψ_(1,3̄,3̄)

Each component couples to exactly the two factors that charge it;
the third SU(3) acts trivially (singlet).

**Higgs/scalar** H in 650 ⊂ 27⊗27̄: since 650 transforms as a
matrix under E6 (conjugation action on the 27×27 realization),
its gauge covariant derivative is the commutator form

    D_μ H = ∂_μ H + i Σ_X g_X [A^a_{Xμ} T^a_X, H]

where [·,·] is the 27×27 matrix commutator — this is the
adjoint-type action inherited from 27⊗27̄. Equivalently,
componentwise in the 650 basis E_α:

    (D_μ H)_α = ∂_μ H_α + i Σ_X g_X f^{(650)}_{X,αβ} A^β_{Xμ} H_β

with f^{(650)} the 650-rep structure constants of SU(3)³
(computable from the embedding; not yet tabulated).

## 4. Field strengths

For each factor X ∈ {F, G, W} ≅ SU(3):

    X^a_{μν} = ∂_μ A^a_{Xν} − ∂_ν A^a_{Xμ}
               + g_X f^{abc}_X A^b_{Xμ} A^c_{Xν}

The three written terms −F² −G² −W² are exactly
−(1/4-normalization-dependent) Tr(X_{μν}X^{μν}) per factor with
INDEPENDENT couplings g_F, g_G, g_W. No cross terms appear
because the factors commute (verified: [I_i,I_j]=0) — mixed
kinetic terms Tr(F G) would vanish identically for commuting
subalgebras.

## 5. Term-by-term invariance audit of L_V4

| Term | Invariance status |
|---|---|
| R | diffeo-invariant; unaffected by internal gauge |
| −F²−G²−W² | invariant: each Tr(X²) is SU(3)_X-invariant (Killing form); cross terms absent by direct product |
| Σ ψ̄_i D ψ_i | invariant by construction of D_μ; needs spin connection for curved space (standard) |
| D_μH†D^μH | invariant under conjugation action; normalization of H kinetic term must match 650 basis metric (2Tr convention) |
| V(H) | must be SU(3)³-invariant AND E6-invariant if H is the 650-plet → the Stage 16-23 E6-invariant potential is the natural candidate |
| λ_ij ψ̄_i H ψ_j | invariant iff 27̄⊗650⊗27 contains a singlet ⟺ 650 ∈ 27⊗27̄ = 1+78+650 ✓ (verified Stage 25). λ_ij is a flavor matrix, gauge-singlet |

## 6. Consistency checks performed / pending

VERIFIED numerically:
- Direct product structure ([I_i,I_j] ≈ 0)
- su(3) identification per factor (dim, closure, Killing)
- 27 branching + anomaly cancellation (Stage 25)
- 650 ⊂ 27⊗27̄ singlet structure (Stage 25)

PENDING (require new definitions, not math):
- f^{(650)}_{X,αβ} structure constants for the Higgs covariant
  derivative — computable, not yet tabulated
- 650 decomposition into SU(3)³ irreps (which components are
  singlets vs charged) — affects which scalar modes get masses
  from gauge breaking (Stage 22/29 input)
- Coupling constants g_F, g_G, g_W — free parameters
- Kinetic normalization of H (2Tr vs canonical) — affects all
  Stage 23 mass eigenvalues by an overall factor
- Whether E6-global currents couple to anything (global
  symmetries have no gauge fields; possible Nambu-Goldstone
  bosons if E6 were gauged — it is not, under candidate 1)

## 7. What this does NOT establish

- That F/G/W *are* SU(3) field strengths — this remains the
  author's identification to confirm (Stage 24 Q5).
- That E6 is the correct global symmetry — alternatives
  (SU(3)³-only without E6) remain open; E6 explains the 650
  scalar sector but is not required by the gauge structure.
- Any energy scale, coupling value, or phenomenology.
