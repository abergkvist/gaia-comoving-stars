"""
Steg 4: Exportera data till 3D-vyn (viz/data.json).

  python scripts/04_export_viz.py                 # använder communities.csv om den finns, annars components.csv
  python scripts/04_export_viz.py --min-size 8    # minsta gruppstorlek som får egen färg

Båda grupperingarna (komponenter och, om den finns, community detection) läggs i samma fil,
så att 3D-vyn kan växla mellan dem. Community detection är förvald när den finns.

Starta vyn:  python -m http.server 8000   och öppna http://localhost:8000/viz/

Urval: alla stjärnor med färgad grupp i någon gruppering, plus --field-sample slumpvalda övriga
(fast slumpfrö). Grupperna beräknas på alla stjärnor, urvalet görs efteråt.

Namn: grupper som sammanfaller med en hop i katalogen får fältet "name" (se name_groups).

Teff: saknas den uppskattas den från färgindex bp_rp med en kurva anpassad på stjärnorna som har båda.
Stjärnfärg och avstånd räknas ut i vyn (från teff och position).
Punktstorlek: från absolut magnitud (verklig ljusstyrka), inte skenbar.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "data" / "processed"
OUT = ROOT / "viz" / "data.json"
# Utdrag ur Hunt & Reffert 2023 (VizieR J/A+A/673/A114, tabell clusters), dist50 < 330 pc
CATALOG = ROOT / "data" / "catalog" / "hunt_reffert_2023.csv"

COMMON_NAMES = {
    "IC_2391": "Omicron Velorum cluster",
    "IC_2602": "Southern Pleiades",
    "Melotte_20": "Alpha Persei",
    "Melotte_22": "Pleiades",
    "Melotte_25": "Hyades",
    "Melotte_111": "Coma Berenices",
    "NGC_2632": "Praesepe",
    "NGC_6475": "Ptolemy's cluster (M7)",
}

# ICRS -> galaktiska koordinater (samma system som pos och vel)
ICRS_TO_GAL = np.array([[-0.0548755604, -0.8734370902, -0.4838350155],
                        [0.4941094279, -0.4448296300, 0.7469822445],
                        [-0.8676661490, -0.1980763734, 0.4559837762]])


def load_catalog():
    return pd.read_csv(CATALOG)


def name_groups(groups, catalog, max_dist=10.0, max_dv=3.0):
    """Sätter "name" på grupper som ligger vid en katalogiserad hop och rör sig som den.

    Hastigheten jämförs bara tvärs siktlinjen (egenrörelsen). Varje hop namnger högst en grupp.
    """
    ra, dec = np.radians(catalog["ra"].to_numpy(float)), np.radians(catalog["dec"].to_numpy(float))
    dist = catalog["dist_pc"].to_numpy(float)[:, None]
    zero = np.zeros_like(ra)
    unit = np.column_stack([np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)])
    east = np.column_stack([-np.sin(ra), np.cos(ra), zero])
    north = np.column_stack([-np.sin(dec) * np.cos(ra), -np.sin(dec) * np.sin(ra), np.cos(dec)])
    pos = (unit * dist) @ ICRS_TO_GAL.T
    pm = catalog["pmra"].to_numpy(float)[:, None] * east + catalog["pmdec"].to_numpy(float)[:, None] * north
    vtan = (4.74047e-3 * dist * pm) @ ICRS_TO_GAL.T  # mas/år * pc -> km/s

    matches = []
    for i, group in enumerate(groups):
        center, vel = np.array(group["center"]), np.array(group["vel"])
        los = center / np.linalg.norm(center)
        dp = np.linalg.norm(pos - center, axis=1)
        dv = np.linalg.norm(vtan - (vel - (vel @ los) * los), axis=1)
        for j in np.flatnonzero((dp <= max_dist) & (dv <= max_dv)):
            matches.append((dp[j] / max_dist + dv[j] / max_dv, i, j))

    named, used = set(), set()
    for _, i, j in sorted(matches):  # bästa träffen först
        if i not in named and j not in used:
            raw = catalog["name"].iloc[j]
            groups[i]["name"] = COMMON_NAMES.get(raw, raw.replace("_", " "))
            named.add(i)
            used.add(j)


def estimate_teff(df):
    teff = df["teff"].to_numpy(float) if "teff" in df else np.full(len(df), np.nan)
    if "bp_rp" in df:
        bprp = df["bp_rp"].to_numpy(float)
        ok = np.isfinite(teff) & np.isfinite(bprp)
        if ok.sum() > 100:
            # medianteff i bp_rp-intervall, sedan interpolation
            bins = np.quantile(bprp[ok], np.linspace(0, 1, 60))
            centers, meds = [], []
            for lo, hi in zip(bins[:-1], bins[1:]):
                m = ok & (bprp >= lo) & (bprp <= hi)
                if m.sum() > 10:
                    centers.append(np.median(bprp[m]))
                    meds.append(np.median(teff[m]))
            fill = ~np.isfinite(teff) & np.isfinite(bprp)
            teff[fill] = np.interp(bprp[fill], centers, meds)
    return np.where(np.isfinite(teff), teff, 5000.0)


def select_stars(group_arrays, field_sample, seed=0):
    """Radindex att exportera: alla grupperade (g >= 0 i någon gruppering) plus ett urval av övriga."""
    grouped = np.logical_or.reduce([np.asarray(g) >= 0 for g in group_arrays])
    field = np.flatnonzero(~grouped)
    if len(field) > field_sample:
        field = np.random.default_rng(seed).choice(field, field_sample, replace=False)
    return np.sort(np.concatenate([np.flatnonzero(grouped), field]))


def remap_edges(ea, eb, keep, n):
    """Kanter med båda ändar i urvalet, omräknade till nya index, platt [a0,b0,a1,b1,...]."""
    new = np.full(n, -1)
    new[keep] = np.arange(len(keep))
    a, b = new[ea], new[eb]
    ok = (a >= 0) & (b >= 0)
    return np.column_stack([a[ok], b[ok]]).ravel().astype(int)


def build_data(stars, edges, tables, min_size, max_groups, field_sample):
    catalog = load_catalog()

    def grouping(name, col, label):
        gcol = stars[["source_id"]].merge(tables[name][["source_id", col]], on="source_id", how="left")[col]
        if gcol.isna().any():
            step = "steg 2" if name == "components" else "steg 3"
            sys.exit(f"{name}.csv saknar {int(gcol.isna().sum()):,} av stjärnorna, den är från en äldre körning. "
                     f"Kör om {step}.")
        sizes = gcol.value_counts()
        big = sizes[sizes >= min_size].head(max_groups)
        rank = {g: r for r, g in enumerate(big.index)}
        g = gcol.map(rank).fillna(-1).astype(int).to_numpy()
        sub = stars.assign(g=g)
        mean = sub[sub["g"] >= 0].groupby("g")[["vx", "vy", "vz", "distance_pc", "x", "y", "z"]].mean()
        groups = [
            {"size": int(big.iloc[r]),
             "dist": round(float(mean.loc[r, "distance_pc"]), 1),
             "center": [round(float(mean.loc[r, c]), 1) for c in ("x", "y", "z")],
             "vel": [round(float(mean.loc[r, c]), 1) for c in ("vx", "vy", "vz")]}
            for r in range(len(big))
        ]
        name_groups(groups, catalog)
        return {"source": label, "group": g, "groups": groups}

    groupings = {"components": grouping("components", "component", "connected components")}
    if "communities" in tables:
        groupings["communities"] = grouping("communities", "community", "Leiden community detection in Neo4j")
    default = "communities" if "communities" in groupings else "components"

    # teff uppskattas på alla stjärnor, före urvalet
    teff = estimate_teff(stars)

    keep = select_stars([v["group"] for v in groupings.values()], field_sample)
    idx = pd.Series(np.arange(len(stars)), index=stars["source_id"].to_numpy())
    ea = edges["a"].map(idx)
    eb = edges["b"].map(idx)
    if ea.isna().any() or eb.isna().any():
        sys.exit("edges.csv innehåller stjärnor som inte finns i stars.parquet. Kör om steg 2.")
    kept_edges = remap_edges(ea.to_numpy(int), eb.to_numpy(int), keep, len(stars))

    total = len(stars)
    stars, teff = stars.iloc[keep], teff[keep]
    for v in groupings.values():
        v["group"] = v["group"][keep].tolist()

    # Punktstorlek från absolut magnitud: ljusstarkare stjärna = större punkt
    absm = stars["abs_g_mag"].to_numpy(float) if "abs_g_mag" in stars else np.full(len(stars), 5.0)
    absm = np.where(np.isfinite(absm), absm, 8.0)
    size = np.clip(np.power(10, -0.12 * (absm - 6)), 0.5, 5.0)

    def flat(cols, nd=1):  # 0,1 pc / 0,1 km/s räcker visuellt och halverar ungefär filstorleken
        return np.round(stars[cols].to_numpy(dtype=float), nd).ravel().tolist()

    return {
        "count": int(len(stars)),
        "total": int(total),
        # source_id är 64-bitars heltal -> sträng, annars tappar JavaScript precision
        "ids": stars["source_id"].astype(str).tolist(),
        "pos": flat(["x", "y", "z"]),
        "vel": flat(["vx", "vy", "vz"]),
        "size": np.round(size, 2).tolist(),
        "teff": np.round(teff).astype(int).tolist(),
        "mag": np.round(stars["phot_g_mean_mag"].fillna(99).to_numpy(float), 2).tolist() if "phot_g_mean_mag" in stars else [],
        # förvald gruppering, alla i "groupings" för växling i vyn
        "grouping": default,
        "groupings": groupings,
        "edges": kept_edges.tolist(),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-size", type=int, default=8)
    ap.add_argument("--max-groups", type=int, default=200)
    ap.add_argument("--field-sample", type=int, default=200_000, help="antal fältstjärnor att ta med")
    args = ap.parse_args()

    stars = pd.read_parquet(PROC / "stars.parquet")
    edges = pd.read_csv(PROC / "edges.csv")
    tables = {"components": pd.read_csv(PROC / "components.csv")}
    if (PROC / "communities.csv").exists():
        tables["communities"] = pd.read_csv(PROC / "communities.csv")

    data = build_data(stars, edges, tables, args.min_size, args.max_groups, args.field_sample)
    OUT.write_text(json.dumps(data, separators=(",", ":")))
    print(f"Skrev {OUT} ({OUT.stat().st_size/1e6:.1f} MB): {data['count']:,} av {data['total']:,} stjärnor, "
          f"{len(data['edges'])//2:,} kanter")
    for k, v in data["groupings"].items():
        print(f"  {k}: {len(v['groups'])} färgade grupper" + ("  (förvald)" if k == data["grouping"] else "")
              + f", {sum('name' in g for g in v['groups'])} namngivna")
        if len(v["groups"]) == args.max_groups:
            print(f"  Varning: {k} slog i taket --max-groups {args.max_groups}")


if __name__ == "__main__":
    main()
