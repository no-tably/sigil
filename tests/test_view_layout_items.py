"""The views' layout items of the agent-usability campaign (beside B1–B6 in
test_view_app_pan.py):

  - B7: the tree's wires auto ladder — all, bundle, folded, then quiet, then
    off, the first that fits the width;
  - E5: tree section rules placed by where a unit lives (slicer.homes: its
    definition, else its declaration or tree entry, else its first mention):
    every section with parts said once — a state machine closed by a plain
    rule, not its section's again — none dropped, the sections without parts
    listed on one row under the outline;
  - E6: `--sim list` keeps two spaces between a long name and its label;
  - E7: --once prints the view's legend (the graph's `arrows` row) unless
    --no-legend; a host's pane (frames draw) gets no arrows rows;
  - E8: the summary counts units apart from data shapes;
  - E9: ↺ is a self-call's alone — a loop frame has no glyph, the run ruler
    marks an iteration `i2`, a state's self-transition is marked ↶;
  - every module of the package compiles with warnings as errors (no invalid
    escape in a docstring).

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
from sigil.model import slice as slicer  # noqa: E402
from sigil.present import app, frames, kit  # noqa: E402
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


# Stores written in flows first, declared (no flow) in a later section.
DECLARED = """\
--- Panels ---
[Panel] -> ~|Focus| : get()
[Panel] -> |Board| : list()
--- Stores ---
~|Focus|  @write(Panel)
|Board|   @read(Panel)
"""

# A tree written in its own section; its parts are wired in a later one.
TREED = """\
--- Entities ---
[Ship]
    \\-& {Transform}
--- Systems ---
[Physics] -> {Transform}
[Physics] -> [Ship]
"""

# A state machine with more of its section's units after it.
MACHINE = """\
--- Life ---
[Svc] -> {Job}
state {Job} {
  +         -<submit>->    Pending
  Pending   -<poke>->      Pending
  Pending   -<ok>->        Done
}
[Other] -> [Svc]
--- Next ---
[Z] -> [Other]
"""


class TestTreeHomes(unittest.TestCase):
    def rules(self, lines):
        return [ln.strip(" ─") for ln in lines if ln.lstrip().startswith("── ")]

    def test_a_declaration_homes_its_node(self):
        _r, _w, lines = tree(DECLARED)
        self.assertEqual(self.rules(lines), ["Panels", "Stores"], "\n".join(lines))
        at = {name: next(i for i, ln in enumerate(lines) if name in ln)
              for name in ("── Stores", "~|Focus|", "|Board|")}
        self.assertLess(at["── Stores"], at["~|Focus|"])
        self.assertLess(at["── Stores"], at["|Board|"])
        self.assertFalse(any("without parts" in ln for ln in lines), "\n".join(lines))

    def test_a_tree_entry_homes_its_node_as_the_slices_do(self):
        g = parse.parse_document(TREED)
        home = vtree._home_sections(g)
        self.assertEqual(home, {nid: kit.section_of(g.sections, line)
                                for nid, line in slicer.homes(g).items()})
        tid = next(n for n in g.nodes if g.nodes[n].name == "Transform")
        self.assertEqual(home[tid], 0)
        self.assertEqual(kit.node_lines(g)[tid], 3)       # its `\\-` entry, not its flow

    def test_a_machine_is_closed_by_a_plain_rule_and_each_section_said_once(self):
        _r, _w, lines = tree(MACHINE)
        self.assertEqual(self.rules(lines), ["Life", "{Job} state machine", "Next"],
                         "\n".join(lines))
        closing = [ln for ln in lines if ln.strip() and set(ln.strip()) == {"─"}]
        self.assertEqual(len(closing), 1, "\n".join(lines))
        self.assertLess(lines.index(closing[0]), next(i for i, ln in enumerate(lines)
                                                      if "[Other]" in ln))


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


class TestHostLegend(_Doc):
    def test_a_hosts_graph_legend_has_no_arrows_rows(self):
        self.path.write_text("#!sketch\n[A] -> [B]\n")
        text = lambda out: ["".join(t for t, _ in r) for r in out["legend"]]
        graph = frames.draw(self.path, "graph", width=100, height=30)
        self.assertFalse(any(ln.startswith("arrows ") for ln in text(graph)), text(graph))
        flow = frames.draw(self.path, "flow", width=100, height=30)
        self.assertTrue(any(ln.startswith("flow ") for ln in text(flow)), text(flow))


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

    def test_a_self_transition_is_marked_apart_from_a_self_call(self):
        rows, _w = vtree.compose_tree(parse.parse_document(MACHINE), 1, wires="off")
        lines = [kit.ansi(r, False) for r in rows]
        pending = next(ln for ln in lines if "Pending" in ln)
        self.assertIn(kit.SELF_LOOP, pending)
        self.assertNotIn("↺", "\n".join(lines))
        marks = app.drawn_call_marks(parse.parse_document(MACHINE), 1, False)
        self.assertIn(kit.SELF_LOOP, marks)
        legend = "".join(t for r in vtree.tree_legend(calls=marks) for t, _ in r)
        self.assertIn(kit.SELF_LOOP + " to itself", legend)
        self.assertNotIn("↺", legend)

    def test_the_run_ruler_marks_an_iteration_i(self):
        from sigil.present.views import run as vrun
        self.assertEqual(vrun.ITERATION, "i")
        legend = "".join(t for t, _ in vrun.run_legend())
        self.assertIn("ik iteration k", legend)
        self.assertNotIn("↺k", legend)


class TestSources(unittest.TestCase):
    def test_every_module_compiles_with_warnings_as_errors(self):
        import warnings
        for p in sorted((_DIR / "sigil").rglob("*.py")):
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                compile(p.read_bytes(), str(p), "exec")


if __name__ == "__main__":
    unittest.main()
