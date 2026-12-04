#!/usr/bin/env python3
"""Stage 21 addendum: Hessian spectrum for vacuum 9 (needed for
Goldstone nullity audit). Reuses stage184 machinery."""
import numpy as np
import torch

import v4_e6_650_vacuum_search as vs
import v4_e6_650_vacuum_classify as vc
from v4_e6_650_refine import hessian_np, spectrum_info


def main():
    torch.set_default_dtype(torch.float64)
    device = torch.device("cpu")
    E_np, d_np = vs.load_artifacts()
    gens_np = vc.load_generators()
    _, _, potential = vs.make_potential(E_np, d_np, device)

    phi9 = np.load("stage20_vacuum9_polished.npy")
    H = hessian_np(potential, phi9, device)
    spec = spectrum_info(H)
    ev = spec.pop("eigvals")
    np.savez("stage21_vac9_hessian.npz", eigvals=ev)
    print({k: v for k, v in spec.items()})


if __name__ == "__main__":
    main()
