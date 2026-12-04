#!/usr/bin/env python3

"""
V4 STAGE 16D
E6 ROOT-SYSTEM AND SU(3)^3 EMBEDDING ENGINE

Purpose:
    1. Construct the E6 root system from its Cartan matrix.
    2. Verify the 72-root structure.
    3. Find an A2 x A2 x A2 root subsystem.
    4. Verify the subgroup has dimension 24.
    5. Identify the 54-root complement.
    6. Classify the complement under SU(3)^3.

Dependencies:
    Python standard library only.

Important:
    This is a root-system and representation-branching
    calculation. It does not yet construct every E6
    Lie-algebra structure constant or a 27-dimensional
    representation matrix.
"""

from collections import deque, Counter
from itertools import combinations


# ============================================================
# 1. E6 CARTAN MATRIX
# ============================================================

RANK = 6

CARTAN = (
    ( 2,  0, -1,  0,  0,  0),
    ( 0,  2,  0, -1,  0,  0),
    (-1,  0,  2, -1,  0,  0),
    ( 0, -1, -1,  2, -1,  0),
    ( 0,  0,  0, -1,  2, -1),
    ( 0,  0,  0,  0, -1,  2),
)


# ============================================================
# 2. BASIC ROOT OPERATIONS
# ============================================================

def add_roots(a, b):
    return tuple(x + y for x, y in zip(a, b))


def negate_root(a):
    return tuple(-x for x in a)


def inner_product(a, b):
    """
    Inner product in the simple-root basis.

    (a,b) = a^T A b

    All E6 roots have squared length 2
    in this normalization.
    """

    return sum(
        a[i] * CARTAN[i][j] * b[j]
        for i in range(RANK)
        for j in range(RANK)
    )


def reflect(root, node):
    """
    Weyl reflection through simple root 'node'.

    s_i(root) = root - (root, alpha_i) alpha_i

    The root is expressed in simple-root coordinates.
    """

    pairing = sum(
        root[j] * CARTAN[j][node]
        for j in range(RANK)
    )

    result = list(root)
    result[node] -= pairing

    return tuple(result)


# ============================================================
# 3. GENERATE THE COMPLETE E6 ROOT SYSTEM
# ============================================================

def generate_e6_roots():

    simple_roots = tuple(
        tuple(1 if i == j else 0 for i in range(RANK))
        for j in range(RANK)
    )

    roots = set(simple_roots)
    queue = deque(simple_roots)

    while queue:

        current = queue.popleft()

        for node in range(RANK):

            reflected = reflect(current, node)

            if reflected not in roots:
                roots.add(reflected)
                queue.append(reflected)

    positive_roots = sorted(
        root for root in roots
        if all(x >= 0 for x in root)
    )

    negative_roots = sorted(
        root for root in roots
        if all(x <= 0 for x in root)
    )

    return roots, positive_roots, negative_roots


# ============================================================
# 4. FIND A2 ROOT PAIRS
# ============================================================

def find_a2_pairs(positive_roots):
    """
    Two simple roots of A2 satisfy:

        (alpha, alpha) = 2
        (beta, beta) = 2
        (alpha, beta) = -1

    Their six roots are:

        alpha
        beta
        alpha + beta
        -alpha
        -beta
        -alpha - beta
    """

    pairs = []

    for a, b in combinations(positive_roots, 2):

        if inner_product(a, b) == -1:
            pairs.append((a, b))

    return pairs


def pairs_are_orthogonal(pair_a, pair_b):

    return all(
        inner_product(a, b) == 0
        for a in pair_a
        for b in pair_b
    )


# ============================================================
# 5. SEARCH FOR A2 x A2 x A2
# ============================================================

def find_a2_cubed(pairs):
    """
    Search for three A2 pairs that are mutually orthogonal.

    This produces a root subsystem:

        A2 x A2 x A2

    The six selected simple roots are linearly independent:
    their Gram matrix consists of three positive-definite
    A2 blocks.
    """

    for i, pair_1 in enumerate(pairs):

        for j in range(i + 1, len(pairs)):

            pair_2 = pairs[j]

            if not pairs_are_orthogonal(pair_1, pair_2):
                continue

            for k in range(j + 1, len(pairs)):

                pair_3 = pairs[k]

                if (
                    pairs_are_orthogonal(pair_1, pair_3)
                    and
                    pairs_are_orthogonal(pair_2, pair_3)
                ):

                    return (
                        pair_1,
                        pair_2,
                        pair_3
                    )

    raise RuntimeError(
        "Could not find an A2 x A2 x A2 subsystem."
    )


# ============================================================
# 6. CONSTRUCT THE SUBGROUP ROOTS
# ============================================================

def construct_subgroup_roots(selected_pairs):

    subgroup_roots = set()
    subgroup_simple_roots = []

    for alpha, beta in selected_pairs:

        subgroup_simple_roots.extend(
            [alpha, beta]
        )

        alpha_plus_beta = add_roots(alpha, beta)

        component_roots = (
            alpha,
            beta,
            alpha_plus_beta,
            negate_root(alpha),
            negate_root(beta),
            negate_root(alpha_plus_beta),
        )

        for root in component_roots:
            subgroup_roots.add(root)

    return subgroup_roots, subgroup_simple_roots


# ============================================================
# 7. CLASSIFY SU(3) REPRESENTATION WEIGHTS
# ============================================================

