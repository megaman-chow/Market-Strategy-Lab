# Stage 28 — Kinetic Normalization

## 1. Scalar sector: field-space metric

The 650 scalar coordinates c_a (a=1..650) parametrize

    X = Σ_a c_a E_a,     E_a Hermitian 27×27,  2Tr(E_a E_b) = δ_ab

verified numerically to machine precision
(`Tr(E_aE_b) = δ_ab/2`, all E_a traceless).

The unique (up to overall constant) gauge-invariant kinetic
term built from the matrix field is

    L_kin = κ Tr[(D_μ X)† D^μ X] = κ Tr[(D_μ X)²]

(X Hermitian ⇒ DX Hermitian up to i-convention).  Expanding:

    Tr[(∂_μX)²] = Σ_{ab} ∂_μc_a ∂^μc_b Tr(E_aE_b)
                = (1/2) Σ_a (∂_μc_a)²

so

    L_kin = (κ/2) Σ_a (∂_μ c_a)² + gauge-commutator terms.

Canonical normalization (1/2)(∂φ)² is achieved by
φ_a = √κ c_a, giving the mass relation

    m_a² = λ_a / κ

where λ_a are the Stage-23 Hessian eigenvalues.

## 2. What κ is — and is not

κ is the coefficient of the scalar kinetic term in V4's
D_μH†D^μH.  The written action does not fix it relative to V(H):
the potential coefficients (M², m₁, m₂, λ₁..λ₅) and κ are
independent parameters.  Therefore:

- **Eigenvalue ratios λ_i/λ_j are physical** (κ cancels).
- **Absolute masses require one experimental input** or a
  convention fixing κ (e.g. κ = 1/2 in units where V coefficients
  are the BBS benchmark values).
- All Stage-23/29 "masses" quoted so far are in units of 1/κ.

## 3. Gauge sector: field-strength normalization

The written terms −F² − G² − W² (no displayed indices) are
consistent with, per factor X ∈ {F,G,W} ≅ SU(3):

    L_X = − Tr[X_{μν} X^{μν}]
    X^a_{μν} = ∂_μA^a_{Xν} − ∂_νA^a_{Xμ} + g̃_X f^{abc}A^bA^c

Two conventions differ by where g_X sits:

- coupling inside curvature (g̃_X = g_X): canonical gauge
  kinetic is −(1/4)F^aF^a per component; Tr normalization with
  Tr(T^aT^b)=3δ fixes relative factor of 3 vs component
  normalization — must be declared.
- coupling outside (g̃_X = 1, D_μ ⊃ ig_X A T): then −Tr X² has
  coefficient g_X² implicit.

Either way the three sectors share coefficient −1, so the only
freedom is the three couplings g_F, g_G, g_W (plus one overall
convention).  No relative anomaly: all three are SU(3), same
Killing normalization.

## 4. Fermion sector

ψ̄_i D ψ_i (Dirac form iψ̄γ^μD_μψ pending convention) is
canonically normalized for ψ of mass dimension 3/2 — standard,
no extra freedom beyond spin-connection convention.

## 5. Summary of free normalization parameters

| Parameter | Status |
|---|---|
| κ (scalar kinetic) | free; sets absolute mass scale |
| g_F, g_G, g_W | free; three gauge couplings |
| gauge kinetic convention (Tr vs component, 1/4 factors) | convention to declare |
| V(H) coefficients | fixed to BBS benchmark in current work |
| Newton's constant (R coefficient) | separate free parameter |

## 6. Consequence for Stage 22

Gauge-boson masses (when computed) will be proportional to
(g_X v)² where v is the symmetry-breaking scale of the 650
vev — i.e. m²_G ∝ g_X² × (vev scale)²/κ_eff.  Ratios between
the three sectors' gauge bosons are fixed by representation
content; absolute scale again needs κ and vev normalization.
