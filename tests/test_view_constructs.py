"""Tests for view.py — the constructs the drawings carry beyond plain flows.

Covers (each in the graph view and the tree + wires view):
  1. control blocks: titled frames (graph) and gutter brackets (tree) for loop /
     parallel / branch / scope / owns, nested blocks nested, a branch's ◇
     decision node and arm chips / arm labels, the `!>` compensation after `}`;
  2. joins: a join bar labelled `&` / `&?` / `/` (graph), join-marked taps (tree);
     a `*>` broadcast's target list is not a join;
  3. the permission graph behind `a` / --access: r / w / b / ƀ heads and lanes, the
     `1w` / `Nw` writer badge;
  4. arrow kinds told apart without colour: `!>`'s ✖ head, the trigger's ╍╏
     stroke, `?>` beside `->` on one pair, the `<->` lane's ▶;
  5. modifiers behind `m` / --mods: chips on edges (after the payload) and after
     node labels, relocated with the payloads when the drawing must fit;
  6. `--- section ---` dividers and the `#!mode` in the status bar;
  7. alias nodes drawn `[[name]]` in their own theme colour;
  8. Mermaid ids unique per expansion path.
  9. a stream's shadowed box (┒┃┛) and ` ≋` tree mark (a mutable stream `~*`:
     a heavy box, ` ≋` after its label); a generic role's stacked
     box (╖║╜) and its generics in ‹ › — told apart from `~`'s heavy box.
 10. a block-string payload's chip (its first line + `…`) and its text as a
     note; a `@borrow(read)`'s ƀ head / lane; an error path's chip led by ✖ (tree).
 11. tree: an expansion's members on dotted rails (├┄┄ ┆), apart from `\\->`'s
     solid ├──; a brace (⎫ ⎪ ⎭) joining a run of `\\-_` one-of siblings.
 12. graph: a flow into a qualified path `[Bullet]/{Transform}` carries the
     path's prefix `[Bullet]/` beside its head; a bare flow to the name none;
     a flow out of one `from [Bullet]/` beside its tail (its head on a shared trunk).
 13. a comment above a glyph-less block header tags the block (graph frame
     title, tree header row), not its first arm; a document header comment
     that precedes no statement is listed as the document's note `¶`.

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

_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_DIR))

from sigil.core import parse  # noqa: E402
from sigil.present import app as view  # noqa: E402
from sigil.present import kit  # noqa: E402
from sigil.present.views import graph as vgraph  # noqa: E402
from sigil.present.views import tree as vtree  # noqa: E402
from sigil.publish import mermaid  # noqa: E402


COVERAGE = _DIR / "tests" / "fixtures" / "coverage.sigil"


def graph(text: str, **kw) -> str:
    rows, _w = vgraph.compose(parse.parse_document(text), kw.pop("depth", 1),
                            kw.pop("payloads", False), **kw)
    return "\n".join(kit.ansi(r, False) for r in rows)


def tree(text: str, **kw) -> str:
    rows, _w = vtree.compose_tree(parse.parse_document(text), kw.pop("depth", 1), **kw)
    return "\n".join(kit.ansi(r, False) for r in rows)


def line_with(out: str, needle: str) -> str:
    return next(ln for ln in out.splitlines() if needle in ln)


BLOCKS = """#!sketch
loop @while |Q|.nonempty {
  [Worker] -> |Obs|
}
parallel @all {
  [Api] -> [Inventory] : reserve => {Hold}
  [Api] -> [Fraud]
}
       !> [Inventory] : release({Hold})
