
#!/usr/bin/env python3

"""
V4 PHASE II - DEGREE OF FREEDOM AUDIT

Calculates standard four-dimensional local physical
polarization counts under explicitly stated assumptions.

No field identities are assigned to V4.
"""


def massless_vector_dof(generator_count):
    if generator_count < 0:
        raise ValueError("Generator count cannot be negative.")

    return 2 * generator_count


def massive_vector_dof(generator_count):
    if generator_count < 0:
        raise ValueError("Generator count cannot be negative.")

    return 3 * generator_count


def massless_pform_dof(dimension, rank):
    """
    Physical polarizations of a massless Abelian p-form:

        C(D - 2, p)

    Requires 0 <= p <= D - 2.
    """

    if dimension < 3:
        raise ValueError("Spacetime dimension must be at least 3.")

    if rank < 0 or rank > dimension - 2:
        return 0

    from math import comb
    return comb(dimension - 2, rank)


def report(name, generators):
    modes = massless_vector_dof(generators)

    print(f"{name:24s}")
    print(f"  Generators: {generators}")
    print(f"  Massless polarizations: {modes}")
    print()


def main():

    print("V4 DEGREE OF FREEDOM AUDIT")
    print("=" * 60)

    report("SU(3) x SU(3) x SU(3)", 24)
    report("E6 parent", 78)
    report("SU(9) parent", 80)

    print("ADDITIONAL PARENT MODES")
    print("-" * 60)

    print("E6 complement:")
    print("  54 generators")
    print("  108 additional massless polarizations")

    print()

    print("SU(9) complement relative to SU(3)^3:")
    print("  2 central generators")
    print("  54 off-diagonal generators")
    print("  112 additional massless polarizations")

    print()

    print("TENSOR FIELD COMPARISON")
    print("-" * 60)

    print(
        "Massless 1-form in 4D:",
        massless_pform_dof(4, 1)
    )

    print(
        "Massless 2-form potential in 4D:",
        massless_pform_dof(4, 2)
    )

    print("Independent algebraic 2-form with only X^2: 0 propagating modes")

    print()
    print("ALL DIMENSION COUNTS COMPLETED.")


if __name__ == "__main__":
    main()
