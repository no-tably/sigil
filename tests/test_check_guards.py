"""State guards (RFC 0005): a condition on a glyph's `.state` is read against the
machine that glyph owns, wherever it is written, and a transition's `@inv`
condition is its guard.

    SGC149 guard-state-unknown     a condition names a state the machine does not have
    SGC140 guarded-event-dropped   a guarded raise in a state where nothing takes the event
    SGC301 inv-unchecked           silent on a transition's guard
    SGL202 (lint)                  a `?> cond` after a transition's target is not read
"""

import textwrap
import unittest

from sigil.analyse import check as ck
from sigil.analyse import lint
from sigil.core.tokens import state_conditions


def check(text, mode="sketch"):
    return ck.check(textwrap.dedent(text).lstrip("\n"), mode=mode)


def found(report, rid):
    return [(f.line, f.hit.statement) for f in report.findings if f.rule.id == rid]


ORDER = """
    state {Order} {
      +       -<Placed>->     Open
      Open    -<Paid>->       Settled
      Open    -<Cancelled>->  Gone
      Settled -<Cancelled>->  Gone
    }
    [Checkout] ~> <Placed>
"""


class Reader(unittest.TestCase):
    def read(self, text):
        return [(c.kind, c.name, c.values, c.negated) for c in state_conditions(text)]

    def test_one_state_a_set_and_a_negation(self):
        self.assertEqual(self.read("[A] ?> {Order}.state = Open -> [B]"),
                         [("data", "Order", ("Open",), False)])
        self.assertEqual(self.read("[A] ?> {Order}.state ∈ {Open, Settled} ~> <Paid>"),
                         [("data", "Order", ("Open", "Settled"), False)])
        self.assertEqual(self.read("[A] @inv [Link].state != Down"),
                         [("service", "Link", ("Down",), True)])
        self.assertEqual(self.read("x ?> |Q|.state ∉ {Full} -> [B]"),
                         [("store", "Q", ("Full",), True)])

    def test_what_is_no_state_condition(self):
        for text in ("{A}.state => {B}", "{A}.status = open", "{A}.state.since = x",
                     "{A}.state >= 3", '[A] -> [B] : say("{A}.state = Open")'):
            with self.subTest(text=text):
                self.assertEqual(self.read(text), [])

    def test_a_set_member_that_is_no_name_is_left_out(self):
        self.assertEqual(self.read("{A}.state ∈ {Open, 3}"), [("data", "A", ("Open",), False)])
        self.assertEqual(self.read("{A}.state == 3"), [])


class UnknownState(unittest.TestCase):
    def test_a_guard_on_a_state_the_machine_lacks(self):
        rep = check(ORDER + "    [Desk] ?> {Order}.state = Payed -> [Packer]\n")
        self.assertEqual(found(rep, "SGC149"), [
            (8, "`{Order}.state` is compared with `Payed`, which is no state of `{Order}` "
                "(its states: `Open`, `Settled` and `Gone`)")])
        self.assertEqual([f.tier for f in rep.findings if f.rule.id == "SGC149"], ["advisory"])

    def test_each_unknown_name_of_a_set_once(self):
        rep = check(ORDER + "    [Desk] ?> {Order}.state ∈ {Open, Shipped, Lost} -> [Packer]\n")
        self.assertEqual(sorted(s.split("`")[3] for _l, s in found(rep, "SGC149")),
                         ["Lost", "Shipped"])

    def test_known_states_in_any_case_are_quiet(self):
        rep = check(ORDER + "    [Desk] ?> {Order}.state = settled -> [Packer]\n"
                            "    [Desk] ?> {Order}.state != GONE -> [Clerk]\n")
        self.assertEqual(found(rep, "SGC149"), [])

    def test_a_transition_guard_and_a_node_invariant_are_read_too(self):
        rep = check("""
            [Checkout] ~> <Placed>
            [Ops] ~> <Open>
            [Desk] @inv {Order}.state != Archived
            state {Order} {
              +     -<Placed>->  Open
            }
            state [Gate] {
              Shut  -<Open>->  Up   @inv {Order}.state = Setled
            }
            """)
        self.assertEqual([(line, s.split("`")[3]) for line, s in found(rep, "SGC149")],
                         [(3, "Archived"), (8, "Setled")])

    def test_a_glyph_with_no_machine_is_not_judged(self):
        rep = check(ORDER + "    [Desk] ?> {Ticket}.state = Anything -> [Packer]\n")
        self.assertEqual(found(rep, "SGC149"), [])

    def test_another_field_is_not_judged(self):
        rep = check(ORDER + "    [Desk] ?> {Order}.status = Anything -> [Packer]\n")
        self.assertEqual(found(rep, "SGC149"), [])

    def test_an_acknowledgement_covers_it(self):
        rep = check(ORDER + "    # accepts: guard-state-unknown — the archive service owns that state\n"
                            "    [Desk] ?> {Order}.state = Archived -> [Packer]\n")
        self.assertEqual(found(rep, "SGC149"), [])
        self.assertEqual([f.rule.id for f in rep.acknowledged], ["SGC149"])


