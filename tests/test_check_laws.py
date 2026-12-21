"""Laws and conversions (RFC 0004): the recognised invariants `pure`, `derived`,
`commutative`, `convergent`, `unique`, `monotonic`, `lossless` and `drops` (what
each satisfies in the flow and state rules, and what contradicts it), SGC307
inv-key-unknown, the conversions between shapes (`=>` and `<=>` between data,
SGC181 conversion-loss-unstated), a shape's closed cases and sums (SGC182
branch-not-exhaustive), and `parallel @gather`.

Run:  python3 -m unittest discover tests
"""
from __future__ import annotations

import sys
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sigil.analyse import check as ck  # noqa: E402
from sigil.analyse.lint import lint  # noqa: E402
from sigil.core.parse import parse_document  # noqa: E402
from sigil.model import scene, sim  # noqa: E402


def doc(text: str) -> str:
    return textwrap.dedent(text).lstrip("\n")


def found(text: str, mode: str = "spec") -> list:
    """(rule name, line) of every finding that counts, in order."""
    rep = ck.check(doc(text), mode=mode)
    return [(f.rule.name, f.line) for f in rep.findings
            if f.severity is not None and not f.hidden and f.ack is None
            and f.folded_into is None]


def names(text: str, mode: str = "spec") -> set:
    return {n for n, _l in found(text, mode)}


def statements(text: str, rule: str) -> list:
    return [f.hit.statement for f in ck.check(doc(text), mode="spec").findings
            if f.rule.name == rule]


class Registry(unittest.TestCase):
    def test_the_heads_are_recognised(self):
        for head in ("pure", "derived", "commutative", "convergent", "unique",
                     "monotonic", "lossless", "drops"):
            self.assertIn(head, ck.INV_HEADS)

    def test_the_rules_are_registered_global_and_tiered(self):
        reg = ck.default_registry()
        want = {"SGC181": ("conversion-loss-unstated", "advisory"),
                "SGC182": ("branch-not-exhaustive", "advisory"),
                "SGC307": ("inv-key-unknown", "hint")}
        for rid, (name, tier) in want.items():
            self.assertEqual((reg[rid].name, reg[rid].tier), (name, tier))
            self.assertEqual(ck.group_of(rid), "global")

    def test_a_recognised_law_is_not_listed_as_unchecked(self):
        text = """
            #!spec
            [Codec] @inv pure
            ~|Totals| @inv commutative
            |Links| @inv unique(code)
        """
        self.assertNotIn("inv-unchecked", names(text))


class Pure(unittest.TestCase):
    BASE = """
        #!spec
        (Client) -> [Api] : post({Raw}) @timeout(5s)
        [Api] @sla(p99<1s)
        [Api] -> [Codec] : decode({Raw}) => {Order}
        [Api] -> [Orders] : place({Order}) @timeout(1s)
          !> <Failed>
        <Failed> -> (Client)
        [Orders] -> |Log| : append({Order}) @inv idempotent(id)
    """

    def test_a_decode_before_a_failing_step_asks_for_compensation(self):
        self.assertIn("saga-uncompensated", names(self.BASE))

    def test_pure_on_the_callee_answers_it(self):
        self.assertNotIn("saga-uncompensated", names(self.BASE + "        [Codec] @inv pure\n"))

    def test_pure_on_the_call_answers_it(self):
        text = self.BASE.replace("=> {Order}\n", "=> {Order} @inv pure\n", 1)
        self.assertNotIn("saga-uncompensated", names(text))

    def test_a_pure_callee_may_be_retried_with_no_key(self):
        text = """
            #!spec
            (Client) -> [Api] : post({Raw}) @timeout(9s)
            [Api] @sla(p99<1s)
            [Api] -> [Rater] : rate({Raw}) ×2 @timeout(1s) @after(1s)
        """
        self.assertIn("retry-without-idempotency", names(text))
        self.assertNotIn("retry-without-idempotency", names(text + "    [Rater] @inv pure\n"))

    def test_a_pure_component_that_writes_is_contradicted(self):
        for effect, said in (("[Codec] -> |Seen| : put({Raw})", "writes"),
                             ("[Codec] ~> <Decoded>", "sends to"),
                             ("[Codec] -> op audit.record({Raw})", "leaves the system")):
            with self.subTest(effect=effect):
                text = self.BASE + f"        {effect}\n        [Codec] @inv pure\n"
                got = statements(text, "inv-contradicted")
                self.assertEqual(len(got), 1)
                self.assertIn(said, got[0])

    def test_a_pure_component_calling_a_pure_one_stands(self):
        text = self.BASE + ("        [Codec] -> [Parser] : parse({Raw})\n"
                            "        [Codec] @inv pure\n        [Parser] @inv pure\n")
        self.assertNotIn("inv-contradicted", names(text))


