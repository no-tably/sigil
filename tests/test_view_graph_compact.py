"""Tests for the graph view's compact (one-row) boxes and the boxes option.

Covers:
  - a compact box is its label alone on one row: no border, the label's
    brackets in its kind's colour; an edge leaves from the row under it and
    its head sits on the row above its target;
  - what a border carried, the label carries: `*|L|`, `~{S}`, a role's `‹N›`,
    a state `⟨Paid⟩`; a self-call's stub hangs from under the label; a join
    bar is one row;
  - the checks overlay colours a marked box's brackets; a sim frame's look
    restyles the label, and a run's frames keep one layout (the memo);
  - sizing (kit.TooLarge) reads the compact height;
  - boxes auto: a drawing too wide for the width compacts before it wraps,
    one too tall for `rows` compacts, a natural one stays full; full never
    compacts, compact always does; the compact legend row.

Run:  python3 -m unittest discover tests
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_DIR))

from sigil.core import parse  # noqa: E402
from sigil.model import scene, sim  # noqa: E402
from sigil.present import kit  # noqa: E402
from sigil.present.views import graph as vgraph  # noqa: E402


def draw(text: str, boxes: str = "compact", width=None, rows=None, **kw):
    g = parse.parse_document(text)
    drawn, w = vgraph.compose(g, kw.pop("depth", 1), kw.pop("payloads", False), width=width,
                              boxes=boxes, rows=rows, **kw)
    return drawn, w


def plain(drawn) -> list:
    return [kit.ansi(r, False) for r in drawn]


def grid(drawn) -> dict:
    """{(x, y): (char, style)} of the drawn cells (one column a character)."""
    out = {}
    for y, row in enumerate(drawn):
        x = 0
        for text, style in row:
            for k, c in enumerate(text):
                out[(x + k, y)] = (c, style)
            x += len(text)
    return out


WIDE = "[Hub] -> " + " & ".join(f"[Worker{k}]" for k in range(8)) + "\n"


class CompactBoxes(unittest.TestCase):
    def test_a_box_is_its_label_row(self):
        drawn, _w = draw("[A] -> [B]\n")
        text = "\n".join(plain(drawn))
        for corner in "┌└┐┘":
            self.assertNotIn(corner, text)
        lines = plain(drawn)
        a = next(i for i, ln in enumerate(lines) if "[A]" in ln)
        b = next(i for i, ln in enumerate(lines) if "[B]" in ln)
        self.assertEqual(lines[a].strip(), "[A]")
        self.assertIn("│", lines[a + 1])                 # the edge leaves from the row under it
        self.assertIn("▼", lines[b - 1])                 # its head on the row above [B]
        self.assertTrue(vgraph.compact_drawn(drawn))

    def test_brackets_in_the_kind_colour(self):
        drawn, _w = draw("[A] -> |S|\n")
        cells = grid(drawn)
        open_ = next(st for (x, y), (c, st) in cells.items() if c == "[")
        self.assertEqual(open_[0], kit.kind_color("service"))

    def test_the_label_carries_the_shape(self):
        lines = plain(draw("[A] -> *|Log|\n~{S} -> [A]\n[A] -> [W<N>]\n[W] -> [A]\n")[0])
        text = "\n".join(lines)
        self.assertIn("*|Log|", text)
        self.assertIn("~{S}", text)
        self.assertNotIn("┃", text)                      # no heavy or shadowed border

    def test_a_role_keeps_its_members_mark(self):
        doc = "[Worker<N>] -> |Reports|\n[Boss] -> [Worker<N>]\n"
        full = "\n".join(plain(draw(doc, "full")[0]))
        compact = "\n".join(plain(draw(doc)[0]))
        role = next(w for w in ("Worker‹N›", "Worker<N>") if w in full)
        self.assertIn(role, compact)

    def test_a_state_is_bracketed(self):
        doc = "state {Order} {\n  Open -> Paid : <Pay>\n}\n<Pay> -> {Order}\n"
        text = "\n".join(plain(draw(doc, depth=kit.ALL_DEPTH)[0]))
        self.assertIn("⟨Open⟩", text)
        self.assertIn("⟨Paid⟩", text)
        self.assertEqual(kit.cell_width("⟨Paid⟩"), 6)

    def test_a_self_call_stub_hangs_under_the_label(self):
        lines = plain(draw("[Sched] -> [Sched] : plan({Seed}) => {Plan}\n", payloads=True)[0])
        at = next(i for i, ln in enumerate(lines) if "[Sched]" in ln)
        self.assertIn("└─●", lines[at + 1])
        self.assertIn("plan({Seed})", lines[at + 1])
        self.assertNotIn("┤", lines[at])                 # no corner tee: there is no corner

    def test_a_join_bar_is_one_row(self):
        lines = plain(draw("[A] & [B] -> [C]\n")[0])
        bar = [i for i, ln in enumerate(lines) if "━" in ln]
        self.assertEqual(len(bar), 1)
        self.assertIn("┷", lines[bar[0]])                # the edges meet the bar's row
        c = next(i for i, ln in enumerate(lines) if "[C]" in ln)
        self.assertIn("▼", lines[c - 1])

    def test_checks_borders_colour_the_brackets(self):
        g = parse.parse_document("[A] -> [B]\n")
        nid = next(k for k, n in g.nodes.items() if n.name == "B")
        lay_cv = vgraph.layout(g, set(), set(), borders={nid: ("#ff0000", None, True)},
                               compact=True)
        cells = {(x, y): c for (x, y), c in lay_cv.text.items()}
        bracket = [c for c in cells.values() if c[0] in "[]" and c[1] == ("#ff0000", None, True)]
        self.assertEqual(len(bracket), 2)                # B's two, not A's

    def test_size_check_reads_the_compact_height(self):
        lay = vgraph._prepare(parse.parse_document("[A] -> [B]\n"), set(), set(), None, None,
                              {}, None, compact=True)
        self.assertEqual((lay.box_h, lay.pad), (1, 2))
        full = vgraph._prepare(parse.parse_document("[A] -> [B]\n"), set(), set(), None, None,
                               {}, None)
        self.assertEqual((full.box_h, full.pad), (vgraph.BOX_H, 4))


class CompactUnderARun(unittest.TestCase):
    DOC = "(User) -> [Api] : get()\n[Api] -> |Db| : read()\n"

    def setUp(self):
        self.g = parse.parse_document(self.DOC)
        canon = sim.canonical(self.g)
        scn = scene.build_scene(self.g, events="nodes", triggers=True, depth=kit.ALL_DEPTH)
        self.trace = sim.project(sim.simulate(canon, sim.scenario(canon, "happy")), scn)

    def frame(self, i, memo=None):
        return vgraph.compose(self.g, kit.ALL_DEPTH, False, trace=self.trace, tick=i,
                              memo=memo, boxes="compact")[0]

    def test_frames_with_a_memo_draw_as_without(self):
        memo = kit.FrameMemo()
        for i in range(len(self.trace.frames)):
            self.assertEqual(plain(self.frame(i, memo)), plain(self.frame(i)), i)

    def test_one_layout_for_the_run(self):
        shapes = {len(self.frame(i)) for i in range(len(self.trace.frames))}
        self.assertEqual(len(shapes), 1)

    def test_sim_focus_finds_the_compact_frame(self):
        for i in range(len(self.trace.frames) - 1):     # (the last has nothing in motion)
            box = vgraph.sim_focus(self.g, kit.ALL_DEPTH, False, trace=self.trace, tick=i,
                                   boxes="compact")
            full = vgraph.sim_focus(self.g, kit.ALL_DEPTH, False, trace=self.trace, tick=i,
                                    boxes="full")
            self.assertIsNotNone(box, i)
            self.assertLessEqual(box[3], full[3])      # rows: a compact frame is shorter


class BoxesOption(unittest.TestCase):
    def test_auto_compacts_a_drawing_too_wide(self):
        full, w = draw(WIDE, "full")
        self.assertGreater(w, 60)
        drawn, w = draw(WIDE, "auto", width=60)
        self.assertTrue(vgraph.compact_drawn(drawn))
        self.assertLessEqual(w, 60)

    def test_auto_compacts_before_it_wraps(self):
        # 8 one-row workers fit 110 columns in one layer; full boxes would wrap
        drawn, w = draw(WIDE, "auto", width=110)
        self.assertTrue(vgraph.compact_drawn(drawn))
        row = [ln for ln in plain(drawn) if "[Worker" in ln]
        self.assertEqual(len(row), 1)
        self.assertEqual(row[0].count("[Worker"), 8)

    def test_natural_stays_full(self):
        drawn, _w = draw(WIDE, "auto")
        self.assertFalse(vgraph.compact_drawn(drawn))

    def test_full_never_compacts(self):
        drawn, _w = draw(WIDE, "full", width=60, rows=5)
        self.assertFalse(vgraph.compact_drawn(drawn))

    def test_compact_always(self):
        drawn, _w = draw("[A] -> [B]\n", "compact")
        self.assertTrue(vgraph.compact_drawn(drawn))

    def test_rows_compact_a_tall_drawing(self):
        doc = "".join(f"[N{k}] -> [N{k + 1}]\n" for k in range(6))
        full, _w = draw(doc, "auto", width=100)
        self.assertFalse(vgraph.compact_drawn(full))
        tall, _w = draw(doc, "auto", width=100, rows=len(full) - 1)
        self.assertTrue(vgraph.compact_drawn(tall))
        self.assertLess(len(tall), len(full))
        natural, _w = draw(doc, "auto", rows=len(full) - 1)   # a natural one: on height
        self.assertTrue(vgraph.compact_drawn(natural))

    def test_unknown_boxes(self):
        with self.assertRaises(ValueError):
            draw("[A] -> [B]\n", "tiny")

    def test_compact_legend(self):
        text = kit.ansi(vgraph.compact_legend(), False)
        for mark in ("~ mutable", "* stream", "‹N› role", "⟨state⟩", "▸ collapsed", "▾ shown"):
            self.assertIn(mark, text)
        live = kit.ansi(vgraph.graph_legend(compact=True), False)
        self.assertIn("⟨state⟩", live)
        self.assertNotIn("┒┃┛", live)


if __name__ == "__main__":
    unittest.main()
