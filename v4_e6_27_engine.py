
#!/usr/bin/env python3

"""
V4 STAGE 16E
E6 FUNDAMENTAL REPRESENTATION ENGINE

Calculates:
    - E6 minuscule 27-dimensional representation
    - Conjugate 27-dimensional representation
    - Weyl-group weight orbits
    - Projection onto the embedded A2 x A2 x A2
    - SU(3)^3 branching rules
    - Tensor-product weight completeness

Dependency:
    v4_e6_root_engine.py

Standard library only.
"""

from collections import deque, Counter, defaultdict
from itertools import product

from v4_e6_root_engine import (
    CARTAN,
    RANK,
    generate_e6_roots,
    find_a2_pairs,
    find_a2_cubed,
)


# ============================================================
# 1. SU(3) WEIGHT SYSTEMS
# ============================================================

FUNDAMENTAL_3 = {
    (1, 0),
    (-1, 1),
    (0, -1),
}

ANTIFUNDAMENTAL_3 = {
    (0, 1),
    (1, -1),
    (-1, 0),
}


# ============================================================
# 2. WEYL REFLECTIONS ON WEIGHTS
# ============================================================

def reflect_weight(weight, node):
    """
    Weyl reflection in Dynkin-label coordinates.

    m'_j = m_j - m_i * A_ij
    """

    result = list(weight)
    m_i = weight[node]

    for j in range(RANK):
        result[j] -= m_i * CARTAN[node][j]

    return tuple(result)


def generate_weight_orbit(highest_weight):
    """
    Generate the Weyl orbit of a highest weight.

    For the two minuscule fundamental representations
    of E6, every orbit weight has multiplicity one.
    """

    weights = {highest_weight}
    queue = deque([highest_weight])

    while queue:

        current = queue.popleft()

        for node in range(RANK):

            candidate = reflect_weight(current, node)

            if candidate not in weights:
                weights.add(candidate)
                queue.append(candidate)

    return weights


# ============================================================
# 3. PROJECT E6 WEIGHTS ONTO SU(3)^3
# ============================================================

def project_to_a2_cubed(weight, subgroup_simple_roots):
    """
    Return six Dynkin labels:

        (a1, a2, b1, b2, c1, c2)

    Two labels for each SU(3) factor.
    """

    return tuple(
        sum(root[i] * weight[i] for i in range(RANK))
        for root in subgroup_simple_roots
    )


def classify_su3_weight(labels):

    if labels == (0, 0):
        return "1"

    if labels in FUNDAMENTAL_3:
        return "3"

    if labels in ANTIFUNDAMENTAL_3:
        return "3bar"

    raise ValueError(
        f"Unexpected SU(3) weight labels: {labels}"
    )


def conjugate_signature(signature):

    return tuple(
        "3bar" if factor == "3" else
        "3" if factor == "3bar" else
        "1"
        for factor in signature
    )


# ============================================================
# 4. BRANCHING ANALYSIS
# ============================================================

def analyze_branching(weights, subgroup_simple_roots):

    projected = [
        project_to_a2_cubed(weight, subgroup_simple_roots)
        for weight in weights
    ]

    if len(set(projected)) != len(weights):
        raise AssertionError(
            "Distinct E6 weights collapsed under projection."
        )

    branching = Counter()
    grouped = defaultdict(set)

    for weight in projected:

        blocks = (
            weight[0:2],
            weight[2:4],
            weight[4:6],
        )

        signature = tuple(
            classify_su3_weight(block)
            for block in blocks
        )

        branching[signature] += 1
        grouped[signature].add(blocks)

    # Verify that every tensor-product representation
    # contains its complete Cartesian product of weights.

    weight_sets = {
        "1": {(0, 0)},
        "3": FUNDAMENTAL_3,
        "3bar": ANTIFUNDAMENTAL_3,
    }

    for signature, actual in grouped.items():

        expected = set(
            product(
                *[
                    weight_sets[factor]
                    for factor in signature
                ]
            )
        )

        if actual != expected:

            raise AssertionError(
                f"Incomplete tensor-product weights: {signature}. "
                f"Got {len(actual)}, expected {len(expected)}."
            )

    return branching


