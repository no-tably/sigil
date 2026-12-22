"""sigil view --focus: a slice drawn in every view (sigil.model.slice).

Covers:
  - once(focus=) in the four views: no crash, the slice summary, a stub drawn
    ` ⋯` in its kind's muted colour, unfilled;
  - with no focus the drawing is the whole design's (byte-identical);
  - lint stays whole-document: `lint: … (1 in slice)`, the rest `(outside)`;
  - a --sim frame over a slice: tokens only on drawn wires, project never raises;
  - --checks over a slice marks only what is drawn and counts `(k in slice)`;
  - the run view folds the lanes outside the slice into one dim lane;
  - the live keys: / picks (typing filters, a digit, enter, esc), { } step,
    f turns the slice off and on (0 in the picker); a focus change homes the view;
  - a reload whose section was renamed falls back to the whole document and
    says so in the footer;
  - frames.draw(focus=): "slice", "slices", the error.

Run:  python3 -m unittest discover tests
"""
from __future__ import annotations

import contextlib
import io
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sigil.core.parse import parse_document  # noqa: E402
from sigil.model import scene  # noqa: E402
from sigil.model import slice as sl  # noqa: E402
from sigil.model import sim  # noqa: E402
from sigil.present import app, frames, kit  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "slices.sigil"


def once(path: Path, **kw) -> tuple:
    buf = io.StringIO()
    kw.setdefault("width", 100)
    with contextlib.redirect_stdout(buf):
        status = app.once(path, None, False, kw.pop("lint", True), **kw)
    return status, buf.getvalue()


def plain(rows) -> list:
    return ["".join(t for t, _ in r).rstrip() for r in rows]


class TestOnce(unittest.TestCase):
    def test_every_view_draws_a_slice_with_its_summary(self):
        for view in app.VIEWS:
            with self.subTest(view=view):
                status, out = once(FIXTURE, view=view, focus="L1")
                self.assertEqual(status, 0)
                self.assertIn('slices.sigil: slice "L1: Saga" — 3 of 12 nodes, 7 of 11 edges, '
                              '5 stubs · #!spec', out)
                if view == "run":
                    self.assertIn("⋯ outside the slice (", out)
                else:
                    self.assertIn("[Archivist] ⋯", out)          # defined in L3: a stub
                    self.assertNotIn("[Worker]", out)            # no kept edge reaches it

    def test_no_focus_is_the_whole_design(self):
        for view in ("graph", "tree"):
            with self.subTest(view=view):
                _s, whole = once(FIXTURE, view=view)
                _s, none = once(FIXTURE, view=view, focus=None)
                self.assertEqual(whole, none)
                self.assertNotIn("⋯", whole)
                self.assertIn("12 nodes, 11 edges", whole)

    def test_a_stub_is_muted_and_unfilled(self):
        g = parse_document(FIXTURE.read_text())
        h = sl.sliced(g, sl.resolve(g, "L1"))
        stub = h.nodes["Archivist_service"]
        self.assertTrue(kit.is_stub(stub))
        border, label = kit.node_styles(stub)
        self.assertEqual(border[0], kit.muted(kit.kind_color("service")))
        self.assertIsNone(border[1])
        self.assertEqual(kit.node_label(stub), "[Archivist] ⋯")
        self.assertEqual(kit.label_runs(stub)[0][1][0], kit.muted(kit.kind_color("service")))
        self.assertFalse(kit.is_stub(g.nodes["Archivist_service"]))

    def test_a_bad_spec_raises(self):
        with self.assertRaises(sl.SliceError):
            once(FIXTURE, focus="Nope")


class _Doc(unittest.TestCase):
    TEXT = ("#!spec 0.8\n--- A ---\n[A] -> [B] : go(\n--- B ---\n[C] -> [D] : x(\n"
            "[C] -> [E] : y(\n")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "doc.sigil"
        self.path.write_text(self.TEXT)

    def tearDown(self):
        self.tmp.cleanup()