class Derived(unittest.TestCase):
    BASE = """
        #!spec
        (Visitor) -> [Redirect] : go(code) @timeout(5s)
        [Redirect] @sla(p99<1s)
        [Redirect] -> |Links| : find(code) => {Link}
        [Redirect] -> |Cache| : put({Link})
        [Redirect] -> [Counter] : count(code) @timeout(1s)
          !> <CountFailed>
        <CountFailed> -> (Visitor)
        [Counter] -> op stats.bump(code) @timeout(1s)
        |Cache| @write(Redirect)
    """

    def test_a_cache_fill_before_a_failing_step_asks_for_compensation(self):
        self.assertIn("saga-uncompensated", names(self.BASE))

    def test_derived_answers_it(self):
        self.assertNotIn("saga-uncompensated",
                         names(self.BASE + "        |Cache| @inv derived(|Links|)\n"))

    def test_it_names_a_source(self):
        got = statements(self.BASE + "        |Cache| @inv derived\n", "inv-contradicted")
        self.assertEqual(len(got), 1)
        self.assertIn("names no store", got[0])

    def test_a_source_the_design_never_draws_dangles(self):
        self.assertIn("inv-dangling", names(self.BASE + "        |Cache| @inv derived(|Linx|)\n"))

    def test_a_writer_no_source_reaches_contradicts_it(self):
        text = self.BASE + ("        (Cron) -> [Janitor] : sweep()\n"
                            "        [Janitor] -> |Cache| : put({Link})\n"
                            "        |Cache| @inv derived(|Links|)\n")
        got = statements(text, "inv-contradicted")
        self.assertEqual(len(got), 1)
        self.assertIn("`[Janitor]` writes `|Cache|` but nothing from `|Links|` reaches it", got[0])

    def test_an_actor_writing_it_directly_contradicts_it(self):
        text = self.BASE + ("        (Admin) -> |Cache| : put({Link})\n"
                            "        |Cache| @inv derived(|Links|)\n")
        self.assertTrue(any("`(Admin)` writes `|Cache|` directly" in s
                            for s in statements(text, "inv-contradicted")))


class Merges(unittest.TestCase):
    BASE = """
        #!spec
        (Phone)×N -> [Sync] : push({Op}) @timeout(5s)
        [Sync] @sla(p99<1s)
        [Sync] -> |List| : merge({Op})
    """

    def test_several_writers_of_a_plain_store_race(self):
        self.assertIn("race", names(self.BASE))

    def test_commutative_and_convergent_resolve_the_race(self):
        for head in ("commutative", "convergent"):
            with self.subTest(head=head):
                self.assertNotIn("race", names(self.BASE + f"        |List| @inv {head}\n"))

    def test_convergent_makes_a_retried_write_safe(self):
        text = self.BASE.replace("merge({Op})", "merge({Op}) ×2 @timeout(1s) @after(1s)")
        self.assertIn("retry-without-idempotency", names(text))
        self.assertNotIn("retry-without-idempotency",
                         names(text + "        |List| @inv convergent\n"))
        self.assertIn("retry-without-idempotency",
                      names(text + "        |List| @inv commutative\n"))

    def test_an_overwrite_contradicts_either(self):
        for head in ("commutative", "convergent"):
            with self.subTest(head=head):
                text = self.BASE + ("        [Sync] -> ~|Last| : ${op}\n"
                                    f"        ~|Last| @inv {head}\n")
                got = statements(text, "inv-contradicted")
                self.assertEqual(len(got), 1)
                self.assertIn("overwrites it", got[0])

    def test_a_counter_contradicts_convergent_only(self):
        tail = "        [Sync] -> ~|Count| : ${state.Count} + 1\n        ~|Count| @inv %s\n"
        self.assertIn("inv-contradicted", names(self.BASE + tail % "convergent"))
        self.assertNotIn("inv-contradicted", names(self.BASE + tail % "commutative"))

    def test_monotonic_and_convergent_state_an_order(self):
        base = """
            #!spec
            (A) -> [Left] : go()
            (B) -> [Right] : go()
            [Left] ~> <Ticked>
            [Right] ~> <Removed>
            state {Item} {
              +      -<Ticked>->   Open
              Open   -<Removed>->  $
              Open   -<Ticked>->   Open
              $      -<Ticked, Removed>-> $
            }
        """
        self.assertIn("ordering-unstated", names(base))
        for head in ("ordered(id)", "monotonic(stamp)", "convergent"):
            with self.subTest(head=head):
                self.assertNotIn("ordering-unstated", names(base + f"    {{Item}} @inv {head}\n"))


