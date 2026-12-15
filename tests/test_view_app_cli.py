"""view.py app edge cases: keys, lane strokes, the CLI, theme validation, legends.

Covers:
  - re-centre (z) followed by a scroll key in the same read doesn't crash;
  - a tree row that is both a lane's target and another lane's source keeps the
    incoming lane's stroke between its ◀ and that lane;
  - --depth with a bad value is a usage error (exit 2), not a traceback;
  - a theme's fill and colours are validated (bad values fall back, fill clamps);
  - a 600-node chain lays out quickly (the barycenter sweep is not quadratic);
  - a bad $SIGIL_THEME is reported once, clearly, with exit 2;
  - paging moves by the viewport height; d steps to the next larger depth;
  - the legends: payload chip sample, lane colours;
  - --focus (a spec naming nothing exits 2 with the slices; repeats join),
    --slices [--json], and the follow control's "focus" field (read_control).

Run:  python3 -m unittest discover tests
"""
from __future__ import annotations

import os
import resource
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_DIR))

from sigil.core import parse  # noqa: E402
from sigil.present import app as view  # noqa: E402
from sigil.present import kit  # noqa: E402
from sigil.present.views import graph as vgraph  # noqa: E402
from sigil.present.views import tree as vtree  # noqa: E402

VIEW = [sys.executable, str(_DIR / "bin" / "sigil"), "view"]
APP = _DIR / "sigil" / "present" / "app.py"


def plain(rows):
    return ["".join(t for t, _ in r) for r in rows]


def run_view(*args, env=None):
    return subprocess.run([*VIEW, *args], capture_output=True,
                          text=True, env=env, timeout=60)


