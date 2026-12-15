"""sigil.model.slice — one piece of a design (`sigil view --focus`).

Covers, on tests/fixtures/slices.sigil (four levelled sections, a `[Narrator]
:= { … }` unit in L2, a `\\-` tree under [Dashboard], a state machine {Quest},
an L1 edge into [Archivist] which L3 defines, a `!>` into another section):
  - Graph.defs: where a node is defined (`:=` and `state` headers);
  - the resolution order of bare text: exact title, level, prefix, substring,
    a glyph's name; an ambiguous or unknown term raises SliceError with the
    candidates;
  - unit, tree and state slices; `+N` neighbours; a nested unit re-roots;
  - a node is homed where it is defined, not where it is first written: the
    L3-defined [Archivist] is a stub of the L1 slice;
  - kept edges and stubs; sliced() keeps the blocks' length and the edges'
    lines, remaps tree parents and marks stubs;
  - candidates and their aliases (a section that only defines one unit).

Run:  python3 -m unittest discover tests
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sigil.core.parse import parse_document  # noqa: E402
from sigil.model import slice as sl  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "slices.sigil"


def graph(text: str | None = None):
    return parse_document(text if text is not None else FIXTURE.read_text(encoding="utf-8"))


class TestDefs(unittest.TestCase):
    def test_definitions_and_state_headers_are_recorded(self):
        g = graph()
        self.assertEqual(g.defs["Narrator_service"], 15)
        self.assertEqual(g.defs["Archivist_service"], 29)
        self.assertEqual(g.defs["Quest_data"], 22)
        self.assertNotIn("Runner_service", g.defs)       # only written in flows

    def test_a_nested_definition_is_its_graph_s(self):
        g = graph("--- L2: Core ---\n[Core] := {\n  [Api] -> [Db]\n}\n--- L3: Api ---\n[Api] := {\n  [H] -> [Q]\n}\n")
        self.assertIn("Core_service", g.defs)
        self.assertEqual(g.expansions["Core_service"].defs.get("Api_service"), 6)


class TestResolve(unittest.TestCase):
    def setUp(self):
        self.g = graph()

    def test_exact_title_level_prefix_substring_and_glyph_name(self):
        for spec, name in (("L2: Campaign", "L2: Campaign"), ("campaign", "L2: Campaign"),
                           ("l3", "L3: Dispatch"), ("Disp", "L3: Dispatch"),
                           ("arty", "L4: Party"), ("Narrator", "[Narrator]")):
            with self.subTest(spec=spec):
                self.assertEqual(sl.resolve(self.g, spec).name, name)

    def test_a_level_takes_every_section_of_it(self):
        g = graph("--- L2: A ---\n[A] -> [B]\n--- L2: C ---\n[C] -> [D]\n")
        s = sl.resolve(g, "L2")
        self.assertEqual(s.members, {"A_service", "B_service", "C_service", "D_service"})

    def test_ambiguous_and_unknown_terms_list_the_candidates(self):
        for spec in ("a", "Nope", "[Nope]", ""):
            with self.subTest(spec=spec), self.assertRaises(sl.SliceError) as cm:
                sl.resolve(self.g, spec)
            names = [c.name for c in cm.exception.candidates]
            self.assertIn("L1: Saga", names)
            self.assertIn("[Narrator]", names)
        self.assertIn("slices: L1: Saga", sl.error_text(cm.exception))

    def test_a_unit_is_its_glyph_expansion_and_nothing_else(self):
        s = sl.resolve(self.g, "[Narrator]")
        self.assertEqual(s.members, {"Narrator_service"})
        self.assertEqual(s.stubs, {"Runner_service", "Dispatcher_service", "Failed_event"})
        h = sl.sliced(self.g, s)
        self.assertIn("Narrator_service", h.expansions)          # kept whole
        self.assertEqual(len(h.expansions["Narrator_service"].edges),
                         len(self.g.expansions["Narrator_service"].edges))
        self.assertTrue(s.covers(16))                            # inside its body

    def test_a_tree_and_a_state_machine(self):
        tree = sl.resolve(self.g, "[Dashboard]")
        self.assertEqual(tree.members, {"Dashboard_service", "Board_service", "Roster_service"})
        self.assertEqual(tree.stubs, {"Ledger_store"})
        state = sl.resolve(self.g, "{Quest}")
        self.assertEqual(state.members, {"Quest_data"})
        self.assertIn("Quest_data", sl.sliced(self.g, state).expansions)

    def test_a_plain_glyph_is_its_neighbours_and_plus_n_widens(self):
        one = sl.resolve(self.g, "[Worker]")
        self.assertEqual(one.members, {"Worker_service", "Dispatcher_service", "Failed_event"})
        two = sl.resolve(self.g, "[Worker]+2")
        self.assertTrue(one.members < two.members)
        self.assertIn("Narrator_service", two.members)
        self.assertEqual(sl.resolve(self.g, "Worker +2").members, two.members)

    def test_a_glyph_only_a_unit_writes_reroots_on_it(self):
        s = sl.resolve(self.g, "[Planner]")
        self.assertEqual(s.root, ("Narrator_service",))
        self.assertEqual(s.inside, ("[Narrator]",))
        h = sl.sliced(self.g, s)
        self.assertIn("Planner_service", h.nodes)
        self.assertNotIn("Runner_service", h.nodes)
        self.assertIn('inside [Narrator]', sl.summary("x.sigil", s, h))

    def test_terms_union(self):
        s = sl.resolve(self.g, "L1, [Dashboard]")
        self.assertTrue({"Runner_service", "Dashboard_service", "Board_service"} <= s.members)

    def test_line_range(self):
        s = sl.resolve(self.g, "#8-9")
        self.assertEqual(s.members, {"Operator_actor", "Runner_service"})


class TestHomes(unittest.TestCase):
    def test_a_node_lives_where_it_is_defined_not_first_written(self):
        g = graph()
        s = sl.resolve(g, "L1")
        self.assertIn("Archivist_service", s.stubs)              # written in L1, defined in L3
        self.assertNotIn("Archivist_service", s.members)
        self.assertIn("Archivist_service", sl.resolve(g, "L3").members)

    def test_kept_edges_and_stubs(self):
        g = graph()
        s = sl.resolve(g, "L1")
        kept = [g.edges[i] for i in s.edges]
        self.assertTrue(all(e.src in s.members or e.dst in s.members for e in kept))
        self.assertTrue(any(e.src == "Failed_event" for e in kept))   # `<Failed> -> [Runner]` (L4)
        ends = {x for e in kept for x in (e.src, e.dst)}
        self.assertEqual(s.stubs, ends - s.members)


class TestSliced(unittest.TestCase):
    def test_blocks_keep_their_length_and_edges_their_lines(self):
        text = ("--- A ---\n[X] -> [Y]\nloop @while |Q|.nonempty {\n  [P] -> [R]\n}\n"
                "--- B ---\n[P] -> [S]\n")
        g = graph(text)
        s = sl.resolve(g, "A")
        h = sl.sliced(g, s)
        self.assertEqual(len(h.blocks), len(g.blocks))
        self.assertEqual([e.line for e in h.edges], [g.edges[i].line for i in s.edges])
        only_b = sl.sliced(g, sl.resolve(g, "[X]"))
        self.assertEqual(len(only_b.blocks), len(g.blocks))
        self.assertEqual(only_b.blocks[0].members, [])           # nothing of it kept
        self.assertEqual(only_b.blocks[0].parent, sl.HIDDEN)     # framed by no view

    def test_tree_parents_are_remapped_and_orphans_become_roots(self):
        g = graph("[Top]\n  \\-> [Mid]\n    \\-> [Leaf]\n--- B ---\n[Leaf] -> [Other]\n")
        h = sl.sliced(g, sl.resolve(g, "[Other]"))
        self.assertEqual([(t.node, t.parent, t.depth) for t in h.tree], [("Leaf_service", None, 0)])
        whole = sl.sliced(g, sl.resolve(g, "[Top]"))
        self.assertEqual([t.parent for t in whole.tree], [None, 0, 1])

    def test_stubs_are_marked_and_follow_the_members(self):
        g = graph()
        h = sl.sliced(g, sl.resolve(g, "L1"))
        nodes = list(h.nodes.values())
        marked = [n.attrs.get(sl.STUB, False) for n in nodes]
        self.assertEqual(marked, sorted(marked))                 # members first
        self.assertFalse(g.nodes["Archivist_service"].attrs.get(sl.STUB))   # copies only

    def test_sections_hold_a_member_or_a_kept_edge(self):
        g = graph()
        h = sl.sliced(g, sl.resolve(g, "[Dashboard]"))
        self.assertEqual([s.title for s in h.sections], ["Party"])


class TestCandidates(unittest.TestCase):
    def test_sections_units_states_and_trees_in_document_order(self):
        cands = sl.candidates(graph())
        self.assertEqual([(c.kind, c.name) for c in cands],
                         [("section", "L1: Saga"), ("section", "L2: Campaign"),
                          ("unit", "[Narrator]"), ("state", "{Quest}"),
                          ("section", "L3: Dispatch"), ("unit", "[Archivist]"),
                          ("section", "L4: Party"), ("tree", "[Dashboard]")])
        for c in cands:
            with self.subTest(name=c.name):
                sl.resolve(graph(), c.name)                      # every name resolves

    def test_a_section_that_only_defines_one_unit_names_it(self):
        g = graph("--- L2: Campaign ---\n[Narrator] := {\n  [A] -> [B]\n}\n"
                  "state {Quest} {\n  Ready -<Go>-> Done\n}\n--- L3: More ---\n[X] -> [Y]\n")
        by = {c.name: c for c in sl.candidates(g)}
        self.assertEqual(by["L2: Campaign"].aliases, ("[Narrator]",))
        self.assertEqual(by["L3: More"].aliases, ())

    def test_a_nested_unit_carries_its_path(self):
        g = graph("--- L2: Core ---\n[Core] := {\n  [Api] -> [Db]\n}\n--- L3: Api ---\n[Api] := {\n  [H] -> [Q]\n}\n")
        api = next(c for c in sl.candidates(g) if c.name == "[Api]")
        self.assertEqual(api.path, ("[Core]",))
        self.assertEqual(sl.resolve(g, "[Api]").root, ("Core_service",))

    def test_split_keeps_generics_whole(self):
        self.assertEqual(sl.split_spec("[Cache<K,V>], L2 ,,"), ["[Cache<K,V>]", "L2"])


if __name__ == "__main__":
    unittest.main()
