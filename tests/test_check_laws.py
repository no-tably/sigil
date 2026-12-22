"""Laws and conversions (RFC 0004): the recognised invariants `pure`, `derived`,
`commutative`, `convergent`, `unique`, `monotonic`, `lossless` and `drops` (what
each satisfies in the flow and state rules, and what contradicts it), SGC307
inv-key-unknown, the conversions between shapes (`=>` and `<=>` between data,
SGC181 conversion-loss-unstated, the body a conversion may carry and SGC183
conversion-unsourced-field), a shape's closed cases and sums (SGC182
branch-not-exhaustive), `parallel @gather`, `agrees([A], [B])` (components
that give the same answer for the same input), `inverse(a, b)` (b undoes a) and
`ranks(a < b < …)` (whoever may do a thing, everyone ranked above may too).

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
                     "monotonic", "lossless", "drops", "agrees", "inverse", "ranks"):
            self.assertIn(head, ck.INV_HEADS)

    def test_the_rules_are_registered_global_and_tiered(self):
        reg = ck.default_registry()
        want = {"SGC181": ("conversion-loss-unstated", "advisory"),
                "SGC182": ("branch-not-exhaustive", "advisory"),
                "SGC183": ("conversion-unsourced-field", "hint"),
                "SGC137": ("stale-derived-read", "hint"),
                "SGC307": ("inv-key-unknown", "hint")}
        for rid, (name, tier) in want.items():
            self.assertEqual((reg[rid].name, reg[rid].tier), (name, tier))
            self.assertEqual(ck.group_of(rid), "global")

    def test_a_recognised_law_is_not_listed_as_unchecked(self):
        text = """
            #!spec 0.8
            [Codec] @inv pure
            ~|Totals| @inv commutative
            |Links| @inv unique(code)
        """
        self.assertNotIn("inv-unchecked", names(text))


class Pure(unittest.TestCase):
    BASE = """
        #!spec 0.8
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
            #!spec 0.8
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
        #!spec 0.8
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


class StaleDerivedRead(unittest.TestCase):
    """SGC137: a component writes a source and then reads the store another
    component derives from it."""
    BASE = """
        #!spec 0.8
        (Client) -> [Orders] : place({Order}) => {Row} @timeout(5s)
        [Orders] @sla(p99<1s)
        [Orders] -> |Log| : append({Order})
        |Log| ~> [Projector] : project({Order})
        [Projector] -> |Summary| : upsert({Row})
        [Orders] -> |Summary| : find({Order}) => {Row}
    """
    DERIVED = "        |Summary| @inv derived(|Log|)\n"

    def test_a_reader_of_its_own_write_is_asked(self):
        got = statements(self.BASE + self.DERIVED, "stale-derived-read")
        self.assertEqual(got, ["`[Orders]` writes `|Log|` then reads `|Summary|`, which "
                               "`[Projector]` derives from it"])

    def test_it_is_a_hint(self):
        rep = ck.check(doc(self.BASE + self.DERIVED), mode="spec")
        self.assertEqual([f.severity for f in rep.findings
                          if f.rule.name == "stale-derived-read"], ["info"])
        self.assertNotIn("stale-derived-read", names(self.BASE + self.DERIVED, "sketch"))

    def test_a_store_not_declared_derived_is_not_asked(self):
        self.assertNotIn("stale-derived-read", names(self.BASE))

    def test_consistent_answers_it_on_the_store_or_the_reader(self):
        for line in ("|Summary| @inv consistent(eventual)",
                     "|Summary| @inv consistent(read-your-writes)",
                     "[Orders] @inv consistent(eventual)"):
            with self.subTest(line=line):
                text = self.BASE + self.DERIVED + f"        {line}\n"
                self.assertNotIn("stale-derived-read", names(text))

    def test_an_acknowledgement_covers_it(self):
        text = self.BASE.replace(
            "find({Order}) => {Row}",
            "find({Order}) => {Row}   # accepts: stale-derived-read — the reply is "
            "built from the command") + self.DERIVED
        self.assertNotIn("stale-derived-read", names(text))

    def test_a_reader_that_keeps_the_store_itself_is_not_asked(self):
        text = self.BASE.replace("|Log| ~> [Projector] : project({Order})\n", "").replace(
            "[Projector] -> |Summary|", "[Orders] -> |Summary|") + self.DERIVED
        self.assertNotIn("stale-derived-read", names(text))

    def test_a_reader_that_calls_the_keeper_first_is_not_asked(self):
        text = self.BASE.replace("|Log| ~> [Projector]", "[Orders] -> [Projector]")
        self.assertNotIn("stale-derived-read", names(text + self.DERIVED))

    def test_a_store_nothing_is_drawn_writing_is_not_asked(self):
        text = self.BASE.replace("        [Projector] -> |Summary| : upsert({Row})\n", "")
        self.assertNotIn("stale-derived-read", names(text + self.DERIVED))

    def test_a_read_before_the_write_is_not_asked(self):
        lines = self.BASE.splitlines(keepends=True)
        read = next(i for i, l in enumerate(lines) if "find(" in l)
        write = next(i for i, l in enumerate(lines) if "append(" in l)
        lines.insert(write, lines.pop(read))
        self.assertNotIn("stale-derived-read", names("".join(lines) + self.DERIVED))

    def test_a_reader_that_writes_no_source_is_not_asked(self):
        text = self.BASE + ("        (Support) -> [Search] : search({Order}) => {Row} @timeout(5s)\n"
                            "        [Search] -> |Summary| : find({Order}) => {Row}\n")
        got = statements(text + self.DERIVED, "stale-derived-read")
        self.assertEqual(len(got), 1)
        self.assertNotIn("[Search]", got[0])

    def test_a_reader_granted_both_modes_writes_only_where_a_flow_puts(self):
        # every flow of a principal in both lists reads as "rw": a load is no write
        text = (self.BASE.replace("[Orders] -> |Log| : append({Order})",
                                  "[Orders] -> |Log| : load({Order}) => {Order}")
                + "        |Log| @write(Orders) @read(Orders, Projector)\n")
        self.assertNotIn("stale-derived-read", names(text + self.DERIVED))
        both = self.BASE + "        |Log| @write(Orders) @read(Orders, Projector)\n"
        self.assertIn("stale-derived-read", names(both + self.DERIVED))

    def test_a_replica_fed_by_the_store_is_one_finding(self):
        # `|Log| ~> |Summary|` is stale-read's case; the hint folds into it
        text = """
            #!spec 0.8
            (Client) -> [Orders] : place({Order}) => {Row} @timeout(5s)
            [Orders] @sla(p99<1s)
            [Orders] -> |Log| : append({Order})
            |Log| ~> |Summary|
            |Log| ~> [Projector] : project({Order})
            [Projector] -> |Summary| : upsert({Row})
            [Orders] -> |Summary| : find({Order}) => {Row}
            |Summary| @inv derived(|Log|)
        """
        got = names(text)
        self.assertIn("stale-read", got)
        self.assertNotIn("stale-derived-read", got)


