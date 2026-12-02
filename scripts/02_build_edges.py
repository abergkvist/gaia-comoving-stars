"""
Steg 2: Bygg COMOVES-kanter: stjärnor som ligger nära varandra OCH rör sig likadant.

  python scripts/02_build_edges.py                       # default k=20, max 15 pc, max 2.0 km/s
  python scripts/02_build_edges.py --k 20 --max-dist 5 --max-dv 1.0

Ut: data/processed/edges.csv  (a, b, dist_pc, dv_kms)  där a/b är source_id
    data/processed/components.csv (source_id, component)  -- enkel fallback om ingen grafdatabas körs

Tumregler: högre --max-dv eller --max-dist ger fler kanter och större, grötigare grupper.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "data" / "processed"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=20, help="antal närmaste grannar att pröva per stjärna")
    ap.add_argument("--max-dist", type=float, default=15.0, help="max avstånd i pc")
    ap.add_argument("--max-dv", type=float, default=2.0, help="max hastighetsskillnad i km/s")
    args = ap.parse_args()

    df = pd.read_parquet(PROC / "stars.parquet")
    pos = df[["x", "y", "z"]].to_numpy()
    vel = df[["vx", "vy", "vz"]].to_numpy()
    n = len(df)
    print(f"{n:,} stjärnor. Söker {args.k} grannar inom {args.max_dist} pc ...")

    tree = cKDTree(pos)
    k = min(args.k + 1, n)
    dist, idx = tree.query(pos, k=k, distance_upper_bound=args.max_dist)

    i = np.repeat(np.arange(n), k - 1)
    j = idx[:, 1:].ravel()
    d = dist[:, 1:].ravel()
    ok = np.isfinite(d) & (j < n)
    i, j, d = i[ok], j[ok], d[ok]

    dv = np.linalg.norm(vel[i] - vel[j], axis=1)
    ok = dv <= args.max_dv
    i, j, d, dv = i[ok], j[ok], d[ok], dv[ok]

    # oriktad graf: behåll varje par en gång
    a, b = np.minimum(i, j), np.maximum(i, j)
    edges = pd.DataFrame({"ia": a, "ib": b, "dist_pc": d, "dv_kms": dv}).drop_duplicates(["ia", "ib"])
    sid = df["source_id"].to_numpy()
    out = pd.DataFrame({
        "a": sid[edges["ia"]],
        "b": sid[edges["ib"]],
        "dist_pc": edges["dist_pc"].round(3),
        "dv_kms": edges["dv_kms"].round(3),
    })
    out.to_csv(PROC / "edges.csv", index=False)

    deg = np.bincount(np.concatenate([edges["ia"], edges["ib"]]), minlength=n)
    print(f"{len(out):,} kanter. {np.count_nonzero(deg):,} stjärnor har minst en kant, "
          f"medelgrad bland dem {deg[deg > 0].mean():.1f}")

    # Fallback-gruppering: sammanhängande komponenter (grovt men kräver ingen databas)
    m = coo_matrix((np.ones(len(edges)), (edges["ia"], edges["ib"])), shape=(n, n))
    _, labels = connected_components(m, directed=False)
    pd.DataFrame({"source_id": sid, "component": labels}).to_csv(PROC / "components.csv", index=False)
    sizes = pd.Series(labels).value_counts()
    print("Största komponenter (antal stjärnor):", sizes.head(10).tolist())


if __name__ == "__main__":
    main()