def classify_complement(roots, subgroup_roots,
                        subgroup_simple_roots):

    complement = roots - subgroup_roots

    # Fundamental 3 of SU(3), in Dynkin-label coordinates.
    fundamental_3 = {
        (1, 0),
        (-1, 1),
        (0, -1),
    }

    # Conjugate representation.
    anti_fundamental_3 = {
        (0, 1),
        (1, -1),
        (-1, 0),
    }

    branching = Counter()
    all_weights = set()

    for root in complement:

        # Six Dynkin labels, two for each SU(3).
        weight = tuple(
            inner_product(root, simple_root)
            for simple_root in subgroup_simple_roots
        )

        all_weights.add(weight)

        sector_weights = (
            weight[0:2],
            weight[2:4],
            weight[4:6],
        )

        signature = []

        for sector_weight in sector_weights:

            if sector_weight in fundamental_3:
                signature.append("3")

            elif sector_weight in anti_fundamental_3:
                signature.append("3bar")

            else:
                raise RuntimeError(
                    "Unexpected SU(3) weight: "
                    f"{sector_weight}"
                )

        branching[tuple(signature)] += 1

    return complement, branching, all_weights


# ============================================================
# 8. MAIN VALIDATION
# ============================================================

def run_e6_embedding():

    print()
    print("V4 E6 ROOT-SYSTEM ENGINE")
    print("=" * 65)

    # Generate roots.
    roots, positive, negative = generate_e6_roots()

    # Basic E6 validation.
    assert len(roots) == 72
    assert len(positive) == 36
    assert len(negative) == 36

    assert all(
        inner_product(root, root) == 2
        for root in roots
    )

    # Verify closure under all simple Weyl reflections.
    reflection_closure = all(
        reflect(root, node) in roots
        for root in roots
        for node in range(RANK)
    )

    assert reflection_closure

    e6_dimension = RANK + len(roots)

    print("Parent algebra: E6")
    print("Rank:", RANK)
    print("Positive roots:", len(positive))
    print("Negative roots:", len(negative))
    print("Total roots:", len(roots))
    print("Dimension:", e6_dimension)

    assert e6_dimension == 78

    print()
    print("E6 ROOT VALIDATION")
    print("-" * 65)
    print("PASS: All roots have squared length 2.")
    print("PASS: All simple Weyl reflections preserve roots.")
    print("PASS: 72 roots generated.")
    print("PASS: E6 dimension is 78.")

    # Find A2 pairs.
    pairs = find_a2_pairs(positive)

    print()
    print("A2 SUBSYSTEM SEARCH")
    print("-" * 65)
    print("Candidate A2 simple-root pairs:", len(pairs))

    # Find three mutually orthogonal A2 systems.
    selected_pairs = find_a2_cubed(pairs)

    subgroup_roots, subgroup_simple_roots = (
        construct_subgroup_roots(selected_pairs)
    )

    print()
    print("SELECTED A2 x A2 x A2 ROOTS")
    print("-" * 65)

    for index, pair in enumerate(selected_pairs, start=1):

        print(f"SU(3) sector {index}:")

        print("  alpha =", pair[0])
        print("  beta  =", pair[1])

        assert inner_product(pair[0], pair[0]) == 2
        assert inner_product(pair[1], pair[1]) == 2
        assert inner_product(pair[0], pair[1]) == -1

    # Verify all three sectors commute at root-system level.
    for i in range(3):
        for j in range(i + 1, 3):
            assert pairs_are_orthogonal(
                selected_pairs[i],
                selected_pairs[j]
            )

    # Each A2 has six roots; three A2 systems have 18.
    assert len(subgroup_roots) == 18

    subgroup_rank = 6
    subgroup_dimension = subgroup_rank + len(subgroup_roots)

    assert subgroup_dimension == 24

    complement, branching, weights = classify_complement(
        roots,
        subgroup_roots,
        subgroup_simple_roots
    )

    print()
    print("SUBGROUP")
    print("-" * 65)
    print("Structure: SU(3) x SU(3) x SU(3)")
    print("Rank:", subgroup_rank)
    print("Subgroup roots:", len(subgroup_roots))
    print("Subgroup dimension:", subgroup_dimension)

    print()
    print("COMPLEMENT")
    print("-" * 65)
    print("Complement roots:", len(complement))
    print("Distinct complement weights:", len(weights))

    assert len(complement) == 54
    assert len(weights) == 54

    # Each representation must occur 27 times.
    assert sorted(branching.values()) == [27, 27]

    # The two representations must be conjugates.
    signatures = set(branching.keys())

    def conjugate_signature(signature):
        return tuple(
            "3bar" if x == "3" else "3"
            for x in signature
        )

    for signature in signatures:
        assert conjugate_signature(signature) in signatures

    print()
    print("COMPLEMENT REPRESENTATION BRANCHING")
    print("-" * 65)

    for signature, count in sorted(branching.items()):

        print(
            "(" + ", ".join(signature) + ")"
            + " : "
            + str(count)
        )

    print()
    print("DIMENSION CHECK")
    print("-" * 65)

    print(
        "78 = 24 + 54"
    )

    print(
        "78 = 8 + 8 + 8 + 27 + 27"
    )

    assert (
        subgroup_dimension + len(complement)
        == e6_dimension
    )

    print()
    print("FINAL VALIDATION")
    print("=" * 65)

    print("PASS: E6 root system generated.")
    print("PASS: E6 root lengths verified.")
    print("PASS: Weyl reflection closure verified.")
    print("PASS: Three mutually orthogonal A2 systems found.")
    print("PASS: SU(3)^3 subgroup dimension = 24.")
    print("PASS: Complement dimension = 54.")
    print("PASS: Complement splits into 27 + 27.")
    print("PASS: Complement representations are conjugates.")

    print()
    print("ALL E6 ROOT-SYSTEM CHECKS PASSED.")


if __name__ == "__main__":
    run_e6_embedding()