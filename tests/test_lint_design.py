"""The agent-usability lint and model rules (design/campaign-agent-usability.md):

  - E1  a data shape's body is a shape whatever the whitespace (`{a, b: {X}}`
        and `{ a, b: {X}, c: {Y} }`), and its field lines are no flows;
  - D3  SGL196 prose-heavy (info, every mode): the comment share, a long
        comment run, a section that draws no node;
  - E3  SGL197 prose-definition (warn): `[X] := plain words`;
  - E4  SGL198 error-route-dead-end (info; warn in #!spec);
  - D4  SGL199 see-link (warn, a file beside the document) and the export's
        "See" section;
  - D8  SGL097 limit-default (info);
  - D7  SGL098 shared-contract (`lint --deep`, a `# shared: OTHER` marker);
  - E10 an acknowledgement is never a note;
  - D5/D9 slices carry their line range and prose share, and a section whose
        one unit is nested is that unit.

Run:  python3 -m unittest discover tests
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sigil.analyse import lint  # noqa: E402
from sigil.core.comments import see_link  # noqa: E402
from sigil.core.parse import parse_document  # noqa: E402
from sigil.model import slice as sl  # noqa: E402

SIGIL = ROOT / "bin" / "sigil"


def found(text: str, rule: str, **kw) -> list:
    """[(severity, line)] of one rule's diagnostics."""
    return [(d.severity, d.line) for d in lint.lint(text, **kw).diagnostics if d.rule == rule]


def rules(text: str, **kw) -> set:
    return {d.rule for d in lint.lint(text, **kw).diagnostics}


class SpacedShapes(unittest.TestCase):
    """E1: the spaced and unspaced shape bodies read alike."""

    def test_two_glyph_fields_on_one_line_lint_clean(self):
        for body in ("{ a, b: {X}, c: {Y} }", "{a, b: {X}, c: {Y}}",
                     "{a, b: {X}, c: {Y}} @inv unique(a)"):
            with self.subTest(body=body):
                text = f"#!spec 0.8\n{{X}} := {{ a }}\n{{Y}} := {{ a }}\n{{S}} := {body}\n" \
                       "[A] -> [B] : f({S})\n"
                self.assertEqual(lint.lint(text).diagnostics, [])

    def test_the_unspaced_body_is_a_shape(self):
        for body in ("{a, b: {X}}", "{ a, b: {X} }"):
            with self.subTest(body=body):
                g = parse_document(f"#!spec 0.8\n{{S}} := {body}\n[A] -> [B] : f({{S}})\n")
                self.assertEqual([f.name for f in g.shapes["S_data"]], ["a", "b"])
                # SGL194 now knows its fields
                self.assertEqual(found(f"#!spec 0.8\n{{S}} := {body}\n[A] -> [B] : f({{S}}.zz)\n",
                                       "SGL194"), [("warn", 3)])


class ProseHeavy(unittest.TestCase):
    """D3: SGL196."""

    def test_comment_share_over_a_third_is_one_document_finding(self):
        text = "#!spec 0.8\n# one\n# two\n[A] -> [B]\n"
        self.assertEqual(found(text, "SGL196"), [("info", 1)])
        self.assertEqual(found("#!spec 0.8\n# one\n[A] -> [B]\n[B] -> [C]\n", "SGL196"), [])

    def test_a_run_over_twelve_lines_is_a_finding_at_its_first_line(self):
        code = "".join(f"[A{i}] -> [B{i}]\n" for i in range(40))
        run = lambda n: "".join(f"# line {i}\n" for i in range(n))
        self.assertEqual(found(f"#!spec 0.8\n{code}{run(13)}{code}", "SGL196"), [("info", 42)])
        self.assertEqual(found(f"#!spec 0.8\n{code}{run(12)}{code}", "SGL196"), [])
        # a blank line ends a run
        self.assertEqual(found(f"#!spec 0.8\n{code}{run(7)}\n{run(7)}{code}", "SGL196"), [])

    def test_a_section_that_draws_nothing(self):
        code = "".join(f"[A{i}] -> [B{i}]\n" for i in range(10))
        text = f"#!sketch\n--- Parts ---\n{code}--- Notes ---\n# only words\n"
        self.assertEqual(found(text, "SGL196"), [("info", 13)])

    def test_info_in_every_mode_and_acks_links_are_no_prose(self):
        for mode in ("#!spec", "#!sketch", "#!craft"):
            self.assertEqual(found(f"{mode}\n# a\n# b\n[A] -> [B]\n", "SGL196"), [("info", 1)])
        text = ("#!spec 0.8\n# accepts: large-unit — fine\n# see: x.md\n# shared: o.sigil\n"
                "[A] -> [B]\n")
        self.assertEqual(found(text, "SGL196"), [])
        self.assertEqual(parse_document(text).prose, ())


