# Fler stjärngrupper (300 pc) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fler stjärngrupper i 3D-vyn genom att gruppera 1 157 506 stjärnor och exportera de grupperade plus ett urval fältstjärnor.

**Architecture:** Steg 1–3 i pipelinen är oförändrade och körs på alla stjärnor. `04_export_viz.py` väljer ut vad som hamnar i `data.json` och slutar skriva härledbara fält. `viz/index.html` räknar själv ut färg och avstånd.

**Tech Stack:** Python (numpy, pandas) i `.venv`, `unittest` ur standardbiblioteket, vanilla JavaScript/three.js, `node` för att testa färgfunktionen, Neo4j via Docker.

**Spec:** `docs/superpowers/specs/2026-12-04-fler-stjarngrupper-design.md`

## Global Constraints

- `viz/data.json`: ungefär 16–18 MB, högst 25 MB.
- Urval: alla stjärnor med färgad grupp i någon gruppering, plus 200 000 övriga, fast slumpfrö.
- `pos` och `vel` med en decimal.
- Parametrar i första körningen: `--k 20`, `--max-dist 15`, `--max-dv 2.0`, `--min-size 8`.
- Filtren i `01_convert.py` ändras inte. Inga nya beroenden.
- Kommentarer på svenska i `scripts/`, på engelska i `viz/` (även all text i vyn).
- Arbeta på grenen `fler-stjarngrupper`. `viz/data.json` committas först när användaren godkänt resultatet.

## Review Focus

- Gammal `communities.csv` kvar när steg 3 hoppas över eller misslyckas: exporten ska avbryta med tydligt fel, inte blanda gamla grupper med nya stjärnor (Task 1).
- Färre övriga stjärnor än `--field-sample`: alla tas med, ingen krasch (Task 1).
- Stjärnor utan `phot_g_mean_mag`-kolumn: `mag` förblir tom lista (Task 1).
- Vyn får en `data.json` utan toppnivåns `group`: ska inte krascha vid uppstart (Task 2).
- Gammal `data.json` utan `total`: statistikrutan visar bara antalet, inget "undefined" (Task 2).

---

### Task 1: Urval och bantad export

**Files:**
- Modify: `scripts/04_export_viz.py`
- Create: `tests/test_export_viz.py`

**Interfaces:**
- Produces:
  - `select_stars(group_arrays: list[np.ndarray], field_sample: int, seed: int = 0) -> np.ndarray`: sorterade radindex. Gruppindex `-1` betyder ingen grupp.
  - `remap_edges(ea: np.ndarray, eb: np.ndarray, keep: np.ndarray, n: int) -> np.ndarray`: platt int-array `[a0,b0,a1,b1,…]` i de nya indexen, endast kanter med båda ändar i `keep`.
  - `build_data(stars: pd.DataFrame, edges: pd.DataFrame, tables: dict[str, pd.DataFrame], min_size: int, max_groups: int, field_sample: int) -> dict`: `tables` har nycklarna `"components"` och eventuellt `"communities"`, med kolumnerna `source_id` samt `component` respektive `community`.
  - `data.json` får nycklarna `count, total, ids, pos, vel, size, teff, mag, grouping, groupings, edges`.

- [ ] **Step 1: Skapa grenen och committa spec och plan**

```bash
git checkout -b fler-stjarngrupper
git add docs/superpowers
git commit -m "docs: design och plan för fler stjärngrupper"
```

Alla commits avslutas med den attributionsrad sessionen anger.

- [ ] **Step 2: Skriv testerna** i `tests/test_export_viz.py`

