#!/usr/bin/env python3
"""
V4 STAGE 17 — FULL 650-DIMENSIONAL COMPETING VACUUM SEARCH

Purpose:
    Search the complete real E6 650-dimensional scalar
    representation for competing local minima of the
    Babu-Bajc-Susic Benchmark-C potential.

Uses existing cached artifacts:
    e6_basis_650.npy
    e6_d_tensor.npy

Checks:
    1. Basis shape, Hermiticity and normalization.
    2. d-tensor symmetry and normalization.
    3. Benchmark-C vacuum reconstruction.
    4. Torch potential against the audited NumPy contractions.
    5. Multi-start minimization in all 650 real coordinates.
    6. Gradient norm and energy clustering.
    7. Saves all converged candidates for later classification.

Important:
    This is a numerical search for local minima.
    It is NOT a proof that all stationary points have
    been found or that the global minimum is established.

NOTE (fix vs. pasted version):
    potential_from_field uses staged contractions
    (~27^3 intermediates).  The original 6-operand
    torch.einsum forms attempt to allocate ~6 GB and
    fail; the staged forms are algebraically identical
    and were verified against invariant_module.invariants.

Run:
    python v4_e6_650_vacuum_search.py

Optional:
    python v4_e6_650_vacuum_search.py --starts-per-scale 12
    python v4_e6_650_vacuum_search.py --max-iter 1500

Dependencies:
    numpy, torch
"""

import os
import json
import argparse
import numpy as np
import torch

import v4_e6_650_invariants as invariant_module


# ============================================================
# CONFIGURATION
# ============================================================

N = 27
DIM = 650

BASIS_FILE = "e6_basis_650.npy"
D_FILE = "e6_d_tensor.npy"

OUTPUT_FILE = "stage17_vacuum_search.npz"
REPORT_FILE = "stage17_vacuum_search_report.json"

PARAMS = {
    "M2": -1.0,
    "m1": 0.5,
    "m2": 1.0,
    "lam1": 0.15,
    "lam2": 0.20,
    "lam3": 0.20,
    "lam4": 0.20,
    "lam5": 0.15,
}

SEED = 170026
GRAD_TOL = 1e-6
ENERGY_CLUSTER_TOL = 1e-7


# ============================================================
# BENCHMARK C
# ============================================================

def benchmark_vacuum():

    p = PARAMS

    m_eff = (
        p["m1"] + 10.0 * p["m2"]
    ) / (4.0 * np.sqrt(3.0))

    lam_eff = (
        18.0 * p["lam1"]
        + p["lam2"]
        + 7.0 * p["lam3"]
        + 34.0 * p["lam4"]
        + 4.0 * p["lam5"]
    ) / 18.0

    discriminant = (
        m_eff**2 - 4.0 * lam_eff * p["M2"]
    )

    if discriminant < 0:
        raise RuntimeError("Negative vacuum discriminant.")

    s0 = (
        m_eff + np.sqrt(discriminant)
    ) / (2.0 * lam_eff)

    # S = (Q_L - 2 Q_M + Q_N)/(6 sqrt(3)).
    diagonal = (
        [1.0] * 9
        + [-2.0] * 9
        + [1.0] * 9
    )

    S = np.diag(
        np.asarray(diagonal, dtype=np.float64)
        / (6.0 * np.sqrt(3.0))
    )

    X0 = s0 * S

    return s0, m_eff, lam_eff, S, X0


# ============================================================
# LOAD AND VALIDATE CACHED ARTIFACTS
# ============================================================

