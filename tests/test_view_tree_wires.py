"""Tests for the tree view's wires modes: trunks, quiet, off, and stub plugs.

Covers:
  - bundle: flows of one kind into one target from several rows share one
    gutter column (a ● on each source row, one ◀); a fan-out out of one
    source likewise; different kinds or colours, qualified paths and joins
    are never bundled; many-to-many never;
  - a token on a trunk starts from its own source row; each call's chip stays
    on its own target row; the checks overlay styles a trunk by its worst
    member;
  - quiet drops the lanes into data and events (and emits) and writes them
    after the source's label; off draws no gutter and counts the lanes;
  - auto: all under TRUNK_AUTO_COLS gutter columns, bundle past them, and
    bundling before folding at a narrow width; all is today's drawing;
  - a lane into a slice's stub is a plug on its live row, the stub's row gone;
  - the legend row of the trunks.

Run:  python3 -m unittest discover tests
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_DIR))

from sigil.core import parse  # noqa: E402
from sigil.model import scene, sim, slice as mslice  # noqa: E402
from sigil.present import kit  # noqa: E402
from sigil.present.views import tree as vtree  # noqa: E402


def draw(text: str, wires: str = "bundle", width=None, **kw):
    g = kw.pop("graph", None) or parse.parse_document(text)
    drawn, w = vtree.compose_tree(g, kw.pop("depth", 1), width=width, wires=wires, **kw)
    return drawn, w


def plain(drawn) -> list:
    return [kit.ansi(r, False) for r in drawn]


def lines_of(text: str, wires: str = "bundle", **kw) -> list:
    drawn, _w = draw(text, wires, **kw)
    out = plain(drawn)
    return out[:out.index("")] if "" in out else out


FAN_IN = "[A] -> |Store|\n[B] -> |Store|\n[C] -> |Store|\n"
FAN_OUT = "[A] -> [D]\n[A] -> [E]\n[A] -> [F]\n"


def row(lines: list, label: str) -> str:
    return next(ln for ln in lines if ln.startswith(label))


def lanes_x(line: str, marks: str = "●") -> set:
    return {i for i, c in enumerate(line) if c in marks}


class Trunks(unittest.TestCase):
    def test_fan_in_takes_one_column(self):
        lines = lines_of(FAN_IN)
        xs = set()
        for label in ("[A]", "[B]", "[C]"):
            xs |= lanes_x(row(lines, label))
        self.assertEqual(len(xs), 1, "\n".join(lines))
        self.assertEqual(row(lines, "|Store|").count("◀"), 1)
        all_ = lines_of(FAN_IN, "all")
        self.assertGreater(len(set().union(*(lanes_x(row(all_, lab)) for lab in
                                             ("[A]", "[B]", "[C]")))), 1)

    def test_fan_out_takes_one_column(self):
        lines = lines_of(FAN_OUT)
        self.assertEqual(row(lines, "[A]").count("●"), 1, "\n".join(lines))
        for label in ("[D]", "[E]", "[F]"):
            self.assertIn("◀", row(lines, label))
        self.assertEqual(max(len(ln) for ln in lines), len("[D] ◀─┤"))

    def test_kinds_are_kept_apart(self):
        lines = lines_of("[A] -> |Store|\n[B] => |Store|\n")
        xs = lanes_x(row(lines, "[A]"), "●◆") | lanes_x(row(lines, "[B]"), "●◆")
        self.assertEqual(len(xs), 2, "\n".join(lines))

    def test_no_many_to_many(self):
        doc = "[A] -> [X]\n[A] -> [Y]\n[B] -> [X]\n[B] -> [Y]\n"
        g = parse.parse_document(doc)
        scn = scene.build_scene(g, events="land", triggers=True, depth=1)
        out = _outline(g)
        lanes = vtree._collect_lanes(kit.Canvas(), vtree._lane_wires(scn), out, {None: g})
        trunks = vtree._bundle_lanes(lanes, {})
        for ln in trunks:
            self.assertFalse(len(set(ln.sy)) > 1 and len(set(ln.dy)) > 1, ln)

    def test_joined_and_qualified_lanes_stay_apart(self):
        g = parse.parse_document(FAN_IN)
        scn = scene.build_scene(g, events="land", triggers=True, depth=1)
        lanes = vtree._collect_lanes(kit.Canvas(), vtree._lane_wires(scn), _outline(g),
                                     {None: g})
        joins = {ln.wire.key: {"dst": "◀&"} for ln in lanes}
        self.assertEqual(len(vtree._bundle_lanes(lanes, joins)), len(lanes))
        qualified = [ln._replace(wire=_with_paths(ln.wire)) for ln in lanes]
        self.assertEqual(len(vtree._bundle_lanes(qualified, {})), len(lanes))

    def test_chips_stay_on_their_rows(self):
        doc = "[A] -> [D] : one()\n[A] -> [E] : two()\n"
        lines = lines_of(doc, payloads=True)
        self.assertIn("one()", row(lines, "[D]"))
        self.assertIn("two()", row(lines, "[E]"))

    def test_token_starts_on_its_own_source_row(self):
        doc = "(U) -> [A] : go()\n[A] -> |S| : w()\n(U) -> [B] : go2()\n[B] -> |S| : w2()\n"
        g = parse.parse_document(doc)
        scn = scene.build_scene(g, events="land", triggers=True, depth=1)
        lanes = vtree._collect_lanes(kit.Canvas(), vtree._lane_wires(scn), _outline(g),
                                     {None: g})
        trunk = next(ln for ln in vtree._bundle_lanes(lanes, {}) if ln.members)
        for m in trunk.members:
            ident = next(iter(m.idents))
            self.assertEqual(vtree._token_row(trunk, 0.0, ident), m.sy[0])
        self.assertEqual(len({m.sy[0] for m in trunk.members}), 2)
        canon = sim.canonical(g)
        trace = sim.project(sim.simulate(canon, sim.scenario(canon, "happy")),
                            scene.build_scene(g, events="land", triggers=True, depth=1))
        for i in range(len(trace.frames)):                  # every frame draws
            draw(doc, trace=trace, tick=i, events="land")

    def test_checks_take_the_worst_member(self):
        g = parse.parse_document(FAN_IN)
        scn = scene.build_scene(g, events="land", triggers=True, depth=1)
        lanes = vtree._collect_lanes(kit.Canvas(), vtree._lane_wires(scn), _outline(g),
                                     {None: g})
        trunk = next(ln for ln in vtree._bundle_lanes(lanes, {}) if ln.members)
        marked = next(iter(trunk.members[-1].idents))
        checks = kit.CheckMarks(nodes={}, wires={marked: (kit.CheckMark(1, "error"),)})
        styled = vtree._check_lanes([trunk], checks)[0]
        self.assertEqual(styled.style, kit.check_mark_style(kit.check_worst(
            checks.wires[marked])))


class QuietAndOff(unittest.TestCase):
    DOC = "[A] -> {Plan}\n[A] -> [B]\n[B] -> <Paid>\n<Paid> -> [C]\n[C] -> |S|\n"

    def test_quiet_writes_data_and_events_after_the_label(self):
        lines = lines_of(self.DOC, "quiet", events="land")
        self.assertIn("→ {Plan}", row(lines, "[A]"))
        self.assertIn("› <Paid>", row(lines, "[B]"))
        self.assertNotIn("◀", row(lines, "{Plan}"))
        self.assertIn("◀", row(lines, "|S|"))              # a store's lane stays

    def test_quiet_keeps_an_event_row_s_lanes_out(self):
        lines = lines_of(self.DOC, "quiet", events="nodes")
        self.assertIn("→ <Paid>", row(lines, "[B]"))
        self.assertIn("◀", row(lines, "[C]"))

    def test_off_counts_and_has_no_gutter(self):
        lines = lines_of(self.DOC, "off", events="nodes")
        self.assertTrue(row(lines, "[A]").endswith("→2"), lines)
        self.assertIn("◀1", row(lines, "[B]"))
        self.assertNotIn("│", "\n".join(lines))

    def test_off_keeps_the_chips(self):
        lines = lines_of("[A] -> [B] : go()\n", "off", payloads=True)
        self.assertIn("go()", row(lines, "[B]"))


class Auto(unittest.TestCase):
    def test_all_is_today(self):
        for doc in (FAN_IN, FAN_OUT, QuietAndOff.DOC):
            self.assertEqual(plain(draw(doc, "all")[0]), plain(draw(doc, "all", width=100)[0]))
            self.assertEqual(vtree.wires_drawn(draw(doc, "all")[0]), "all")

    def test_a_narrow_gutter_is_not_bundled(self):
        drawn, _w = draw(FAN_IN, "auto")
        self.assertEqual(vtree.wires_drawn(drawn), "all")
        self.assertEqual(plain(drawn), plain(draw(FAN_IN, "all")[0]))

    def test_a_wide_gutter_is_bundled(self):
        doc = "".join(f"[S{k}] -> |Store|\n" for k in range(vtree.TRUNK_AUTO_COLS + 2))
        drawn, _w = draw(doc, "auto")
        self.assertEqual(vtree.wires_drawn(drawn), "bundle")

    def test_bundling_comes_before_folding(self):
        doc = FAN_IN + FAN_OUT
        _all, nat_w = draw(doc, "all")
        bundled, bw = draw(doc, "bundle")
        self.assertLess(bw, nat_w)
        drawn, w = draw(doc, "auto", width=bw)
        self.assertEqual(vtree.wires_drawn(drawn), "bundle")
        self.assertNotIn("①", "\n".join(plain(drawn)))
        folded, _w = draw(doc, "all", width=bw)
        self.assertIn("①", "\n".join(plain(folded)))

    def test_unknown_wires(self):
        with self.assertRaises(ValueError):
            draw(FAN_IN, "some")


class StubPlugs(unittest.TestCase):
    def stubbed(self, doc: str, names: tuple):
        g = parse.parse_document(doc)
        for n in g.nodes.values():
            if n.name in names:
                n.attrs = {**n.attrs, mslice.STUB: True}
        return g

    def test_a_lane_into_a_stub_is_a_plug(self):
        g = self.stubbed("[X] -> [A]\n[A] -> [B]\n[B] -> [SagaRunner]\n", ("X", "SagaRunner"))
        lines = lines_of("", "all", graph=g)
        self.assertIn("→ [SagaRunner] ⋯", row(lines, "[B]"))
        self.assertIn("◀ [X] ⋯", row(lines, "[A]"))
        self.assertFalse(any(ln.startswith(("[SagaRunner]", "[X]")) for ln in lines), lines)

    def test_a_lane_between_two_stubs_keeps_its_rows(self):
        g = self.stubbed("[X] -> [Y]\n[A] -> [X]\n", ("X", "Y"))
        lines = lines_of("", "all", graph=g)
        self.assertTrue(any(ln.startswith("[Y]") for ln in lines), lines)

    def test_no_stubs_no_change(self):
        doc = "[X] -> [A]\n[A] -> [B]\n"
        self.assertEqual(plain(draw(doc, "all")[0]),
                         plain(draw("", "all", graph=self.stubbed(doc, ()))[0]))


class Legend(unittest.TestCase):
    def test_trunk_row(self):
        rows = vtree.tree_legend(wires_mode="bundle")
        self.assertIn("a trunk", kit.ansi(rows[-1], False))
        self.assertEqual(len(vtree.tree_legend()), 3)
        self.assertIn("→3 ◀2", kit.ansi(vtree.tree_legend(wires_mode="off")[-1], False))


def _outline(g):
    cv = kit.Canvas()
    rows = vtree._tree_rows(g, 1)
    return vtree._draw_outline(cv, rows, {})


def _with_paths(w):
    from dataclasses import replace
    return replace(w, paths=(("A",), None))


if __name__ == "__main__":
    unittest.main()