class TestEmptyBlocks(_Doc):
    TEXT = ("#!sketch\n--- A ---\n[X] -> [Y]\nloop @while |Q|.nonempty {\n  [P] -> [R]\n}\n"
            "branch on {Z}.k {\n  a => [P] -> [S]\n}\n")

    def test_a_block_the_slice_empties_is_framed_by_no_view(self):
        for view in ("graph", "tree", "flow"):
            with self.subTest(view=view):
                _s, out = once(self.path, view=view, focus="[X]", lint=False)
                drawing = out.split("doc.sigil:")[0]
                self.assertNotIn("loop @while", drawing)
                self.assertNotIn("branch on {Z}", drawing)
                _s, out = once(self.path, view=view, focus="[R]", lint=False)
                self.assertIn("loop @while", out.split("doc.sigil:")[0])


class TestLint(_Doc):
    def test_lint_is_whole_document_with_the_slice_s_first(self):
        _s, out = once(self.path, view="graph", focus="A")
        lines = out.splitlines()
        at = next(i for i, ln in enumerate(lines) if ln.startswith("lint: "))
        self.assertEqual(lines[at], "lint: 3 errors (1 in slice)")
        self.assertTrue(lines[at + 1].startswith("error:3:"))
        rest = [ln for ln in lines[at + 2:] if ln.startswith("(outside) ")]
        self.assertEqual(len(rest), 2)

    def test_live_lint_panel_says_how_many_are_outside(self):
        st = app.ViewState(self.path, view="graph", focus="A")
        st.reload(force=True)
        st.key("l")                                      # the panel open (a count by default)
        text = "\n".join(plain(st.frame(100, 60)))
        self.assertIn("error:3 ", text)
        self.assertNotIn("error:5 ", text)
        self.assertIn("… 2 outside the slice", text)
        self.assertIn("slice A · 2/5 nodes", text)


class TestSim(unittest.TestCase):
    def test_tokens_only_on_drawn_wires(self):
        g = parse_document(FIXTURE.read_text())
        h = sl.sliced(g, sl.resolve(g, "L1"))
        player = app.SimPlayer(g, "happy")
        options = scene.SceneOptions("nodes", True, False, 1)
        shown = player.shown(options, h)
        drawn = {w.ident for w in scene.build_scene(h, **options._asdict()).wires}
        moving = {t.wire for f in shown.frames for t in f.tokens}
        self.assertTrue(moving)
        self.assertLessEqual(moving, drawn)
        self.assertIs(player.shown(options, h), shown)               # cached per graph
        self.assertIsNot(player.shown(options), shown)               # the whole design's
        whole = {t.wire for f in player.shown(options).frames for t in f.tokens}
        self.assertTrue(moving < whole)

    def test_once_sim_on_a_slice(self):
        for view in app.VIEWS:
            with self.subTest(view=view):
                status, out = once(FIXTURE, view=view, focus="L2", sim="happy", frame=5)
                self.assertEqual(status, 0)
                self.assertIn('slice "L2: Campaign"', out)

    def test_status_bar_says_when_the_run_is_outside(self):
        st = app.ViewState(FIXTURE, view="graph", focus="[Dashboard]", sim="happy",
                           do_lint=False)
        st.reload(force=True)
        st.frame(100, 40)
        p = st.player
        p.at = next(i for i, f in enumerate(p.trace.frames) if f.tokens)
        st._recompose()
        self.assertIn("outside the slice", plain([st._bar(200)])[0])