def load_artifacts():

    if not os.path.exists(BASIS_FILE):
        raise FileNotFoundError(BASIS_FILE)

    if not os.path.exists(D_FILE):
        raise FileNotFoundError(D_FILE)

    E = np.load(BASIS_FILE)
    d = np.load(D_FILE)

    if E.shape != (DIM, N, N):
        raise AssertionError(
            f"Unexpected basis shape: {E.shape}"
        )

    if d.shape != (N, N, N):
        raise AssertionError(
            f"Unexpected d-tensor shape: {d.shape}"
        )

    E = np.asarray(E, dtype=np.complex128)
    d = np.asarray(d, dtype=np.float64)

    herm_error = np.max(
        np.abs(E - E.conj().transpose(0, 2, 1))
    )

    gram = 2.0 * np.einsum(
        "aij,bji->ab",
        E,
        E
    ).real

    basis_error = np.max(
        np.abs(gram - np.eye(DIM))
    )

    trace_error = np.max(
        np.abs(np.trace(E, axis1=1, axis2=2))
    )

    d_symmetry_error = max(
        np.max(np.abs(d - d.transpose(1, 0, 2))),
        np.max(np.abs(d - d.transpose(0, 2, 1))),
        np.max(np.abs(d - d.transpose(2, 1, 0))),
    )

    d_norm = np.einsum(
        "ikl,jkl->ij",
        d,
        d
    )

    d_norm_error = np.max(
        np.abs(d_norm - 10.0 * np.eye(N))
    )

    print("\nARTIFACT VALIDATION")
    print("-" * 68)
    print("Basis shape:", E.shape)
    print("d tensor shape:", d.shape)
    print("Basis Hermiticity:", f"{herm_error:.3e}")
    print("Basis orthonormality:", f"{basis_error:.3e}")
    print("Basis trace:", f"{trace_error:.3e}")
    print("d symmetry:", f"{d_symmetry_error:.3e}")
    print("d normalization:", f"{d_norm_error:.3e}")

    if herm_error > 1e-9:
        raise AssertionError("Basis Hermiticity failed.")

    if basis_error > 1e-8:
        raise AssertionError("Basis orthonormality failed.")

    if trace_error > 1e-8:
        raise AssertionError("Basis tracelessness failed.")

    if d_symmetry_error > 1e-10:
        raise AssertionError("d tensor symmetry failed.")

    if d_norm_error > 1e-8:
        raise AssertionError("d tensor normalization failed.")

    print("PASS: cached artifacts validated.")

    return E, d


# ============================================================
# TORCH POTENTIAL
# ============================================================

def make_potential(E_np, d_np, device):

    E = torch.tensor(
        E_np,
        dtype=torch.complex128,
        device=device
    )

    d = torch.tensor(
        d_np,
        dtype=torch.complex128,
        device=device
    )

    p = PARAMS

    def field_from_coordinates(phi):

        return torch.einsum(
            "a,aij->ij",
            phi.to(torch.complex128),
            E
        )

    def potential_from_field(X):

        X2 = X @ X

        I2 = torch.trace(X2)
        I3a = torch.trace(X2 @ X)

        # Staged contractions (~27^3 intermediates).
        # Algebraically identical to the audited einsum
        # definitions; verified against
        # invariant_module.invariants.

        # I3b = sum X_il X_jm X_kn d_lmn d_ijk
        C1 = torch.einsum("lmn,kn->lmk", d, X)
        C2 = torch.einsum("lmk,jm->ljk", C1, X)
        C3 = torch.einsum("ljk,il->ijk", C2, X)
        I3b = torch.einsum("ijk,ijk->", C3, d)

        I4a = I2 * I2
        I4b = torch.trace(X2 @ X2)

        # I4c = sum X2_ki X2_lj d_ijm d_klm
        U = torch.einsum("klm,lj->kmj", d, X2)
        T = torch.einsum("ki,kmj->ijm", X2, U)
        I4c = torch.einsum("ijm,ijm->", T, d)

        # K_mn = sum d_ijm X_ik X_jl d_kln ; I4d = Tr(K^2)
        P1 = torch.einsum("ijm,ik->jkm", d, X)
        P2 = torch.einsum("jkm,jl->klm", P1, X)
        K = torch.einsum("klm,kln->mn", P2, d)
        I4d = torch.trace(K @ K)

        # I4e = sum X_il X_jm (X2)_kn d_lmn d_ijk
        D1 = torch.einsum("lmn,kn->lmk", d, X2)
        D2 = torch.einsum("lmk,jm->ljk", D1, X)
        D3 = torch.einsum("ljk,il->ijk", D2, X)
        I4e = torch.einsum("ijk,ijk->", D3, d)

        V = (
            p["M2"] * I2
            + p["m1"] * I3a
            + p["m2"] * I3b
            + p["lam1"] * I4a
            + p["lam2"] * I4b
            + p["lam3"] * I4c
            + p["lam4"] * I4d
            + p["lam5"] * I4e
        )

        return V.real

    def potential_from_coordinates(phi):

        X = field_from_coordinates(phi)

        return potential_from_field(X)

    return E, d, potential_from_coordinates


# ============================================================
# COORDINATE HELPERS
# ============================================================

def coordinates_of_field(E, X):

    return (
        2.0 * np.einsum(
            "aij,ji->a",
            E,
            X
        ).real
    )


# ============================================================
# NUMPY / TORCH CROSS-CHECK
# ============================================================