checkout {
  [Cart] -> [Api]
}
[Handler] @owns |Conn| {
  [Handler] -> |Conn|
}
branch on {Request}.kind {
  read  => [Reader] -> |DB|
  write => [Writer] -> |DB|
  _     => <Rejected>
}
"""


class TestBlocks(unittest.TestCase):
    def test_graph_frames_carry_their_titles(self):
        out = graph(BLOCKS)
        for title in ("╭╌ loop @while |Q|.nonempty ╌", "╭╌ ∥ parallel @all ╌",
                      "╭╌ □ checkout ╌", "╭╌ □ [Handler] @owns |Conn| ╌",
                      "╭╌ ◇ branch on {Request}.kind ╌"):
            self.assertIn(title, out)
        self.assertEqual(out.count("╭╌"), 5)
        # a member sits inside its frame: the box row is between the frame's sides
        self.assertRegex(line_with(out, "│ [Worker] │"), r"╎\s+│ \[Worker\] │\s+╎")

    def test_block_flows_leave_the_main_layout(self):
        out = graph(BLOCKS)
        self.assertEqual(out.count("[Reader]"), 1)          # only in the branch frame
        self.assertEqual(out.count("[Obs]"), 0)
        self.assertEqual(out.count("|Obs|"), 1)

    def test_branch_decision_node_and_arm_chips(self):
        out = graph(BLOCKS)
        self.assertIn("│ ◇ {Request}.kind │", out)
        self.assertRegex(out, r"╱─+╲")                     # the decision node's top
        for arm in ("┆ read ┆", "┆ write ┆", "┆ _ ┆"):
            self.assertIn(arm, out)
        # the arms are choices: no `=>` chain from one arm into the next
        self.assertNotIn("━", line_with(out, "[Reader]"))

    def test_compensation_hangs_from_the_subject_inside_the_frame(self):
        out = graph(BLOCKS)
        self.assertEqual(out.count("[Inventory]"), 1)       # drawn once, in the frame
        # `!> [Inventory]` after `}`: its own stroke beside the `->`, headed ✖
        self.assertRegex(out, r"╎[^╎]*✖ ▼[^╎]*╎")

    def test_nested_blocks_nest(self):
        doc = "parallel @all {\n  [A] -> [C]\n  loop @times 2 {\n    [A] -> [B]\n  }\n}\n"
        out = graph(doc)
        self.assertRegex(line_with(out, "loop @times 2"), r"^╎ ╭╌ loop @times 2")
        t = tree(doc)
        self.assertIn("┌─── ∥ parallel @all", t)
        self.assertRegex(line_with(t, "loop @times 2"), r"^│ ├─ loop @times 2")
        self.assertRegex(line_with(t, "[B]"), r"^└─└─ \[B\]")

    def test_tree_brackets_headers_and_arm_labels(self):
        for out in (tree(BLOCKS), tree(BLOCKS, width=30, payloads=True)):
            for entry, arm in (("[Reader]", "‹read›"), ("[Writer]", "‹write›")):
                self.assertIn(f"{entry} {arm}", out)
        out = tree(BLOCKS)
        self.assertRegex(out, r"┌─+ loop @while \|Q\|\.nonempty")
        self.assertRegex(line_with(out, "|Obs|"), r"^[│ ]*└─+ \|Obs\|")
        self.assertIn("◇ branch on {Request}.kind", out)
        for entry, arm in (("[Reader]", "‹read›"), ("[Writer]", "‹write›"),
                           ("<Rejected>", "‹_›")):
            self.assertIn(f"{entry} {arm}", out)

    def test_no_blocks_no_gutter(self):
        out = tree("[A] -> [B]\n")
        self.assertTrue(out.startswith("[A]"))


class TestJoins(unittest.TestCase):
    DOC = ("[Api] -> [Stock] & [Tax]\n[Api] -> [PspA] &? [PspB]\n"
           "[Api] => {Resp} / {Err}\n[X] & [Y] -> [Z]\n")

    def test_graph_join_bars_and_labels(self):
        out = graph(self.DOC)
        self.assertRegex(out, r"━[┯┷┿━]+━ &(?!\?)")
        self.assertRegex(out, r"━[┯┷┿━]+━ &\?")
        self.assertRegex(out, r"━[┳┻╋━]+━ /")              # `=>` joins are heavy
        self.assertEqual(len(re.findall(r"━ &(?!\?)", out)), 2)   # the fork and the fan-in

    def test_tree_marks_joined_taps(self):
        out = tree(self.DOC)
        self.assertIn("[Stock] ◀&", out)
        self.assertIn("[Tax] ◀&─", out)
        self.assertIn("[PspA] ◀&?", out)
        self.assertIn("{Resp} ◀/", out)
        self.assertRegex(line_with(out, "[X]"), r"\[X\] ─&")

    def test_broadcast_target_list_is_not_a_join(self):
        doc = "<Go> *> [A] & [B]\n"
        self.assertNotIn(" &", graph(doc))
        self.assertNotIn("◀&", tree(doc))


class TestAccess(unittest.TestCase):
    DOC = ("[Boss]\n[Worker]\n[Helper]\n|Directives| @read(Worker) @write(Boss)\n"
           "|Results| @read(Boss) @write(Worker, Boss)\n[Helper] @borrow(read) |Results|\n")

    def test_off_by_default(self):
        self.assertNotIn("1w", graph(self.DOC))
        self.assertNotIn("1w", tree(self.DOC))

    def test_graph_heads_and_writer_badges(self):
        out = graph(self.DOC, access=True)
        self.assertIn("|Directives| 1w", out)
        self.assertIn("|Results| 2w", out)
        heads = "".join(re.findall(r"(?<=[┆ ])[rwbƀ](?= |$)", out, re.M))
        for letter in "rwƀ":                                 # ƀ: the @borrow(read)
            self.assertIn(letter, heads)
        self.assertIn("┆", out)                              # dotted access strokes

    def test_tree_access_lanes(self):
        out = tree(self.DOC, access=True)
        self.assertRegex(line_with(out, "[Boss]"), r"[┄─]w")
        self.assertRegex(line_with(out, "[Helper]"), r"┄ƀ")
        self.assertIn("|Results| 2w ◀", out)

    def test_key_and_flag(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "acc.sigil"
            p.write_text(self.DOC)
            st = view.ViewState(p, do_lint=False)
            st.reload(force=True)
            before = "\n".join(kit.ansi(r, False) for r in st._rows)
            self.assertTrue(st.key("a"))
            after = "\n".join(kit.ansi(r, False) for r in st._rows)
            self.assertNotIn("2w", before)
            self.assertIn("2w", after)
            keys = "".join(t for t, _ in view.keys_legend(st))
            self.assertIn("a access", keys)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                view.once(p, 1, False, False, access=True)
            self.assertIn("2w", buf.getvalue())


class TestArrowKinds(unittest.TestCase):
    def test_error_has_its_own_head(self):
        out = graph("[A] !> [B]\n")
        self.assertIn("✖", out)
        self.assertNotIn("▼", out)
        self.assertIn("▼", graph("[A] -> [B]\n"))

    def test_trigger_stroke_is_not_the_async_one(self):
        doc = "[Pay] ~> <Paid>\n<Paid> -> {Order}\nstate {Order} {\n  Open -<Paid>-> Done\n}\n"
        out = graph(doc)
        self.assertRegex(out, "[╏╍]")
        t = tree(doc)
        self.assertIn("›", line_with(t, "[Pay]"))        # the emitter's lane
        self.assertIn("{Order} <Paid> ◀", t)             # named where it lands
        self.assertRegex(t, "[╏╍]")
        legend = "".join(t for t, _ in vgraph.graph_legend())
        self.assertIn("╍╍▼ trigger", legend)
        self.assertIn("──✖ error", legend)

    def test_maybe_and_call_on_one_pair_stay_two_strokes(self):
        out = graph("[A] -> [B]\n[A] ?> [B]\n")
        self.assertIn("┆", out)                              # the dotted `?>`
        self.assertEqual(out.count("▼"), 2)                  # two heads into [B]
        self.assertEqual(graph("[A] -> [B]\n").count("▼"), 1)

    def test_bidirectional_lane_marker(self):
        out = tree("[A] <-> [B]\n")
        self.assertIn("▶", line_with(out, "[A]"))
        self.assertNotIn("●", out)
        self.assertIn("◀─▶ both ways", "".join(t for r in vtree.tree_legend() for t, _ in r))

    def test_conversion_both_ways_has_a_head_at_both_ends(self):
        # `<=>` (Edge.mutual on a `=>`): the heavy stroke of `=>`, the two heads of `<->`
        out = tree("{A} <=> {B}\n")
        self.assertEqual(line_with(out, "{A}").split("}")[1].strip(), "◀━▶")
        self.assertEqual(line_with(out, "{B}").split("}")[1].strip(), "◀━┛")
        self.assertNotIn("◆", out)
        one_way = tree("{A} => {B}\n")                       # a plain `=>` is unchanged
        self.assertEqual(line_with(one_way, "{A}").split("}")[1].strip(), "━━◆")
        self.assertNotIn("▶", one_way)

    def test_conversion_both_ways_is_not_bundled_with_one_way(self):
        # one trunk has one source mark: a `<=>` and a `=>` into one target stay two lanes
        out = tree("{A} <=> {C}\n{B} => {C}\n", wires="bundle")
        self.assertIn("▶", line_with(out, "{A}"))
        self.assertIn("◀", line_with(out, "{A}"))
        self.assertIn("◆", line_with(out, "{B}"))
        self.assertNotIn("◀", line_with(out, "{B}"))


class TestModifiers(unittest.TestCase):
    DOC = ("[Api] @sla(p99<200ms)\n(User) -> [Api] : {Cart} !\n"
           "[Api] -> [Scorer] : score({Cart}) @timeout(30s) ×3\n[Api] -> [Shard] ×4\n"
           "[Ingest] => *<Raw>^10k@drop\n")

    def test_off_by_default(self):
        for out in (graph(self.DOC, payloads=True), tree(self.DOC, payloads=True)):
            self.assertNotIn("@timeout", out)
            self.assertNotIn("@sla", out)
            self.assertNotIn("×4", out)

    def test_graph_chips_and_node_labels(self):
        out = graph(self.DOC, payloads=True, mods=True)
        self.assertIn("┆ score({Cart}) ┆ @timeout 30s ×3 ┆", out)
        self.assertIn("┆ {Cart} ┆ ! ┆", out)
        self.assertIn("┆ ×4 ┆", out)                         # a modifier-only chip
        self.assertIn("[Api] @sla p99<200ms", out)
        self.assertIn("*<Raw> ^10k drop", out)
        out = graph(self.DOC, mods=True)                     # without payloads
        self.assertIn("┆ @timeout 30s ×3 ┆", out)
        self.assertNotIn("score(", out)

    def test_tree_after_the_payload(self):
        out = tree(self.DOC, payloads=True, mods=True)
        self.assertIn("┆ score({Cart}) ┆ @timeout 30s ×3 ┆", line_with(out, "[Scorer]"))
        self.assertIn("[Api] @sla p99<200ms", out)
        out = tree(self.DOC, payloads=True, mods=True, width=40)    # margins relocated
        self.assertIn("[Api] @sla p99<200ms", out)
        self.assertIn("@timeout 30s ×3", out)

    def test_transition_mods_not_repeated_as_payload(self):
        doc = "state {Order} {\n  Open -<Paid>-> Settled @timeout(1d)\n}\n"
        out = graph(doc, depth=1, payloads=True, mods=True)
        self.assertEqual(out.count("@timeout"), 1)

    def test_relocated_with_payloads_when_fitting(self):
        rows, w = vgraph.compose(parse.parse_document(self.DOC), 1, True, mods=True, width=40)
        out = "\n".join(kit.ansi(r, False) for r in rows)
        self.assertIn("┆a┆", out)                            # the chip's letter in the panel
        self.assertIn("@timeout 30s ×3", out)                # and its modifiers beside it

    def test_key(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "m.sigil"
            p.write_text(self.DOC)
            st = view.ViewState(p, do_lint=False)
            st.reload(force=True)
            st.key("m")
            self.assertIn("@sla", "\n".join(kit.ansi(r, False) for r in st._rows))
            self.assertIn("m mods", "".join(t for t, _ in view.keys_legend(st)))


class TestSections(unittest.TestCase):
    DOC = ("#!craft\n# shop\n--- L1: Shop ---\n[A] -> [B]\n# kept for later\n[Lone]\n"
           "--- L2: Payments ---\n[Solo]\n[P] -> [Q]\n")

    def test_graph_dividers_group_the_flows(self):
        out = graph(self.DOC)
        lines = out.splitlines()
        shop = next(i for i, ln in enumerate(lines) if ln.startswith("── L1 · Shop ─"))
        pay = next(i for i, ln in enumerate(lines) if ln.startswith("── L2 · Payments ─"))
        between = "\n".join(lines[shop:pay])
        self.assertIn("[A]", between)
        self.assertIn("[Lone]", between)
        self.assertNotIn("[P]", between)
        self.assertIn("[P]", "\n".join(lines[pay:]))
        self.assertIn("[Solo]", "\n".join(lines[pay:]))     # declared as L2 opens

    def test_tree_divider_before_the_first_unit(self):
        lines = tree(self.DOC).splitlines()
        k = next(i for i, ln in enumerate(lines) if "── L2 · Payments ──" in ln)
        self.assertTrue(lines[k + 1].startswith("[Solo]"))
        self.assertTrue(lines[0].startswith("── L1 · Shop ──"))

    def test_no_sections_no_divider(self):
        self.assertFalse(any(ln.startswith("── ") for ln in graph("[A] -> [B]\n").splitlines()))
        self.assertFalse(any(ln.startswith("── ") for ln in tree("[A] -> [B]\n").splitlines()))

    def test_mode_in_status_bar_and_summary(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.sigil"
            p.write_text(self.DOC)
            st = view.ViewState(p, do_lint=False)
            st.reload(force=True)
            self.assertIn("#!craft", "".join(t for t, _ in st._bar(120)))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                view.once(p, 1, False, False)
            self.assertIn("· #!craft", buf.getvalue().splitlines()[-1])


class TestAlias(unittest.TestCase):
    DOC = "walk := [Node] -> walk(.children)\n"

    def test_alias_brackets_in_both_views(self):
        self.assertIn("│ [[walk]] ▾ │", graph(self.DOC))
        self.assertIn("[[walk]]", tree(self.DOC))

    def test_alias_colour_is_a_theme_role(self):
        n = parse.parse_document(self.DOC).nodes["walk_alias"]
        runs = kit.label_runs(n)
        self.assertEqual([t for t, _ in runs], ["[[", "walk", "]]"])
        self.assertEqual(runs[0][1][0].role, "kinds-alias")


class TestThemeRoles(unittest.TestCase):
    def test_new_roles_are_in_the_theme(self):
        text = (_DIR / "themes" / "sigil.yaml").read_text()
        for key in ("alias:", "arm:", "access:", "frame:", "section:", "mode:"):
            self.assertIn("  " + key, text)
        self.assertEqual(kit.FRAME_STYLE[0].role, "ui-frame")
        self.assertEqual(kit.SECTION_STYLE[0].role, "ui-section")
        self.assertEqual(kit.EDGE_COLOR["access"].role, "edges-access")
        self.assertEqual(kit.EDGE_COLOR["arm"].role, "edges-arm")


class TestMermaidIds(unittest.TestCase):
    def test_same_name_in_two_graphs_gets_two_ids(self):
        doc = ("[Handler] -> [X]\n[Core] := {\n  [Router] -> [Handler]\n}\n"
               "--- L3: [Handler] ---\n[Handler] := {\n  [In] -> [Out]\n}\n")
        out = mermaid.render(doc, depth=99)
        defined = re.findall(r"^\s*(?:subgraph )?([A-Za-z0-9_]+)[\[\(\{>]", out, re.M)
        self.assertEqual(len(defined), len(set(defined)), defined)
        self.assertIn("Core_service__Handler_service", out)
        self.assertIn("Router_service --> Core_service__Handler_service", out)

    def test_coverage_fixture_ids_unique(self):
        out = mermaid.render(COVERAGE.read_text(), depth=99)
        defined = re.findall(r"^\s*(?:subgraph )?([A-Za-z0-9_]+)[\[\(\{>]", out, re.M)
        self.assertEqual(len(defined), len(set(defined)))

    def test_triggers_follow_renamed_states(self):
        doc = ("[Shop] := {\n  [Pay] ~> <Paid>\n  {Order}\n}\n<Paid> -> {Order}\n"
               "state {Order} {\n  Open -<Paid>-> Done\n}\n")
        out = mermaid.render(doc, depth=99)
        for m in re.finditer(r"(\w+) -\. \"triggers\" \.-> (\w+)", out):
            for nid in m.groups():
                self.assertRegex(out, r"(?m)^\s*(?:subgraph )?" + nid + r"[\[\(\{>]")


class TestStreamsAndRoles(unittest.TestCase):
    DOC = ("[Ingest] => *<Raw>\n*<Raw> -> [Parse]\n~{Session}\n[Worker<N>] -> [Api]\n"
           "[Cache<K,V>]\n|Tasks| @read(Worker)\n")

    @staticmethod
    def box(out: str, label: str) -> list:
        """The three rows of the box drawn around `label`."""
        lines = out.splitlines()
        y = next(i for i, ln in enumerate(lines) if f" {label} " in ln)
        x = lines[y].index(f" {label} ") - 1
        return [ln[x:x + len(label) + 4] for ln in lines[y - 1:y + 2]]

    def test_graph_shadows_a_stream_box(self):
        out = graph(self.DOC)
        self.assertEqual(self.box(out, "*<Raw>"), ["┌────────┒", "│ *<Raw> ┃", "┕━━━━━━━━┛"])
        self.assertEqual(self.box(out, "~{Session}")[1], "┃ ~{Session} ┃")   # `~` stays heavy

    def test_graph_marks_a_mutable_stream_in_its_heavy_box(self):
        out = graph("[Src] -> ~*<Raw>\n~*<Raw> -> [Sink]\n[Src] -> *<Plain>\n")
        self.assertEqual(self.box(out, "~*<Raw> ≋"),
                         ["┏━━━━━━━━━━━┓", "┃ ~*<Raw> ≋ ┃", "┗━━━━━━━━━━━┛"])
        self.assertIn("│ *<Plain> ┃", out)              # a plain stream: shadowed, no mark
        self.assertNotIn("<Plain> ≋", out)

    def test_mutable_stream_mark_comes_before_its_tags(self):
        out = graph("[Src] -> ~*<Raw>\n# fed\n~*<Raw>\n", notes="markers")
        self.assertIn("┃ ~*<Raw> ≋ #1 ┃", out)

    def test_graph_stacks_a_role_box(self):
        out = graph(self.DOC)
        self.assertEqual(self.box(out, "[Worker‹N›]"),
                         ["┌─────────────╖", "│ [Worker‹N›] ║", "└─────────────╜"])
        self.assertEqual(self.box(out, "[Cache<K,V>]")[1], "│ [Cache<K,V>] │")   # a type

    def test_self_call_stub_leaves_a_role_box(self):
        out = graph("[Worker<N>] -> run()\n[Worker<N>] -> stop()\n|Q| @write(Worker)\n",
                    payloads=True)
        self.assertIn("╢", out)
        self.assertIn("╟─● ┆ ↺ run() ┆", out)       # the double side runs on into its stubs
        self.assertIn("╙─● ┆ ↺ stop() ┆", out)
        col = line_with(out, "╢").index("╢")
        self.assertEqual(line_with(out, "╙─●").index("╙"), col)

    def test_tree_marks_streams_and_roles(self):
        out = tree(self.DOC)
        self.assertIn("[Parse] *<Raw> ≋", out)       # an event landed on its target row
        self.assertIn("[Worker‹N›]", out)
        out = tree(self.DOC, events="nodes")
        self.assertIn("*<Raw> ≋", out)

    def test_tree_legend_lists_the_marks_drawn(self):
        marks = view.drawn_call_marks(parse.parse_document(self.DOC), 1, False)
        text = "".join(t for r in vtree.tree_legend(calls=marks) for t, _ in r)
        self.assertIn("≋ stream", text)
        self.assertIn("[R‹N›] role: N members", text)
        plain = view.drawn_call_marks(parse.parse_document("[A] -> [B]\n"), 1, False)
        text = "".join(t for r in vtree.tree_legend(calls=plain) for t, _ in r)
        self.assertNotIn("stream", text)


class TestBlockStringsBorrowsErrorChips(unittest.TestCase):
    BLOCK = '[Grader] -> ~|Sys| : """\n  You are a strict rubric grader.\n  Be terse.\n"""\n'

    def test_chip_shows_the_first_line(self):
        for out in (graph(self.BLOCK, payloads=True), tree(self.BLOCK, payloads=True)):
            self.assertIn('"""You are a strict rubric…"""', out)
            self.assertNotIn("block-string", out)

    def test_preview_cuts_at_a_word(self):
        self.assertEqual(kit.block_preview("one"), '"""one"""')
        self.assertEqual(kit.block_preview("\n a\n b\n"), '"""a…"""')
        self.assertEqual(kit.block_preview("Rate the draft 1-10 on ${state.rubric}."),
                         '"""Rate the draft 1-10 on…"""')
        self.assertEqual(kit.block_preview("x" * 30), '"""' + "x" * 24 + '…"""')

    def test_full_text_is_listed_with_the_notes(self):
        out = graph(self.BLOCK, notes="markers")
        self.assertIn('#1 """You are a strict rubric grader.', out)
        self.assertIn('   Be terse."""', out)                 # one row per text line
        self.assertRegex(line_with(tree(self.BLOCK, notes="markers"), "~|Sys|"), r"#1")

    def test_block_note_numbers_in_document_order(self):
        doc = "[A] -> [B]  # first\n" + self.BLOCK + "[C] -> [D]  # last\n"
        idx = kit.note_index(parse.parse_document(doc))
        texts = [t for _n, t, _k, _e in sorted(e for es in idx.values() for e in es)]
        self.assertEqual(texts[0], "first")
        self.assertTrue(texts[1].startswith('"""You are'))
        self.assertEqual(texts[2], "last")

    BORROW = "[Helper]\n|Directives|\n|Results|\n[Helper] @borrow |Directives|\n" \
             "[Helper] @borrow(read) |Results|\n"

    def test_borrow_read_has_its_own_head(self):
        out = graph(self.BORROW, access=True)
        heads = "".join(re.findall(r"(?<=[┆ ])[rwbƀ](?= |$)", out, re.M))
        self.assertEqual(sorted(heads), ["b", "ƀ"])
        self.assertRegex(line_with(tree(self.BORROW, access=True), "[Helper]"), r"┄ƀ┄b|┄b┄ƀ")

    def test_borrow_read_is_in_the_legends_when_drawn(self):
        self.assertIn("ƀ borrow(read)", "".join(t for t, _ in vgraph.graph_legend(access=True)))
        marks = view.drawn_call_marks(parse.parse_document(self.BORROW), 1, False)
        text = "".join(t for r in vtree.tree_legend(access=True, calls=marks) for t, _ in r)
        self.assertIn("ƀ┄ borrows read", text)
        text = "".join(t for r in vtree.tree_legend(access=True) for t, _ in r)
        self.assertNotIn("ƀ", text)

    def test_tree_error_chip_leads_with_a_cross(self):
        doc = "[Api] -> [Inventory] : reserve => {Hold}\n       !> [Inventory] : release({Hold})\n"
        row = line_with(tree(doc, payloads=True), "[Inventory]")
        self.assertIn("┆ reserve => {Hold} ┆", row)
        self.assertIn("┆ ✖ release({Hold}) ┆", row)
        self.assertNotIn("✖ release", graph(doc, payloads=True))   # the graph edge has its ✖ head