class ProseDefinition(unittest.TestCase):
    """E3: SGL197."""

    def test_plain_words_on_the_right_hand_side(self):
        text = "#!sketch\n[Baseline] := WK-00 reproduce the baseline\n[A] -> [B]\n"
        self.assertEqual(found(text, "SGL197"), [("warn", 2)])

    def test_modifiers_glyphs_and_one_word_stay_clean(self):
        text = ("#!spec 0.8\nretry := @after(1s)\n[Cache] := {Summary} store\nalias := other\n"
                "[A] -> [Cache] : get() ×3 retry\n")
        self.assertEqual(found(text, "SGL197"), [])

    def test_store_and_event_heads_and_an_aside_are_prose_too(self):
        text = ("#!spec 0.8\n[A] -> |PROV| : put({X})\n"
                "|PROV| := immutable time-indexed JSON-LD store\n"
                "<Ev> := some words here\n"
                "[MCP.r] := read-path semantic interface (hydration)\n")
        self.assertEqual(found(text, "SGL197"), [("warn", 3), ("warn", 4), ("warn", 5)])

    def test_a_call_or_one_word_with_an_aside_stays_clean(self):
        text = "#!spec 0.8\n[X] := foo (bar)\n[Z] := run() now\n[A] -> [X]\n"
        self.assertEqual(found(text, "SGL197"), [])


class DeadEndRoutes(unittest.TestCase):
    """E4: SGL198."""

    TEXT = ("[A] -> [B] : go() !> [Rejected]\n[B] -> [C] !> [Rejected]\n"
            "[B] -> [D] !> [Retry]\n[Retry] -> [B]\n[B] -> [E] !> <Failed>\n"
            "[B] -> [F] !> [Unit]\n[Unit] := {\n  [X] -> [Y]\n}\n")

    def test_one_finding_per_target_warn_in_spec(self):
        self.assertEqual(found("#!spec 0.8\n" + self.TEXT, "SGL198"), [("warn", 2)])
        self.assertEqual(found("#!craft\n" + self.TEXT, "SGL198"), [("info", 2)])
        self.assertEqual(found("#!sketch\n" + self.TEXT, "SGL198"), [("info", 2)])

    def test_a_composition_subtree_or_a_machine_is_no_dead_end(self):
        bare = "#!spec 0.8\n[A] -> [B] !> [Handler]\n[Handler]\n"
        self.assertEqual(found(bare, "SGL198"), [("warn", 2)])
        self.assertEqual(found(bare + "  \\-> [Part]\n", "SGL198"), [])
        self.assertEqual(found("#!spec 0.8\n[A] -> [B] !> [M]\nstate [M] {\n"
                               "  Idle -<Go>-> Busy\n}\n", "SGL198"), [])

    def test_an_implied_edge_is_no_flow_out(self):
        # `=> <Done>` makes [H] emit <Done>: implied, so [H] still drops the error
        text = "#!spec 0.8\n[A] -> [B] !> [H]\n[A] -> [H] : f() => <Done>\n"
        self.assertTrue(any(e.src == "H_service" and e.implied
                            for e in parse_document(text).edges))
        self.assertEqual(found(text, "SGL198"), [("warn", 2)])


    def test_a_route_that_calls_the_component_is_a_compensation(self):
        text = ("#!spec 0.8\n[A] -> [Inventory] : hold({Order}) => {Hold}\n"
                "[A] -> [Pay] : charge({Order})\n  !> [Inventory] : release({Hold})\n")
        self.assertEqual(found(text, "SGL198"), [])

    def test_the_fix_offers_an_outcome_event_or_the_call(self):
        res = lint.lint("#!spec 0.8\n[A] -> [B] !> [Rejected]\n")
        msg = next(d.message for d in res.diagnostics if d.rule == "SGL198")
        self.assertIn("`!> <Rejected>` if [Rejected] is one", msg)
        self.assertIn("`!> [Rejected] : op(…)`", msg)