class GuardedEventDropped(unittest.TestCase):
    def test_a_raise_guarded_on_a_state_that_drops_the_event(self):
        rep = check(ORDER + "    [Payments] ?> {Order}.state ∈ {Open, Settled} ~> <Paid>\n")
        self.assertEqual(found(rep, "SGC140"), [
            (8, "`<Paid>` is raised while `{Order}` is in `Settled`, where no transition "
                "takes it")])

    def test_a_guard_on_the_states_that_take_it_is_quiet(self):
        rep = check(ORDER + "    [Payments] ?> {Order}.state = Open ~> <Paid>\n"
                            "    [Desk] ?> {Order}.state ∈ {Open, Settled} ~> <Cancelled>\n")
        self.assertEqual(found(rep, "SGC140"), [])

    def test_a_negated_guard_lets_every_other_state_through(self):
        rep = check(ORDER + "    [Payments] ?> {Order}.state != Gone ~> <Paid>\n")
        self.assertEqual([s for _l, s in found(rep, "SGC140")], [
            "`<Paid>` is raised while `{Order}` is in `Settled`, where no transition takes it"])

    def test_a_self_loop_takes_the_event(self):
        text = ORDER.replace("    }", "      Settled -<Paid>-> Settled\n    }")
        rep = check(text + "    [Payments] ?> {Order}.state ∈ {Open, Settled} ~> <Paid>\n")
        self.assertEqual(found(rep, "SGC140"), [])

    def test_a_wildcard_takes_the_event(self):
        text = ORDER.replace("    }", "      _ -<Paid>-> Settled\n    }")
        rep = check(text + "    [Payments] ?> {Order}.state ∈ {Open, Settled, Gone} ~> <Paid>\n")
        self.assertEqual(found(rep, "SGC140"), [])

    def test_a_guarded_call_that_raises_nothing_is_not_judged(self):
        rep = check(ORDER + "    [Payments] ?> {Order}.state = Gone -> (Bank) : charge()\n")
        self.assertEqual(found(rep, "SGC140"), [])

    def test_an_event_the_machine_does_not_name_is_not_judged(self):
        rep = check(ORDER + "    [Payments] ?> {Order}.state = Gone ~> <Refunded>\n")
        self.assertEqual(found(rep, "SGC140"), [])

    def test_an_event_aimed_at_another_machine_is_not_judged(self):
        rep = check(ORDER + """
            [Payments] ?> {Order}.state = Gone ~> <Paid>
            <Paid> -> [Till]
            state [Till] {
              Busy -<Paid>-> Idle
            }
            """)
        self.assertEqual(found(rep, "SGC140"), [])

    def test_an_unknown_state_is_the_other_rules(self):
        rep = check(ORDER + "    [Payments] ?> {Order}.state = Opne ~> <Paid>\n")
        self.assertEqual(found(rep, "SGC140"), [])
        self.assertEqual(len(found(rep, "SGC149")), 1)