class Merges(unittest.TestCase):
    BASE = """
        #!spec 0.8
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
            #!spec 0.8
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
                got = statements(f"#!spec 0.8\n|S| @inv {head}\n", "inv-contradicted")
                self.assertEqual(len(got), 1)
                self.assertIn("names no field", got[0])
                self.assertNotIn("inv-contradicted", names(f"#!spec 0.8\n|S| @inv {head}(id)\n"))

    def test_the_colon_form_names_a_field_too(self):
        self.assertEqual(names("#!spec 0.8\n|Users| @inv unique:email\n"), set())

    def test_a_near_miss_of_a_field_is_reported(self):
        text = """
            #!spec 0.8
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
                    #!spec 0.8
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
        #!spec 0.8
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
        self.assertEqual(names("#!spec 0.8\n{A} := { x, y }\n{A} => {B}\n"), set())

    def test_drops_of_a_kept_field_is_contradicted_and_of_no_field_dangles(self):
        text = self.SHAPES + "        {User} => {Card} @inv drops(email, Prefs, id, nope)\n"
        self.assertEqual(found(text), [("inv-dangling", 5), ("inv-contradicted", 5)])

    def test_a_conversion_law_off_a_conversion_dangles(self):
        self.assertEqual(found("#!spec 0.8\n[Repo] @inv lossless\n"), [("inv-dangling", 2)])


