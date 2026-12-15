"""The app's boxes and wires options: key b, the status bar, the CLI flags, frames.

Covers:
  - key b cycles the graph's boxes (auto → compact → full) and the tree's
    wires (auto → bundle → quiet → off → all), each view its own; it does
    nothing in the flow and run views; the status bar says what is drawn
    (`boxes auto→compact`, `wires bundle`) and the keys row the mode;
  - the live graph compacts a drawing too tall for its pane (boxes auto);
  - --once: --boxes and --wires parse and draw; compact boxes add their
    legend row; --compact draws compact graph boxes, and with --flow or --run
    says on stderr that it has no effect there, then draws;
  - frames draw passes boxes and wires through.

Run:  python3 -m unittest discover tests
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_DIR))

from sigil.present import app as view  # noqa: E402
from sigil.present import frames  # noqa: E402
from sigil.present.views import graph as vgraph  # noqa: E402
from sigil.present.views import tree as vtree  # noqa: E402

SIGIL = [sys.executable, str(_DIR / "bin" / "sigil")]
CHAIN = "".join(f"[N{i}] -> [N{i + 1}]\n" for i in range(12))


def plain(rows):
    return ["".join(t for t, _ in r) for r in rows]


class _Doc(unittest.TestCase):
    TEXT = CHAIN

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "doc.sigil"
        self.path.write_text(self.TEXT)

    def tearDown(self):
        self.tmp.cleanup()

    def state(self, v="graph", **kw):
        st = view.ViewState(self.path, do_lint=False, view=v, **kw)
        st.reload(force=True)
        return st


class KeyB(_Doc):
    def test_cycles_the_graph_boxes(self):
        st = self.state()
        seen = []
        for _ in range(3):
            self.assertTrue(st.key("b"))
            seen.append(st.boxes)
        self.assertEqual(seen, ["compact", "full", "auto"])
        self.assertEqual(st.wires, "auto")              # the tree's own stays

    def test_cycles_the_tree_wires(self):
        st = self.state("tree")
        seen = []
        for _ in range(5):
            st.key("b")
            seen.append(st.wires)
        self.assertEqual(seen, ["bundle", "quiet", "off", "all", "auto"])
        self.assertEqual(st.boxes, "auto")

    def test_nothing_in_flow_and_run(self):
        for v in ("flow", "run"):
            st = self.state(v)
            self.assertFalse(st.key("b"))

    def test_status_bar_says_what_is_drawn(self):
        st = self.state()
        bar = "".join(plain([st.frame(100, 200)[0]]))
        self.assertIn("boxes auto→full", bar)
        st.key("b")
        bar = "".join(plain([st.frame(100, 200)[0]]))
        self.assertIn("boxes compact", bar)
        tree = self.state("tree")
        tree.key("b")
        self.assertIn("wires bundle", "".join(plain([tree.frame(100, 60)[0]])))

    def test_keys_row_names_the_mode(self):
        st = self.state()
        self.assertIn("b boxes:auto", "".join(t for t, _ in view.keys_legend(st)))
        tree = self.state("tree")
        self.assertIn("b wires:auto", "".join(t for t, _ in view.keys_legend(tree)))
        flow = self.state("flow")
        self.assertNotIn(" boxes", "".join(t for t, _ in view.keys_legend(flow)))

    def test_a_tall_graph_compacts_to_its_pane(self):
        st = self.state()
        frame = plain(st.frame(100, 30))
        self.assertIn("boxes auto→compact", frame[0])
        self.assertFalse(any("┌" in ln for ln in frame[1:]))
        roomy = self.state()
        self.assertIn("boxes auto→full", plain(roomy.frame(100, 200))[0])


class Once(_Doc):
    TEXT = "[A] -> *|Log|\n[A] -> [B]\n[B] -> |S|\n[C] -> |S|\n"

    def run_cli(self, *args):
        return subprocess.run([*SIGIL, "view", str(self.path), "--once", "--no-lint",
                               "--color", "never", *args], capture_output=True, text=True,
                              timeout=60)

    def test_boxes_flag(self):
        out = self.run_cli("--graph", "--boxes", "compact")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertNotIn("│ [A] │", out.stdout)
        self.assertIn("[A]", out.stdout)
        self.assertIn("compact boxes: ~ mutable", out.stdout)
        full = self.run_cli("--graph", "--boxes", "full")
        self.assertIn("│ [A] │", full.stdout)
        self.assertNotIn("compact boxes:", full.stdout)

    def test_compact_flag_draws_compact_graph_boxes(self):
        out = self.run_cli("--graph", "--compact")
        self.assertNotIn("│ [A] │", out.stdout)
        self.assertEqual(out.stderr, "")

    def test_compact_says_flow_and_run_are_compact_already(self):
        for v in ("flow", "run"):
            out = self.run_cli(f"--{v}", "--compact")
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn(f"--compact has no effect in the {v} view (already compact)",
                          out.stderr)
            self.assertTrue(out.stdout.strip())

    def test_wires_flag(self):
        out = self.run_cli("--tree", "--wires", "bundle")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("a trunk", out.stdout)
        off = self.run_cli("--tree", "--wires", "off")
        self.assertIn("◀2", off.stdout)
        bad = self.run_cli("--tree", "--wires", "some")
        self.assertEqual(bad.returncode, 2)

    def test_once_passes_both(self):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            view.once(self.path, None, False, False, view="tree", wires="off")
        self.assertIn("→2", buf.getvalue())


class Frames(_Doc):
    TEXT = Once.TEXT

    def test_draw_passes_boxes_and_wires(self):
        full = frames.draw(self.path, "graph", boxes="full")
        compact = frames.draw(self.path, "graph", boxes="compact")
        self.assertLess(len(compact["frames"][0]), len(full["frames"][0]))
        said = lambda d: "".join(t for row in d["legend"] for t, _s in row)
        self.assertIn("⟨state⟩", said(compact))           # the compact boxes' marks
        self.assertNotIn("⟨state⟩", said(full))
        off = frames.draw(self.path, "tree", wires="off")
        self.assertNotIn("error", off)

    def test_cli(self):
        out = subprocess.run([*SIGIL, "frames", "draw", str(self.path), "--view", "tree",
                              "--wires", "quiet", "--boxes", "compact"],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("frames", json.loads(out.stdout))

    def test_modes_are_the_views(self):
        self.assertEqual(vgraph.BOXES, ("auto", "compact", "full"))
        self.assertEqual(vtree.WIRES, ("auto", "bundle", "quiet", "off", "all"))


if __name__ == "__main__":
    unittest.main()