class _TempDoc(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "doc.sigil"

    def tearDown(self):
        self.tmp.cleanup()


class TestKeys(_TempDoc):
    def setUp(self):
        super().setUp()
        self.path.write_text("".join(f"[N{i}] -> [N{i + 1}]\n" for i in range(30)))
        self.st = view.ViewState(self.path, do_lint=False, view="graph")
        self.st.reload(force=True)

    def test_recentre_then_scroll_in_one_read(self):
        self.st.frame(60, 20)
        for k in view.parse_keys("zj"):
            self.st.key(k)
        frame = self.st.frame(60, 20)
        self.assertEqual(len(frame), 20)
        self.assertIsInstance(self.st.sx, int)
        self.assertIsInstance(self.st.sy, int)
        self.assertGreater(self.st.sy, 0)              # centred on the tall drawing

    def test_page_moves_by_the_viewport(self):
        self.st.frame(60, 20)
        vh = self.st._vh
        self.st.key("pgdn")
        self.st.frame(60, 20)
        self.assertEqual(self.st.sy, vh)
        self.st.key(" ")
        self.st.key("pgup")
        self.st.frame(60, 20)
        self.assertEqual(self.st.sy, vh)

    def test_depth_steps_to_the_next_larger(self):
        self.st.depth = 2                              # e.g. --depth 2, not in DEPTHS
        self.st.key("d")
        self.assertEqual(self.st.depth, kit.ALL_DEPTH)
        self.st.key("d")
        self.assertEqual(self.st.depth, 0)


class TestLaneStrokes(unittest.TestCase):
    def test_target_and_source_row_keeps_incoming_stroke(self):
        g = parse.parse_document("[A] ~> [B]\n[B] *> [C]\n")
        rows, _w = vtree.compose_tree(g, 1)
        b = next(ln for ln in plain(rows) if ln.startswith("[B]"))
        head = b.index("◀")
        self.assertEqual(b[head + 1], "╌")             # the async lane's dashes reach ◀
        self.assertNotIn("╩", b)                       # not taken over by the double run
        self.assertNotIn("◀═", b)
        self.assertIn("✱", b)                          # and B still sources its lane

    def test_lane_colour_is_the_source_kind(self):
        g = parse.parse_document("(User) -> [API]\n[API] !> <Failed>\n")
        rows, _w = vtree.compose_tree(g, 1)
        user = next(r for r in rows if plain([r])[0].startswith("(User)"))
        mark = next(st for t, st in user if "●" in t)
        self.assertEqual(mark[0], kit.kind_color("actor"))
        api = next(r for r in rows if plain([r])[0].startswith("[API]"))
        fail = next(st for t, st in api if "✖" in t)
        self.assertEqual(fail[0], kit.EDGE_COLOR["!>"])


class TestCli(_TempDoc):
    def test_bad_depth_is_a_usage_error(self):
        self.path.write_text("[A] -> [B]\n")
        p = run_view(str(self.path), "--once", "--depth", "abc")
        self.assertEqual(p.returncode, 2)
        self.assertIn("usage", p.stderr)
        self.assertNotIn("Traceback", p.stderr)

    def test_bad_theme_env_reported_once(self):
        self.path.write_text("[A] -> [B]\n")
        env = {**os.environ, "SIGIL_THEME": str(Path(self.tmp.name) / "missing.yaml")}
        p = run_view(str(self.path), "--once", "--no-lint", env=env)
        self.assertEqual(p.returncode, 2)
        lines = p.stderr.strip().splitlines()
        self.assertEqual(len(lines), 1, p.stderr)
        self.assertTrue(lines[0].startswith("sigil view: "))
        self.assertNotIn("built-in", p.stderr)

    def test_long_chain_is_fast(self):
        """Layering stays linear-ish: doubling the chain must not quadruple the CPU
        time (the quadratic sweeps did: ~1 s → ~4 s). CPU time of the child, not
        wall-clock, so other load on the machine doesn't count."""
        took = {}
        for n in (600, 1200):
            self.path.write_text("".join(f"[N{i}] -> [N{i + 1}]\n" for i in range(n - 1)))
            before = resource.getrusage(resource.RUSAGE_CHILDREN)
            p = run_view(str(self.path), "--once", "--no-lint")
            after = resource.getrusage(resource.RUSAGE_CHILDREN)
            took[n] = (after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn(f"[N{n - 1}]", p.stdout)
        self.assertLess(took[1200], 3.0 * took[600] + 0.3, took)
        self.assertLess(took[1200], 4.0, took)


class TestThemeValidation(unittest.TestCase):
    def tearDown(self):
        kit.use_theme("sigil")

    def test_fill_map_and_out_of_range(self):
        kit.apply_theme({"ui": {"fill": {"a": "b"}}})
        self.assertEqual(kit.FILL, 0.22)
        kit.apply_theme({"ui": {"fill": "3"}})
        self.assertEqual(kit.FILL, 1.0)
        tint = kit._tint(kit.CORE_KINDS["service"]["color"])
        self.assertRegex(tint, r"^#[0-9a-f]{6}$")
        kit.apply_theme({"ui": {"fill": "-2"}})
        self.assertEqual(kit.FILL, 0.0)
        kit.apply_theme({"ui": {"fill": "nan"}})
        self.assertEqual(kit.FILL, 0.22)

    def test_malformed_colours_fall_back(self):
        kit.apply_theme({"kinds": {"service": "#zzzzzz", "data": "#abc"},
                          "ui": {"key_bg": "#12", "bar_bg": 7}})
        self.assertEqual(kit.CORE_KINDS["service"]["color"], "#8aa0ff")
        self.assertEqual(kit.CORE_KINDS["data"]["color"], "#aabbcc")
        self.assertEqual(kit.KEY_STYLE[1], "#30363d")
        self.assertEqual(kit.BAR_STYLE[1], "#161b22")
        kit._sgr(kit.KEY_STYLE)                      # every colour is SGR-safe

    def test_partial_theme_starts_from_the_builtins(self):
        kit.apply_theme({"kinds": {"service": "#123456"}})
        kit.apply_theme({"kinds": {"data": "#654321"}})
        self.assertEqual(kit.CORE_KINDS["service"]["color"], "#8aa0ff")
        self.assertEqual(kit.CORE_KINDS["data"]["color"], "#654321")


class TestLegends(unittest.TestCase):
    def test_payload_sample_is_a_rounded_dotted_chip(self):
        row = vgraph.graph_legend(triggers=False, payloads=True)
        sample = next(t for t, _ in row if "{…}" in t)
        self.assertTrue(sample.startswith("╭┄") and sample.endswith("┄╯"), sample)

    def test_tree_legend_says_lanes_take_the_source_colour(self):
        text = "".join(t for r in vtree.tree_legend() for t, _ in r)
        self.assertIn("lane: its source's colour", text)
        self.assertNotIn("l-arrow", APP.read_text())


class TestFocusFlags(unittest.TestCase):
    """--focus / --slices (sigil.model.slice) and the follow control's focus."""
    FIXTURE = _DIR / "tests" / "fixtures" / "slices.sigil"

    def test_a_spec_that_names_nothing_exits_2_with_the_slices(self):
        r = run_view(str(self.FIXTURE), "--once", "--focus", "Foo")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, "")
        self.assertIn("focus: no section, unit or glyph matches 'Foo'; slices: L1: Saga, "
                      "L2: Campaign, [Narrator]", r.stderr)

    def test_focus_repeats_and_joins(self):
        r = run_view(str(self.FIXTURE), "--once", "--graph", "--color", "never",
                     "--focus", "L1", "--focus", "[Dashboard]")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('slice "L1: Saga, [Dashboard]"', r.stdout)

    def test_slices_lists_and_json(self):
        r = run_view(str(self.FIXTURE), "--slices")
        self.assertEqual(r.returncode, 0)
        lines = r.stdout.splitlines()
        self.assertTrue(lines[0].startswith("section  L1: Saga"))
        self.assertTrue(any(ln.startswith("unit     [Narrator]") for ln in lines))
        self.assertTrue(any(ln.startswith("tree     [Dashboard]") for ln in lines))
        import json
        r = run_view(str(self.FIXTURE), "--slices", "--json")
        data = json.loads(r.stdout)
        self.assertEqual(data[0], {"kind": "section", "name": "L1: Saga", "line": 6, "end": 12,
                                   "size": 3, "comments": 0, "aliases": [], "inside": []})

    def test_slices_is_a_reading_of_its_own(self):
        r = run_view(str(self.FIXTURE), "--slices", "--sim", "happy")
        self.assertEqual(r.returncode, 2)
        self.assertIn("--slices is a reading of its own", r.stderr)

    def test_follow_control_focus(self):
        from sigil import cli
        read = lambda doc: cli.read_control(__import__("json").dumps(doc).encode())
        self.assertEqual(read({"argv": ["a.sigil"], "focus": "Act"}),
                         ["a.sigil", "--focus", "Act"])
        self.assertEqual(read({"argv": ["a.sigil"], "focus": ["Perceive", "Act"]}),
                         ["a.sigil", "--focus", "Perceive,Act"])
        for junk in (3, ["Act", 4], {"x": 1}, "", [], None):
            with self.subTest(junk=junk):
                self.assertEqual(read({"argv": ["a.sigil"], "focus": junk}), ["a.sigil"])
        self.assertEqual(read({"argv": ["a.sigil", "--focus", "L1"], "focus": "Act"}),
                         ["a.sigil", "--focus", "L1"])
        self.assertEqual(read({"argv": ["a.sigil", "--focus=L1"], "focus": "Act"}),
                         ["a.sigil", "--focus=L1"])


if __name__ == "__main__":
    unittest.main()