class ConversionBody(unittest.TestCase):
    SHAPES = """
        #!spec 0.8
        {OrderV1} := { id, name, total, note }
        {OrderV2} := { id, given_name, family_name, amount, currency, tag? }
    """
    FULL = """
        {OrderV1} => {OrderV2} {
          name  => given_name, family_name
          total => amount
          _     => currency                # no source: a default is needed
        } @inv drops(note)
    """

    def text(self, body: str) -> str:
        return doc(self.SHAPES) + doc(body)

    def test_the_body_is_the_conversions_mapping_and_draws_nothing(self):
        g = parse_document(self.text(self.FULL))
        (e,) = g.edges
        self.assertEqual((e.src, e.kind, e.dst, e.line), ("OrderV1_data", "=>", "OrderV2_data", 4))
        self.assertEqual([(m.sources, m.targets, m.line) for m in e.mapping],
                         [(("name",), ("given_name", "family_name"), 5),
                          (("total",), ("amount",), 6), ((), ("currency",), 7)])
        self.assertEqual(e.mods, [("inv", "drops(note)")])
        self.assertEqual((g.blocks, list(g.nodes)), ([], ["OrderV1_data", "OrderV2_data"]))
        self.assertEqual(lint(self.text(self.FULL)).diagnostics, [])

    def test_a_conversion_without_a_body_has_no_mapping(self):
        (e,) = parse_document(self.text("{OrderV1} => {OrderV2}\n")).edges
        self.assertIsNone(e.mapping)

    def test_one_line_both_ways_and_modifiers_before_the_brace(self):
        for line, mutual, mods in (
                ("{OrderV1} => {OrderV2} { name => given_name }", False, []),
                ("{OrderV1} <=> {OrderV2} { name => given_name }", True, []),
                ("{OrderV1} => {OrderV2} @inv lossless { name => given_name }", False,
                 [("inv", "lossless")]),
                ("{OrderV1} => {OrderV2} { name => given_name } @inv lossless", False,
                 [("inv", "lossless")])):
            with self.subTest(line=line):
                (e,) = parse_document(self.text(line + "\n")).edges
                self.assertEqual((e.mutual, e.mods), (mutual, mods))
                self.assertEqual([(m.sources, m.targets) for m in e.mapping],
                                 [(("name",), ("given_name",))])
                self.assertEqual(lint(self.text(line + "\n")).diagnostics, [])

    def test_the_statement_after_the_body_reads_as_before(self):
        g = parse_document(self.text(self.FULL) + "[A] -> [B]\n    !> [C]\n")
        self.assertEqual([(e.src, e.kind, e.dst) for e in g.edges][1:],
                         [("A_service", "->", "B_service"), ("A_service", "!>", "C_service")])

    def test_a_field_named_by_its_glyph_and_several_sources(self):
        text = """
            #!spec 0.8
            {Row}    := { first, last, {Meta} }
            {Person} := { full_name, info }
            {Row} => {Person} {
              first, last => full_name
              {Meta} => info
            } @inv lossless
        """
        (e,) = parse_document(doc(text)).edges
        self.assertEqual([(m.sources, m.targets) for m in e.mapping],
                         [(("first", "last"), ("full_name",)), (("Meta",), ("info",))])
        self.assertEqual(found(text), [])

    def test_a_line_that_is_no_mapping_is_lint_and_adds_nothing(self):
        text = self.text("""
            {OrderV1} => {OrderV2} {
              name => given_name, family_name
              total -> amount
              note => _
              [Mapper] -> convert()
            }
        """)
        self.assertEqual([(d.severity, d.rule, d.line) for d in lint(text).diagnostics],
                         [("error", "SGL201", 6), ("error", "SGL201", 7),
                          ("error", "SGL201", 8)])
        g = parse_document(text)
        (e,) = g.edges
        self.assertEqual(len(e.mapping), 1)
        self.assertEqual(list(g.nodes), ["OrderV1_data", "OrderV2_data"])

    def test_a_body_never_closed_is_reported(self):
        text = self.text("{OrderV1} => {OrderV2} {\n  name => given_name\n")
        self.assertEqual([d.rule for d in lint(text).diagnostics], ["SGL160"])
        (e,) = parse_document(text).edges
        self.assertEqual(len(e.mapping), 1)

    def test_a_mapped_field_is_not_lost(self):
        self.assertEqual(found(self.text(self.FULL)), [])
        got = statements(self.text("""
            {OrderV1} => {OrderV2} {
              name => given_name, family_name
              _ => amount, currency
            }
        """), "conversion-loss-unstated")
        self.assertEqual(len(got), 1)
        self.assertIn("`total`, `note`", got[0])
        self.assertNotIn("`name`", got[0])

    def test_lossless_with_a_body_is_contradicted_by_a_field_that_goes_nowhere(self):
        text = self.text("""
            {OrderV1} => {OrderV2} {
              name  => given_name, family_name
              total => amount
              _     => currency
            } @inv lossless
        """)
        self.assertEqual(found(text), [("inv-contradicted", 4)])
        (got,) = statements(text, "inv-contradicted")
        self.assertIn("`note`", got)
        self.assertNotIn("`total`", got)
        self.assertNotIn("conversion-loss-unstated", names(text))

    def test_lossless_with_a_body_that_places_every_field_stands(self):
        for extra in ("  note => tag\n", ""):
            with self.subTest(extra=extra):
                text = self.text("{OrderV1} => {OrderV2} {\n  name => given_name, family_name\n"
                                 "  total => amount\n  _ => currency\n" + extra + "} @inv lossless"
                                 + ("" if extra else " @inv drops(note)") + "\n")
                self.assertEqual(found(text), [])

    def test_lossless_without_a_body_is_still_taken_as_stated(self):
        self.assertEqual(found(self.text("{OrderV1} => {OrderV2} @inv lossless\n")), [])

    def test_a_required_target_field_nothing_fills_is_asked_about(self):
        text = self.text("""
            {OrderV1} => {OrderV2} {
              name => given_name, family_name
            } @inv drops(total, note)
        """)
        self.assertEqual(found(text), [("conversion-unsourced-field", 4)])
        (got,) = statements(text, "conversion-unsourced-field")
        self.assertIn("`amount`, `currency`", got)
        self.assertNotIn("`tag`", got)             # optional
        self.assertNotIn("`id`", got)              # the source has it by name
        (f,) = [f for f in ck.check(text, mode="spec").findings
                if f.rule.name == "conversion-unsourced-field"]
        self.assertEqual((f.rule.tier, f.severity), ("hint", "info"))

    def test_a_default_line_a_source_or_an_optional_field_answers_it(self):
        for body, shape in (("  total => amount\n  _ => currency\n", "currency"),
                            ("  total => amount, currency\n", "currency"),
                            ("  total => amount\n", "currency?")):
            with self.subTest(body=body, shape=shape):
                text = doc(f"""
                    #!spec 0.8
                    {{OrderV1}} := {{ id, name, total }}
                    {{OrderV2}} := {{ id, name, amount, {shape} }}
                """) + "{OrderV1} => {OrderV2} {\n" + body + "}\n"
                self.assertEqual(found(text), [])

    def test_a_conversion_without_a_body_is_not_asked_where_fields_come_from(self):
        for line in ("{OrderV1} => {OrderV2} @inv lossless", "{OrderV1} <=> {OrderV2}"):
            with self.subTest(line=line):
                self.assertEqual(found(self.text(line + "\n")), [])

    def test_both_ways_with_a_body_is_asked_about_what_the_body_leaves_out(self):
        text = self.text("{OrderV1} <=> {OrderV2} { name => given_name, family_name }\n")
        self.assertEqual(found(text), [("conversion-loss-unstated", 4),
                                       ("conversion-unsourced-field", 4)])
        (got,) = [f.hit.fix for f in ck.check(text, mode="spec").findings
                  if f.rule.name == "conversion-loss-unstated"]
        self.assertNotIn("drops(", got)

    def test_an_unwritten_shape_is_not_judged_with_a_body_either(self):
        text = "#!spec 0.8\n{A} := { x, y }\n{A} => {B} { x => z } @inv lossless\n"
        self.assertEqual(found(text), [])

    def test_the_laws_after_the_brace_are_the_conversions(self):
        text = self.text("{OrderV1} => {OrderV2} {\n  name => given_name\n} @inv drops(nope)\n")
        self.assertIn(("inv-dangling", 4), found(text))

    def test_it_is_hidden_in_a_sketch_and_asked_in_craft(self):
        text = self.text("{OrderV1} => {OrderV2} { name => given_name } @inv drops(total, note)\n")
        self.assertEqual(found(text.replace("#!spec", "#!sketch"), mode="sketch"), [])
        self.assertEqual(found(text.replace("#!spec", "#!craft"), mode="craft"),
                         [("conversion-unsourced-field", 4)])

    def test_the_views_and_mermaid_draw_the_conversion_as_without_a_body(self):
        import subprocess
        import tempfile
        from sigil.publish import mermaid
        call = "[Api] -> [Codec] : toV2({OrderV1}) => {OrderV2}\n"
        with_body = self.text(call + doc(self.FULL))
        without = self.text(call + "{OrderV1} => {OrderV2} @inv drops(note)\n")
        self.assertEqual(mermaid.render(with_body), mermaid.render(without))
        drawn = []
        for text in (with_body, without):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "x.sigil"
                path.write_text(text, encoding="utf-8")
                drawn.append([subprocess.run(
                    [sys.executable, "-m", "sigil", "view", str(path), "--once", view,
                     "--color", "never"], cwd=ROOT, capture_output=True, text=True,
                    check=True).stdout.replace(tmp, "") for view in ("--flow", "--tree", "--graph")])
        self.assertEqual(drawn[0], drawn[1])
        self.assertIn("{OrderV1}", drawn[0][0])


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
        #!spec 0.8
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