```python
import importlib.util
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

spec = importlib.util.spec_from_file_location(
    "export_viz", Path(__file__).resolve().parent.parent / "scripts" / "04_export_viz.py")
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)


def make_stars(n=30):
    f = np.arange(n, dtype=float)
    return pd.DataFrame({
        "source_id": np.arange(n) + 10**18,
        "x": f, "y": f, "z": f, "vx": f, "vy": f, "vz": f,
        "distance_pc": f + 1, "teff": np.full(n, 5000.0),
    })


def make_tables(stars, group_size=10):
    labels = [0 if i < group_size else i for i in range(len(stars))]
    return {"components": pd.DataFrame({"source_id": stars["source_id"], "component": labels})}


NO_EDGES = pd.DataFrame({"a": [], "b": []}, dtype=int)


class SelectTest(unittest.TestCase):
    def test_keeps_grouped_in_any_grouping_plus_sample(self):
        a = np.array([0, -1, -1, -1, -1, -1])
        b = np.array([-1, 0, -1, -1, -1, -1])
        keep = ev.select_stars([a, b], field_sample=2)
        self.assertEqual(len(keep), 4)
        self.assertTrue({0, 1} <= set(keep.tolist()))
        self.assertTrue(np.all(np.diff(keep) > 0))
        np.testing.assert_array_equal(keep, ev.select_stars([a, b], field_sample=2))

    def test_sample_larger_than_field_keeps_all(self):
        keep = ev.select_stars([np.array([0, -1, -1])], field_sample=200_000)
        self.assertEqual(keep.tolist(), [0, 1, 2])

    def test_remap_drops_edges_with_missing_end(self):
        out = ev.remap_edges(np.array([0, 2, 1]), np.array([2, 4, 4]), np.array([0, 2, 4]), 5)
        self.assertEqual(out.tolist(), [0, 1, 1, 2])


class BuildTest(unittest.TestCase):
    def test_fields_and_counts(self):
        s = make_stars()
        d = ev.build_data(s, NO_EDGES, make_tables(s), min_size=8, max_groups=80, field_sample=5)
        self.assertEqual(set(d), {"count", "total", "ids", "pos", "vel", "size", "teff",
                                  "mag", "grouping", "groupings", "edges"})
        self.assertEqual((d["count"], d["total"]), (15, 30))
        self.assertEqual(len(d["pos"]), 45)
        self.assertEqual(len(d["groupings"]["components"]["group"]), 15)
        self.assertEqual(d["groupings"]["components"]["groups"][0]["size"], 10)
        self.assertEqual(d["mag"], [])

    def test_stale_grouping_file_aborts(self):
        s = make_stars()
        tables = make_tables(s)
        tables["communities"] = pd.DataFrame({"source_id": [1, 2], "community": [0, 0]})
        with self.assertRaises(SystemExit) as cm:
            ev.build_data(s, NO_EDGES, tables, min_size=8, max_groups=80, field_sample=5)
        self.assertIn("communities", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 3: Kör testerna och se att de fallerar**

Run: `.venv/bin/python -m unittest discover -s tests -v`
Expected: FAIL med `AttributeError: module 'export_viz' has no attribute 'select_stars'`

- [ ] **Step 4: Implementera** de tre funktionerna i `scripts/04_export_viz.py`

- `build_data` tar över det mesta av `main()`; `main()` läser filer, anropar den, skriver JSON och skriver ut sammanfattningen.
- Teff-uppskattning, grupprangordning och gruppernas `size/dist/center/vel` räknas på alla stjärnor. Urvalet görs efteråt.
- En grupptabell vars `source_id` inte täcker alla stjärnor i `stars` ger `sys.exit` med grupperingens namn och uppmaningen att köra om steg 2 eller 3.
- Ta bort `rgb`, `dist`, `source`, `group`, `groups` på toppnivå och funktionen `teff_to_rgb`. `source/group/groups` finns kvar inne i varje post i `groupings`.
- Ny flagga `--field-sample` (int, default 200000).
- `main()` skriver ut en varning om en gruppering har exakt `--max-groups` grupper, och antal exporterade stjärnor av totalen.
- Uppdatera modulens docstring.

- [ ] **Step 5: Kör testerna**

Run: `.venv/bin/python -m unittest discover -s tests -v`
Expected: 5 tester, OK

- [ ] **Step 6: Commit**

```bash
git add scripts/04_export_viz.py tests/test_export_viz.py
git commit -m "feat: exportera grupper och urval av fältstjärnor, ta bort härledbara fält"
```

### Task 2: Vyn räknar färg och avstånd själv

**Files:**
- Modify: `viz/index.html`
- Create: `tests/test_viewer.py`

**Interfaces:**
- Consumes: `data.json` enligt Task 1 (`teff`, `pos`, `total`, `groupings`).
- Produces: `function teffToRgb(teff)` i `viz/index.html`, returnerar `[r, g, b]` i 0..255, omgiven av raderna `// teffToRgb:start` och `// teffToRgb:end`.

- [ ] **Step 1: Skriv testet** i `tests/test_viewer.py`

