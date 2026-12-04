"""V4 Unified Field Theory — Field and Symmetry Registry v0.3

Purpose
-------
Create a machine-readable inventory of the symbols in the user's original
V4 path-integral expression without assigning invented meanings to F, G or W.

This module is a research ledger and consistency checker. It is NOT a proof
that the proposed action is a consistent or experimentally supported theory.

Run:
    python v4_field_registry_v0_3.py
    python v4_field_registry_v0_3.py --json
    python v4_field_registry_v0_3.py --strict

No third-party dependencies are required.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from typing import Dict, List, Optional, Tuple

VERSION = "0.3"
EXPECTED_SPACETIME_DIMENSION = 4


@dataclass(frozen=True)
class FieldRecord:
    symbol: str
    mathematical_object: str
    spin_or_geometric_role: str
    canonical_mass_dimension_4d: Optional[float]
    spacetime_transformation: str
    internal_symmetry: str
    covariant_derivative: str
    original_equation_role: str
    status: str
    unresolved_questions: Tuple[str, ...]


@dataclass(frozen=True)
class TermRecord:
    label: str
    original_form: str
    assumed_operator_dimension: Optional[float]
    coefficient_needed: str
    gauge_or_spacetime_condition: str
    status: str
    notes: str


FIELD_REGISTRY: Tuple[FieldRecord, ...] = (
    FieldRecord(
        symbol="g_{mu nu}",
        mathematical_object="Lorentzian spacetime metric",
        spin_or_geometric_role="dynamical geometry; rank-(0,2) symmetric tensor",
        canonical_mass_dimension_4d=0,
        spacetime_transformation="tensor under coordinate changes",
        internal_symmetry="internal singlet unless further structure is introduced",
        covariant_derivative="Levi-Civita connection; tetrad/spin connection needed for spinors",
        original_equation_role="defines sqrt(-g), index raising/lowering and R",
        status="identified structurally; sign and curvature conventions not fixed",
        unresolved_questions=(
            "Is the metric integrated over in D(Fields), or treated semiclassically?",
            "Which metric signature and Riemann-tensor sign convention are used?",
            "Are torsion or independent connection degrees of freedom allowed?",
        ),
    ),
    FieldRecord(
        symbol="R",
        mathematical_object="Ricci scalar formed from a spacetime connection/metric",
        spin_or_geometric_role="spacetime scalar; not an independent matter field",
        canonical_mass_dimension_4d=2,
        spacetime_transformation="scalar under diffeomorphisms",
        internal_symmetry="internal singlet",
        covariant_derivative="constructed from the chosen geometric connection",
        original_equation_role="gravity sector",
        status="identified structurally; coefficient and geometry formulation missing",
        unresolved_questions=(
            "What coefficient multiplies R?",
            "Is the connection Levi-Civita or independent (for example, metric-affine)?",
            "Are a cosmological constant or higher-curvature terms intended?",
        ),
    ),
    FieldRecord(
        symbol="F_{mu nu}",
        mathematical_object="unspecified rank-2 field-strength candidate",
        spin_or_geometric_role="likely antisymmetric spacetime 2-form if it is a gauge curvature",
        canonical_mass_dimension_4d=2,
        spacetime_transformation="two-form under coordinate changes, conditional on gauge-curvature interpretation",
        internal_symmetry="UNASSIGNED; group and representation unknown",
        covariant_derivative="would use the relevant gauge connection if non-Abelian",
        original_equation_role="first quadratic field-strength sector: -F_{mu nu}F^{mu nu}",
        status="unassigned; dimension 2 is conditional on canonical gauge-field normalization",
        unresolved_questions=(
            "Is F an Abelian curvature, non-Abelian curvature, or another tensor?",
            "If a gauge curvature, what is its gauge group and Lie-algebra normalization?",
            "Are suppressed internal indices and a trace implied?",
            "Is F independent of G and W, or part of a larger unified connection?",
        ),
    ),
    FieldRecord(
        symbol="G_{mu nu}",
        mathematical_object="unspecified rank-2 field-strength candidate",
        spin_or_geometric_role="likely antisymmetric spacetime 2-form if it is a gauge curvature",
        canonical_mass_dimension_4d=2,
        spacetime_transformation="two-form under coordinate changes, conditional on gauge-curvature interpretation",
        internal_symmetry="UNASSIGNED; group and representation unknown",
        covariant_derivative="would use the relevant gauge connection if non-Abelian",
        original_equation_role="second quadratic field-strength sector: -G_{mu nu}G^{mu nu}",
        status="unassigned; dimension 2 is conditional on canonical gauge-field normalization",
        unresolved_questions=(
            "Is G an Abelian curvature, non-Abelian curvature, or another tensor?",
            "If a gauge curvature, what is its gauge group and Lie-algebra normalization?",
            "Are suppressed internal indices and a trace implied?",
            "Is G independent of F and W, or part of a larger unified connection?",
        ),
    ),
    FieldRecord(
        symbol="W_{mu nu}",
        mathematical_object="unspecified rank-2 field-strength candidate",
        spin_or_geometric_role="likely antisymmetric spacetime 2-form if it is a gauge curvature",
        canonical_mass_dimension_4d=2,
        spacetime_transformation="two-form under coordinate changes, conditional on gauge-curvature interpretation",
        internal_symmetry="UNASSIGNED; group and representation unknown",
        covariant_derivative="would use the relevant gauge connection if non-Abelian",
        original_equation_role="third quadratic field-strength sector: -W_{mu nu}W^{mu nu}",
        status="unassigned; dimension 2 is conditional on canonical gauge-field normalization",
        unresolved_questions=(
            "Is W an Abelian curvature, non-Abelian curvature, or another tensor?",
            "If a gauge curvature, what is its gauge group and Lie-algebra normalization?",
            "Are suppressed internal indices and a trace implied?",
            "Is W independent of F and G, or part of a larger unified connection?",
        ),
    ),
    FieldRecord(
        symbol="psi_i",
        mathematical_object="fermion spinor field; Dirac, Weyl or another spinor type not specified",
        spin_or_geometric_role="spin-1/2 matter field",
        canonical_mass_dimension_4d=1.5,
        spacetime_transformation="spinor representation of local Lorentz group; curved-space treatment requires tetrad/spin connection",
        internal_symmetry="UNASSIGNED; representations under F/G/W sectors unknown",
        covariant_derivative="spin covariant derivative plus each applicable gauge connection",
        original_equation_role="fermion kinetic term sum_i bar(psi_i) D psi_i",
        status="spinorial role indicated; spinor type and internal representations missing",
        unresolved_questions=(
            "Does i label flavour, generation, species, or another index?",
            "Are the fields Dirac, Weyl, Majorana, or a mixture?",
            "What are the left- and right-handed gauge representations?",
            "Does D mean gamma^mu D_mu (the slash operator), including the factor i convention?",
        ),
    ),
    FieldRecord(
        symbol="bar(psi_i)",
        mathematical_object="Dirac adjoint or appropriate conjugate spinor",
        spin_or_geometric_role="conjugate spinor needed to form Lorentz scalars",
        canonical_mass_dimension_4d=1.5,
        spacetime_transformation="conjugate spinor representation",
        internal_symmetry="conjugate of the representation carried by psi_i",
        covariant_derivative="induced conjugate spinor and gauge representation",
        original_equation_role="appears in fermion kinetic and Yukawa terms",
        status="notation requires definition, especially if psi is Weyl rather than Dirac",
        unresolved_questions=(
            "Is the bar a Dirac adjoint, charge conjugate, or notation for a Weyl conjugate?",
        ),
    ),
    FieldRecord(
        symbol="H",
        mathematical_object="scalar field or scalar multiplet; complex/real character unspecified",
        spin_or_geometric_role="spin-0 matter field",
        canonical_mass_dimension_4d=1,
        spacetime_transformation="scalar under spacetime coordinate transformations",
        internal_symmetry="UNASSIGNED; gauge representation unknown",
        covariant_derivative="partial_mu plus the gauge connections under which H transforms",
        original_equation_role="scalar kinetic term, potential and Yukawa interaction",
        status="scalar role indicated; components, representation and potential missing",
        unresolved_questions=(
            "Is H real, complex, or a multiplet?",
            "What is its representation under each gauge sector?",
            "What is the exact potential V(H)?",
            "Does H acquire a vacuum expectation value, and if so under what conditions?",
        ),
    ),
    FieldRecord(
        symbol="lambda_{ij}",
        mathematical_object="Yukawa-like coupling matrix",
        spin_or_geometric_role="dimensionless coupling in a canonical dimension-four Yukawa operator",
        canonical_mass_dimension_4d=0,
        spacetime_transformation="spacetime scalar coupling; may be constant or field-dependent, which must be declared",
        internal_symmetry="must make the full fermion-scalar-fermion contraction a gauge singlet",
        covariant_derivative="not applicable if constant; otherwise its transformation/dynamics must be specified",
        original_equation_role="fermion-scalar interaction coefficient",
        status="role suggested by notation; chirality, contractions and hermitian completion unresolved",
        unresolved_questions=(
            "Are i,j flavour/generation labels?",
            "Which fermion chiralities are coupled?",
            "Is a Hermitian conjugate term required?",
            "Is lambda a constant matrix, dynamical field, or effective coupling?",
        ),
    ),
    FieldRecord(
        symbol="D_mu",
        mathematical_object="covariant derivative operator",
        spin_or_geometric_role="one spacetime derivative; mass dimension 1",
        canonical_mass_dimension_4d=1,
        spacetime_transformation="spacetime-covariant derivative with appropriate connection",
        internal_symmetry="must include exactly the gauge connections for the representation of the field it acts on",
        covariant_derivative="operator being defined; distinguish spin, gauge and coordinate connections",
        original_equation_role="acts on fermion and scalar fields",
        status="symbol present; operator content and sign conventions unassigned",
        unresolved_questions=(
            "Does D_mu include the spin connection for fermions?",
            "Which gauge connections and coupling constants appear in D_mu?",
            "Is D in the fermion term already contracted with gamma matrices?",
        ),
    ),
)


TERM_REGISTRY: Tuple[TermRecord, ...] = (
    TermRecord(
        label="gravity", original_form="R", assumed_operator_dimension=2,
        coefficient_needed="dimension-two coefficient, conventionally M_g^2/2",
        gauge_or_spacetime_condition="R must be the scalar curvature for the declared connection",
        status="dimensionally incomplete as written in four dimensions unless a coefficient is implicit",
        notes="M_g is an unspecified scale; it must be related to observation only after the gravitational sector is defined.",
    ),
    TermRecord(
        label="F sector", original_form="-F_{mu nu}F^{mu nu}", assumed_operator_dimension=4,
        coefficient_needed="kinetic normalization and, if relevant, trace/invariant group metric",
        gauge_or_spacetime_condition="indices and internal contraction must form a real gauge-invariant scalar",
        status="conditional dimensionally OK; identity and normalization unresolved",
        notes="The dimension-four statement assumes a canonically normalized gauge curvature in 4D.",
    ),
    TermRecord(
        label="G sector", original_form="-G_{mu nu}G^{mu nu}", assumed_operator_dimension=4,
        coefficient_needed="kinetic normalization and, if relevant, trace/invariant group metric",
        gauge_or_spacetime_condition="indices and internal contraction must form a real gauge-invariant scalar",
        status="conditional dimensionally OK; identity and normalization unresolved",
        notes="The dimension-four statement assumes a canonically normalized gauge curvature in 4D.",
    ),
    TermRecord(
        label="W sector", original_form="-W_{mu nu}W^{mu nu}", assumed_operator_dimension=4,
        coefficient_needed="kinetic normalization and, if relevant, trace/invariant group metric",
        gauge_or_spacetime_condition="indices and internal contraction must form a real gauge-invariant scalar",
        status="conditional dimensionally OK; identity and normalization unresolved",
        notes="The dimension-four statement assumes a canonically normalized gauge curvature in 4D.",
    ),
    TermRecord(
        label="fermion kinetic", original_form="sum_i bar(psi_i) D psi_i", assumed_operator_dimension=4,
        coefficient_needed="usually no extra dimensionful coefficient for a canonical kinetic term",
        gauge_or_spacetime_condition="must specify slash D or gamma^mu D_mu; spinor and internal contractions must be invariant",
        status="dimensionally consistent under the Dirac-operator interpretation; notation incomplete",
        notes="A conventional Lorentzian Dirac form contains i*bar(psi)*gamma^mu*D_mu(psi); sign depends on conventions.",
    ),
    TermRecord(
        label="scalar kinetic", original_form="D_mu H^dagger D^mu H", assumed_operator_dimension=4,
        coefficient_needed="canonical normalization may be required",
        gauge_or_spacetime_condition="interpret as (D_mu H)^dagger(D^mu H); gauge indices must contract to a singlet",
        status="dimensionally consistent for a canonically normalized 4D scalar; notation should be parenthesized",
        notes="For complex H, dagger acts on the complete covariant derivative of H.",
    ),
    TermRecord(
        label="scalar potential", original_form="-V(H)", assumed_operator_dimension=4,
        coefficient_needed="mass parameters and dimensionless/higher-dimension couplings as required",
        gauge_or_spacetime_condition="V must be real and invariant under all declared symmetries",
        status="underdetermined until V(H) is specified",
        notes="Higher-dimensional operators require suppressing scales and signal an EFT or other specified UV completion.",
    ),
    TermRecord(
        label="Yukawa interaction", original_form="-lambda_ij bar(psi_i) H psi_j", assumed_operator_dimension=4,
        coefficient_needed="dimensionless lambda_ij for a canonical dimension-four operator",
        gauge_or_spacetime_condition="fermion chiralities and H representation must permit a gauge-singlet contraction; action must be real",
        status="dimensionally consistent under canonical assignments; gauge and Hermiticity conditions unresolved",
        notes="A Hermitian-conjugate term is commonly needed for complex couplings; whether it is implicit must be decided.",
    ),
)


SYMMETRY_REGISTER: Dict[str, Dict[str, str]] = {
    "diffeomorphism_invariance": {
        "requirement": "The integrand must be a scalar density; sqrt(-g) times a scalar Lagrangian is the usual metric construction.",
        "status": "partially indicated by sqrt(-g) and R; all matter contractions still need explicit confirmation.",
    },
    "local_lorentz_invariance": {
        "requirement": "Spinor fields in curved spacetime require a tetrad/vierbein and spin connection (or an equivalent formalism).",
        "status": "not specified.",
    },
    "internal_gauge_invariance": {
        "requirement": "Every kinetic and interaction term must be invariant under the declared internal gauge group(s); covariant derivatives and invariant contractions must match field representations.",
        "status": "not testable until F/G/W groups and all representations are specified.",
    },
    "reality_and_hermiticity": {
        "requirement": "The Lorentzian action should be real for the intended field configurations; complex interactions need a stated Hermitian completion where required.",
        "status": "not established; Yukawa conjugation and field reality conventions unresolved.",
    },
    "quantum_gauge_measure": {
        "requirement": "Gauge redundancies in the path integral require a declared gauge-fixing/quotient prescription and corresponding determinant/ghost structure where applicable.",
        "status": "not specified; cannot construct the full quantum measure yet.",
    },
}


OPEN_DECISIONS: Tuple[str, ...] = (
    "D1: Identify the intended mathematical/physical meaning of F, G and W; do not assign Standard Model identities by default.",
    "D2: Decide whether F, G and W are three independent gauge sectors or components/curvatures of a larger unified connection.",
    "D3: Specify each gauge group, Lie algebra, generator normalization, coupling and representation.",
    "D4: Specify whether psi_i are Dirac, Weyl or Majorana fields and what i indexes.",
    "D5: Specify whether H is real/complex and its component count and internal representation.",
    "D6: Give V(H), including allowed operators, parameter dimensions and vacuum assumptions.",
    "D7: Specify Yukawa chirality, contractions and whether the Hermitian conjugate is implicit.",
    "D8: Define D_mu, including gauge and spin connections and sign conventions.",
    "D9: Declare metric signature, Riemann-tensor convention and whether gravity is metric or metric-affine.",
    "D10: Define the field-integration measure, gauge fixing, boundary conditions and regulator for Z.",
)


def dimensional_checks() -> List[Dict[str, object]]:
    """Return transparent engineering-dimension checks for d=4, hbar=c=1."""
    checks = [
        {"term": "d^4 x", "dimension": -4, "expected": -4, "result": "PASS"},
        {"term": "sqrt(-g)", "dimension": 0, "expected": 0, "result": "PASS under dimensionless-metric convention"},
        {"term": "R", "dimension": 2, "expected": 4, "result": "NEEDS dimension-two coefficient"},
        {"term": "F^2, G^2, W^2", "dimension": 4, "expected": 4, "result": "CONDITIONAL on canonical gauge-strength normalization"},
        {"term": "bar(psi) slash(D) psi", "dimension": 4, "expected": 4, "result": "PASS under canonical spinor normalization"},
        {"term": "(D H)^dagger (D H)", "dimension": 4, "expected": 4, "result": "PASS under canonical scalar normalization"},
        {"term": "V(H)", "dimension": 4, "expected": 4, "result": "REQUIRES specified potential / coefficient assignments"},
        {"term": "lambda bar(psi) H psi", "dimension": 4, "expected": 4, "result": "PASS for dimensionless lambda and canonical fields"},
    ]
    return checks


def generic_gauge_templates() -> Dict[str, str]:
    """Give conditional templates only; these do not identify F/G/W."""
    return {
        "connection": "A^X_mu = A^X_mu_a T^a_X",
        "curvature_if_gauge_sector": "X^a_{mu nu} = partial_mu A^a_nu - partial_nu A^a_mu + g_X f_X^{abc} A^b_mu A^c_nu",
        "abelian_limit": "f_X^{abc} = 0",
        "matter_derivative_template": "D_mu = nabla_mu^(spin) + i sum_X g_X A^X_mu,a T^a_(X,field) (sign convention to be fixed)",
        "yukawa_invariance_test": "The product representation Rbar(psi_L) tensor R(H) tensor R(psi_R) must contain a gauge singlet.",
        "status": "conditional mathematical templates; no assignment to original F, G or W has been made",
    }


def print_report() -> None:
    print(f"V4 FIELD AND SYMMETRY REGISTRY v{VERSION}")
    print("=" * 78)
    print("Canonical original symbols are preserved. Unknown identities remain unknown.\n")

    print("FIELD REGISTRY")
    for field in FIELD_REGISTRY:
        dim = "unknown" if field.canonical_mass_dimension_4d is None else str(field.canonical_mass_dimension_4d)
        print(f"\n[{field.symbol}]  dim={dim}")
        print(f"  object: {field.mathematical_object}")
        print(f"  spacetime: {field.spacetime_transformation}")
        print(f"  internal: {field.internal_symmetry}")
        print(f"  status: {field.status}")
        for q in field.unresolved_questions:
            print(f"  OPEN: {q}")

    print("\nDIMENSIONAL CHECKS")
    for row in dimensional_checks():
        print(f"  {row['term']}: {row['result']}")

    print("\nSYMMETRY REGISTER")
    for name, item in SYMMETRY_REGISTER.items():
        print(f"  {name}: {item['status']}")

    print("\nCONDITIONAL GAUGE-THEORY TEMPLATES")
    for key, value in generic_gauge_templates().items():
        print(f"  {key}: {value}")

    print("\nNEXT OPEN DECISIONS")
    for item in OPEN_DECISIONS:
        print(f"  {item}")

    print("\nSTATUS: registry established; full gauge symmetry and field equations remain undetermined.")


def as_json() -> Dict[str, object]:
    return {
        "version": VERSION,
        "framework": "V4 Unified Field Theory research registry",
        "scope": "Original equation preserved; no identities assigned to F, G or W.",
        "fields": [asdict(x) for x in FIELD_REGISTRY],
        "terms": [asdict(x) for x in TERM_REGISTRY],
        "symmetries": SYMMETRY_REGISTER,
        "dimensional_checks": dimensional_checks(),
        "conditional_gauge_templates": generic_gauge_templates(),
        "open_decisions": list(OPEN_DECISIONS),
    }


def self_test() -> bool:
    checks = dimensional_checks()
    names = {row["term"]: row for row in checks}
    tests = {
        "measure dimension is -4": names["d^4 x"]["dimension"] == -4,
        "curvature dimension is 2": names["R"]["dimension"] == 2,
        "F/G/W kept unassigned": all(
            "UNASSIGNED" in field.internal_symmetry
            for field in FIELD_REGISTRY if field.symbol in {"F_{mu nu}", "G_{mu nu}", "W_{mu nu}"}
        ),
        "Yukawa template remains conditional": "gauge singlet" in generic_gauge_templates()["yukawa_invariance_test"],
        "all original interaction sectors are registered": len(TERM_REGISTRY) == 8,
    }
    for name, passed in tests.items():
        print(f"{'PASS' if passed else 'FAIL'}: {name}")
    return all(tests.values())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="emit registry as JSON")
    parser.add_argument("--strict", action="store_true", help="exit nonzero while key definitions remain open")
    parser.add_argument("--self-test", action="store_true", help="run registry sanity tests")
    args = parser.parse_args()

    if args.self_test:
        return 0 if self_test() else 1
    if args.json:
        print(json.dumps(as_json(), indent=2))
        return 0

    print_report()
    if args.strict:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