class Agrees(unittest.TestCase):
    """`@inv agrees([A], [B], …)`: the named components give the same answer for
    the same input."""
    BASE = """
        #!spec 0.8
        {Old} := { id, full_name }
        {New} := { id, given, family }
        (Client) -> [Router] : fetch(id) => {Old} @timeout(5s)
        [Router] @sla(p99<1s)
        [Router] -> [Legacy] : read(id) => %s
        [Router] -> [Fresh] : read(id) => %s
        [Router] -> [Legacy] : apply({Change}) => {Ack}
        [Router] -> [Fresh] : apply(%s) => {Ack}
        %s
    """

    def text(self, last: str, returns: str = "{Old}", takes: str = "{Change}",
             legacy: str = "{Old}") -> str:
        return self.BASE % (legacy, returns, takes, last)

    def hits(self, text: str) -> list:
        return [(n, l) for n, l in found(text) if n.startswith("inv-")]

    def test_it_is_recognised_and_stands_where_the_shapes_match(self):
        self.assertEqual(self.hits(self.text("[Router] @inv agrees([Legacy], [Fresh])")), [])

    def test_it_is_written_on_any_line_and_names_components_bare_too(self):
        for last in ("[Legacy] @inv agrees([Legacy], [Fresh])",
                     "[Router] @inv agrees(Legacy, Fresh)",
                     "(Client) @inv agrees([Fresh], [Legacy], [Router])"):
            self.assertEqual(self.hits(self.text(last)), [], last)

    def test_it_answers_no_other_rule(self):
        with_it = set(found(self.text("[Router] @inv agrees([Legacy], [Fresh])")))
        without = set(found(self.text("")))
        self.assertEqual(with_it, without)

    def test_a_component_the_design_never_draws_dangles(self):
        text = self.text("[Router] @inv agrees([Legacy], [Frehs])")
        self.assertEqual(self.hits(text), [("inv-dangling", 10)])
        said = statements(text, "inv-dangling")
        self.assertEqual(len(said), 1)
        self.assertIn("`[Frehs]`, which is no component the design draws", said[0])
        fix = [f.hit.fix for f in ck.check(doc(text), mode="spec").findings
               if f.rule.name == "inv-dangling"]
        self.assertEqual(fix, ["write `[Fresh]`"])

    def test_a_bare_word_that_is_no_component_dangles(self):
        text = self.text("[Router] @inv agrees(live, backfill)")
        self.assertEqual(self.hits(text), [("inv-dangling", 10)] * 2)

    def test_fewer_than_two_components_dangles(self):
        for last in ("[Router] @inv agrees", "[Router] @inv agrees()",
                     "[Router] @inv agrees([Legacy])",
                     "[Router] @inv agrees([Legacy], [Legacy])"):
            said = statements(self.text(last), "inv-dangling")
            self.assertEqual(len(said), 1, last)
            self.assertIn("names fewer than two components", said[0])

    def test_a_store_a_shape_an_event_or_an_actor_is_no_subject(self):
        for other in ("|Accounts|", "{Old}", "<Changed>", "(Client)"):
            text = self.text(f"[Router] @inv agrees([Legacy], [Fresh], {other})")
            said = statements(text, "inv-dangling")
            self.assertEqual(len(said), 1, other)
            self.assertIn(f"`{other}`, which is no component:", said[0])

    def test_an_op_both_have_returning_unrelated_shapes_contradicts_it(self):
        text = self.text("[Router] @inv agrees([Legacy], [Fresh])", returns="{New}")
        self.assertEqual(self.hits(text), [("inv-contradicted", 10)])
        self.assertEqual(statements(text, "inv-contradicted"), [
            "`read` on `[Legacy]` returns `{Old}`, on `[Fresh]` `{New}`, yet they "
            "are declared `@inv agrees([Legacy], [Fresh])`"])

    def test_an_op_both_have_called_with_unrelated_shapes_contradicts_it(self):
        text = self.text("[Router] @inv agrees([Legacy], [Fresh])", takes="{Patch}, n")
        self.assertEqual(self.hits(text), [("inv-contradicted", 10)])
        self.assertIn("`apply` on `[Legacy]` is called with `{Change}`, on `[Fresh]` "
                      "`{Patch}`", statements(text, "inv-contradicted")[0])

    def test_every_pair_of_several_is_compared(self):
        text = self.text("[Third] @inv agrees([Legacy], [Third], [Fresh])\n"
                         "        [Router] -> [Third] : read(id) => {New}")
        self.assertEqual(len(statements(text, "inv-contradicted")), 2)

    def test_a_relation_between_the_shapes_answers_it(self):
        for relation in ("{Old} => {New} @inv lossless", "{New} <=> {Old}",
                         "{Either} := {Old} / {New}",
                         "{Wrapped} := { at, old: {Old} }\n"
                         "        {Wrapped} => {New} @inv drops(at, old)"):
            text = self.text("[Router] @inv agrees([Legacy], [Fresh])\n        " + relation,
                             returns="{New}")
            self.assertNotIn("inv-contradicted", names(text), relation)

    def test_a_shared_shape_among_several_stands(self):
        text = self.text("[Router] @inv agrees([Legacy], [Fresh])",
                         returns="{New} / {Old}", takes="{Change}, {Hint}")
        self.assertEqual(self.hits(text), [])

    def test_what_is_not_written_or_not_shared_is_not_compared(self):
        text = """
            #!spec 0.8
            (Support) -> [Preview] : whatIf({Request}) => {Report} @timeout(5s)
            [Preview] @sla(p99<1s)
            (Team) -> [Dispatcher] : run({Plan}) @timeout(5s)
            [Dispatcher] @sla(p99<1s)
            (Team) -> [Dispatcher] : status(id) => {State} @timeout(5s)
            (Support) -> [Preview] : status(id) @timeout(5s)
            [Preview] @inv agrees([Preview], [Dispatcher])
        """
        self.assertEqual([n for n in names(text) if n.startswith("inv-")], [])

    def test_it_is_hidden_in_a_sketch_asked_in_craft_and_an_error_in_a_spec(self):
        text = self.text("[Router] @inv agrees([Legacy], [Fresh])", returns="{New}")
        sev = {mode: [(f.severity, f.hidden) for f in ck.check(doc(text), mode=mode).findings
                      if f.rule.name == "inv-contradicted"]
               for mode in ("sketch", "craft", "spec")}
        self.assertEqual(sev, {"sketch": [("info", True)], "craft": [("warn", False)],
                               "spec": [("error", False)]})