class TestInternalsAndOneOf(unittest.TestCase):
    DOC = ("[Core]\n    \\-> [Hull]\n[Core] := {\n  [Router] -> [Handler]\n"
           "  loop @while |Q|.nonempty {\n    [Handler] -> |Q|\n  }\n}\n")
    ONE_OF = ("[Pay]\n    \\-_ [A]\n        \\-& {X}\n    \\-_ [B]\n    \\-_ [Cee]\n"
              "    \\-> [D]\n    \\-_ [E]\n[A] -> [B]\n")

    def test_members_hang_off_dotted_rails(self):
        out = tree(self.DOC)
        self.assertRegex(out, r"(?m)^\S* *├┄┄ \[Router\]")
        self.assertRegex(out, r"[├└]── \[Hull\]")          # contains stays solid
        self.assertIn("┆   loop", out)                    # the rail runs on dotted
        self.assertNotRegex(out, r"[├└]── \[Router\]")

    def test_nested_members_keep_dotted_rails(self):
        out = tree("[A] := {\n  [B] -> [C]\n  [B] := {\n    [D] -> [E]\n  }\n}\n", depth=9)
        self.assertIn("├┄┄ [B]", out)
        self.assertIn("┆  ├┄┄ [D]", out)

    def test_state_members_keep_their_mark(self):
        out = tree("state {Order} {\n  Open -<Paid>-> Settled\n}\n")
        self.assertIn("├─· Open", out)

    def test_brace_joins_a_run_of_one_of_siblings(self):
        lines = tree(self.ONE_OF).splitlines()
        col = lines[1].index("⎫")
        self.assertTrue(lines[1].startswith("├─_ [A]"))
        self.assertEqual([ln[col] for ln in lines[1:5]], ["⎫", "⎪", "⎪", "⎭"])
        self.assertNotIn("⎫", line_with("\n".join(lines), "[E]"))  # a lone `_`: no brace
        self.assertNotIn("⎫", tree("[P]\n    \\-_ [Q]\n"))
        self.assertIn("⎫ ──●", lines[1])                    # lanes start after the brace

    def test_legend_lists_internals_and_brace_when_drawn(self):
        def legend(text, depth=1):
            marks = view.drawn_call_marks(parse.parse_document(text), depth, False)
            return "".join(t for r in vtree.tree_legend(calls=marks) for t, _ in r)
        self.assertIn("┄ := internals", legend(self.DOC))
        self.assertNotIn("internals", legend(self.DOC, depth=0))
        self.assertIn("_⎫ one of", legend(self.ONE_OF))
        plain = legend("[A] -> [B]\n")
        self.assertNotIn("internals", plain)
        self.assertIn("_ one of", plain)


