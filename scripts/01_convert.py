"""
Steg 1: Läs Gaia-uttag (VOTable) och räkna om till 3D-position och hastighet.

  python scripts/01_convert.py                     # tar första VOTable i data/raw/
  python scripts/01_convert.py data/raw/min.vo     # eller ange fil
  python scripts/01_convert.py --allow-no-rv       # behåll stjärnor utan radialhastighet (sätts till 0, sämre kvalitet)

Ut: data/processed/stars.parquet och stars.csv
Koordinater: galaktiska kartesiska, solen i origo. x mot galaxens centrum, z mot galaktiska nordpolen.
Enheter: position i parsek (pc), hastighet i km/s (relativt solen).
"""
import argparse
import glob
import sys
from pathlib import Path

import astropy.units as u
import numpy as np
from astropy.coordinates import Galactic, SkyCoord
from astropy.table import Table

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"

REQUIRED = ["source_id", "ra", "dec", "parallax", "pmra", "pmdec"]
OPTIONAL = ["radial_velocity", "radial_velocity_error", "parallax_over_error", "ruwe",
            "phot_g_mean_mag", "bp_rp", "teff", "logg", "mh", "phot_variable_flag"]


def find_input(arg):
    if arg:
        return Path(arg)
    for pattern in ("*.vo", "*.vot", "*.votable", "*.xml", "*.vo.gz", "*.vot.gz"):
        hits = sorted(glob.glob(str(RAW / pattern)))
        if hits:
            return Path(hits[0])
    sys.exit(f"Hittade ingen VOTable i {RAW}. Lägg filen där eller ange sökväg.")


def col(t, name):
    """Returnerar kolumn som float-array med NaN för saknade värden."""
    c = t[name]
    arr = np.array(c.filled(np.nan) if hasattr(c, "filled") else c, dtype=float)
    return arr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file", nargs="?")
    ap.add_argument("--min-poe", type=float, default=10.0, help="minsta parallax_over_error (default 10)")
    ap.add_argument("--allow-no-rv", action="store_true")
    ap.add_argument("--max-ruwe", type=float, default=1.4, help="högsta RUWE om kolumnen finns (default 1.4)")
    args = ap.parse_args()

    path = find_input(args.file)
    print(f"Läser {path} ...")
    t = Table.read(path, format="votable")
    # Gaia-arkivet returnerar ibland versaler (t.ex. SOURCE_ID) – normalisera till gemener
    for name in list(t.colnames):
        if name != name.lower():
            t.rename_column(name, name.lower())
    print(f"  {len(t):,} rader, kolumner: {t.colnames}")

    missing = [c for c in REQUIRED if c not in t.colnames]
    if missing:
        sys.exit(f"Saknar nödvändiga kolumner: {missing}")

    plx = col(t, "parallax")
    keep = np.isfinite(plx) & (plx > 0)
    for c in ("ra", "dec", "pmra", "pmdec"):
        keep &= np.isfinite(col(t, c))

    if "parallax_over_error" in t.colnames:
        keep &= col(t, "parallax_over_error") > args.min_poe
    elif "parallax_error" in t.colnames:
        keep &= plx / col(t, "parallax_error") > args.min_poe
    else:
        print("  Varning: ingen parallaxosäkerhet i uttaget, hoppar över kvalitetsfilter.")

    if "ruwe" in t.colnames:
        keep &= col(t, "ruwe") <= args.max_ruwe
    if "unreliable_astrometry" in t.colnames:
        flag = t["unreliable_astrometry"]
        flag = np.array(flag.filled(True) if hasattr(flag, "filled") else flag, dtype=bool)
        print(f"  {flag.sum():,} stjärnor flaggade unreliable_astrometry tas bort")
        keep &= ~flag

    has_rv = "radial_velocity" in t.colnames
    rv = col(t, "radial_velocity") if has_rv else np.full(len(t), np.nan)
    if not args.allow_no_rv:
        if not has_rv:
            sys.exit("Uttaget saknar radial_velocity. Kör med --allow-no-rv eller hämta om med den kolumnen.")
        keep &= np.isfinite(rv)

    t = t[keep]
    rv = rv[keep]
    print(f"  {len(t):,} stjärnor kvar efter filtrering")

    rv_known = np.isfinite(rv)
    rv = np.where(rv_known, rv, 0.0)

    c = SkyCoord(
        ra=col(t, "ra") * u.deg,
        dec=col(t, "dec") * u.deg,
        distance=(1000.0 / col(t, "parallax")) * u.pc,
        pm_ra_cosdec=col(t, "pmra") * u.mas / u.yr,
        pm_dec=col(t, "pmdec") * u.mas / u.yr,
        radial_velocity=rv * u.km / u.s,
        frame="icrs",
    ).transform_to(Galactic())

    cart = c.cartesian
    vel = cart.differentials["s"]

    df = t[[n for n in REQUIRED + OPTIONAL if n in t.colnames]].to_pandas()
    df["distance_pc"] = 1000.0 / df["parallax"]
    if "phot_g_mean_mag" in df:
        # absolut magnitud (hur ljusstark stjärnan verkligen är, oberoende av avstånd)
        df["abs_g_mag"] = df["phot_g_mean_mag"] + 5 + 5 * np.log10(df["parallax"] / 1000.0)
    df["x"] = cart.x.to_value(u.pc)
    df["y"] = cart.y.to_value(u.pc)
    df["z"] = cart.z.to_value(u.pc)
    df["vx"] = vel.d_x.to_value(u.km / u.s)
    df["vy"] = vel.d_y.to_value(u.km / u.s)
    df["vz"] = vel.d_z.to_value(u.km / u.s)
    df["rv_known"] = rv_known

    OUT.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT / "stars.parquet", index=False)
    df.to_csv(OUT / "stars.csv", index=False)
    print(f"Skrev {OUT/'stars.parquet'} och stars.csv")
    print(df[["distance_pc", "vx", "vy", "vz"]].describe().round(1).to_string())


if __name__ == "__main__":
    main()
