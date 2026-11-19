"""Check each generated label against its research callback and visibility condition."""
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "handbook"))
from handbook_effects import field, read, script


class ResearchDateUITests(unittest.TestCase):
    def test_all_timestamped_techs_have_matching_labels_and_localisation(self):
        windows = field(script(read(ROOT / "interface/DGL_research_dates.gui")), "guiTypes")
        scripts = field(script(read(ROOT / "common/scripted_guis/DGL_research_dates.txt")), "scripted_gui")
        labels = {}
        for _, _, window in windows:
            triggers = field(field(scripts, field(window, "name")), "triggers")
            for kind, _, widget in window:
                if kind != "instantTextBoxType":
                    continue
                control = field(widget, "name")
                condition = field(triggers, control + "_visible")
                label = field(widget, "text")
                tech = label.removeprefix("DGL_DATE_")
                with self.subTest(label=label):
                    self.assertEqual(field(condition, "has_variable"), "DGL_researched_" + tech)
                    self.assertEqual(field(widget, "alwaystransparent"), "yes")
                labels[label] = f"[?DGL_researched_{tech}.GetDateStringNoHour]"

        recorded = set()
        for path in (ROOT / "common/technologies").glob("*.txt"):
            recorded.update(re.findall(r"\bDGL_researched_(\w+)\s*=\s*\{\s*value\s*=\s*global\.date\b", read(path)))
        self.assertEqual(set(labels), {"DGL_DATE_" + tech for tech in recorded})
        for lang in ("english", "simp_chinese"):
            loc = ROOT / "localisation" / lang / f"DGL_research_dates_l_{lang}.yml"
            self.assertEqual(dict(re.findall(r'^ (\w+):0 "([^"]*)"$', read(loc), re.M)), labels)


if __name__ == "__main__":
    unittest.main()