class Inverse(unittest.TestCase):
    """`@inv inverse(a, b)`: b undoes a. Two ops as calls write them, or two
    events a machine moves on."""
    OPS = """
        #!spec 0.8
        (Member) -> [Api] : edit({EditRequest}) => {Receipt} @timeout(5s)
        (Member) -> [Api] : undo({UndoRequest}) => {Undone} @timeout(5s)
        [Api] @sla(p99<1s)
        [Api] -> [Patcher] : makePatch({EditRequest}) => {Patch}
        [Api] -> [Undoer] : undo({UndoRequest}) => {Undone}
        %s
    """
    MACHINE = """
        #!spec 0.8
        (Operator) ~> <Begin>
        (Operator) ~> <Advance>
        (Operator) ~> <Retreat>
        %s
        state [Controller] {
          +         -<Begin>->   Legacy
          Legacy    -<Advance>-> Dual
          Dual      -<Advance>-> Retired
          %s
          Dual      -<Retreat>-> Legacy
          Legacy    -<Retreat>-> Legacy
          Retired   -<Advance>-> Retired
        }
    """
    BACK = "Retired   -<Retreat>-> Dual"
    CLAIM = "[Controller] @inv inverse(<Advance>, <Retreat>)"

    def hits(self, text: str) -> list:
        return [(n, l) for n, l in found(text) if n.startswith("inv-")]

    def machine(self, claim: str = CLAIM, back: str = BACK) -> str:
        return self.MACHINE % (claim, back)

    def test_two_ops_are_recognised_and_taken_as_stated(self):
        for last in ("[Undoer] @inv inverse(makePatch, undo)",
                     "[Api] @inv inverse(makePatch(), undo())",
                     "[Api] @inv inverse(edit, edit)"):
            self.assertEqual(self.hits(self.OPS % last), [], last)

    def test_it_answers_no_other_rule(self):
        with_it = set(found(self.OPS % "[Undoer] @inv inverse(makePatch, undo)"))
        self.assertEqual(with_it, set(found(self.OPS % "")))

    def test_a_name_no_call_is_written_with_dangles(self):
        text = self.OPS % "[Undoer] @inv inverse(makePatch, undoo)"
        self.assertEqual(self.hits(text), [("inv-dangling", 7)])
        said = statements(text, "inv-dangling")
        self.assertIn("`undoo`, which is no op a call is written with and no event", said[0])
        fix = [f.hit.fix for f in ck.check(doc(text), mode="spec").findings
               if f.rule.name == "inv-dangling"]
        self.assertEqual(fix, ["write `undo`"])

    def test_a_component_a_store_or_a_shape_is_no_step(self):
        for other in ("[Undoer]", "|EditLog|", "{Patch}", "(Member)"):
            said = statements(self.OPS % f"[Undoer] @inv inverse(makePatch, {other})",
                              "inv-dangling")
            self.assertEqual(len(said), 1, other)
            self.assertIn(f"`{other}`, which is no op and no event", said[0])

    def test_anything_but_two_arguments_dangles(self):
        for last in ("[Undoer] @inv inverse", "[Undoer] @inv inverse()",
                     "[Undoer] @inv inverse(undo)",
                     "[Undoer] @inv inverse(edit, makePatch, undo)"):
            said = statements(self.OPS % last, "inv-dangling")
            self.assertEqual(len(said), 1, last)
            self.assertIn("does not name two things", said[0])

    def test_two_events_a_machine_takes_back_stand(self):
        self.assertEqual(self.hits(self.machine()), [])
        for claim in ("[Controller] @inv inverse(Advance, Retreat)",
                      "(Operator) @inv inverse(<Retreat>, <Advance>)"):
            self.assertEqual(self.hits(self.machine(claim)), [], claim)

    def test_an_event_no_machine_names_and_nothing_draws_dangles(self):
        text = self.machine("[Controller] @inv inverse(<Advance>, <Retrat>)")
        self.assertEqual(self.hits(text), [("inv-dangling", 5)])
        self.assertIn("`<Retrat>`, which is no event the design draws",
                      statements(text, "inv-dangling")[0])
        fix = [f.hit.fix for f in ck.check(doc(text), mode="spec").findings
               if f.rule.name == "inv-dangling"]
        self.assertEqual(fix, ["write `<Retreat>`"])

    def test_a_trigger_only_a_machine_names_is_an_event(self):
        text = self.machine("[Controller] @inv inverse(<Begin>, <Halt>)",
                            "Retired   -<Halt>-> Dual")
        self.assertEqual(self.hits(text), [])

    def test_a_move_the_undo_drops_contradicts_it(self):
        text = self.machine(back="")
        self.assertEqual(self.hits(text), [("inv-contradicted", 5)])
        self.assertEqual(statements(text, "inv-contradicted"), [
            "`[Controller]` moves `Dual` to `Retired` on `<Advance>`, and `<Retreat>` "
            "is dropped in `Retired`, not back to `Dual`, yet they are declared "
            "`@inv inverse(<Advance>, <Retreat>)`"])

    def test_a_move_the_undo_takes_elsewhere_contradicts_it(self):
        text = self.machine(back="Retired   -<Retreat>-> Legacy")
        said = statements(text, "inv-contradicted")
        self.assertEqual(len(said), 1)
        self.assertIn("`<Retreat>` leads to `Legacy`, not back to `Dual`", said[0])

    def test_an_undo_that_ends_the_machine_or_a_wildcard_that_returns_stands(self):
        for back in ("Retired   -<Retreat>-> $", "_         -<Retreat>-> Dual"):
            self.assertNotIn("inv-contradicted", names(self.machine(back=back)), back)

    def test_one_of_two_transitions_on_the_undo_returning_is_enough(self):
        back = ("Retired   -<Retreat>-> Legacy @inv guarded\n"
                "          Retired   -<Retreat>-> Dual @inv guarded")
        self.assertNotIn("inv-contradicted", names(self.machine(back=back)))

    def test_starts_ends_and_self_loops_are_not_judged(self):
        text = """
            #!spec 0.8
            (User) ~> <Open>
            (User) ~> <Close>
            {Ticket} @inv inverse(<Open>, <Close>)
            state {Ticket} {
              +      -<Open>->  Active
              Active -<Open>->  Active
              Active -<Close>-> Closed
              Closed -<Open>->  $
            }
        """
        self.assertEqual([n for n in names(text) if n.startswith("inv-")], [])

    def test_a_machine_that_never_names_the_undo_is_not_judged(self):
        text = self.machine("[Controller] @inv inverse(<Advance>, <Rewind>)\n"
                            "        (Operator) ~> <Rewind>")
        self.assertEqual(self.hits(text), [])

    def test_an_op_and_an_event_are_not_compared(self):
        text = self.machine("[Controller] @inv inverse(<Advance>, rollback)\n"
                            "        (Operator) -> [Controller] : rollback(id) @timeout(5s)",
                            back="")
        self.assertEqual(self.hits(text), [])

    def test_it_is_hidden_in_a_sketch_asked_in_craft_and_an_error_in_a_spec(self):
        text = self.machine(back="")
        sev = {mode: [(f.severity, f.hidden) for f in ck.check(doc(text), mode=mode).findings
                      if f.rule.name == "inv-contradicted"]
               for mode in ("sketch", "craft", "spec")}
        self.assertEqual(sev, {"sketch": [("info", True)], "craft": [("warn", False)],
                               "spec": [("error", False)]})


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