class TestChecks(unittest.TestCase):
    def test_marks_only_what_the_slice_draws(self):
        g = parse_document(FIXTURE.read_text())
        s = sl.resolve(g, "L1")
        h = sl.sliced(g, s)
        report = app.run_checks(FIXTURE.read_text())
        overlay = app.ChecksOverlay(g, report, app.checks_summary(report))
        options = scene.SceneOptions("nodes", True, False, 1)
        marks = overlay.marks(options, h)
        view = scene.build_scene(h, **options._asdict())
        self.assertLessEqual(set(marks.nodes), set(view.nodes))
        self.assertLessEqual(set(marks.wires), {w.ident for w in view.wires})
        whole = overlay.marks(options)
        self.assertNotEqual(set(whole.nodes) | set(whole.wires), set(marks.nodes) | set(marks.wires))
        panel = plain(overlay.panel(100, sl=s))
        inside = sum(1 for e in overlay.entries if s.covers(e.finding.line))
        self.assertTrue(panel[0].endswith(f"({inside} in slice)"))

    def test_once_checks_on_a_slice(self):
        _s, out = once(FIXTURE, view="tree", focus="L1", checks=True)
        self.assertRegex(out, r"\(\d+ in slice\)")


class TestRunView(unittest.TestCase):
    def test_lanes_outside_fold_into_one(self):
        g = parse_document(FIXTURE.read_text())
        h = sl.sliced(g, sl.resolve(g, "[Dashboard]"))
        rows, _w = app.compose_view(g, "run", depth=99, payloads=False, notes="off",
                                    triggers=True, spaced=True, width=None, access=False,
                                    mods=False, events="nodes", keep=app.slice_keep(h))
        text = plain(rows)
        fold = [ln for ln in text if "outside the slice" in ln]
        self.assertEqual(len(fold), 1)
        self.assertTrue(any(ln.lstrip().startswith("[Board]") for ln in text))
        self.assertFalse(any(ln.lstrip().startswith("[Runner]") for ln in text))
        n = int(re.search(r"outside the slice \((\d+)\)", fold[0]).group(1))
        whole, _w = app.compose_view(g, "run", depth=99, payloads=False, notes="off",
                                     triggers=True, spaced=True, width=None, access=False,
                                     mods=False, events="nodes")
        self.assertGreater(n, 1)
        self.assertLess(len(rows), len(whole))


class TestKeys(unittest.TestCase):
    def state(self, **kw):
        st = app.ViewState(FIXTURE, do_lint=False, view="tree", **kw)
        st.reload(force=True)
        return st

    def test_picker(self):
        st = self.state()
        self.assertTrue(st.key("/"))
        self.assertEqual(st.picking, "")
        self.assertIn("slice /", "\n".join(plain(st.frame(100, 60))))
        for k in "dash":
            st.key(k)
        self.assertEqual([c.name for c in st.picks()], ["[Dashboard]"])
        st.key("backspace")
        self.assertEqual(st.picking, "das")
        st.key("enter")
        self.assertIsNone(st.picking)
        self.assertEqual(st.slice.name, "[Dashboard]")
        self.assertEqual(st._place, "home")
        st.key("/")
        st.key("2")                                              # nothing typed: the 2nd
        self.assertEqual(st.slice.name, "L2: Campaign")
        st.key("/")
        st.key("x")
        st.key("esc")
        self.assertIsNone(st.picking)
        self.assertEqual(st.slice.name, "L2: Campaign")
        st.key("/")
        st.key("0")                                              # nothing typed: the whole design
        self.assertIsNone(st.picking)
        self.assertIsNone(st.slice)
        st.key("/")
        st.key("f")                                              # typed: a filter, not f's toggle
        self.assertEqual(st.picking, "f")

    def test_f_turns_the_slice_off_and_on(self):
        st = self.state()
        st.key("}")
        name = st.slice.name
        self.assertTrue(st.key("f"))                             # off: the whole design
        self.assertIsNone(st.slice)
        self.assertIs(st.view_graph, st.graph)
        self.assertTrue(st.key("f"))                             # on: the slice it left
        self.assertEqual(st.slice.name, name)
        self.assertEqual(st._place, "home")

    def test_F_is_no_key(self):
        st = self.state(focus="L2")
        self.assertFalse(st.key("F"))
        self.assertEqual(st.slice.name, "L2: Campaign")

    def test_f_brings_back_a_slice_the_picker_cleared(self):
        st = self.state(focus="L2")
        st.key("/")
        st.key("0")
        self.assertIsNone(st.slice)
        self.assertTrue(st.key("f"))
        self.assertEqual(st.slice.name, "L2: Campaign")

    def test_f_goes_back_to_the_last_slice_shown(self):
        st = self.state(focus="L2")
        st.key("}")                                              # one slice to the next: nothing left yet
        name = st.slice.name
        self.assertIsNone(st.last_focus)
        st.key("f")
        st.key("f")
        self.assertEqual(st.slice.name, name)

    def test_f_never_goes_back_to_a_focus_that_matched_nothing(self):
        st = self.state(focus="L2")
        st.focus = "No such section"
        st._resolve_focus()
        self.assertIsNotNone(st.focus_error)
        self.assertTrue(st.key("f"))                             # clears the stale focus
        self.assertIsNone(st.focus_error)
        self.assertFalse(st.key("f"))                            # and has nothing to return to

    def test_step_and_clear(self):
        st = self.state()
        self.assertFalse(st.key("f"))                            # no slice, none to go back to
        st.key("}")
        self.assertEqual(st.slice.name, "L1: Saga")
        st.key("}")
        self.assertEqual(st.slice.name, "L2: Campaign")
        st.key("{")
        st.key("{")
        self.assertEqual(st.slice.name, "[Dashboard]")           # wraps
        self.assertTrue(st.key("f"))
        self.assertIsNone(st.slice)
        self.assertIs(st.view_graph, st.graph)

    def test_legend_shows_the_slice(self):
        st = self.state(focus="L2")
        row = "".join(t for t, _ in app.keys_legend(st))
        self.assertIn("/ slice:L2: Campaign  { } step  f all", row)

    def test_legend_offers_f_only_with_a_focus(self):
        row = "".join(t for t, _ in app.keys_legend(self.state()))
        self.assertIn("/ slice:all  { } step  l lint", row)
        self.assertNotIn("f all", row)


