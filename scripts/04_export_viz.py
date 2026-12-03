"""
Steg 4: Exportera data till 3D-vyn (viz/data.json).

  python scripts/04_export_viz.py                 # använder communities.csv om den finns, annars components.csv
  python scripts/04_export_viz.py --min-size 8    # minsta gruppstorlek som får egen färg

Båda grupperingarna (komponenter och, om den finns, community detection) läggs i samma fil,
så att 3D-vyn kan växla mellan dem. Community detection är förvald när den finns.

Starta vyn:  python -m http.server 8000   och öppna http://localhost:8000/viz/

Stjärnfärg: från yttemperatur (teff) via svartkroppsapproximation. Saknas teff uppskattas den
från färgindex bp_rp med en kurva anpassad på stjärnorna som har båda.
Punktstorlek: från absolut magnitud (verklig ljusstyrka), inte skenbar.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "data" / "processed"
OUT = ROOT / "viz" / "data.json"


def teff_to_rgb(teff):
    """Tanner Hellands approximation av svartkroppsfärg, teff i Kelvin -> RGB 0..255."""
    t = np.clip(teff, 1000, 40000) / 100.0
    r = np.where(t <= 66, 255, 329.698727446 * np.power(np.maximum(t - 60, 1e-6), -0.1332047592))
    g = np.where(t <= 66,
                 99.4708025861 * np.log(t) - 161.1195681661,
                 288.1221695283 * np.power(np.maximum(t - 60, 1e-6), -0.0755148492))
    b = np.where(t >= 66, 255,
                 np.where(t <= 19, 0, 138.5177312231 * np.log(np.maximum(t - 10, 1e-6)) - 305.0447927307))
    return np.clip(np.stack([r, g, b], axis=1), 0, 255)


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-size", type=int, default=8)
    ap.add_argument("--max-groups", type=int, default=80)
    args = ap.parse_args()

    stars = pd.read_parquet(PROC / "stars.parquet")

    def grouping(csv, col, label):
        grp = pd.read_csv(PROC / csv)[["source_id", col]]
        gcol = stars[["source_id"]].merge(grp, on="source_id", how="left")[col]
        sizes = gcol.value_counts()
        big = sizes[sizes >= args.min_size].head(args.max_groups)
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
        return {"source": label, "group": g.tolist(), "groups": groups}

    groupings = {"components": grouping("components.csv", "component", "connected components")}
    if (PROC / "communities.csv").exists():
        groupings["communities"] = grouping("communities.csv", "community", "community detection in the graph database")
    default = "communities" if "communities" in groupings else "components"

    idx = {sid: i for i, sid in enumerate(stars["source_id"])}
    edges = pd.read_csv(PROC / "edges.csv")
    ea = edges["a"].map(idx).to_numpy()
    eb = edges["b"].map(idx).to_numpy()

    teff = estimate_teff(stars)
    rgb = teff_to_rgb(teff).round().astype(int)

    # Punktstorlek från absolut magnitud: ljusstarkare stjärna = större punkt
    absm = stars["abs_g_mag"].to_numpy(float) if "abs_g_mag" in stars else np.full(len(stars), 5.0)
    absm = np.where(np.isfinite(absm), absm, 8.0)
    size = np.clip(np.power(10, -0.12 * (absm - 6)), 0.5, 5.0)

    def flat(cols, nd=1):  # 0,1 pc / 0,1 km/s räcker visuellt och halverar ungefär filstorleken
        return np.round(stars[cols].to_numpy(dtype=float), nd).ravel().tolist()

    data = {
        "count": int(len(stars)),
        # source_id är 64-bitars heltal -> sträng, annars tappar JavaScript precision
        "ids": stars["source_id"].astype(str).tolist(),
        "pos": flat(["x", "y", "z"]),
        "vel": flat(["vx", "vy", "vz"]),
        "rgb": rgb.ravel().tolist(),
        "size": np.round(size, 2).tolist(),
        "teff": np.round(teff).astype(int).tolist(),
        "dist": np.round(stars["distance_pc"].to_numpy(float), 1).tolist(),
        "mag": np.round(stars["phot_g_mean_mag"].fillna(99).to_numpy(float), 2).tolist() if "phot_g_mean_mag" in stars else [],
        # förvald gruppering på toppnivå, alla i "groupings" för växling i vyn
        "grouping": default,
        "source": groupings[default]["source"],
        "group": groupings[default]["group"],
        "groups": groupings[default]["groups"],
        "groupings": groupings,
        "edges": np.column_stack([ea, eb]).ravel().astype(int).tolist(),
    }
    OUT.write_text(json.dumps(data, separators=(",", ":")))
    print(f"Skrev {OUT} ({OUT.stat().st_size/1e6:.1f} MB): {len(stars):,} stjärnor, {len(edges):,} kanter")
    for k, v in groupings.items():
        print(f"  {k}: {len(v['groups'])} färgade grupper" + ("  (förvald)" if k == default else ""))


if __name__ == "__main__":
    main()