class Ranks(unittest.TestCase):
    """`@inv ranks(a < b < …)`: whoever may do a thing, everyone ranked above may
    too. Principals of the permission graph, or the cases of a field."""
    BASE = """
        #!spec 0.8
        [Viewer]
        [Editor]
        (Admin)
        [Viewer] -> |Docs| : select(id) => {Doc}
        [Editor] -> |Docs| : write({Doc})
        %s
    """
    CLAIM = "[Policy] @inv ranks(Viewer < Editor < Admin)"
    CLOSED = "|Docs| @read(Viewer, Editor, Admin) @write(Editor, Admin)"

    def hits(self, text: str) -> list:
        return [(n, l) for n, l in found(text) if n.startswith("inv-")]

    def text(self, *lines: str) -> str:
        return self.BASE % "\n        ".join(lines)

    def test_an_upward_closed_graph_holds_the_claim(self):
        for claim in (self.CLAIM, "[Policy] @inv ranks([Viewer] < [Editor] < (Admin))",
                      "|Docs| @inv ranks(Viewer <= Editor, Editor ≤ Admin)",
                      "[Policy] @inv ranks(Viewer < Admin, Editor < Admin)"):
            self.assertEqual(self.hits(self.text(self.CLOSED, claim)), [], claim)

    def test_it_adds_no_finding_and_satisfies_none(self):
        with_it = set(found(self.text(self.CLOSED, self.CLAIM)))
        self.assertEqual(with_it, set(found(self.text(self.CLOSED))))

    def test_with_no_access_list_it_is_taken_as_stated(self):
        self.assertEqual(self.hits(self.text(self.CLAIM)), [])

    def test_a_list_without_a_higher_principal_contradicts_it(self):
        text = self.text("|Docs| @read(Viewer, Editor) @write(Editor, Admin)", self.CLAIM)
        self.assertEqual(self.hits(text), [("inv-contradicted", 8)])
        self.assertEqual(statements(text, "inv-contradicted"), [
            "`|Docs|` lists `Viewer` and `Editor` in `@read(…)` and not `Admin`, ranked "
            "above by `@inv ranks(Viewer < Editor < Admin)`"])

    def test_each_store_and_mode_is_one_finding_naming_every_missing_principal(self):
        text = self.text("|Docs| @read(Viewer) @write(Viewer)", self.CLAIM)
        self.assertEqual(statements(text, "inv-contradicted"), [
            "`|Docs|` lists `Viewer` in `@read(…)` and not `Editor` and `Admin`, ranked "
            "above by `@inv ranks(Viewer < Editor < Admin)`",
            "`|Docs|` lists `Viewer` in `@write(…)` and not `Admin`, ranked above by "
            "`@inv ranks(Viewer < Editor < Admin)`"])    # Editor writes it by a flow

    def test_read_and_write_are_judged_apart(self):
        text = self.text("|Docs| @read(Viewer, Editor, Admin) @write(Admin)", self.CLAIM)
        self.assertEqual(self.hits(text), [])

    def test_a_borrow_or_ownership_gives_the_higher_principal_the_access(self):
        for how in ("(Admin) @borrow |Docs|", "(Admin) @borrow(read) |Docs|",
                    "(Admin) @owns |Docs|"):
            text = self.text("|Docs| @read(Viewer, Editor) @write(Editor, Admin)",
                             self.CLAIM, how)
            self.assertEqual(self.hits(text), [], how)
        text = self.text("|Docs| @read(Viewer, Editor) @write(Editor, Admin)", self.CLAIM,
                         "(Admin) @borrow(write) |Docs|")
        self.assertEqual(self.hits(text), [("inv-contradicted", 8)])

    def test_a_flow_the_higher_principal_draws_gives_it_the_access(self):
        listed = "|Docs| @write(Viewer, Editor)"
        self.assertIn("inv-contradicted", names(self.text(listed, self.CLAIM)))
        text = self.text(listed, self.CLAIM, "(Admin) -> |Docs| : write({Doc})")
        self.assertNotIn("inv-contradicted", names(text))

    def test_principals_the_order_leaves_unrelated_are_not_judged(self):
        text = self.text("|Docs| @read(Viewer, Editor) @write(Editor)",
                         "[Policy] @inv ranks(Viewer < Editor, Viewer < Admin)",
                         "(Admin) @borrow(read) |Docs|")
        self.assertEqual(self.hits(text), [])

    def test_a_generic_role_is_named_by_its_base_name(self):
        text = """
            #!spec 0.8
            [Worker<N>]
            [Boss]
            |Tasks| @read(Worker) @write(Boss)
            [Worker<N>] -> |Tasks| : select(id) => {Task}
            [Boss] -> |Tasks| : write({Task})
            [Boss] @inv ranks(Worker < Boss)
        """
        self.assertEqual(statements(text, "inv-contradicted"), [
            "`|Tasks|` lists `Worker` in `@read(…)` and not `Boss`, ranked above by "
            "`@inv ranks(Worker < Boss)`"])
        self.assertNotIn("inv-dangling", names(text))

    def test_a_name_above_itself_contradicts_it(self):
        text = self.text(self.CLOSED, "[Policy] @inv ranks(Viewer < Editor, Editor < Viewer)")
        self.assertEqual(statements(text, "inv-contradicted"), [
            "`@inv ranks(Viewer < Editor, Editor < Viewer)` ranks `Viewer` above itself"])

    def test_the_cases_of_a_field_are_ordered_and_taken_as_stated(self):
        text = self.text("{Principal} := { member_id, role: viewer / editor / admin }",
                         "[Policy] @inv ranks(viewer < editor < admin)")
        self.assertEqual(self.hits(text), [])
        looped = self.text("{Principal} := { member_id, role: viewer / editor / admin }",
                           "[Policy] @inv ranks(viewer < editor < viewer)")
        self.assertEqual(self.hits(looped), [("inv-contradicted", 8)])

    def test_a_name_the_design_never_writes_dangles_with_the_nearest_offered(self):
        text = self.text(self.CLOSED, "[Policy] @inv ranks(Viewer < Editr < Admin)")
        self.assertEqual(self.hits(text), [("inv-dangling", 8)])
        self.assertEqual(statements(text, "inv-dangling"), [
            "`@inv ranks(Viewer < Editr < Admin)` names `Editr`, which is no component "
            "or actor the design draws and no case a field lists"])
        fixes = [f.hit.fix for f in ck.check(doc(text), mode="spec").findings
                 if f.rule.name == "inv-dangling"]
        self.assertEqual(fixes, ["write `Editor`"])

    def test_a_store_a_shape_or_an_event_is_no_role(self):
        for other in ("|Docs|", "{Doc}", "<Saved>", "Admin > Viewer"):
            said = statements(self.text(self.CLOSED, f"[Policy] @inv ranks(Viewer < {other})"),
                              "inv-dangling")
            self.assertEqual(len(said), 1, other)
            self.assertIn("is no principal and no case", said[0])

    def test_an_order_of_nothing_dangles(self):
        for claim in ("[Policy] @inv ranks", "[Policy] @inv ranks()",
                      "[Policy] @inv ranks(Viewer)", "[Policy] @inv ranks(Viewer, Admin)"):
            said = statements(self.text(self.CLOSED, claim), "inv-dangling")
            self.assertEqual(len(said), 1, claim)
            self.assertIn("ranks nothing above anything", said[0])

    def test_the_tiers_of_layers_are_not_roles(self):
        text = self.text(self.CLOSED, "[Viewer] @loc(ui)", "[Editor] @loc(data)",
                         "[Policy] @inv ranks(ui < data)")
        self.assertEqual(len(statements(text, "inv-dangling")), 2)

    def test_severity_follows_the_mode(self):
        text = self.text("|Docs| @read(Viewer, Editor) @write(Editor, Admin)", self.CLAIM)
        for mode, want in (("sketch", ("info", True)), ("craft", ("warn", False)),
                           ("spec", ("error", False))):
            got = [(f.severity, f.hidden) for f in ck.check(doc(text), mode=mode).findings
                   if f.rule.name == "inv-contradicted"]
            self.assertEqual(got, [want], mode)


if __name__ == "__main__":
    unittest.main()