class TransitionGuards(unittest.TestCase):
    GUARDED = """
        (Operator) ~> <Advance>
        state [Controller] {
          +          -<Advance>->  DualWrite
          DualWrite  -<Advance>->  NewReads   @inv {Diffs}.quiet
          DualWrite  -<Advance>->  DualWrite  @inv not {Diffs}.quiet
        }
        """

    def test_a_condition_on_a_transition_is_not_an_unchecked_law(self):
        rep = check(self.GUARDED, mode="spec")
        self.assertEqual(found(rep, "SGC301"), [])
        on_a_node = check(self.GUARDED.replace("NewReads   @inv {Diffs}.quiet", "NewReads")
                          + "        [Controller] @inv {Diffs}.quiet\n", mode="spec")
        self.assertEqual(len(found(on_a_node, "SGC301")), 1)
        self.assertEqual(found(rep, "SGC143"), [])

    def test_a_lone_guarded_transition_is_quiet_too(self):
        rep = check("""
            (Operator) ~> <Advance>
            state [Controller] {
              +          -<Advance>->  DualWrite
              DualWrite  -<Advance>->  NewReads   @inv {Diffs}.quiet
            }
            """, mode="spec")
        self.assertEqual(found(rep, "SGC301"), [])

    def test_a_free_claim_anywhere_else_is_still_listed(self):
        rep = check(self.GUARDED + "        [Controller] @inv careful\n", mode="spec")
        self.assertEqual([line for line, _s in found(rep, "SGC301")], [7])

    def test_both_guarded_transitions_are_a_choice_the_runs_make(self):
        from sigil.model import scene, sim
        from sigil.core.parse import parse_document
        text = textwrap.dedent(self.GUARDED).lstrip("\n")
        names = [s.name for s in sim.scenarios(scene.build_scene(parse_document(text)))]
        self.assertTrue(any("DualWrite-<Advance>->DualWrite" in n for n in names), names)


class GuardAfterTheTarget(unittest.TestCase):
    """RFC 0005 open question 3: `S -<T>-> D ?> cond` is read by nothing, and lint
    says so (SGL202), naming the one form that is read."""

    MACHINE = """
        #!sketch
        (Operator) ~> <Advance>
        state [Controller] {
          +          -<Advance>->  DualWrite
          DualWrite  -<Advance>->  NewReads   %s
        }
    """

    def lint(self, tail):
        text = textwrap.dedent(self.MACHINE % tail).lstrip("\n")
        return [(d.severity, d.line, d.message) for d in lint.lint(text).diagnostics
                if d.rule == "SGL202"]

    def test_it_is_an_error_that_gives_the_inv_form(self):
        (severity, line, message), = self.lint("?> {Quiet}")
        self.assertEqual((severity, line), ("error", 5))
        self.assertIn("`?> {Quiet}` after a transition's target is not read", message)
        self.assertIn("`DualWrite -<Advance>-> NewReads @inv {Quiet}`", message)

    def test_the_other_modifiers_keep_their_place(self):
        (_s, _l, message), = self.lint("×3 ?> {Order}.state = Open @timeout(5s)")
        self.assertIn("`DualWrite -<Advance>-> NewReads ×3 @inv {Order}.state = Open "
                      "@timeout(5s)`", message)

    def test_the_inv_form_and_a_string_are_quiet(self):
        self.assertEqual(self.lint("@inv {Quiet}"), [])
        self.assertEqual(self.lint('@inv note("?> {Quiet}")'), [])

    def test_it_is_not_a_second_form_of_the_guard(self):
        # The machine reads as it did: the transition is kept, with no condition.
        from sigil.core.parse import parse_state_block
        from sigil.core.statements import read_transition
        line = "DualWrite -<Advance>-> NewReads ?> {Quiet}"
        edge, = parse_state_block([read_transition(1, line, line)], "Controller").edges
        self.assertEqual((edge.label, edge.mods), ("<Advance>", []))


if __name__ == "__main__":
    unittest.main()