class Fields(unittest.TestCase):
    def test_unique_and_monotonic_name_a_field(self):
        for head in ("unique", "monotonic"):
            with self.subTest(head=head):
                got = statements(f"#!spec\n|S| @inv {head}\n", "inv-contradicted")
                self.assertEqual(len(got), 1)
                self.assertIn("names no field", got[0])
                self.assertNotIn("inv-contradicted", names(f"#!spec\n|S| @inv {head}(id)\n"))

    def test_the_colon_form_names_a_field_too(self):
        self.assertEqual(names("#!spec\n|Users| @inv unique:email\n"), set())

    def test_a_near_miss_of_a_field_is_reported(self):
        text = """
            #!spec
            {Op} := { op_id, item }
            (User) -> [Sync] : push({Op}) @timeout(5s)
            [Sync] @sla(p99<1s)
            [Sync] -> |Ops| : put({Op}) @inv idempotent(opp_id)
            |Ops| @write(Sync)
        """
        got = statements(text, "inv-key-unknown")
        self.assertEqual(len(got), 1)
        self.assertIn("`opp_id` is no field of `{Op}`", got[0])

    def test_a_field_a_key_unlike_any_field_and_a_nested_field_are_not(self):
        for key in ("op_id", "opId", "item", "tenant", "stamp", "sku"):
            with self.subTest(key=key):
                text = f"""
                    #!spec
                    {{Line}} := {{ sku, qty }}
                    {{Op}} := {{ op_id, item, {{Line}} }}
                    (User) -> [Sync] : push({{Op}}) @timeout(5s)
                    [Sync] @sla(p99<1s)
                    [Sync] -> |Ops| : put({{Op}}) @inv idempotent({key})
                    |Ops| @write(Sync)
                """
                self.assertNotIn("inv-key-unknown", names(text))


class Conversions(unittest.TestCase):
    SHAPES = """
        #!spec
        {User}    := { id, email, name, {Prefs}? }
        {UserRow} := { id, email, name, prefs_json?, updated_at }
        {Card}    := { id, name }
    """

    def test_both_ways_lexes_as_one_arrow_and_one_edge(self):
        g = parse_document(doc(self.SHAPES + "        {User} <=> {UserRow}\n"))
        (e,) = g.edges
        self.assertEqual((e.src, e.kind, e.dst, e.mutual), ("User_data", "=>", "UserRow_data", True))
        (plain,) = parse_document(doc(self.SHAPES + "        {User} => {UserRow}\n")).edges
        self.assertFalse(plain.mutual)

    def test_both_ways_joins_data_glyphs_only(self):
        res = lint(doc("#!sketch\n[A] <=> [B]\n"))
        self.assertEqual([(d.severity, d.rule) for d in res.diagnostics], [("error", "SGL200")])
        self.assertEqual(lint(doc("#!sketch\n{A} <=> {B}\n")).diagnostics, [])

    def test_a_conversion_is_no_work_to_reach(self):
        self.assertEqual(names(self.SHAPES + "        {User} <=> {UserRow}\n"), set())

    def test_a_lost_field_is_asked_about(self):
        got = statements(self.SHAPES + "        {User} => {Card}\n", "conversion-loss-unstated")
        self.assertEqual(len(got), 1)
        self.assertIn("`email`, `Prefs`", got[0])

    def test_lossless_both_ways_and_a_full_drops_answer_it(self):
        for line in ("{User} => {Card} @inv lossless", "{User} <=> {Card}",
                     "{User} => {Card} @inv drops(email, Prefs)"):
            with self.subTest(line=line):
                self.assertNotIn("conversion-loss-unstated",
                                 names(self.SHAPES + f"        {line}\n"))

    def test_a_partial_drops_leaves_the_rest_asked(self):
        got = statements(self.SHAPES + "        {User} => {Card} @inv drops(email)\n",
                         "conversion-loss-unstated")
        self.assertEqual(len(got), 1)
        self.assertIn("`Prefs`", got[0])
        self.assertNotIn("`email`", got[0])

    def test_an_unwritten_shape_is_not_judged(self):
        self.assertEqual(names("#!spec\n{A} := { x, y }\n{A} => {B}\n"), set())

    def test_drops_of_a_kept_field_is_contradicted_and_of_no_field_dangles(self):
        text = self.SHAPES + "        {User} => {Card} @inv drops(email, Prefs, id, nope)\n"
        self.assertEqual(found(text), [("inv-dangling", 5), ("inv-contradicted", 5)])

    def test_a_conversion_law_off_a_conversion_dangles(self):
        self.assertEqual(found("#!spec\n[Repo] @inv lossless\n"), [("inv-dangling", 2)])