class TestQualifiedPaths(unittest.TestCase):
    DOC = ("[Ship]\n    \\-*-> [Bullet]\n        \\-& {Transform}\n"
           "[Physics] -> {Transform}\n[Homing] -> [Bullet]/{Transform}\n")

    def test_path_prefix_sits_beside_the_head(self):
        out = graph(self.DOC)
        self.assertRegex(out, r"▼ \[Bullet\]/")
        self.assertEqual(out.count("[Bullet]/"), 1)         # Physics' edge: no chip

    def test_deeper_paths_and_unknown_names(self):
        out = graph("[Ship]\n    \\-*-> [Bullet]\n[A] -> [Ship]/[Bullet]/{Transform}\n")
        self.assertIn("▼ [Ship]/[Bullet]/", out)
        self.assertIn("▼ Ship/", graph("[A] -> [Ship]/{T}\n"))   # no [Ship] node: bare

    def test_legend_lists_the_path_mark(self):
        legend = "".join(t for t, _ in vgraph.graph_legend())
        self.assertIn("[A]/ in path", legend)
        self.assertIn("│ from [A]/ out of path", legend)

    SHIP = "[Ship]\n    \\-*-> [Bullet]\n        \\-& {Transform}\n"

    def test_source_path_sits_beside_the_tail(self):
        out = graph(self.SHIP + "[Homing] -> [Bullet]/{Transform}\n"
                    "[Bullet]/{Transform} -> [Render]\n")
        lines = out.splitlines()
        at = next(i for i, ln in enumerate(lines) if "from [Bullet]/" in ln)
        self.assertRegex(lines[at], r"│ from \[Bullet\]/")   # on the stroke, not a head
        self.assertIn("{Transform}", lines[at - 2])            # just under the source box
        self.assertIn("▼ [Bullet]/", out)                     # the head side's, unchanged

    def test_shared_trunk_moves_it_beside_the_head(self):
        out = graph(self.SHIP + "{Transform} -> [Audit]\n[Bullet]/{Transform} -> [Render]\n")
        self.assertRegex(out, r"▼ from \[Bullet\]/")
        self.assertNotRegex(out, r"│ from")                   # not on the shared trunk
        self.assertEqual(out.count("from [Bullet]/"), 1)       # Audit's edge: none

    def test_back_edge_tail_and_head(self):
        out = graph(self.SHIP + "{Transform} -> [Audit]\n[Bullet]/{Transform} -> [Render]\n"
                    "[Render] -> [Ship]/[Bullet]/{Transform}\n")
        self.assertIn("▲ [Ship]/[Bullet]/", out)
        self.assertIn("from [Bullet]/", out)

    def test_graph_legend_lists_the_stream_and_role_boxes(self):
        legend = "".join(t for t, _ in vgraph.graph_legend())
        self.assertIn("┒┃┛ ≋ stream", legend)
        self.assertIn("╖║╜ role", legend)


