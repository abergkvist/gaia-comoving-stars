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

    def test_group_label_prefers_name(self):
        fn = re.search(r"// groupLabel:start(.*?)// groupLabel:end", HTML, re.S).group(1)
        js = fn + 'console.log(JSON.stringify([groupLabel({name:"Pleiades"},3), groupLabel({},7)]))'
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), ["Pleiades", "group #7"])

    def test_scale_rings(self):
        self.assertRegex(HTML, r"const RINGS = \[50, 100, 200, 300\];")
        self.assertNotIn("rings = 50 and 100 pc", HTML)

    def test_no_use_of_removed_fields(self):
        self.assertNotRegex(HTML, r"data\.rgb|data\.dist\[")
        # grupparrayerna får bara fyllas från applyGrouping, efter att data.group satts
        for name in ("fillGroupArrays", "fillEdgeGroups"):
            self.assertEqual(len(re.findall(rf"^{name}\(\);", HTML, re.M)), 0)


if __name__ == "__main__":
    unittest.main()