```python
import json
import re
import subprocess
import unittest
from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "viz" / "index.html").read_text()


class ViewerTest(unittest.TestCase):
    def test_teff_to_rgb_matches_previous_export(self):
        fn = re.search(r"// teffToRgb:start(.*?)// teffToRgb:end", HTML, re.S).group(1)
        js = fn + "console.log(JSON.stringify([1500,3000,5000,6600,10000].map(t=>teffToRgb(t).map(Math.round))))"
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
        # facit från den tidigare Python-funktionen teff_to_rgb
        expected = [[255, 108, 0], [255, 177, 110], [255, 228, 206], [255, 255, 255], [202, 218, 255]]
        for got, want in zip(json.loads(out), expected):
            for g, w in zip(got, want):
                self.assertAlmostEqual(g, w, delta=1)

    def test_no_use_of_removed_fields(self):
        self.assertNotRegex(HTML, r"data\.rgb|data\.dist\[")
        # grupparrayerna får bara fyllas från applyGrouping, efter att data.group satts
        for name in ("fillGroupArrays", "fillEdgeGroups"):
            self.assertEqual(len(re.findall(rf"^{name}\(\);", HTML, re.M)), 0)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Kör testet och se att det fallerar**

Run: `.venv/bin/python -m unittest tests/test_viewer.py -v`
Expected: 2 FAIL/ERROR

- [ ] **Step 3: Ändra `viz/index.html`**

- Lägg in `teffToRgb` (Tanner Helland, samma konstanter som `teff_to_rgb` hade; finns i `git show main:scripts/04_export_viz.py`) och fyll `starCol` från `data.teff`.
- Ta bort de två toppnivåanropen `fillGroupArrays();` och `fillEdgeGroups();`. `applyGrouping` anropar dem före första bildrutan.
- I `showInfo`: avståndet är `Math.hypot` av stjärnans tre värden i `data.pos`, visat med en decimal.
- I `updateStats`: om `data.total > N`, visa `<N> of <total> stars · <E> edges` och raden `Field stars are a random sample`. Annars som idag.
- Laddningstexten blir `Loading stars …`.

- [ ] **Step 4: Kör alla tester**

Run: `.venv/bin/python -m unittest discover -s tests -v`
Expected: 7 tester, OK

- [ ] **Step 5: Kontrollera i webbläsaren med nuvarande `data.json`**

Run: `python3 -m http.server 8000`, öppna `http://localhost:8000/viz/`
Expected: inga fel i konsolen, stjärnfärger och avstånd som förut, inget "undefined" i statistiken.

- [ ] **Step 6: Commit**

```bash
git add viz/index.html tests/test_viewer.py
git commit -m "feat: räkna stjärnfärg och avstånd i vyn"
```

### Task 3: Kör pipelinen på det nya uttaget och dokumentera

**Files:**
- Modify: `README.md`, `viz/data.json`
- Vid behov: `compose.yaml` (Neo4j-minne)

**Interfaces:**
- Consumes: `data/raw/gaia-ds4.vot`, Task 1 och 2.

- [ ] **Step 1: Konvertera och bygg kanter**

```bash
.venv/bin/python scripts/01_convert.py data/raw/gaia-ds4.vot
.venv/bin/python scripts/02_build_edges.py --k 20 --max-dist 15 --max-dv 2.0
```
Expected: antalet stjärnor efter filtrering skrivs ut (högst 1 157 506), liksom antal kanter och största komponenter. Anteckna dem.

- [ ] **Step 2: Community detection**

Docker måste vara igång (var avstängt när planen skrevs; be användaren starta det).

```bash
docker compose up -d --wait neo4j
.venv/bin/python scripts/03_load_graph.py
```
Expected: `Största communities: [...]`. Vid minnesfel: höj `NEO4J_server_memory_heap_max__size` i `compose.yaml`, starta om och kör igen.

- [ ] **Step 3: Exportera**

Run: `.venv/bin/python scripts/04_export_viz.py`
Expected: filen är högst 25 MB. Vid varning om taket: kör om med högre `--max-groups` tills varningen försvinner, och rapportera antalet.
Om filen är större än 25 MB: stoppa och fråga användaren.

- [ ] **Step 4: Kontrollera resultatet**

- Antal färgade grupper per gruppering jämfört med 31 idag.
- Gruppcentra nära Hyaderna (cirka 48 pc), Coma Berenices (86 pc), Plejaderna (136 pc), Praesepe (186 pc), Alpha Persei (175 pc).
- Ovanligt stora eller utdragna grupper på långt håll (tecken på att de smält ihop): rapportera, ändra inte parametrar utan att fråga.
- I webbläsaren: färger, avstånd, klick, byte av gruppering, rundturen, tidsreglaget. Bedöm skalringar (50/100 pc) och kamerans startläge och föreslå ändring till användaren.

- [ ] **Step 5: Uppdatera `README.md`**

Den nya ADQL-frågan ur specen, ny filstorlek (uppmätt, även komprimerad), urvalet och `--field-sample`, samt testkommandot.

- [ ] **Step 6: Commit av README (och ev. `compose.yaml`)**

```bash
git add README.md compose.yaml
git commit -m "docs: uttag till 300 pc och urval av fältstjärnor"
```

- [ ] **Step 7: Visa resultatet och vänta på godkännande**

Rapportera antal grupper, filstorlek och iakttagelser. Först efter ett ja:

```bash
git add viz/data.json
git commit -m "data: 300 pc med fler stjärngrupper"
```
