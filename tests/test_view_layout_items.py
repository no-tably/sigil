"""The views' layout items of the agent-usability campaign (beside B1–B6 in
test_view_app_pan.py):

  - B7: the tree's wires auto ladder — all, bundle, folded, then quiet, then
    off, the first that fits the width;
  - E5: tree section rules placed by where a unit is defined (Graph.defs):
    every section with parts said once, none dropped, the sections without
    parts listed on one row under the outline;
  - E6: `--sim list` keeps two spaces between a long name and its label;
  - E7: --once prints the view's legend (the graph's `arrows` row) unless
    --no-legend;
  - E8: the summary counts units apart from data shapes;
  - E9: ↺ is a self-call's alone — a loop frame has no glyph, the run ruler
    marks an iteration `i2`.

Run:  python3 -m unittest discover tests
"""
from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_DIR))

from sigil.core import parse  # noqa: E402
from sigil.present import app, kit  # noqa: E402
from sigil.present.views import tree as vtree  # noqa: E402


def tree(text: str, width=None, wires: str = "auto"):
    rows, w = vtree.compose_tree(parse.parse_document(text), 1, width=width, wires=wires)
    return rows, w, [kit.ansi(r, False) for r in rows]


class _Doc(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "doc.sigil"

    def tearDown(self):
        self.tmp.cleanup()

    def once(self, text: str, **kw) -> str:
        self.path.write_text(text)
        out = io.StringIO()
        with redirect_stdout(out):
            app.once(self.path, None, False, False, **kw)
        return out.getvalue()


# Many lanes between rows far apart: too wide for a narrow pane until quiet / off.
WIRED = "".join(f"[S{i}] -> {{D{j}}}\n[S{i}] -> <E{j}>\n" for i in range(6) for j in range(4))


class TestWiresLadder(unittest.TestCase):
    def test_auto_steps_down_to_the_first_mode_that_fits(self):
        _rows, natural, _ = tree(WIRED)
        seen = {}
        for width in range(natural, 8, -4):
            rows, w, _ = tree(WIRED, width=width)
            seen.setdefault(vtree.wires_drawn(rows), width)
            if vtree.wires_drawn(rows) in ("quiet", "off"):
                self.assertLessEqual(w, width)
        self.assertIn("off", seen)
        self.assertLess(seen["off"], seen.get("quiet", natural + 1))

    def test_a_drawing_that_fits_is_not_quieted(self):
        rows, _w, _ = tree(WIRED, width=500)
        self.assertIn(vtree.wires_drawn(rows), ("all", "bundle"))

    def test_without_a_width_auto_stays_all_or_bundle(self):
        rows, _w, _ = tree(WIRED)
        self.assertIn(vtree.wires_drawn(rows), ("all", "bundle"))

    def test_an_explicit_mode_is_not_laddered(self):
        rows, w, _ = tree(WIRED, width=20, wires="bundle")
        self.assertEqual(vtree.wires_drawn(rows), "bundle")
        self.assertGreater(w, 20)


SECTIONED = """\
--- First ---
[A] -> [B]
[A] -> [Late]
--- Talk only ---
--- Second ---
[Late] := { [X] -> [Y] }
[C] -> [Late]
--- Third ---
[D] -> [A]
"""


class TestTreeSections(unittest.TestCase):
    def test_every_section_with_parts_is_said_once_in_order(self):
        _r, _w, lines = tree(SECTIONED)
        rules = [ln.strip(" ─") for ln in lines if ln.lstrip().startswith("── ")]
        self.assertEqual(rules, ["First", "Second", "Third"], "\n".join(lines))

    def test_a_unit_sits_under_the_section_that_defines_it(self):
        _r, _w, lines = tree(SECTIONED)
        at = {name: next(i for i, ln in enumerate(lines) if name in ln)
              for name in ("── Second", "[Late]", "── Third")}
        self.assertLess(at["── Second"], at["[Late]"])
        self.assertLess(at["[Late]"], at["── Third"])

    def test_sections_without_parts_are_listed_on_one_row(self):
        _r, _w, lines = tree(SECTIONED)
        self.assertIn("sections without parts: Talk only", lines)
        _r, _w, lines = tree("--- Only ---\n[A] -> [B]\n")
        self.assertFalse(any("without parts" in ln for ln in lines))


class TestSimList(unittest.TestCase):
    def test_a_long_name_keeps_two_spaces_before_its_label(self):
        class Sc:
            def __init__(self, name, label):
                self.name, self.label = name, label
        long = "n" * 40
        lines = app.sim_list([Sc("happy", "every default"), Sc(long, "the long one")], 120)
        self.assertTrue(lines[1].startswith(long + "  the long one"), lines)
        self.assertTrue(lines[0].startswith("happy" + " " * 27 + "  every default"), lines)


class TestOnceLegend(_Doc):
    def test_the_graph_prints_its_legend_unless_asked_not_to(self):
        text = "#!sketch\n[A] -> [B]\n"
        out = self.once(text, view="graph")
        self.assertIn("arrows ", out)
        self.assertNotIn("arrows ", self.once(text, view="graph", legend=False))

    def test_every_view_prints_the_live_views_legend(self):
        text = "#!sketch\n[A] -> [B]\n"
        for v, head in (("flow", ""), ("tree", "wires "), ("run", "")):
            out = self.once(text, view=v)
            body = out.split("\n\n")
            self.assertGreaterEqual(len(body), 3, (v, out))
            if head:
                self.assertIn(head, out)


class TestSummary(_Doc):
    def test_units_and_shapes_are_counted_apart(self):
        g = parse.parse_document("[A] := { [X] -> [Y] }\n{Doc} := { title, body }\n"
                                 "{Page} := { n }\n[A] -> [B] : put({Doc})\n")
        self.assertEqual(app.expansion_counts(g), "1 unit, 2 shapes")
        self.assertEqual(app.expansion_counts(parse.parse_document("[A] -> [B]\n")), "0 units")
        out = self.once("#!sketch\n[A] := { [X] -> [Y] }\n{Doc} := { t }\n[A] -> [B] : f({Doc})\n")
        self.assertIn("1 unit, 1 shape", out)


class TestLoopGlyph(unittest.TestCase):
    def test_a_loop_frame_has_no_glyph(self):
        g = parse.parse_document("loop @times 2 {\n  [A] -> [B]\n}\n")
        b = g.blocks[0]
        self.assertEqual(kit.block_title(b), "loop @times 2")
        runs = kit.block_title_runs(b)
        self.assertEqual(runs[0][0], "loop ")
        self.assertEqual("".join(t for t, _ in runs), "loop @times 2")
        for b in parse.parse_document("parallel @all {\n  [A] -> [B]\n  [A] -> [C]\n}\n").blocks:
            self.assertEqual(kit.block_title(b), "∥ parallel @all")

    def test_the_run_ruler_marks_an_iteration_i(self):
        from sigil.present.views import run as vrun
        self.assertEqual(vrun.ITERATION, "i")
        legend = "".join(t for t, _ in vrun.run_legend())
        self.assertIn("ik iteration k", legend)
        self.assertNotIn("↺k", legend)


if __name__ == "__main__":
    unittest.main()
