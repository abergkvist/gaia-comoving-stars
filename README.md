# gaia4: Gaia DR4 som graf i 3D

Grafdemo på ESA:s Gaia Data Release 4. Stjärnor som ligger nära varandra **och** rör sig likadant
kopplas ihop med `COMOVES`-kanter. Community detection hittar sedan stjärnhopar och rörelsegrupper,
som visas i 3D i verkliga rumskoordinater. Tidsreglaget spolar stjärnornas rörelse ±2 miljoner år:
fältstjärnorna sprids medan grafens grupper håller ihop.

## Kom igång

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Lägg Gaia-uttaget (VOTable, `.vo`/`.vot`) i `data/raw/`.

```bash
python scripts/01_convert.py          # VOTable -> stars.parquet (x,y,z i pc, vx,vy,vz i km/s)
python scripts/02_build_edges.py      # kNN + hastighetsfilter -> edges.csv (+ components.csv som fallback)
python scripts/03_load_graph.py --db memgraph --uri bolt://localhost:7690   # valfritt: ladda i grafdatabas + community detection
python scripts/04_export_viz.py       # -> viz/data.json
python -m http.server 8000            # öppna http://localhost:8000/viz/
```

Steg 3 kan hoppas över. Då färgar 3D-vyn efter sammanhängande komponenter i stället.

### Grafdatabas

Memgraph med MAGE (Louvain):
```bash
docker compose up -d --wait memgraph
python scripts/03_load_graph.py --db memgraph --uri bolt://localhost:7690
```

Neo4j med Graph Data Science (Leiden), via [compose.yaml](compose.yaml):
```bash
docker compose up -d --wait neo4j
python scripts/03_load_graph.py --db neo4j --uri bolt://localhost:7689 --user neo4j --password gaia4secret
```
Neo4j Browser: http://localhost:7475. Stoppa med `docker compose down` (data ligger kvar; `down -v` raderar den).

Exempelfrågor finns i `cypher/demo_queries.cypher`.

## GitHub Pages

`viz/data.json` checkas in, så vyn kan visas direkt från GitHub Pages:
Settings → Pages → Deploy from a branch → `main` / `(root)`.
Rotens `index.html` vidarebefordrar till `viz/`.

Varje ny version av `data.json` (cirka 23 MB, cirka 8 MB komprimerat vid överföring) läggs till i git-historiken, så generera om den med eftertanke.

## Datauttag (ADQL i Gaia-arkivet)

Kolumner som behövs: `source_id, ra, dec, parallax, parallax_over_error, pmra, pmdec, radial_velocity`.
Bra att ha: `phot_g_mean_mag, bp_rp`.

```sql
SELECT source_id, ra, dec, parallax, parallax_over_error, pmra, pmdec,
       radial_velocity, phot_g_mean_mag, bp_rp
FROM gaiadr4.gaia_source            -- verifiera tabellnamnet i arkivet
WHERE parallax > 7                  -- inom ~143 pc
  AND parallax_over_error > 10
  AND radial_velocity IS NOT NULL
```

## 3D-vyn

- **Stjärnfärg** från yttemperatur (`teff`, svartkroppsfärg). Saknas den uppskattas den från `bp_rp`.
- **Punktstorlek** från absolut magnitud, alltså verklig ljusstyrka.
- **Tid** flyttas helt på GPU:n (vertex shader), så animationen kostar inget per stjärna i JavaScript.
- **Referensram:** "lokalt medel" drar av stjärnornas medianrörelse. Fältet står då still och grupperna glider iväg som sammanhållna moln. "Solen" visar rörelsen relativt oss.
- **Klicka på en stjärna** för id, avstånd, temperatur och grupp. "Fokusera grupp" tonar ner allt annat.

## Grafmodell

```
(:Star {source_id, x, y, z, vx, vy, vz, distance_pc, phot_g_mean_mag, bp_rp, community})
(:Star)-[:COMOVES {dist_pc, dv_kms}]->(:Star)
```

## Parametrar att skruva på (`02_build_edges.py`)

| Flagga | Default | Effekt |
|---|---|---|
| `--k` | 20 | grannar att pröva per stjärna |
| `--max-dist` | 15 pc | högre ger större och lösare grupper |
| `--max-dv` | 2.0 km/s | högre ger fler falska kanter mellan fältstjärnor |

## Kända begränsningar

- Osäkerhet i parallaxen sträcker ut hopar längs siktlinjen. Höj `--min-poe` i steg 1 om det ser cigarrformat ut.
- Bara stjärnor med radialhastighet används som standard (`--allow-no-rv` släpper på det, men då blir hastighetsjämförelsen sämre).
- Hastigheterna är relativa solen, så hela fältet driver i animationen. Det som syns är *gemensam* rörelse.
- Sanity check: med standardparametrarna dyker Hyaderna (48 pc), Plejaderna (136 pc), Coma Berenices (86 pc),
  Tucana–Horologium (45 pc) och Scorpius–Centaurus delgrupper (LCC, UCL, Upper Sco, 110–140 pc) upp.
- Rörelsen är linjär extrapolering. Galaxens gravitation ignoreras, vilket är rimligt över några miljoner år.

## Källhänvisning

Gaia-data är öppen och fri att använda, förutsatt att källan anges som ESA/Gaia/DPAC.

This work has made use of data from the European Space Agency (ESA) mission
*Gaia* (https://www.cosmos.esa.int/gaia), processed by the *Gaia*
Data Processing and Analysis Consortium (DPAC,
https://www.cosmos.esa.int/web/gaia/dpac/consortium). Funding for the DPAC
has been provided by national institutions, in particular the institutions
participating in the *Gaia* Multilateral Agreement.
