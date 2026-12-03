# gaia4: Gaia DR4 as a 3D graph

A graph demo on ESA's Gaia Data Release 4. Stars that are close to each other **and** move alike
are connected by `COMOVES` edges. Community detection then finds star clusters and moving groups,
shown in 3D in real spatial coordinates. The time slider plays the stars' motion forward and back
by millions of years: field stars disperse while the graph's groups stay together.

## Getting started

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Put the Gaia extract (VOTable, `.vo`/`.vot`) in `data/raw/`.

```bash
python scripts/01_convert.py          # VOTable -> stars.parquet (x,y,z in pc, vx,vy,vz in km/s)
python scripts/02_build_edges.py      # kNN + velocity filter -> edges.csv (+ components.csv as fallback)
docker compose up -d --wait neo4j     # optional (with the next line): graph database + Leiden community detection
python scripts/03_load_graph.py
python scripts/04_export_viz.py       # -> viz/data.json
python -m http.server 8000            # open http://localhost:8000/viz/
```

Step 3 can be skipped. The 3D view then colors by connected components instead.

### Graph database

Neo4j with Graph Data Science (Leiden), via [compose.yaml](compose.yaml):
```bash
docker compose up -d --wait neo4j
python scripts/03_load_graph.py
```
Neo4j Browser: http://localhost:7475. Stop with `docker compose down` (data is kept; `down -v` deletes it).

Example queries are in `cypher/demo_queries.cypher`.

## GitHub Pages

`viz/data.json` is checked in, so the view can be served directly from GitHub Pages:
Settings → Pages → Deploy from a branch → `main` / `(root)`.
The root `index.html` redirects to `viz/`.

Every new version of `data.json` (about 23 MB, about 8 MB compressed in transfer) is added to the git history, so regenerate it deliberately.

## Data extract (ADQL in the Gaia Archive)

Required columns: `source_id, ra, dec, parallax, parallax_over_error, pmra, pmdec, radial_velocity`.
Nice to have: `phot_g_mean_mag, bp_rp`.

```sql
SELECT source_id, ra, dec, parallax, parallax_over_error, pmra, pmdec,
       radial_velocity, phot_g_mean_mag, bp_rp
FROM gaiadr4.gaia_source            -- verify the table name in the archive
WHERE parallax > 7                  -- within ~143 pc
  AND parallax_over_error > 10
  AND radial_velocity IS NOT NULL
```

## The 3D view

- **Star color** from surface temperature (`teff`, blackbody color). If missing, it is estimated from `bp_rp`.
- **Point size** from absolute magnitude, i.e. true luminosity.
- **Time** is applied entirely on the GPU (vertex shader), so the animation costs nothing per star in JavaScript.
- **Reference frame:** "local mean" subtracts the stars' median motion. The field then stands still and the groups drift away as coherent clouds. "Sun" shows the motion relative to us.
- **Click a star** for its id, distance, temperature and group. "Focus group" dims everything else.
- **Switch grouping** between "Components" (step 2, no database) and "Community (Neo4j)" (step 3, Leiden).
  Both are stored in the same `data.json`. The buttons only appear when step 3 has been run.

## Graph model

```
(:Star {source_id, x, y, z, vx, vy, vz, distance_pc, phot_g_mean_mag, bp_rp, community})
(:Star)-[:COMOVES {dist_pc, dv_kms}]->(:Star)
```

## Parameters to tune (`02_build_edges.py`)

| Flag | Default | Effect |
|---|---|---|
| `--k` | 20 | neighbors to test per star |
| `--max-dist` | 15 pc | higher gives larger, looser groups |
| `--max-dv` | 2.0 km/s | higher gives more false edges between field stars |

## Known limitations

- Parallax uncertainty stretches clusters along the line of sight. Raise `--min-poe` in step 1 if they look cigar-shaped.
- Only stars with a radial velocity are used by default (`--allow-no-rv` relaxes this, but velocity comparison gets worse).
- Velocities are relative to the Sun, so in the Sun frame the whole field drifts in the animation. What you are looking for is *common* motion.
- Sanity check: with the default parameters the Hyades (48 pc), Pleiades (136 pc), Coma Berenices (86 pc),
  Tucana–Horologium (45 pc) and the Scorpius–Centaurus subgroups (LCC, UCL, Upper Sco, 110–140 pc) show up.
- Motion is a linear extrapolation. The Galaxy's gravity is ignored, which is reasonable over a few million years.

## Attribution

Gaia data is open and free to use, provided the source is credited as ESA/Gaia/DPAC.

This work has made use of data from the European Space Agency (ESA) mission
*Gaia* (https://www.cosmos.esa.int/gaia), processed by the *Gaia*
Data Processing and Analysis Consortium (DPAC,
https://www.cosmos.esa.int/web/gaia/dpac/consortium). Funding for the DPAC
has been provided by national institutions, in particular the institutions
participating in the *Gaia* Multilateral Agreement.

The app icon is based on [Twemoji 1f31f](https://github.com/twitter/twemoji/blob/v14.0.2/assets/svg/1f31f.svg), copyright 2020 Twitter, Inc and other contributors, licensed under [CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/).