class Cases(unittest.TestCase):
    def test_a_field_lists_its_cases(self):
        g = parse_document(doc("#!sketch\n{Entry} := { link?, status: hit / miss }\n"))
        fields = {f.name: f for f in g.shapes["Entry_data"]}
        self.assertEqual(fields["status"].cases, ("hit", "miss"))
        self.assertEqual(fields["link"].cases, ())
        self.assertEqual(lint(doc("#!sketch\n{Entry} := { link?, status: hit / miss }\n")).diagnostics, [])

    def test_one_name_after_the_colon_is_no_field(self):
        res = lint(doc("#!sketch\n{Entry} := { status: hit }\n"))
        self.assertEqual([d.rule for d in res.diagnostics], ["SGL193"])

    def test_a_sum_of_shapes_is_read(self):
        g = parse_document(doc("#!sketch\n{Event} := {Placed} / {Paid} / {Cancelled}\n"))
        self.assertEqual(g.sums, {"Event_data": ("Placed", "Paid", "Cancelled")})

    BRANCH = """
        #!spec
        {Entry} := { link?, status: hit / miss }
        {Event} := {Placed} / {Paid}
        (Visitor) -> [R] : go(code) @timeout(5s)
        [R] @sla(p99<1s)
        [R] -> |Cache| : get(code) => {Entry}
        branch on {Entry}.status {
          hit  => [R] -> (Visitor) : "found"
          %s
        }
        [R] -> |Log| : next() => {Event}
        branch on {Event} {
          Placed => [R] -> (Visitor) : "placed"
          %s
        }
    """

    def test_a_missing_case_is_named(self):
        got = statements(self.BRANCH % ("", ""), "branch-not-exhaustive")
        self.assertEqual(len(got), 2)
        self.assertIn("`{Entry}.status` has no arm for `miss`", got[0])
        self.assertIn("`{Event}` has no arm for `Paid`", got[1])

    def test_every_case_or_a_wildcard_arm_answers_it(self):
        full = self.BRANCH % ('miss => [R] -> (Visitor) : "none"', 'Paid => [R] -> (Visitor) : "paid"')
        wild = self.BRANCH % ('_ => [R] -> (Visitor) : "none"', '_ => [R] -> (Visitor) : "other"')
        for text in (full, wild):
            self.assertNotIn("branch-not-exhaustive", names(text))

    def test_a_branch_on_a_field_with_no_cases_is_not_judged(self):
        text = (self.BRANCH % ("", "Paid => [R] -> (Visitor) : \"paid\"")).replace(
            "status: hit / miss", "status")
        self.assertNotIn("branch-not-exhaustive", names(text))

    def test_it_is_hidden_in_a_sketch_and_asked_in_craft(self):
        text = (self.BRANCH % ("", "")).replace("#!spec", "#!sketch")
        self.assertNotIn("branch-not-exhaustive", names(text, "sketch"))
        self.assertIn("branch-not-exhaustive", names(text, "craft"))


class Gather(unittest.TestCase):
    TEXT = """
        #!sketch
        (User) -> [Validator] : check({Row})
        parallel @%s {
          [Validator] -> [EmailCheck] : check({Row}) @timeout(1s)
          [Validator] -> [PhoneCheck] : check({Row}) @timeout(1s)
        }
        !> <RowRejected>
        <RowRejected> -> (User)
        [EmailCheck] -> op mx.lookup() @timeout(1s)
        [PhoneCheck] -> op tel.lookup() @timeout(1s)
    """

    def run_of(self, mode: str, scenario: str):
        sc = scene.build_scene(parse_document(doc(self.TEXT % mode)))
        picked = next(s for s in sim.scenarios(sc) if s.name == scenario)
        return sim.simulate(sc, picked)

    def test_it_lints_clean(self):
        self.assertEqual(lint(doc(self.TEXT % "gather")).diagnostics, [])

    def test_a_failing_member_cancels_nothing_and_the_block_still_fails(self):
        gather = self.run_of("gather", "Validator.check:fails@4")
        strict = self.run_of("all", "Validator.check:fails@4")
        for run in (gather, strict):
            self.assertEqual(run.outcome, "failed")
            self.assertTrue(run.end["routes"])
        self.assertTrue(any("cancelled" in line for line in strict.end["log"]))
        self.assertFalse(any("cancelled" in line for line in gather.end["log"]))
        self.assertGreater(len(gather.frames), len(strict.frames))


if __name__ == "__main__":
    unittest.main()