def audit_potential(E, d, potential, device):

    rng = np.random.default_rng(1700)

    coefficients = rng.normal(size=DIM)
    coefficients *= 1.25 / np.linalg.norm(coefficients)

    X = np.einsum(
        "a,aij->ij",
        coefficients,
        E
    )

    values = invariant_module.invariants(X, d)

    p = PARAMS

    V_numpy = (
        p["M2"] * values["I2"]
        + p["m1"] * values["I3a"]
        + p["m2"] * values["I3b"]
        + p["lam1"] * values["I4a"]
        + p["lam2"] * values["I4b"]
        + p["lam3"] * values["I4c"]
        + p["lam4"] * values["I4d"]
        + p["lam5"] * values["I4e"]
    )

    phi = torch.tensor(
        coefficients,
        dtype=torch.float64,
        device=device
    )

    with torch.no_grad():
        V_torch = potential(phi).item()

    error = abs(
        V_torch - float(np.real(V_numpy))
    )

    print("\nPOTENTIAL CROSS-CHECK")
    print("-" * 68)
    print(f"NumPy potential: {float(np.real(V_numpy)):.12f}")
    print(f"Torch potential: {V_torch:.12f}")
    print(f"Absolute error:  {error:.3e}")

    if error > 1e-8:
        raise AssertionError(
            "NumPy/Torch potential mismatch."
        )

    print("PASS: potential implementations agree.")


# ============================================================
# OPTIMIZATION STARTS
# ============================================================

def build_initial_conditions(
    phi0,
    starts_per_scale,
    seed
):

    rng = np.random.default_rng(seed)

    starts = [phi0.copy()]

    # Perturbations around the known vacuum.
    noise_scales = [0.25, 0.75, 1.5, 3.0]

    for scale in noise_scales:

        for _ in range(starts_per_scale):

            noise = rng.normal(size=DIM)

            noise /= np.linalg.norm(noise)

            starts.append(
                phi0 + scale * noise
            )

    # Independent directions at several field radii.
    radii = [0.5, 1.5, 3.0, 5.0]

    for radius in radii:

        for _ in range(starts_per_scale):

            direction = rng.normal(size=DIM)

            direction /= np.linalg.norm(direction)

            starts.append(
                radius * direction
            )

    return starts


# ============================================================
# SINGLE FULL-SPACE MINIMIZATION
# ============================================================

def minimize_from_start(
    initial,
    potential,
    device,
    max_iter
):

    phi = torch.tensor(
        initial,
        dtype=torch.float64,
        device=device,
        requires_grad=True
    )

    optimizer = torch.optim.LBFGS(
        [phi],
        lr=1.0,
        max_iter=max_iter,
        max_eval=max_iter * 2,
        tolerance_grad=1e-10,
        tolerance_change=1e-14,
        history_size=50,
        line_search_fn="strong_wolfe"
    )

    def closure():

        optimizer.zero_grad(set_to_none=True)

        loss = potential(phi)

        if not torch.isfinite(loss):
            raise FloatingPointError(
                "Non-finite potential during optimization."
            )

        loss.backward()

        if phi.grad is None:
            raise RuntimeError("Missing gradient.")

        if not torch.isfinite(phi.grad).all():
            raise FloatingPointError(
                "Non-finite gradient during optimization."
            )

        return loss

    try:

        optimizer.step(closure)

        with torch.enable_grad():

            final_loss = potential(phi)

            final_gradient = torch.autograd.grad(
                final_loss,
                phi
            )[0]

        coordinates = phi.detach().cpu().numpy()

        energy = float(
            final_loss.detach().cpu()
        )

        gradient_norm = float(
            torch.linalg.vector_norm(
                final_gradient
            ).detach().cpu()
        )

        gradient_max = float(
            torch.max(
                torch.abs(final_gradient)
            ).detach().cpu()
        )

        finite = (
            np.isfinite(energy)
            and np.isfinite(gradient_norm)
            and np.all(np.isfinite(coordinates))
        )

        return {
            "coordinates": coordinates,
            "energy": energy,
            "gradient_norm": gradient_norm,
            "gradient_max": gradient_max,
            "finite": bool(finite),
            "error": None,
        }

    except Exception as exc:

        return {
            "coordinates": None,
            "energy": np.nan,
            "gradient_norm": np.inf,
            "gradient_max": np.inf,
            "finite": False,
            "error": repr(exc),
        }


# ============================================================
# ENERGY CLUSTERING
# ============================================================

