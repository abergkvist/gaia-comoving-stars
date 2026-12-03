# Design: fler stjärngrupper (300 pc)

Datum: 2026-12-04. Status: väntar på godkännande.

## Syfte

Vyn visar bara ett fåtal stjärngrupper (31 färgade communities). Målet är fler, genom att
söka i en större volym. `viz/data.json` ska samtidigt hållas klart under GitHubs varningsgräns på 50 MB.

## Mål

- Fler färgade grupper än idag.
- `data.json` ungefär 16–18 MB (uppskattning), högst 25 MB.
- Vyn ska inte bli märkbart tyngre än idag.

## Inte mål

- Visa alla fältstjärnor.
- Binärt filformat eller uppdelning i flera filer.
- Lösare kvalitetsfilter.

## Underlag

`data/raw/gaia-ds4.vot` (124 MB, gitignorerad), 1 157 506 rader, Gaia DR4:

```sql
SELECT source_id, ra, dec, parallax, parallax_over_error, pmra, pmdec,
       radial_velocity, radial_velocity_error, ruwe, unreliable_astrometry,
       phot_g_mean_mag, bp_rp, teff
FROM gaiadr4.gaia_source
WHERE parallax >= 3.3 AND parallax_over_error >= 10
  AND ruwe <= 1.4 AND radial_velocity_error <= 3
```

## Vägval

| Väg | För | Emot |
|---|---|---|
| A. Alla stjärnor, bantad JSON | komplett fält | ungefär 80–110 MB, stoppas eller varnas av GitHub |
| B. Alla stjärnor, binärfil | komplett fält, kompakt | cirka 20–30 MB, nytt format, vyn blir mycket tyngre |
| **C. Grupper + urval av fältstjärnor, bantad JSON (vald)** | liten fil, lika lätt vy | fältet är glesare i förhållande till grupperna |

## Design

1. **Steg 1–3 körs på alla stjärnor.** Filtren i `01_convert.py` är oförändrade.
   Grupperingen påverkas alltså inte av urvalet.
2. **Urval i `04_export_viz.py`:**
   - Alla stjärnor som har en färgad grupp i *någon* av grupperingarna (komponenter eller communities).
   - Dessutom 200 000 slumpvalda av övriga, med fast slumpfrö. Flagga `--field-sample`.
   - Endast kanter där båda ändarna är med. Kantindex räknas om efter urvalet.
   - Gruppernas storlek, centrum och hastighet beräknas som idag (alla medlemmar är med).
3. **Fält i `data.json`:**
   - Bort: `rgb`, `dist`, samt `group`, `groups`, `source` på toppnivå.
   - Kvar: `count`, `ids`, `pos`, `vel`, `size`, `teff`, `mag`, `grouping`, `groupings`, `edges`.
   - Nytt: `total`, antalet stjärnor före urvalet.
   - `pos` och `vel` behåller en decimal.
4. **`viz/index.html`:**
   - Färgen räknas från `teff` med samma svartkroppsformel som exportskriptet använder idag.
   - Avståndet räknas från `pos`.
   - Statistikrutan anger att fältstjärnorna är ett urval av `total`.
   - Laddningstexten ("about 250,000 stars") uppdateras.
5. **Parametrar:** `--k 20`, `--max-dist 15`, `--max-dv 2.0`, `--min-size 8` behålls i första körningen.
6. **README:** ny fråga, nya filstorlekar och beskrivning av urvalet.

## Kontroll

- Antal färgade grupper jämfört med idag (31).
- Kända hopar finns kvar (Hyaderna, Plejaderna, Coma Berenices), och nya syns, till exempel
  Praesepe och Alpha Persei.
- `data.json` inom storleksmålet.
- Vyn: färger, avstånd, klick på stjärna, byte av gruppering och rundturen fungerar.

## Risker och öppna punkter

- Slår antalet grupper i taket `--max-groups 80` höjs det. Mitt val; säg till om du vill ha ett tak.
- Neo4j kan behöva mer minne för 1,16 miljoner stjärnor.
- Kantparametrarna kan behöva justeras om grupper på långt håll smälter ihop. Det beslutas efter första körningen.
- Skalringarna (50 och 100 pc) och kamerans startläge kan behöva anpassas till 300 pc. Avgörs när vyn har testats.
- Varje ny `data.json` läggs till i git-historiken, så den checkas in först när resultatet är godkänt.