class SeeLinks(unittest.TestCase):
    """D4: SGL199, and `# see:` in the export."""

    def test_parse(self):
        self.assertEqual(see_link("see: docs/x.md#limits"), ("docs/x.md", "limits"))
        self.assertEqual(see_link("see: a.md."), ("a.md", ""))
        self.assertIsNone(see_link("we see: nothing"))

    def test_a_note_keeps_the_links_of_its_comment_lines(self):
        g = parse_document("#!spec 0.8\n# The API.\n# see: a.md#b\n# Callers see: nothing much.\n"
                           "[Api] -> [Db]  # see: c.md, then\n")
        self.assertEqual([n.links for n in g.notes], [("a.md#b",), ("c.md",)])

    def test_prose_that_says_see_is_no_link_in_the_export(self):
        # one reader: lint never checks `nothing`, so the export lists no link
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / "a.sigil"
            spec.write_text("#!spec 0.8\n# Callers see: nothing much here.\n[C] -> [D]\n")
            self.assertEqual(found(spec.read_text(), "SGL199", base=Path(tmp)), [])
            out = Path(tmp) / "out"
            p = subprocess.run([sys.executable, str(SIGIL), "export", str(spec), "--out",
                                str(out)], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertNotIn("## See", (out / "a" / "c.md").read_text())

    def test_a_missing_path_warns_only_with_a_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "docs").mkdir()
            (base / "docs" / "x.md").write_text("# x\n")
            text = ("#!spec 0.8\n# see: docs/x.md#a\n[A] -> [B]\n# see: missing.md\n[B] -> [C]\n"
                    "# see: https://example.com/x\n[C] -> [D]\n")
            self.assertEqual(found(text, "SGL199", base=base), [("warn", 4)])
            self.assertEqual(found(text, "SGL199"), [])

    def test_the_cli_reads_beside_the_file_and_the_export_lists_see(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "limits.md").write_text("# limits\n")
            spec = base / "a.sigil"
            spec.write_text("#!spec 0.8\n# The API.\n# see: limits.md#rate\n"
                            "[Api] -> [Db] : get() => {Row}\n# see: gone.md\n[Db] -> [Log]\n")
            p = subprocess.run([sys.executable, str(SIGIL), "lint", str(spec)],
                               capture_output=True, text=True)
            self.assertIn("warn:5:SGL199", p.stdout)
            self.assertNotIn(":3:SGL199", p.stdout)
            out = base / "out"
            p = subprocess.run([sys.executable, str(SIGIL), "export", str(spec), "--out",
                                str(out)], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            md = (out / "a" / "api.md").read_text()
            self.assertIn("## See\n\n- limits.md#rate\n", md)

    def test_the_view_lints_beside_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / "a.sigil"
            spec.write_text("#!spec 0.8\n# see: gone.md\n[A] -> [B]\n")
            p = subprocess.run([sys.executable, str(SIGIL), "view", str(spec), "--once",
                                "--tree"], capture_output=True, text=True)
            self.assertIn("SGL199", p.stdout)
            self.assertNotIn("lint: OK", p.stdout)


class LimitDefault(unittest.TestCase):
    """D8: SGL097."""

    def test_a_limit_at_its_default(self):
        self.assertEqual(found("#!spec 0.8\n#% job iterations=2\n[A] -> [B]\n", "SGL097"),
                         [("info", 2)])
        self.assertEqual(found("#!spec 0.8\n#% job iterations=3 frames=2000\n[A] -> [B]\n",
                               "SGL097"), [])


class SharedContract(unittest.TestCase):
    """D7: SGL098, `lint --deep` only."""

    A = ("#!spec 0.8\n[A] -> |Config| : read() => {Settings}\n[A] ~> <Saved>\n\n"
         "--- Contract ---\n# shared: b.sigil\n~|Config|   @read(A)\n"
         "{Settings} := { max, budget?, spec: {Spec} }\n{Spec} := { name }\n<Saved>\n")

    def run_on(self, a: str, b: str, deep: bool = True) -> list:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "b.sigil").write_text(b)
            return [(d.line, d.message) for d in lint.lint(a, base=base, deep=deep).diagnostics
                    if d.rule == "SGL098"]

    def test_identical_copies_are_clean(self):
        b = self.A.replace("# shared: b.sigil", "# shared: a.sigil").replace("@read", "@write")
        self.assertEqual(self.run_on(self.A, b), [])

    def test_drift_and_missing_names_warn(self):
        b = (self.A.replace("{ max, budget?, spec: {Spec} }", "{ max, budget, spec: {Spec} }")
             .replace("~|Config|   @read", "|Config|   @read").replace("<Saved>\n", ""))
        got = self.run_on(self.A, b)
        self.assertEqual([line for line, _m in got], [7, 8, 10])
        self.assertIn("{Settings} has drifted", got[1][1])
        self.assertIn("<Saved> is marked shared", got[2][1])
        self.assertEqual(self.run_on(self.A, b, deep=False), [])

    def test_an_unreadable_other_warns_on_the_marker(self):
        got = self.run_on(self.A.replace("b.sigil", "nope.sigil"), self.A)
        self.assertEqual([line for line, _m in got], [6])