def cluster_candidates(results):

    valid = [
        r for r in results
        if r["finite"]
        and r["gradient_norm"] < GRAD_TOL
    ]

    valid.sort(
        key=lambda r: r["energy"]
    )

    clusters = []

    for result in valid:

        placed = False

        for cluster in clusters:

            reference = cluster["energy"]

            tolerance = ENERGY_CLUSTER_TOL * max(
                1.0,
                abs(reference),
                abs(result["energy"])
            )

            if abs(
                result["energy"] - reference
            ) <= tolerance:

                cluster["members"].append(result)

                placed = True
                break

        if not placed:

            clusters.append({
                "energy": result["energy"],
                "members": [result],
            })

    return clusters


# ============================================================
# MAIN
# ============================================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--starts-per-scale",
        type=int,
        default=6
    )

    parser.add_argument(
        "--max-iter",
        type=int,
        default=800
    )

    parser.add_argument(
        "--cpu",
        action="store_true"
    )

    args = parser.parse_args()

    if args.starts_per_scale < 1:
        raise ValueError(
            "--starts-per-scale must be positive."
        )

    torch.set_default_dtype(torch.float64)

    if args.cpu:
        device = torch.device("cpu")
    else:
        device = torch.device(
            "cuda" if torch.cuda.is_available() else "cpu"
        )

    print("=" * 76)
    print("V4 STAGE 17 — FULL 650-DIMENSIONAL VACUUM SEARCH")
    print("=" * 76)

    print("Device:", device)
    print("Random seed:", SEED)
    print("Starts per scale:", args.starts_per_scale)
    print("LBFGS max iterations:", args.max_iter)

    # --------------------------------------------------------
    # 1. Load and validate
    # --------------------------------------------------------

    E_np, d_np = load_artifacts()

    E, d, potential = make_potential(
        E_np,
        d_np,
        device
    )

    # --------------------------------------------------------
    # 2. Validate potential implementation
    # --------------------------------------------------------

    audit_potential(
        E_np,
        d_np,
        potential,
        device
    )

    # --------------------------------------------------------
    # 3. Benchmark vacuum
    # --------------------------------------------------------

    s0, m_eff, lam_eff, S, X0 = benchmark_vacuum()

    phi0 = coordinates_of_field(
        E_np,
        X0
    )

    X_reconstructed = np.einsum(
        "a,aij->ij",
        phi0,
        E_np
    )

    reconstruction_error = np.max(
        np.abs(X_reconstructed - X0)
    )

    if reconstruction_error > 1e-9:
        raise AssertionError(
            "Benchmark vacuum reconstruction failed."
        )

    phi0_t = torch.tensor(
        phi0,
        dtype=torch.float64,
        device=device
    )

    with torch.no_grad():
        V0 = float(potential(phi0_t).item())

    print("\nBENCHMARK C REFERENCE")
    print("-" * 68)
    print(f"m_eff:       {m_eff:.12f}")
    print(f"lambda_eff:  {lam_eff:.12f}")
    print(f"s0:          {s0:.12f}")
    print(f"||phi0||:    {np.linalg.norm(phi0):.12f}")
    print(f"V(phi0):     {V0:.12f}")
    print(f"reconstruct: {reconstruction_error:.3e}")

    # Verify stationarity before searching.
    phi_check = torch.tensor(
        phi0,
        dtype=torch.float64,
        device=device,
        requires_grad=True
    )

    V_check = potential(phi_check)

    grad_check = torch.autograd.grad(
        V_check,
        phi_check
    )[0]

    benchmark_gradient = float(
        torch.linalg.vector_norm(grad_check).item()
    )

    print(
        f"Benchmark gradient norm: "
        f"{benchmark_gradient:.3e}"
    )

    if benchmark_gradient > 1e-7:
        raise AssertionError(
            "Known Benchmark-C vacuum failed stationarity."
        )

    # --------------------------------------------------------
    # 4. Build multi-start initial conditions
    # --------------------------------------------------------

    starts = build_initial_conditions(
        phi0,
        args.starts_per_scale,
        SEED
    )

    print("\nMULTI-START SEARCH")
    print("-" * 68)
    print("Total initial conditions:", len(starts))

    # --------------------------------------------------------
    # 5. Optimize every initial condition
    # --------------------------------------------------------

    results = []

    for index, initial in enumerate(starts, start=1):

        result = minimize_from_start(
            initial,
            potential,
            device,
            args.max_iter
        )

        results.append(result)

        if result["finite"]:

            status = (
                "STATIONARY"
                if result["gradient_norm"] < GRAD_TOL
                else "NOT CONVERGED"
            )

            print(
                f"[{index:03d}/{len(starts):03d}] "
                f"V={result['energy']:+.10f}  "
                f"|grad|={result['gradient_norm']:.3e}  "
                f"{status}"
            )

        else:

            print(
                f"[{index:03d}/{len(starts):03d}] "
                f"FAILED: {result['error']}"
            )

    # --------------------------------------------------------
    # 6. Cluster stationary minima
    # --------------------------------------------------------

    clusters = cluster_candidates(results)

    print("\nSEARCH SUMMARY")
    print("=" * 76)

    successful = sum(
        1 for r in results
        if r["finite"]
    )

    stationary = sum(
        1 for r in results
        if r["finite"]
        and r["gradient_norm"] < GRAD_TOL
    )

    print("Total starts:", len(results))
    print("Finite optimizations:", successful)
    print("Stationary endpoints:", stationary)
    print("Distinct energy clusters:", len(clusters))

    print("\nENERGY CLUSTERS")
    print("-" * 76)

    for i, cluster in enumerate(clusters, start=1):

        members = cluster["members"]

        best = min(
            members,
            key=lambda r: r["gradient_norm"]
        )

        print(
            f"Cluster {i}: "
            f"V={cluster['energy']:+.12f}  "
            f"members={len(members)}  "
            f"best |grad|={best['gradient_norm']:.3e}"
        )

    # --------------------------------------------------------
    # 7. Compare with Benchmark C
    # --------------------------------------------------------

    if clusters:

        lowest = clusters[0]["energy"]

        difference = lowest - V0

        print("\nBENCHMARK COMPARISON")
        print("-" * 68)
        print(f"Benchmark C energy: {V0:+.12f}")
        print(f"Lowest found energy: {lowest:+.12f}")
        print(f"Difference:          {difference:+.12e}")

        if difference < -1e-7:
            verdict = "LOWER_ENERGY_COMPETITOR_FOUND"

        elif abs(difference) <= 1e-7:
            verdict = "NO_LOWER_ENERGY_FOUND"

        else:
            verdict = "ALL_FOUND_CANDIDATES_ABOVE_BENCHMARK"

    else:

        lowest = None
        difference = None
        verdict = "NO_STATIONARY_ENDPOINTS"

    print("\nINITIAL SEARCH VERDICT:", verdict)

    # --------------------------------------------------------
    # 8. Save reproducible results
    # --------------------------------------------------------

    saved_coordinates = []
    saved_energies = []
    saved_gradients = []
    saved_cluster_ids = []

    for cluster_id, cluster in enumerate(clusters):

        for member in cluster["members"]:

            saved_coordinates.append(
                member["coordinates"]
            )

            saved_energies.append(
                member["energy"]
            )

            saved_gradients.append(
                member["gradient_norm"]
            )

            saved_cluster_ids.append(
                cluster_id
            )

    np.savez_compressed(
        OUTPUT_FILE,
        coordinates=np.asarray(
            saved_coordinates,
            dtype=np.float64
        ).reshape(-1, DIM),
        energies=np.asarray(
            saved_energies,
            dtype=np.float64
        ),
        gradient_norms=np.asarray(
            saved_gradients,
            dtype=np.float64
        ),
        cluster_ids=np.asarray(
            saved_cluster_ids,
            dtype=np.int64
        ),
        benchmark_coordinates=phi0,
        benchmark_energy=V0,
        seed=SEED,
    )

    report = {
        "stage": "17",
        "seed": SEED,
        "device": str(device),
        "parameters": PARAMS,
        "benchmark": {
            "s0": float(s0),
            "m_eff": float(m_eff),
            "lambda_eff": float(lam_eff),
            "energy": float(V0),
            "gradient_norm": benchmark_gradient,
        },
        "search": {
            "starts": len(starts),
            "finite_optimizations": successful,
            "stationary_endpoints": stationary,
            "distinct_energy_clusters": len(clusters),
            "gradient_tolerance": GRAD_TOL,
            "energy_cluster_tolerance": ENERGY_CLUSTER_TOL,
            "lowest_found_energy": lowest,
            "difference_from_benchmark": difference,
            "verdict": verdict,
        },
        "clusters": [
            {
                "energy": float(c["energy"]),
                "members": len(c["members"]),
                "best_gradient_norm": float(
                    min(
                        x["gradient_norm"]
                        for x in c["members"]
                    )
                ),
            }
            for c in clusters
        ],
    }

    with open(
        REPORT_FILE,
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            report,
            f,
            indent=2
        )

    print("\nSAVED")
    print("-" * 68)
    print(OUTPUT_FILE)
    print(REPORT_FILE)

    print("\nSTAGE 17 INITIAL SEARCH COMPLETE.")
    print(
        "Remember: multi-start convergence is numerical evidence, "
        "not a global-minimum proof."
    )


if __name__ == "__main__":
    main()