class TestCoverageFixture(unittest.TestCase):
    def test_every_toggle_draws_the_fixture(self):
        g = parse.parse_document(COVERAGE.read_text())
        for kw in ({}, {"access": True, "mods": True}, {"width": 80, "mods": True}):
            rows, w = vgraph.compose(g, 99, True, "markers", True, **kw)
            self.assertTrue(rows)
            rows, w = vtree.compose_tree(g, 99, notes="callouts", payloads=True, **kw)
            self.assertTrue(rows)
            if "width" in kw:
                self.assertLessEqual(w, max(kw["width"], w))


class TestBlockAndDocumentNotes(unittest.TestCase):
    DOC = ("#!sketch\n# Router: the document header\n\n# route by kind\n"
           "branch on {Req}.kind {\n  read  => [Reader] -> |DB|\n  write => [Writer] -> |DB|\n}\n"
           "# entry\n[Api] -> [Reader]\n")

    def test_note_index_keys(self):
        idx = kit.note_index(parse.parse_document(self.DOC))
        b = parse.parse_document(self.DOC).blocks[0]
        self.assertEqual(idx[kit.DOC_NOTE], [(0, "Router: the document header", "block", ())])
        self.assertEqual(idx[kit.block_note_key(b)], [(1, "route by kind", "block", ())])
        self.assertEqual(idx["Api_service"][0][:2], (2, "entry"))   # numbering skips ¶
        self.assertNotIn("Reader_service", idx)

    def test_graph_tags_the_frame_title(self):
        out = graph(self.DOC, notes="markers")
        self.assertIn("╭╌ ◇ branch on {Req}.kind #1 ╌", out)
        self.assertIn("│ [Reader] │", out)                  # the arm's glyph is untagged
        self.assertIn("│ [Api] #2 │", out)
        self.assertIn("¶ Router: the document header", out)
        self.assertIn("#1 route by kind", out)
        self.assertNotIn("#0", out)

    def test_graph_callouts_panel_lists_the_document_note(self):
        out = graph(self.DOC, notes="callouts", width=40)
        self.assertIn("¶", out)
        self.assertIn("#1", out)

    def test_tree_tags_the_block_header_row(self):
        out = tree(self.DOC, notes="markers")
        self.assertIn("◇ branch on {Req}.kind #1", out)
        self.assertNotIn("[Reader] #", out)
        self.assertIn("¶ Router: the document header", out)

    def test_tree_callouts_point_at_the_header_and_list_the_document(self):
        out = tree(self.DOC, notes="callouts")
        self.assertIn("#> ┌─ ◇ branch on {Req}.kind", line_with(out, "route by kind"))
        self.assertIn("¶ Router: the document header", out)

    def test_a_header_comment_on_a_loop_frame(self):
        doc = "[A] -> [B]\nloop @times 3 {   # bounded\n  [A] -> [C]\n}\n"
        self.assertIn("loop @times 3 #1", graph(doc, notes="markers"))
        # An inline comment trails its line: the header row's right margin.
        self.assertRegex(line_with(tree(doc, notes="markers"), "loop @"), r"loop @times 3 ┄.*#1$")
        self.assertIn("# bounded", line_with(tree(doc, notes="callouts"), "loop @"))

    def test_no_notes_mode_tags_nothing(self):
        self.assertNotIn("#1", graph(self.DOC))
        self.assertNotIn("¶", tree(self.DOC))


if __name__ == "__main__":
    unittest.main()


class TestArrowheadColour(unittest.TestCase):
    def test_target_head_takes_the_nearest_incoming_lane_colour(self):
        # [App] receives a call from (Rider) and a !> failure path: its ◀ must be
        # the colour of the lane whose stroke runs into it, not the last drawn.
        doc = "(Rider) -> [App]\n[Pay] !> [App]\n[X] -> [Pay]\n"
        rows, _ = vtree.compose_tree(parse.parse_document(doc), 1)
        for row in rows:
            if not "".join(t for t, _ in row).startswith("[App]"):
                continue
            cells = [(ch, st) for t, st in row for ch in t]
            x = next(i for i, (ch, _st) in enumerate(cells) if ch == "◀")
            run = next(st for ch, st in cells[x + 1:] if ch in "─━╌┄═")
            self.assertEqual(cells[x][1][0], run[0])
            return
        self.fail("no [App] row")