# ============================================================
# 5. FORMATTING
# ============================================================

def format_representation(signature):

    return "(" + ", ".join(signature) + ")"


# ============================================================
# 6. MAIN ENGINE
# ============================================================

def run():

    print()
    print("V4 E6 FUNDAMENTAL REPRESENTATION ENGINE")
    print("=" * 68)

    # --------------------------------------------------------
    # Reconstruct and validate E6 root system
    # --------------------------------------------------------

    roots, positive, negative = generate_e6_roots()

    if (
        len(roots) != 72
        or len(positive) != 36
        or len(negative) != 36
    ):
        raise AssertionError(
            "Stage 16D root-system validation failed."
        )

    # --------------------------------------------------------
    # Reconstruct exactly the same A2^3 embedding
    # --------------------------------------------------------

    pairs = find_a2_pairs(positive)

    selected_pairs = find_a2_cubed(pairs)

    subgroup_simple_roots = [
        root
        for pair in selected_pairs
        for root in pair
    ]

    print()
    print("EMBEDDING")
    print("-" * 68)
    print("Parent: E6")
    print("Subgroup: SU(3) x SU(3) x SU(3)")
    print("Subgroup rank:", len(subgroup_simple_roots))

    # --------------------------------------------------------
    # Highest weights
    # --------------------------------------------------------

    # Fundamental representation:
    # omega_1 = (1,0,0,0,0,0)

    highest_27 = tuple(
        1 if i == 0 else 0
        for i in range(RANK)
    )

    # Conjugate fundamental representation:
    # omega_6 = (0,0,0,0,0,1)

    highest_27bar = tuple(
        1 if i == 5 else 0
        for i in range(RANK)
    )

    # --------------------------------------------------------
    # Generate Weyl orbits
    # --------------------------------------------------------

    weights_27 = generate_weight_orbit(highest_27)

    weights_27bar = generate_weight_orbit(highest_27bar)

    if len(weights_27) != 27:

        raise AssertionError(
            f"Expected 27 weights, got {len(weights_27)}"
        )

    if len(weights_27bar) != 27:

        raise AssertionError(
            "Conjugate representation does not contain 27 weights."
        )

    # --------------------------------------------------------
    # Branching
    # --------------------------------------------------------

    branch_27 = analyze_branching(
        weights_27,
        subgroup_simple_roots
    )

    branch_27bar = analyze_branching(
        weights_27bar,
        subgroup_simple_roots
    )

    # --------------------------------------------------------
    # Conjugacy verification
    # --------------------------------------------------------

    expected_conjugate = Counter({
        conjugate_signature(signature): count
        for signature, count in branch_27.items()
    })

    if expected_conjugate != branch_27bar:

        raise AssertionError(
            "27bar is not conjugate to 27 branching."
        )

    # --------------------------------------------------------
    # Dimension checks and output
    # --------------------------------------------------------

    for name, weights, branching in (
        ("27", weights_27, branch_27),
        ("27bar", weights_27bar, branch_27bar),
    ):

        if sum(branching.values()) != 27:

            raise AssertionError(
                f"{name} dimension does not sum to 27."
            )

        if sorted(branching.values()) != [9, 9, 9]:

            raise AssertionError(
                f"Unexpected {name} summand dimensions."
            )

        print()
        print(f"{name} REPRESENTATION")
        print("-" * 68)

        print("Weyl orbit:", len(weights))

        for signature, count in sorted(branching.items()):

            print(
                f"{format_representation(signature):32s}"
                f" dimension {count}"
            )

    # --------------------------------------------------------
    # Final validation
    # --------------------------------------------------------

    print()
    print("DIMENSION AND BRANCHING CHECKS")
    print("-" * 68)

    print("27 = 9 + 9 + 9")
    print("27bar = 9 + 9 + 9")

    print()
    print("PASS: Both Weyl orbits contain exactly 27 weights.")
    print("PASS: Projection produces 27 distinct weights.")
    print("PASS: Every tensor-product weight grid is complete.")
    print("PASS: 27bar branching is conjugate to 27 branching.")

    print()
    print("ALL E6 FUNDAMENTAL-REPRESENTATION CHECKS PASSED.")


if __name__ == "__main__":
    run()
