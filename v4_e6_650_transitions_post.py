"""Stage 20 post-processing: classify NEB results, build transition network.

Reads stage20_shards/shard*.json, classifies each pair as:
  - verified_saddle: |grad| small AND Hessian index >= 1 (true stationary saddle)
  - route_through_vacuum: refined point landed on a known vacuum minimum
  - unresolved: neither (poor convergence or ambiguous)

Builds directed barrier matrix from verified saddles, plus minimax
multi-step routes through intermediate vacua.
"""
import json
import glob
import numpy as np

SHARD_DIR = "stage20_shards"

# vacuum energies (10 nodes: clusters 0-8 + discovered vacuum 9)
vac = np.load("stage184_refined_vacua.npz")
rep = json.load(open("stage184_refined_vacua.json"))
energies = {e["cluster"]: e["energy_refined"] for e in rep}
phis = {e["cluster"]: vac[f"phi_cluster{e['cluster']}"]
        for e in rep}
v9 = np.load("stage20_vacuum9.npz")
energies[9] = float(v9["energy"])
phis[9] = v9["phi_cluster9"]
VACS = sorted(energies)
NVAC = len(VACS)

E_TOL = 2e-4      # energy match tolerance for "landed on vacuum"
G_TOL = 1e-6      # gradient tolerance for "true stationary point"


def classify(r):
    Vs = r["Vs_refined"]
    g = r["saddle_grad"]
    neg = r["hessian"]["neg"]
    zero = r["hessian"]["zero"]
    # energy match to a vacuum?
    matches = [k for k in VACS if abs(Vs - energies[k]) < E_TOL]
    # also check raw distance to vacuum reps
    phi_s = np.array(r["saddle_phi"])
    dmin, dk = min(
        ((float(np.linalg.norm(phi_s - phis[k])), k) for k in VACS))
    if matches or (g < 1e-4 and neg == 0 and dmin < 0.3):
        k = matches[0] if matches else dk
        return {"class": "route_through_vacuum", "via": k,
                "Vs": Vs, "grad": g, "dmin": dmin}
    if g < G_TOL and neg >= 1:
        return {"class": "verified_saddle", "index": neg,
                "zero_modes": zero, "Vs": Vs, "grad": g,
                "dmin": dmin}
    if g < 1e-4 and neg == 0:
        return {"class": "route_through_vacuum", "via": dk,
                "Vs": Vs, "grad": g, "dmin": dmin,
                "note": "index0_unconverged"}
    return {"class": "unresolved", "Vs": Vs, "grad": g,
            "index": neg, "dmin": dmin}


def main():
    allres = []
    for fn in sorted(glob.glob(f"{SHARD_DIR}/shard*.json")):
        allres += json.load(open(fn))["results"]
    allres.sort(key=lambda r: tuple(r["pair"]))
    print(f"{len(allres)} pair results")

    rows = []
    for r in allres:
        c = classify(r)
        i, j = r["pair"]
        rows.append({"pair": [i, j], "Vi": r["Vi"], "Vj": r["Vj"],
                     "line_max": r["line_max"],
                     "Vs_approx": r["Vs_approx"], **c})
        tag = c["class"]
        extra = (f"via={c.get('via')}" if "via" in c
                 else f"idx={c.get('index')}")
        print(f"  ({i:2d},{j:2d}) {tag:22s} {extra:12s} "
              f"Vs={c['Vs']:.6f} g={c['grad']:.1e}")

    # ---- barrier matrix from verified saddles only ----
    # edge weight = saddle energy; directed barrier = Vs - V_from
    INF = 1e9
    # adjacency: node -> list of (neighbor, saddle_energy)
    adj = {k: [] for k in VACS}
    for row, r in zip(rows, allres):
        if row["class"] != "verified_saddle":
            continue
        i, j = row["pair"]
        Vs = row["Vs"]
        adj[i].append((j, Vs))
        adj[j].append((i, Vs))

    # minimax path: for each source s, widest-path (maximin) over saddle
    # energy gives lowest possible max-V route; barrier = that - V_s.
    # Since all edge "costs" for leaving s is Vs_edge - V_s, and we want
    # min over paths of max edge Vs, compute min over paths of max Vs.
    def minmax_route(s, t):
        # widest path: maximize bottleneck = min edge Vs along path
        # we want MINIMAX of Vs: modified Dijkstra on "minimize max Vs"
        best = {s: -INF}
        # cost(node) = minimal achievable max-Vs to reach node
        cost = {s: -INF}
        import heapq
        pq = [(-INF, s)]
        prev = {}
        while pq:
            c, u = heapq.heappop(pq)
            c = -c
            if u == t:
                break
            if c > cost.get(u, INF):
                continue
            for v, Vs in adj[u]:
                nc = max(c, Vs)
                if nc < cost.get(v, INF):
                    cost[v] = nc
                    prev[v] = u
                    heapq.heappush(pq, (-nc, v))
        if t not in cost:
            return None, None
        # reconstruct
        path = [t]
        while path[-1] != s:
            path.append(prev[path[-1]])
        path.reverse()
        return cost[t], path

    B = np.full((NVAC, NVAC), np.nan)
    Bdirect = np.full((NVAC, NVAC), np.nan)
    routes = {}
    for a in range(NVAC):
        for b in range(NVAC):
            if a == b:
                continue
            vs_max, path = minmax_route(a, b)
            if vs_max is not None:
                B[a, b] = vs_max - energies[VACS[a]]
                routes[f"{VACS[a]}->{VACS[b]}"] = {
                    "max_saddle_V": vs_max,
                    "path": path,
                    "n_hops": len(path) - 1}
            # direct saddle barrier (same saddle both directions)
            for row in rows:
                if sorted(row["pair"]) == sorted([VACS[a], VACS[b]]) \
                        and row["class"] == "verified_saddle":
                    i, j = row["pair"]
                    Bdirect[a, b] = row["Vs"] - energies[VACS[a]]

    out = {
        "n_pairs": len(allres),
        "classes": {c: sum(1 for r in rows if r["class"] == c)
                    for c in {r["class"] for r in rows}},
        "rows": rows,
        "barrier_matrix_minimax": B.tolist(),
        "barrier_matrix_direct": Bdirect.tolist(),
        "routes": routes,
        "vacuum_energies": {str(k): v for k, v in energies.items()},
    }
    with open("stage20_network_classified.json", "w") as f:
        json.dump(out, f, indent=2)
    np.save("stage20_barrier_matrix_minimax.npy", B)
    np.save("stage20_barrier_matrix_direct.npy", Bdirect)
    print("\nclasses:", out["classes"])
    print("wrote stage20_network_classified.json, "
          "stage20_barrier_matrix_minimax.npy, "
          "stage20_barrier_matrix_direct.npy")


if __name__ == "__main__":
    main()