class AcknowledgementsAreNoNotes(unittest.TestCase):
    """E10."""

    def test_header_and_trailing_acks_make_no_note(self):
        g = parse_document("#!spec 0.8\n# The system.\n\n# accepts: large-unit — fine\n\n"
                           "# about A\n# accepts: unit-cycle — ok\n[A] -> [B]   # accepts: x — y\n")
        self.assertEqual([(n.node, n.text) for n in g.notes],
                         [(None, "The system."), ("A_service", "about A")])


class Slices(unittest.TestCase):
    """D5, D9."""

    TEXT = ("#!spec 0.8\n--- L1: Top ---\n# words\n[Core] := {\n  [Api] -> [Db]\n"
            "  [Disp] -> [Q]\n}\n--- L2: Disp ---\n# the dispatcher\n[Disp] := {\n"
            "  [H] -> [R]\n  [R] -> [S]\n}\n")

    def test_line_range_and_prose(self):
        cands = {c.name: c for c in sl.candidates(parse_document(self.TEXT))}
        top, unit = cands["L1: Top"], cands["[Core]"]
        self.assertEqual((top.line, top.end, top.comments), (2, 7, 1))
        self.assertEqual((unit.line, unit.end, unit.comments), (4, 7, 0))
        self.assertEqual((cands["L2: Disp"].line, cands["L2: Disp"].end), (8, 13))

    def test_a_section_aliases_its_nested_unit_and_focus_draws_it(self):
        # [Api] is written in [Core] and defined at the top: its unit is Core's
        g = parse_document("#!spec 0.8\n--- L2: Core ---\n[Core] := {\n  [Api] -> [Db]\n"
                           "  [X] -> [Y]\n}\n--- L3: Api ---\n# words\n[Api] := {\n"
                           "  [H] -> [Q]\n  [Q] -> [R]\n}\n")
        sec = next(c for c in sl.candidates(g) if c.name == "L3: Api")
        self.assertEqual(sec.aliases, ("[Api]",))
        self.assertGreaterEqual(sec.size, 4)          # the unit's nodes count
        s = sl.resolve(g, "L3")
        self.assertEqual((s.root, s.name), (("Core_service",), "L3: Api"))
        self.assertIn("H_service", sl.sliced(g, s).expansions["Api_service"].nodes)

    def test_a_node_written_at_two_levels_counts_once(self):
        g = parse_document("--- One ---\n[A] -> [U]\n[U] := { [A] -> [X]  [X] -> [Y] }\n")
        sec = next(c for c in sl.candidates(g) if c.kind == "section")
        self.assertEqual(sec.size, 4)                 # A, U, X, Y

    def test_slices_json_and_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / "d.sigil"
            spec.write_text(self.TEXT)
            p = subprocess.run([sys.executable, str(SIGIL), "view", str(spec), "--slices",
                                "--json"], capture_output=True, text=True)
            rows = json.loads(p.stdout)
            self.assertEqual({(r["name"], r["line"], r["end"], r["comments"]) for r in rows
                              if r["kind"] == "section"},
                             {("L1: Top", 2, 7, 1), ("L2: Disp", 8, 13, 1)})
            p = subprocess.run([sys.executable, str(SIGIL), "view", str(spec), "--slices"],
                               capture_output=True, text=True)
            self.assertRegex(p.stdout, r"section  L1: Top\s+:2-7\s+\d+ nodes\s+17% prose")


if __name__ == "__main__":
    unittest.main()
