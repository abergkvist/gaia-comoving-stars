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


def make_catalog(*rows):
    return pd.DataFrame(rows, columns=["name", "ra", "dec", "dist_pc", "pmra", "pmdec"])


# ICRS-riktning mot galaktiska centrum, dvs. galaktisk +x
GC = (266.40499, -28.93617)


def group_at(x, size=10, vel=(0.0, 0.0, 0.0)):
    return {"size": size, "center": [x, 0.0, 0.0], "vel": list(vel)}


class NameTest(unittest.TestCase):
    def test_names_group_at_same_position_and_motion(self):
        groups = [group_at(100.0)]
        ev.name_groups(groups, make_catalog(("Blanco_1", *GC, 102.0, 0.0, 0.0)))
        self.assertEqual(groups[0]["name"], "Blanco 1")

    def test_common_name_replaces_designation(self):
        groups = [group_at(136.0)]
        ev.name_groups(groups, make_catalog(("Melotte_22", *GC, 136.0, 0.0, 0.0)))
        self.assertEqual(groups[0]["name"], "Pleiades")

    def test_too_far_or_different_motion_gives_no_name(self):
        groups = [group_at(100.0)]
        # 12 pc bort respektive ca 4,7 km/s skillnad tvärs siktlinjen
        ev.name_groups(groups, make_catalog(("Far", *GC, 112.0, 0.0, 0.0), ("Fast", *GC, 100.0, 10.0, 0.0)))
        self.assertNotIn("name", groups[0])

    def test_radial_velocity_is_ignored(self):
        groups = [group_at(100.0, vel=(30.0, 0.0, 0.0))]
        ev.name_groups(groups, make_catalog(("Blanco_1", *GC, 100.0, 0.0, 0.0)))
        self.assertEqual(groups[0]["name"], "Blanco 1")

    def test_each_cluster_names_only_its_best_group(self):
        groups = [group_at(106.0), group_at(101.0)]
        ev.name_groups(groups, make_catalog(("Blanco_1", *GC, 100.0, 0.0, 0.0)))
        self.assertNotIn("name", groups[0])
        self.assertEqual(groups[1]["name"], "Blanco 1")

    def test_checked_in_catalog_loads(self):
        cat = ev.load_catalog()
        self.assertTrue({"Melotte_22", "Melotte_25"} <= set(cat["name"]))
        self.assertTrue(np.isfinite(cat[["ra", "dec", "dist_pc", "pmra", "pmdec"]].to_numpy(float)).all())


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