class TestReload(_Doc):
    TEXT = "#!spec 0.8\n--- Act ---\n[A] -> [B]\n--- Other ---\n[C] -> [D]\n"

    def test_a_renamed_section_falls_back_with_a_footer_row(self):
        st = app.ViewState(self.path, do_lint=False, view="graph", focus="Act")
        st.reload(force=True)
        self.assertEqual(st.slice.name, "Act")
        self.path.write_text(self.TEXT.replace("Act", "Perform") + "\n")
        st.reload(force=True)
        self.assertIsNone(st.slice)
        self.assertIs(st.view_graph, st.graph)
        text = "\n".join(plain(st.frame(100, 40)))
        self.assertIn("focus 'Act' no longer matches: f clears, / picks", text)
        self.path.write_text(self.TEXT + "\n\n")
        st.reload(force=True)
        self.assertEqual(st.slice.name, "Act")
        self.assertIsNone(st.focus_error)


class TestFrames(unittest.TestCase):
    def test_slice_and_slices(self):
        out = frames.draw(FIXTURE, "tree", focus="L1")
        self.assertEqual(out["slice"], {"name": "L1: Saga", "spec": "L1", "nodes": 3, "of": 12,
                                        "edges": 7, "stubs": 5})
        self.assertIn("[Narrator]", out["slices"])
        self.assertIn('slice "L1: Saga"', out["summary"])
        whole = frames.draw(FIXTURE, "tree")
        self.assertNotIn("slice", whole)
        self.assertEqual(whole["slices"], out["slices"])

    def test_a_run_on_a_slice(self):
        out = frames.draw(FIXTURE, "flow", focus="L2", scenario="happy", count=3)
        self.assertEqual(len(out["frames"]), 3)

    def test_error(self):
        out = frames.draw(FIXTURE, "graph", focus="Nope")
        self.assertTrue(out["error"].startswith("focus: no section, unit or glyph matches 'Nope'"))


if __name__ == "__main__":
    unittest.main()
